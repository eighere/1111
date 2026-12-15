// 태양계 한 바퀴 — 코드로 3D 공간을 짓고, 그 안에 카메라를 두어 촬영한다.
// renderAt(t) 가 시간 t(초)의 장면을 결정론적으로 그린다. 렌더러(render.mjs)가 프레임마다 호출한다.
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

const W = 1920, H = 1080;
export const DURATION = 80;

// ---------- 결정론적 노이즈 ----------
function hash3(x, y, z) {
  let h = Math.imul(x, 374761393) ^ Math.imul(y, 668265263) ^ Math.imul(z, 1274126177);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967295;
}
const fade = t => t * t * (3 - 2 * t);
function vnoise(x, y, z) {
  const xi = Math.floor(x), yi = Math.floor(y), zi = Math.floor(z);
  const xf = fade(x - xi), yf = fade(y - yi), zf = fade(z - zi);
  const l = (a, b, t) => a + (b - a) * t;
  const c = (dx, dy, dz) => hash3(xi + dx, yi + dy, zi + dz);
  return l(l(l(c(0,0,0), c(1,0,0), xf), l(c(0,1,0), c(1,1,0), xf), yf),
           l(l(c(0,0,1), c(1,0,1), xf), l(c(0,1,1), c(1,1,1), xf), yf), zf);
}
function fbm(x, y, z, oct = 5) {
  let s = 0, a = 0.5, f = 1;
  for (let i = 0; i < oct; i++) { s += a * vnoise(x * f, y * f, z * f); f *= 2.03; a *= 0.5; }
  return s / (1 - Math.pow(0.5, oct));
}
let seed = 1234567;
const rand = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; };

// ---------- 절차적 텍스처 (구면 좌표로 노이즈를 뽑아 이음새가 없다) ----------
function sphereTex(w, h, fn) {
  const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
  const ctx = cv.getContext('2d'); const img = ctx.createImageData(w, h); const d = img.data;
  for (let j = 0; j < h; j++) {
    const lat = Math.PI * (0.5 - (j + 0.5) / h);
    const cy = Math.sin(lat), cr = Math.cos(lat);
    for (let i = 0; i < w; i++) {
      const lon = 2 * Math.PI * (i + 0.5) / w;
      const [r, g, b, a = 255] = fn(cr * Math.cos(lon), cy, cr * Math.sin(lon), lat, lon);
      const k = (j * w + i) * 4; d[k] = r; d[k + 1] = g; d[k + 2] = b; d[k + 3] = a;
    }
  }
  ctx.putImageData(img, 0, 0);
  const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
  return tex;
}
const mix = (c1, c2, t) => c1.map((v, i) => v + (c2[i] - v) * Math.min(1, Math.max(0, t)));
const sstep = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

function rockyTex(base, dark, scale, w = 1024) {
  return sphereTex(w, w / 2, (x, y, z) => {
    const n = fbm(x * scale, y * scale, z * scale, 6);
    const cr = fbm(x * scale * 4 + 9, y * scale * 4, z * scale * 4, 3);
    return mix(mix(dark, base, n * 1.4 - 0.2), dark, sstep(0.62, 0.75, cr) * 0.6);
  });
}
function bandTex(palette, turb, bands, extra, w = 1024) {
  return sphereTex(w, w / 2, (x, y, z, lat, lon) => {
    const n = fbm(x * 3, y * 3, z * 3, 5);
    let v = Math.sin((y + (n - 0.5) * turb) * bands) * 0.5 + 0.5;
    const idx = v * (palette.length - 1); const i0 = Math.floor(idx);
    let c = mix(palette[i0], palette[Math.min(i0 + 1, palette.length - 1)], idx - i0);
    const fine = fbm(x * 12, y * 40, z * 12, 3);
    c = c.map(ch => ch * (0.9 + fine * 0.2));
    return extra ? extra(c, x, y, z, lat, lon) : c;
  });
}

// ---------- 렌더러 / 씬 ----------
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setSize(W, H); renderer.setPixelRatio(1);
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.1;
document.body.prepend(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(42, W / H, 0.05, 8000);
scene.add(new THREE.AmbientLight(0x404a60, 0.35));
const sunLight = new THREE.PointLight(0xfff2e0, 3.2, 0, 0); scene.add(sunLight);

// 별 배경 + 은하수 띠
{
  const N = 16000, pos = new Float32Array(N * 3), col = new Float32Array(N * 3);
  const tilt = new THREE.Euler(0.9, 0.3, 0.4); const v = new THREE.Vector3();
  for (let i = 0; i < N; i++) {
    const band = i > 6000;
    const u = rand() * 2 * Math.PI;
    let yy = band ? (rand() + rand() + rand() - 1.5) * 0.12 : rand() * 2 - 1;
    const r = Math.sqrt(1 - yy * yy);
    v.set(r * Math.cos(u), yy, r * Math.sin(u)); if (band) v.applyEuler(tilt);
    v.multiplyScalar(3000 + rand() * 1500); pos.set([v.x, v.y, v.z], i * 3);
    const b = band ? 0.25 + rand() * 0.45 : 0.4 + Math.pow(rand(), 3) * 0.9;
    const tint = rand();
    col.set(tint < 0.2 ? [b * 0.8, b * 0.9, b * 1.2] : tint > 0.85 ? [b * 1.2, b, b * 0.8] : [b, b, b], i * 3);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  scene.add(new THREE.Points(g, new THREE.PointsMaterial({ size: 2.2, sizeAttenuation: false, vertexColors: true })));
}

// 태양: 시간에 따라 끓어오르는 표면 셰이더 + 코로나
const NOISE_GLSL = `
float h(vec3 p){ p=fract(p*0.3183099+.1); p*=17.0; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float n3(vec3 x){ vec3 i=floor(x); vec3 f=fract(x); f=f*f*(3.0-2.0*f);
 return mix(mix(mix(h(i),h(i+vec3(1,0,0)),f.x),mix(h(i+vec3(0,1,0)),h(i+vec3(1,1,0)),f.x),f.y),
            mix(mix(h(i+vec3(0,0,1)),h(i+vec3(1,0,1)),f.x),mix(h(i+vec3(0,1,1)),h(i+vec3(1,1,1)),f.x),f.y),f.z); }
float fb(vec3 p){ float s=0.0,a=.5; for(int i=0;i<5;i++){ s+=a*n3(p); p*=2.1; a*=.5;} return s; }`;
const sunMat = new THREE.ShaderMaterial({
  uniforms: { uTime: { value: 0 } },
  vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV;
    void main(){ vP=position; vN=normalize(normalMatrix*normal); vec4 mv=modelViewMatrix*vec4(position,1.0); vV=-mv.xyz; gl_Position=projectionMatrix*mv; }`,
  fragmentShader: `uniform float uTime; varying vec3 vP; varying vec3 vN; varying vec3 vV; ${NOISE_GLSL}
    void main(){ vec3 p=normalize(vP)*3.0;
      float n=fb(p+vec3(uTime*.05,uTime*.03,-uTime*.04)); float g=fb(p*4.0-uTime*.1);
      float t=n*.7+g*.3;
      vec3 c=mix(vec3(1.0,.35,.05),vec3(1.0,.85,.45),smoothstep(.3,.75,t));
      float limb=pow(max(dot(normalize(vN),normalize(vV)),0.0),.4);
      gl_FragColor=vec4(c*(1.05+0.9*t)*(.5+.5*limb),1.0); }`,
});
const SUN_R = 10;
const sun = new THREE.Mesh(new THREE.SphereGeometry(SUN_R, 128, 64), sunMat); scene.add(sun);
function glowTex(stops) {
  const cv = document.createElement('canvas'); cv.width = cv.height = 512; const c = cv.getContext('2d');
  const g = c.createRadialGradient(256, 256, 0, 256, 256, 256);
  stops.forEach(([o, col]) => g.addColorStop(o, col)); c.fillStyle = g; c.fillRect(0, 0, 512, 512);
  return new THREE.CanvasTexture(cv);
}
const corona = new THREE.Sprite(new THREE.SpriteMaterial({
  map: glowTex([[0, 'rgba(255,220,150,.9)'], [0.2, 'rgba(255,170,60,.35)'], [0.45, 'rgba(255,120,30,.07)'], [1, 'rgba(255,90,0,0)']]),
  blending: THREE.AdditiveBlending, depthWrite: false, transparent: true }));
corona.scale.setScalar(SUN_R * 5); scene.add(corona);

// 대기 림 글로우 (태양 쪽 면만 빛난다)
function atmosphere(r, color, strength = 1.2, power = 3.0) {
  return new THREE.Mesh(new THREE.SphereGeometry(r, 96, 48), new THREE.ShaderMaterial({
    uniforms: { uColor: { value: new THREE.Color(color) }, uS: { value: strength }, uP: { value: power } },
    vertexShader: `varying vec3 vN; varying vec3 vV; varying vec3 vWN; varying vec3 vWP;
      void main(){ vN=normalize(normalMatrix*normal); vec4 wp=modelMatrix*vec4(position,1.0); vWP=wp.xyz;
        vWN=normalize(mat3(modelMatrix)*normal); vec4 mv=viewMatrix*wp; vV=-mv.xyz; gl_Position=projectionMatrix*mv; }`,
    fragmentShader: `uniform vec3 uColor; uniform float uS; uniform float uP; varying vec3 vN; varying vec3 vV; varying vec3 vWN; varying vec3 vWP;
      void main(){ float f=pow(1.0-abs(dot(normalize(vN),normalize(vV))),uP);
        float lit=clamp(dot(normalize(vWN),normalize(-vWP))*.8+.35,0.0,1.0);
        gl_FragColor=vec4(uColor*f*uS*lit,1.0); }`,
    blending: THREE.AdditiveBlending, transparent: true, depthWrite: false,
  }));
}

// ---------- 행성 ----------
const W0 = 0.015; // 지구 공전 각속도(rad/s)
const bodies = {};
function planet(name, { r, d, phase, tex, tilt = 0, spin = 0.1, atm, rough = 0.95 }) {
  const orbit = new THREE.Group(); scene.add(orbit);
  const tiltG = new THREE.Group(); tiltG.rotation.z = tilt; orbit.add(tiltG);
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(r, 128, 64),
    new THREE.MeshStandardMaterial({ map: tex, roughness: rough, metalness: 0 }));
  tiltG.add(mesh);
  if (atm) orbit.add(atmosphere(r * atm.scale, atm.color, atm.s, atm.p));
  const omega = W0 * Math.pow(44 / d, 1.5);
  const b = { name, r, d, phase, omega, spin, orbit, tiltG, mesh,
    pos: (t) => new THREE.Vector3(d * Math.cos(phase + omega * t), 0, -d * Math.sin(phase + omega * t)) };
  bodies[name] = b;
  // 궤도선
  const pts = []; for (let i = 0; i <= 256; i++) { const a = i / 256 * Math.PI * 2; pts.push(new THREE.Vector3(d * Math.cos(a), 0, -d * Math.sin(a))); }
  const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts),
    new THREE.LineBasicMaterial({ color: 0x8fb4ff, transparent: true, opacity: 0.0, depthWrite: false }));
  scene.add(line); orbitLines.push(line);
  return b;
}
const orbitLines = [];

planet('mercury', { r: 1.0, d: 22, phase: 2.2, tex: rockyTex([170, 160, 150], [80, 74, 70], 4) });
planet('venus', { r: 1.8, d: 32, phase: 0.9, spin: 0.03,
  tex: bandTex([[200, 160, 100], [230, 200, 140], [245, 225, 175], [215, 180, 120]], 1.4, 7),
  atm: { scale: 1.06, color: 0xffd9a0, s: 1.4, p: 2.5 } });
planet('earth', { r: 2.0, d: 44, phase: 4.0, tilt: 0.41, spin: 0.12, rough: 0.8,
  tex: sphereTex(2048, 1024, (x, y, z) => {
    const n = fbm(x * 2.2 + 3, y * 2.2, z * 2.2, 7);
    const ice = sstep(0.82, 0.9, Math.abs(y) + (n - 0.5) * 0.15);
    let c;
    if (n < 0.52) c = mix([8, 30, 80], [25, 80, 140], sstep(0.38, 0.52, n));
    else { const m = fbm(x * 6, y * 6, z * 6, 4); c = mix(mix([60, 110, 50], [150, 130, 80], sstep(0.45, 0.65, m)), [120, 100, 80], sstep(0.62, 0.75, n)); }
    return mix(c, [240, 245, 250], ice);
  }),
  atm: { scale: 1.07, color: 0x5fa8ff, s: 1.6, p: 2.8 } });
{ // 지구 구름
  const clouds = new THREE.Mesh(new THREE.SphereGeometry(2.03, 128, 64), new THREE.MeshStandardMaterial({
    map: sphereTex(1024, 512, (x, y, z) => { const n = fbm(x * 3 + 7, y * 5, z * 3, 6); const a = sstep(0.5, 0.72, n) * 255; return [255, 255, 255, a]; }),
    transparent: true, depthWrite: false, roughness: 1 }));
  bodies.earth.tiltG.add(clouds); bodies.earth.clouds = clouds;
  // 달
  const moon = new THREE.Mesh(new THREE.SphereGeometry(0.55, 64, 32),
    new THREE.MeshStandardMaterial({ map: rockyTex([185, 185, 180], [90, 90, 92], 5, 512), roughness: 1 }));
  bodies.earth.orbit.add(moon); bodies.earth.moon = moon;
}
planet('mars', { r: 1.3, d: 58, phase: 5.3, tilt: 0.44, spin: 0.11,
  tex: sphereTex(1024, 512, (x, y, z) => {
    const n = fbm(x * 3, y * 3, z * 3, 6);
    const c = mix([110, 45, 25], [205, 105, 60], n * 1.5 - 0.2);
    return mix(c, [235, 225, 215], sstep(0.88, 0.93, Math.abs(y)));
  }), atm: { scale: 1.04, color: 0xff9966, s: 0.5, p: 3 } });
planet('jupiter', { r: 6.0, d: 105, phase: 0.2, spin: 0.15,
  tex: bandTex([[200, 170, 140], [235, 220, 200], [170, 120, 90], [225, 200, 170], [150, 110, 85], [240, 230, 215]], 0.5, 18,
    (c, x, y, z, lat, lon) => { // 대적점
      const dl = (lat + 0.38) / 0.09, dn = (Math.atan2(Math.sin(lon - 1.0), Math.cos(lon - 1.0))) / 0.22;
      const e = dl * dl + dn * dn; return e < 1 ? mix(c, [190, 85, 60], (1 - e) * 1.6) : c; }, 2048) });
planet('saturn', { r: 5.0, d: 140, phase: 1.5, tilt: 0.47, spin: 0.14,
  tex: bandTex([[210, 190, 140], [235, 215, 170], [195, 170, 120], [240, 225, 185]], 0.3, 14) });
{ // 토성 고리 (반지름 방향 UV)
  const inner = 6.6, outer = 11.5;
  const geo = new THREE.RingGeometry(inner, outer, 256, 1);
  const p = geo.attributes.position, uv = geo.attributes.uv;
  for (let i = 0; i < p.count; i++) { const r = Math.hypot(p.getX(i), p.getY(i)); uv.setXY(i, (r - inner) / (outer - inner), 0.5); }
  const cv = document.createElement('canvas'); cv.width = 1024; cv.height = 4; const c = cv.getContext('2d');
  for (let i = 0; i < 1024; i++) {
    const u = i / 1024; const n = fbm(u * 60, 0.5, 0.5, 4);
    let a = 0.35 + n * 0.6; if (u > 0.55 && u < 0.6) a *= 0.08; if (u < 0.12) a *= 0.35; if (u > 0.93) a *= 0.4;
    const b = 170 + n * 70; c.fillStyle = `rgba(${b},${b * 0.92},${b * 0.78},${a})`; c.fillRect(i, 0, 1, 4);
  }
  const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace;
  const ring = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ map: tex, emissiveMap: tex, emissive: 0x9a8a70, transparent: true, side: THREE.DoubleSide, depthWrite: false, roughness: 1 }));
  ring.rotation.x = -Math.PI / 2; bodies.saturn.tiltG.add(ring);
}
planet('uranus', { r: 3.2, d: 175, phase: 3.0, tilt: 1.71, spin: 0.1,
  tex: bandTex([[160, 215, 220], [175, 225, 228], [150, 205, 215]], 0.2, 8),
  atm: { scale: 1.05, color: 0x9ff0ff, s: 0.9, p: 3 } });
planet('neptune', { r: 3.1, d: 205, phase: 4.6, tilt: 0.49, spin: 0.11,
  tex: bandTex([[40, 70, 170], [60, 100, 200], [35, 60, 150], [80, 125, 215]], 0.6, 10,
    (c, x, y, z, lat, lon) => { const dl = (lat + 0.35) / 0.08, dn = Math.atan2(Math.sin(lon - 2.5), Math.cos(lon - 2.5)) / 0.16;
      const e = dl * dl + dn * dn; return e < 1 ? mix(c, [20, 30, 90], (1 - e) * 1.4) : c; }),
  atm: { scale: 1.05, color: 0x6f9bff, s: 1.0, p: 3 } });

// 소행성대
const BELT_R = 74, BELT_OMEGA = W0 * Math.pow(44 / BELT_R, 1.5);
const belt = new THREE.Group(); scene.add(belt);
{
  const geo = new THREE.IcosahedronGeometry(1, 2); const p = geo.attributes.position; const v = new THREE.Vector3();
  for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i); const k = 0.7 + 0.6 * vnoise(v.x * 2 + 5, v.y * 2, v.z * 2); v.multiplyScalar(k); p.setXYZ(i, v.x, v.y, v.z); }
  geo.computeVertexNormals();
  const N = 5000; const inst = new THREE.InstancedMesh(geo, new THREE.MeshStandardMaterial({ color: 0x8a7f74, roughness: 1, flatShading: true }), N);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), e = new THREE.Euler();
  for (let i = 0; i < N; i++) {
    const a = rand() * Math.PI * 2, r = BELT_R + (rand() + rand() - 1) * 8, y = (rand() + rand() - 1) * 2.5;
    e.set(rand() * 6, rand() * 6, rand() * 6); q.setFromEuler(e);
    const sc = 0.04 + Math.pow(rand(), 5) * 0.42; s.set(sc, sc * (0.6 + rand() * 0.5), sc * (0.7 + rand() * 0.4));
    m.compose(new THREE.Vector3(r * Math.cos(a), y, -r * Math.sin(a)), q, s); inst.setMatrixAt(i, m);
    const g = 0.75 + rand() * 0.4; inst.setColorAt(i, new THREE.Color(g, g * 0.95, g * 0.9));
  }
  belt.add(inst);
}

// ---------- 카메라 샷 ----------
const ease = t => t < 0 ? 0 : t > 1 ? 1 : t * t * (3 - 2 * t);
const lerp = (a, b, k) => a + (b - a) * k;
function dirFrom(az, el) { return new THREE.Vector3(Math.cos(el) * Math.cos(az), Math.sin(el), -Math.cos(el) * Math.sin(az)); }
// 행성 주위를 도는 샷. a=0 이면 태양 쪽(정면 조명), ±값이면 명암 경계가 보인다.
function orbitShot(name, t0, t1, { d0, d1, a0, a1, e0, e1 = e0 }) {
  return { t0, t1, eval(t) {
    const k = (t - t0) / (t1 - t0); const b = bodies[name]; const P = b.pos(t);
    const base = Math.atan2(-P.z, P.x) + Math.PI;
    const pos = P.clone().add(dirFrom(base + lerp(a0, a1, k), lerp(e0, e1, k)).multiplyScalar(lerp(d0, d1, ease(k))));
    return { pos, look: P };
  } };
}
const shots = [
  { t0: 0, t1: 7, eval(t) { const k = ease(t / 7); return { pos: new THREE.Vector3(lerp(-60, 0, k), lerp(330, 150, k), lerp(520, 300, k)), look: new THREE.Vector3(0, 0, 0) }; } },
  { t0: 7, t1: 14, eval(t) { const k = (t - 7) / 7; return { pos: dirFrom(lerp(1.2, 2.2, k), lerp(0.28, 0.12, k)).multiplyScalar(lerp(48, 36, ease(k))), look: new THREE.Vector3(0, 0, 0) }; } },
  orbitShot('mercury', 14, 19, { d0: 6.5, d1: 4.8, a0: -1.1, a1: -0.4, e0: 0.3, e1: 0.22 }),
  orbitShot('venus', 19, 24, { d0: 9, d1: 7.2, a0: 1.0, a1: 0.45, e0: 0.3, e1: 0.2 }),
  { t0: 24, t1: 33, eval(t) { const s = orbitShot('earth', 24, 33, { d0: 13, d1: 8.5, a0: -1.25, a1: -0.15, e0: 0.32, e1: 0.14 }).eval(t);
    const M = bodies.earth.moon.getWorldPosition(new THREE.Vector3()); s.look = s.look.clone().lerp(M, 0.18); return s; } },
  orbitShot('mars', 33, 39, { d0: 7, d1: 5.4, a0: 1.1, a1: 0.45, e0: 0.3, e1: 0.2 }),
  { t0: 39, t1: 45, eval(t) { // 소행성대 관통 비행
    const phi = 1.2 + BELT_OMEGA * t + 0.11 * (t - 39);
    const pos = new THREE.Vector3(BELT_R * Math.cos(phi), 1.2 + 0.4 * Math.sin(t), -BELT_R * Math.sin(phi));
    const ah = phi + 0.16; const look = new THREE.Vector3((BELT_R - 2) * Math.cos(ah), 0, -(BELT_R - 2) * Math.sin(ah));
    return { pos, look }; } },
  orbitShot('jupiter', 45, 53, { d0: 28, d1: 20, a0: -1.15, a1: -0.25, e0: 0.22, e1: 0.1 }),
  orbitShot('saturn', 53, 62, { d0: 42, d1: 27, a0: 1.0, a1: 0.2, e0: 0.75, e1: 0.3 }),
  orbitShot('uranus', 62, 66.5, { d0: 17, d1: 13, a0: -0.95, a1: -0.35, e0: 0.22 }),
  orbitShot('neptune', 66.5, 71, { d0: 13, d1: 10.5, a0: 0.95, a1: 0.35, e0: 0.18 }),
  { t0: 71, t1: DURATION, eval(t) { const k = ease((t - 71) / (DURATION - 71 - 1)); return { pos: new THREE.Vector3(lerp(40, 0, k), lerp(70, 470, k), lerp(150, 330, k)), look: new THREE.Vector3(0, 0, 0) }; } },
];
const BLEND = 2.0;
function cameraAt(t) {
  let i = shots.findIndex(s => t >= s.t0 && t < s.t1); if (i < 0) i = shots.length - 1;
  const cur = shots[i].eval(t);
  if (i > 0 && t < shots[i].t0 + BLEND) {
    const prev = shots[i - 1].eval(t); const k = ease((t - shots[i].t0) / BLEND);
    const kl = ease(Math.min(1, (t - shots[i].t0) / (BLEND * 0.6))); // 카메라가 먼저 다음 대상 쪽으로 고개를 돌린다
    return { pos: prev.pos.lerp(cur.pos, k), look: prev.look.lerp(cur.look, kl) };
  }
  return cur;
}

// ---------- 자막 ----------
const captions = [
  [7.4, 13.6, '태양', '태양계 전체 질량의 99.8%를 차지하는 별'],
  [15.4, 18.8, '수성', '태양에 가장 가까운 행성 · 1년이 88일'],
  [20.4, 23.8, '금성', '두꺼운 대기에 갇힌 열 · 표면 약 465°C'],
  [25.6, 32.6, '지구와 달', '액체 물이 흐르는 행성 · 달은 27.3일마다 한 바퀴'],
  [34.6, 38.6, '화성', '붉은 산화철 먼지로 덮인 사막 행성'],
  [40.2, 44.6, '소행성대', '화성과 목성 사이를 도는 수많은 암석 조각'],
  [46.6, 52.6, '목성', '지구 1,300개가 들어가는 가장 큰 행성'],
  [55.0, 61.6, '토성', '얼음과 암석 조각으로 이루어진 거대한 고리'],
  [63.8, 66.3, '천왕성', '옆으로 누운 채 자전하는 얼음 거인'],
  [68.2, 70.8, '해왕성', '초속 수백 m의 바람이 부는 가장 먼 행성'],
  [72.6, 78.2, '하나의 공간, 하나의 카메라', '모든 장면은 코드로 지은 하나의 3D 우주 안에서 촬영되었습니다'],
];
const capEl = document.getElementById('cap'), capT = capEl.querySelector('.t'), capS = capEl.querySelector('.s');
const titleEl = document.getElementById('title'), fadeEl = document.getElementById('fade');
titleEl.querySelector('.t').textContent = '태양계 한 바퀴';
titleEl.querySelector('.s').textContent = '코드로 지은 우주를 카메라로 여행하다';
const win = (t, a, b, f = 0.7) => Math.min(ease((t - a) / f), ease((b - t) / f));

// ---------- 합성 ----------
const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
composer.addPass(new UnrealBloomPass(new THREE.Vector2(W, H), 0.6, 0.5, 0.92));
composer.addPass(new OutputPass());

function renderAt(t) {
  sunMat.uniforms.uTime.value = t;
  for (const b of Object.values(bodies)) {
    b.orbit.position.copy(b.pos(t)); b.mesh.rotation.y = b.spin * t;
  }
  bodies.earth.clouds.rotation.y = 0.02 * t;
  const ma = 0.9 + 0.25 * t; bodies.earth.moon.position.set(5 * Math.cos(ma), 0.4 * Math.sin(ma), -5 * Math.sin(ma));
  bodies.earth.moon.rotation.y = ma;
  belt.rotation.y = BELT_OMEGA * t;
  const lineOp = 0.22 * Math.max(1 - ease((t - 5) / 3), ease((t - 72) / 3));
  orbitLines.forEach(l => { l.material.opacity = lineOp; l.visible = lineOp > 0.003; });

  const c = cameraAt(t); camera.position.copy(c.pos); camera.lookAt(c.look);
  scene.updateMatrixWorld(true);
  composer.render();

  titleEl.style.opacity = win(t, 0.8, 6.4, 1.0);
  const cap = captions.find(([a, b]) => t >= a - 0.1 && t <= b + 0.1);
  if (cap) { capT.textContent = cap[2]; capS.textContent = cap[3]; capEl.style.opacity = win(t, cap[0], cap[1]); }
  else capEl.style.opacity = 0;
  capEl.style.transform = cap ? `translateY(${(1 - win(t, cap[0], cap[1])) * 14}px)` : '';
  fadeEl.style.opacity = Math.max(1 - ease(t / 1.0), ease((t - (DURATION - 1.6)) / 1.5));
}
window.renderAt = renderAt;
window.DURATION = DURATION;
window.sceneReady = true;

if (new URLSearchParams(location.search).has('preview')) {
  const st = performance.now(); const loop = () => { renderAt(((performance.now() - st) / 1000) % DURATION); requestAnimationFrame(loop); }; loop();
}
