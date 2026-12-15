// 무대를 코드로 짓고, 코드로 모델링한 캐릭터가 춤추는 것을 카메라로 촬영한다.
// renderAt(t): 시간 t(초)의 장면을 결정론적으로 그린다. 100 BPM, 조명/컷/안무가 박자에 맞는다.
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { Reflector } from 'three/addons/objects/Reflector.js';

const W = 1920, H = 1080;
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { buildCharacter } from './character.js';
import { pose, BPM, B as BEAT, DURATION } from './choreo.js';

let seed = 99;
const rand = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; };
const clamp01 = x => Math.min(1, Math.max(0, x));
const ease = t => { t = clamp01(t); return t * t * (3 - 2 * t); };
const easeIO = t => { t = clamp01(t); return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; };
const lerp = (a, b, k) => a + (b - a) * k;
const V = (x, y, z) => new THREE.Vector3(x, y, z);
const kick = t => { const b = t / BEAT; return (b < 16 || (b >= 64 && b < 72) || b >= 78) ? 0 : Math.exp(-(b % 1) * 5); };

// ---------- 렌더러 ----------
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setSize(W, H); renderer.setPixelRatio(1);
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 0.85;
document.body.prepend(renderer.domElement);
const scene = new THREE.Scene();
scene.fog = new THREE.FogExp2(0x050208, 0.035);
const camera = new THREE.PerspectiveCamera(35, W / H, 0.05, 200);

const loader = new THREE.TextureLoader();
const loadTex = async (url) => { const t = await loader.loadAsync(url); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; };
const [texSmile, texPortrait, texFace] = await Promise.all(['smile.png', 'portrait.png', 'face_tex.jpg'].map(n => loadTex(`assets/${n}`)));

function canvasTex(w, h, draw, srgb = true) {
  const cv = document.createElement('canvas'); cv.width = w; cv.height = h; draw(cv.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(cv); if (srgb) t.colorSpace = THREE.SRGBColorSpace; return t;
}
const softDot = canvasTex(128, 128, (c) => { const g = c.createRadialGradient(64, 64, 0, 64, 64, 64);
  g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.3, 'rgba(255,255,255,.5)'); g.addColorStop(1, 'rgba(255,255,255,0)'); c.fillStyle = g; c.fillRect(0, 0, 128, 128); });

// ---------- 바닥: 반사 + 검은 무대 바닥 + 테이프 라인 ----------
const floorMirror = new Reflector(new THREE.PlaneGeometry(60, 60), { textureWidth: W / 2, textureHeight: H / 2, color: 0x8a8a8a });
floorMirror.rotation.x = -Math.PI / 2; scene.add(floorMirror);
{
  const tex = canvasTex(2048, 2048, (c, w, h) => {
    c.fillStyle = 'rgba(4,4,6,0.72)'; c.fillRect(0, 0, w, h);
    const m = w / 60; // 1m 당 픽셀
    c.strokeStyle = 'rgba(70,70,80,0.9)'; c.lineWidth = 2;
    for (let x = -30; x <= 30; x += 2.5) { c.beginPath(); c.moveTo((x + 30) * m, 0); c.lineTo((x + 30) * m, h); c.stroke(); }
    for (let z = -30; z <= 30; z += 2.5) { c.beginPath(); c.moveTo(0, (z + 30) * m); c.lineTo(w, (z + 30) * m); c.stroke(); }
    c.strokeStyle = 'rgba(200,200,210,0.5)'; c.lineWidth = 3; // 센터 마크 (T자 테이프)
    c.beginPath(); c.moveTo(29.7 * m, 30 * m); c.lineTo(30.3 * m, 30 * m); c.moveTo(30 * m, 29.85 * m); c.lineTo(30 * m, 30.3 * m); c.stroke();
    for (let i = 0; i < 400; i++) { c.fillStyle = `rgba(120,120,130,${rand() * 0.25})`; c.fillRect(rand() * w, rand() * h, 1 + rand() * 30, 1); } // 스크래치
  });
  const over = new THREE.Mesh(new THREE.PlaneGeometry(60, 60), new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false }));
  over.rotation.x = -Math.PI / 2; over.position.y = 0.002; scene.add(over);
}

// ---------- LED 월: 쉐브론 패턴 + 이미지 ----------
const LED_W = 15, LED_H = LED_W * 9 / 16;
const ledMat = new THREE.ShaderMaterial({
  uniforms: { uTime: { value: 0 }, uImg: { value: texPortrait }, uImgAspect: { value: 1 }, uImgMix: { value: 0 }, uImgScale: { value: 0.95 },
    uPower: { value: 0 }, uBoot: { value: 0 }, uFlash: { value: 0 }, uHue: { value: 0 } },
  vertexShader: `varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`,
  fragmentShader: `uniform float uTime,uImgAspect,uImgMix,uImgScale,uPower,uBoot,uFlash,uHue; uniform sampler2D uImg; varying vec2 vUv;
    void main(){
      const float A=16.0/9.0; vec2 p=vec2((vUv.x-0.5)*A, vUv.y-0.5);
      float s=abs(p.x)*1.1-abs(p.y)*1.3+uTime*0.22;
      float d=abs(fract(s*1.4)-0.5); float line=smoothstep(0.05,0.0,0.5-d-0.0)+smoothstep(0.47,0.5,d)*1.0;
      float glow=exp(-(0.5-d)*10.0)*0.6;
      vec3 red=mix(vec3(1.0,0.08,0.06),vec3(1.0,0.35,0.1),uHue);
      vec3 col=red*(line*1.3+glow*0.5)+vec3(0.18,0.01,0.02)*(1.0-length(p)*1.1);
      float ih=uImgScale; float iw=ih*uImgAspect/A;
      vec2 iuv=(vUv-vec2(0.5-iw*0.5,0.5-ih*0.5))/vec2(iw,ih);
      if(iuv.x>0.0&&iuv.x<1.0&&iuv.y>0.0&&iuv.y<1.0){ vec4 im=texture2D(uImg,iuv);
        col=mix(col,col*0.25+im.rgb*0.72,im.a*uImgMix); }
      float scan=0.92+0.08*sin(vUv.y*540.0*3.14159);
      float boot=smoothstep(uBoot*1.15-0.15,uBoot*1.15,1.0-vUv.y); boot=1.0-boot;
      col*=scan*uPower*boot;
      col+=vec3(uFlash);
      gl_FragColor=vec4(col,1.0); }`,
});
const led = new THREE.Mesh(new THREE.PlaneGeometry(LED_W, LED_H), ledMat);
led.position.set(0, 0.7 + LED_H / 2, -6.5); scene.add(led);
const darkMetal = new THREE.MeshBasicMaterial({ color: 0x141418 });
{ const frame = new THREE.Mesh(new THREE.BoxGeometry(LED_W + 0.4, LED_H + 0.4, 0.3), darkMetal); frame.position.set(0, led.position.y, -6.7); scene.add(frame); }

// ---------- 트러스 ----------
function truss(a, b, size = 0.35) {
  const g = new THREE.Group(); const dir = b.clone().sub(a); const len = dir.length();
  const bar = (w, h, d, x, y, z) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), darkMetal); m.position.set(x, y, z); g.add(m); };
  for (const [x, z] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) bar(0.04, len, 0.04, x * size / 2, len / 2, z * size / 2);
  for (let y = 0; y < len; y += size) { bar(size, 0.03, 0.03, 0, y, size / 2); bar(size, 0.03, 0.03, 0, y, -size / 2); bar(0.03, 0.03, size, size / 2, y, 0); bar(0.03, 0.03, size, -size / 2, y, 0); }
  g.position.copy(a); g.quaternion.setFromUnitVectors(V(0, 1, 0), dir.normalize()); scene.add(g); return g;
}
truss(V(-9, 0, -1.5), V(-9, 7.6, -1.5)); truss(V(9, 0, -1.5), V(9, 7.6, -1.5)); truss(V(-9, 7.6, -1.5), V(9, 7.6, -1.5));
truss(V(-9, 0, -5.5), V(-9, 7.6, -5.5)); truss(V(9, 0, -5.5), V(9, 7.6, -5.5)); truss(V(-9, 7.6, -5.5), V(9, 7.6, -5.5));

// 측면 조명 타워 (LED PAR 패널)
const parTex = canvasTex(256, 1024, (c, w, h) => {
  c.fillStyle = '#0a0a0c'; c.fillRect(0, 0, w, h);
  for (let r = 0; r < 4; r++) { const cy = 130 + r * 255; c.fillStyle = '#1b1b20'; c.beginPath(); c.arc(128, cy, 100, 0, 7); c.fill();
    for (let k = 0; k < 19; k++) { const a = k * 2.4, rr = k === 0 ? 0 : 25 + (k % 3) * 22; c.fillStyle = '#ffffff';
      c.beginPath(); c.arc(128 + Math.cos(a) * rr, cy + Math.sin(a) * rr, 9, 0, 7); c.fill(); } }
});
const parMats = [];
for (const x of [-7.6, 7.6]) {
  const m = new THREE.MeshBasicMaterial({ map: parTex, color: 0x111111 }); parMats.push(m);
  const tower = new THREE.Mesh(new THREE.BoxGeometry(1.3, 5.2, 0.8), [darkMetal, darkMetal, darkMetal, darkMetal, m, darkMetal]);
  tower.position.set(x, 2.6, -5.2); scene.add(tower);
}

// ---------- 무빙 라이트 빔 ----------
const beamGeo = (() => { const L = 14; const g = new THREE.CylinderGeometry(0.05, 1.0, L, 40, 1, true); g.translate(0, -L / 2, 0); return g; })();
function makeBeam(pos) {
  const mat = new THREE.ShaderMaterial({
    uniforms: { uColor: { value: new THREE.Color(1, 1, 1) }, uI: { value: 0 } },
    vertexShader: `varying vec3 vN; varying vec3 vV; varying float vT;
      void main(){ vT=-position.y/14.0; vN=normalize(normalMatrix*normal); vec4 mv=modelViewMatrix*vec4(position,1.0); vV=-mv.xyz; gl_Position=projectionMatrix*mv; }`,
    fragmentShader: `uniform vec3 uColor; uniform float uI; varying vec3 vN; varying vec3 vV; varying float vT;
      void main(){ float f=abs(dot(normalize(vN),normalize(vV))); float a=pow(f,3.5)*pow(1.0-clamp(vT,0.0,1.0),2.0)*uI*0.5;
        gl_FragColor=vec4(uColor*a,1.0); }`,
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide,
  });
  const mesh = new THREE.Mesh(beamGeo, mat); mesh.position.copy(pos); scene.add(mesh);
  const lens = new THREE.Sprite(new THREE.SpriteMaterial({ map: softDot, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true }));
  lens.position.copy(pos); lens.scale.setScalar(0.8); scene.add(lens);
  const head = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.22, 0.35, 16), darkMetal); head.position.copy(pos).add(V(0, 0.2, 0)); scene.add(head);
  return { mesh, mat, lens, pos };
}
const topBeams = [-6, -3.6, -1.2, 1.2, 3.6, 6].map(x => makeBeam(V(x, 7.3, -1.5)));
const backBeams = [-6.5, -3.2, 0, 3.2, 6.5].map(x => makeBeam(V(x, 0.35, -5.6)));
const spot = makeBeam(V(0, 7.3, 0.6));
const DOWN = V(0, -1, 0);
function aim(b, dir, color, inten) {
  b.mesh.quaternion.setFromUnitVectors(DOWN, dir.clone().normalize());
  b.mat.uniforms.uColor.value.copy(color); b.mat.uniforms.uI.value = inten;
  b.lens.material.color.copy(color).multiplyScalar(Math.min(1.5, inten * 1.2)); b.lens.visible = inten > 0.01;
}
const pool = new THREE.Mesh(new THREE.CircleGeometry(1.4, 48), new THREE.MeshBasicMaterial({ map: softDot, color: 0xffffff, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
pool.rotation.x = -Math.PI / 2; pool.position.y = 0.004; scene.add(pool);

// ---------- 헤이즈 + 파티클 ----------
const hazeTex = canvasTex(256, 256, (c) => {
  for (let i = 0; i < 40; i++) { const x = 60 + rand() * 136, y = 60 + rand() * 136, r = 30 + rand() * 60;
    const g = c.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, 'rgba(255,255,255,.12)'); g.addColorStop(1, 'rgba(255,255,255,0)'); c.fillStyle = g; c.fillRect(0, 0, 256, 256); }
});
const hazes = [];
for (let i = 0; i < 14; i++) {
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: hazeTex, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, opacity: 0 }));
  s.position.set((rand() - 0.5) * 16, 1 + rand() * 5, -5 + rand() * 6); s.scale.setScalar(5 + rand() * 5); s.userData.p = rand() * 10; scene.add(s); hazes.push(s);
}
const PN = 700; const pBase = new Float32Array(PN * 3); const pPos = new Float32Array(PN * 3);
for (let i = 0; i < PN; i++) pBase.set([(rand() - 0.5) * 18, rand() * 8, -6 + rand() * 10], i * 3);
const pGeo = new THREE.BufferGeometry(); pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
const pMat = new THREE.PointsMaterial({ map: softDot, size: 0.05, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, color: 0xffe8d0 });
scene.add(new THREE.Points(pGeo, pMat));


// ---------- 캐릭터 + 조명 ----------
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture; scene.environmentIntensity = 0.22;
const headData = await (await fetch('assets/head.json')).json();
const ch = buildCharacter({ face: texFace, head: headData }); scene.add(ch.group);
const hemi = new THREE.HemisphereLight(0x8890b0, 0x201418, 0.5); scene.add(hemi);
const keyL = new THREE.SpotLight(0xfff2e6, 120, 0, 0.32, 0.7, 2); keyL.position.set(1.8, 7.0, 6.5); keyL.castShadow = true;
keyL.shadow.mapSize.set(2048, 2048); keyL.shadow.bias = -0.0004; keyL.shadow.camera.near = 2; keyL.shadow.camera.far = 20; scene.add(keyL, keyL.target);
const fill = new THREE.SpotLight(0xd8e4ff, 40, 0, 0.45, 0.9, 2); fill.position.set(-4, 2.2, 5); scene.add(fill, fill.target);
const rimA = new THREE.SpotLight(0xff3040, 120, 0, 0.4, 0.7, 2); rimA.position.set(-3.5, 5.5, -3.5); scene.add(rimA, rimA.target);
const rimB = new THREE.SpotLight(0x3a8cff, 120, 0, 0.4, 0.7, 2); rimB.position.set(3.5, 5.5, -3.5); scene.add(rimB, rimB.target);
const shadowRecv = new THREE.Mesh(new THREE.PlaneGeometry(30, 30), new THREE.ShadowMaterial({ opacity: 0.55 }));
shadowRecv.rotation.x = -Math.PI / 2; shadowRecv.position.y = 0.003; shadowRecv.receiveShadow = true; scene.add(shadowRecv);

// ---------- 카메라 연출 (박 단위 샷 목록, 캐릭터를 따라간다) ----------
const tmpV = new THREE.Vector3();
const wp = (bone) => ch.bones[bone].getWorldPosition(new THREE.Vector3());
function hand(t, amt = 1) { // 핸드헬드 흔들림
  return V(Math.sin(t * 1.3) * 0.6 + Math.sin(t * 3.1) * 0.25, Math.sin(t * 1.7 + 1) * 0.5 + Math.sin(t * 2.9) * 0.2, Math.sin(t * 1.1 + 2) * 0.4).multiplyScalar(0.012 * amt);
}
const around = (c, ang, r, y) => V(c.x + Math.sin(ang) * r, y, c.z + Math.cos(ang) * r);
const L = (a, b, k) => a + (b - a) * k;
const SHOTS = [
  [0, 8, (k, t, A) => ({ pos: V(L(-1.8, -0.9, easeIO(k)), L(0.95, 1.1, k), L(6.8, 5.0, easeIO(k))), look: V(0, 1.15, 0), fov: 32 })],
  [8, 16, (k, t, A) => ({ pos: around(A.root, L(0.55, -0.15, easeIO(k)), L(3.2, 2.6, easeIO(k)), 1.35).add(hand(t)), look: A.chest.clone().add(V(0, 0.02, 0)), fov: 32 })],
  [16, 20, (k, t, A) => ({ pos: V(A.root.x + 0.3, 1.42, A.root.z + L(2.9, 2.2, k)).add(hand(t, 1.5)), look: V(A.root.x, 1.08, A.root.z), fov: 34 })],
  [20, 24, (k, t, A) => ({ pos: around(A.root, L(0.55, 0.35, k), 1.6, 1.38).add(hand(t, 1.5)), look: A.chest.clone().add(V(0, 0.1, 0)), fov: 38 })],
  [24, 28, (k, t, A) => ({ pos: around(A.root, L(0.35, -0.25, easeIO(k)), 3.1, 1.15).add(hand(t)), look: V(A.root.x, 0.95, A.root.z), fov: 30 })],
  [28, 32, (k, t, A) => ({ pos: around(A.root, L(-0.75, -0.55, k), 2.2, L(1.0, 1.5, easeIO(k))).add(hand(t)), look: A.chest.clone().add(V(0, -0.05, 0)), fov: 32 })],
  [32, 34, (k, t, A) => ({ pos: V(A.root.x - 2.6, 1.0, A.root.z + 4.6), look: V(A.root.x, 1.3, A.root.z - 1), fov: 34 })],
  [34, 36, (k, t, A) => ({ pos: V(A.root.x + 2.2, 0.85, A.root.z + 4.0), look: V(A.root.x, 1.2, A.root.z), fov: 32 })],
  [36, 40, (k, t, A) => ({ pos: around(A.root, L(-0.3, 0.25, k), 1.7, A.head.y - 0.05).add(hand(t, 0.8)), look: A.head.clone().add(V(0, -0.2, 0)), fov: 32 })],
  [40, 44, (k, t, A) => ({ pos: around(A.root, L(0.7, -0.5, easeIO(k)), 3.3, 1.9), look: V(A.root.x, 0.95, A.root.z), fov: 34 })],
  [44, 48, (k, t, A) => ({ pos: V(A.root.x + 0.2, L(1.45, 1.25, easeIO(k)), A.root.z + 2.6).add(hand(t)), look: V(A.root.x, L(1.1, 0.95, easeIO(k)), A.root.z), fov: 32 })],
  [48, 50, (k, t, A) => ({ pos: V(A.root.x + 0.1, 1.38, A.root.z + 1.9).add(hand(t, 2)), look: A.chest.clone().add(V(0, 0.1, 0)), fov: 38 })],
  [50, 52, (k, t, A) => ({ pos: around(A.root, -0.8, 2.4, 1.25).add(hand(t, 2)), look: A.chest.clone(), fov: 34 })],
  [52, 54, (k, t, A) => ({ pos: V(A.root.x + 3.6, 0.9, A.root.z + 3.2).add(hand(t, 1.5)), look: V(A.root.x, 1.1, A.root.z), fov: 32 })],
  [54, 56, (k, t, A) => ({ pos: around(A.root, 0.6, 1.9, 1.45).add(hand(t, 2)), look: A.head.clone().add(V(0, -0.25, 0)), fov: 36 })],
  [56, 64, (k, t, A) => ({ pos: V(A.root.x + L(-2.2, 2.0, easeIO(k)), 1.25, A.root.z + 2.3).add(hand(t)), look: V(A.root.x, 1.05, A.root.z), fov: 32 })],
  [64, 72, (k, t, A) => ({ pos: around(A.root, L(-1.2, 1.0, easeIO(k)), 2.7, 1.3), look: A.chest.clone().add(V(0, 0.05, 0)), fov: 32 })],
  [72, 80, (k, t, A) => { const r = L(4.6, 1.15, easeIO(Math.min(1, k * 1.15))); return { pos: V(A.root.x + 0.08, L(1.25, A.head.y + 0.03, easeIO(k)), A.root.z + r).add(hand(t, 0.6)),
      look: V(A.root.x, L(1.0, A.head.y + 0.02, easeIO(k)), A.root.z), fov: L(32, 30, k) }; }],
];
function cameraAt(t) {
  const beat = t / BEAT; const s = SHOTS.find(([a, b]) => beat >= a && beat < b) || SHOTS[SHOTS.length - 1];
  const P = pose(t); const A = { root: V(P.rootX, 0, P.rootZ), chest: wp('chest'), head: wp('head').add(V(0, 0.08, 0)) };
  return s[2]((beat - s[0]) / (s[1] - s[0]), t, A);
}
const flashBeats = [16, 32, 48, 64, 72];

// ---------- 팔레트 ----------
const C = (h) => new THREE.Color(h);
const WARM = C(0xfff0d8), RED = C(0xff2a3a), BLUE = C(0x3a8cff), ICE = C(0xbfe2ff), GOLD = C(0xffc46b), MAG = C(0xff3a8c);

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
composer.addPass(new UnrealBloomPass(new THREE.Vector2(W, H), 0.4, 0.45, 0.9));
composer.addPass(new OutputPass());
const flashEl = document.getElementById('flash'), fadeEl = document.getElementById('fade');

function renderAt(t) {
  const beat = t / BEAT, k = kick(t);
  // 섹션: 0 인트로 / 1 드롭 / 3 골드 / 4 스트로브 / 2 브리지(블루) / 5 엔딩
  const sec = beat < 16 ? 0 : beat < 32 ? 1 : beat < 48 ? 3 : beat < 64 ? 4 : beat < 72 ? 2 : 5;

  // 캐릭터 (2차 모션 포함) → 카메라
  ch.update(t, pose);
  const c = cameraAt(t); camera.position.copy(c.pos); camera.lookAt(c.look); camera.fov = c.fov; camera.updateProjectionMatrix();

  const tint = [WARM, RED, BLUE, GOLD, ICE, WARM][sec];
  const rimCols = [[GOLD, GOLD], [RED, BLUE], [BLUE, ICE], [GOLD, RED], [RED, BLUE], [WARM, MAG]][sec];
  const hipsW = wp('hips'); const chestW = wp('chest');
  keyL.target.position.copy(chestW); fill.target.position.copy(chestW); rimA.target.position.copy(chestW); rimB.target.position.copy(chestW);
  const on = (i) => sec === 0 ? ease((t - 2.4 - i * BEAT) / 0.2) : 1;
  keyL.intensity = sec === 0 ? 120 * ease((beat - 9) / 4) : sec === 5 && beat >= 78 ? 0 : 120 * (1 + 0.12 * k);
  fill.intensity = sec === 0 ? 10 * ease((beat - 9) / 4) : 40;
  rimA.color.copy(rimCols[0]); rimB.color.copy(rimCols[1]);
  const rimI = sec === 0 ? 220 * ease((t - 1.0) / 2.0) : sec === 4 ? (Math.floor(beat * 2) % 2 ? 260 : 90) : 160 + 120 * k;
  rimA.intensity = rimI; rimB.intensity = sec === 0 ? rimI : rimI;
  hemi.intensity = sec === 0 ? 0.2 : 0.5;

  // 무빙 빔
  topBeams.forEach((b, i) => {
    let dir, col, I;
    if (sec === 0) { dir = V((i < 3 ? -1 : 1) * 0.15, -1, 0.35); col = WARM; I = on(i) * 0.3; }
    else if (sec === 1) { dir = V(Math.sin(t * 1.1 + i) * 0.6, -1, 0.4 + Math.cos(t * 0.9 + i) * 0.3); col = i % 2 ? RED : BLUE; I = 0.42 + 0.3 * k; }
    else if (sec === 2) { dir = V(-b.pos.x * 0.12, -1, 0.15 + 0.1 * Math.sin(t + i)); col = i % 2 ? BLUE : ICE; I = 0.25; }
    else if (sec === 3) { const a = t * 0.7 + i * 1.05; dir = V(Math.sin(a) * 0.9, -1, 0.5 + 0.4 * Math.cos(a)); col = i % 2 ? GOLD : RED; I = 0.42 + 0.3 * k; }
    else if (sec === 4) { const strobe = Math.floor(beat * 2 + i) % 2; dir = V(Math.sin(t * 2.0 + i * 0.8) * 0.9, -1, Math.cos(t * 1.5 + i) * 0.7); col = [RED, BLUE, MAG][i % 3]; I = strobe ? 0.7 : 0.1; }
    else { dir = V(0, -1, 0.3); col = WARM; I = beat < 74 ? 0.3 * (1 - (beat - 72) / 2) : 0; }
    aim(b, dir, col, I);
  });
  backBeams.forEach((b, i) => {
    let dir, col, I;
    if (sec === 0) { dir = V(b.pos.x * 0.06, 1, 0.25); col = GOLD; I = on(i + 6) * 0.25; }
    else if (sec === 5) { dir = V(0, 1, 0.2); col = WARM; I = Math.max(0, 1 - (beat - 72) / 3) * 0.3; }
    else { const fan = sec === 4 ? Math.sin(t * 3 + i) : Math.sin(t * 0.8 + i * 0.7);
      dir = V(fan * 0.55 + b.pos.x * 0.04, 1, 0.35 + 0.15 * Math.cos(t + i)); col = [RED, BLUE, BLUE, GOLD, ICE][sec]; I = 0.3 + 0.35 * k; }
    aim(b, dir, col, I);
  });
  spot.mesh.position.set(hipsW.x, 7.3, hipsW.z + 0.6); spot.lens.position.copy(spot.mesh.position);
  const spotI = sec === 0 ? ease((t - 5.5) / 1.5) * 0.5 : sec === 5 ? (beat < 78 ? 0.8 : 0) : 0.18;
  aim(spot, V(0, -7.3, -0.6), WARM, spotI);
  pool.position.set(hipsW.x, 0.004, hipsW.z); pool.material.opacity = spotI * 0.35;
  parMats.forEach((m, i) => { const lv = sec === 0 ? on(10) * 0.25 : sec === 5 ? 0.05 : 0.2 + 0.8 * k * (sec === 4 ? 1 : 0.6);
    m.color.copy(sec === 4 ? [RED, BLUE][(Math.floor(beat) + i) % 2] : tint).multiplyScalar(lv); });

  // LED 월
  ledMat.uniforms.uTime.value = t;
  ledMat.uniforms.uBoot.value = ease((t - 3.6) / 1.8);
  ledMat.uniforms.uPower.value = (sec === 5 ? L(1, 0.2, ease((beat - 72) / 7)) : 1) * (1 + 0.2 * k) * (beat >= 78 ? 0 : 1);
  ledMat.uniforms.uHue.value = sec === 3 ? 0.6 : 0;
  let img = null, mix = 0;
  if (sec === 2 || sec === 5) { img = texPortrait; mix = ease((beat - (sec === 2 ? 64 : 72)) / 1.0); }
  else if (sec === 3) { img = texPortrait; mix = ease((beat - 32) / 0.7); }
  else if (sec === 4) { const bar = Math.floor((beat - 48) / 4); img = [null, texPortrait, null, texSmile][bar]; mix = img ? 1 : 0; }
  if (img) { ledMat.uniforms.uImg.value = img; ledMat.uniforms.uImgAspect.value = img.image.width / img.image.height; }
  ledMat.uniforms.uImgMix.value = mix; ledMat.uniforms.uImgScale.value = img === texSmile ? 0.95 : 0.9;

  // 헤이즈, 파티클
  const amb = sec === 0 ? ease((t - 2) / 4) : sec === 5 ? 0.6 : 1;
  hazes.forEach((h, i) => { h.material.opacity = 0.03 * amb; h.material.color.copy(i % 2 ? tint : WARM); });
  for (let i = 0; i < PN; i++) { const y = (pBase[i * 3 + 1] + t * 0.15) % 8;
    pPos[i * 3] = pBase[i * 3] + Math.sin(t * 0.5 + i) * 0.2; pPos[i * 3 + 1] = y; pPos[i * 3 + 2] = pBase[i * 3 + 2]; }
  pGeo.attributes.position.needsUpdate = true; pMat.opacity = 0.6 * amb;

  composer.render();

  let fl = 0; for (const fb of flashBeats) { const ts = fb * BEAT; if (t >= ts - 0.05) fl = Math.max(fl, Math.exp(-(t - ts + 0.05) * 6) * (t - ts < 1.2 ? 1 : 0)); }
  flashEl.style.opacity = Math.min(0.75, fl);
  fadeEl.style.opacity = Math.max(1 - ease(t / 1.2), beat >= 78 ? 1 : 0);
}

window.renderAt = renderAt; window.DURATION = DURATION; window.sceneReady = true;
if (new URLSearchParams(location.search).has('preview')) {
  const st = performance.now(); const loop = () => { renderAt(((performance.now() - st) / 1000) % DURATION); requestAnimationFrame(loop); }; loop();
}
