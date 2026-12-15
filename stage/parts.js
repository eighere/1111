// 새 머리(사진 기반 얼굴 메시) · 손 · 머리카락 · 피부 셰이더
import * as THREE from 'three';

const V = (x, y, z) => new THREE.Vector3(x, y, z);
const sstep = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
const lin = (r, g, b) => new THREE.Color().setRGB(r, g, b, THREE.SRGBColorSpace);
export function rng(seed) { let s = seed >>> 0; return () => { s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 4294967296; }; }

// ---------------- 피부: 랩 라이팅(피하 산란 흉내) + 자기 발광 비율 + 모공 노멀 ----------------
const LINE = 'reflectedLight.directDiffuse += irradiance * diffuseBRDF * ( 1.0 - F );';
if (!THREE.ShaderChunk.lights_physical_pars_fragment.includes(LINE)) throw new Error('three 셰이더 청크가 바뀌었다');
const SSS_CHUNK = THREE.ShaderChunk.lights_physical_pars_fragment.replace(LINE, `
	float wrapNL = saturate( ( dot( geometryNormal, directLight.direction ) + 0.55 ) / 1.55 );
	vec3 sssIrr = directLight.color * ( dotNL + vec3( 0.62, 0.26, 0.16 ) * max( 0.0, wrapNL - dotNL ) * 1.5 );
	reflectedLight.directDiffuse += sssIrr * diffuseBRDF * ( 1.0 - F );`);
export function skinify(m, selfLit = 0.1) {
  m.userData.selfLit = { value: selfLit };
  m.onBeforeCompile = (s) => {
    s.uniforms.selfLit = m.userData.selfLit;
    s.fragmentShader = 'uniform float selfLit;\n' + s.fragmentShader
      .replace('#include <lights_physical_pars_fragment>', SSS_CHUNK)
      .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n\ttotalEmissiveRadiance += diffuseColor.rgb * selfLit;');
  };
  m.customProgramCacheKey = () => 'skin-sss';
  return m;
}
let _pores = null;
export function poreNormalMap() {
  if (_pores) return _pores;
  const N = 256, h = new Float32Array(N * N), r = rng(11);
  for (let k = 0; k < 2600; k++) { const cx = r() * N, cy = r() * N, rad = 0.8 + r() * 1.6, d = 0.4 + r() * 0.6;
    for (let y = -3; y <= 3; y++) for (let x = -3; x <= 3; x++) { const q = Math.hypot(x, y) / rad; if (q < 1) h[((Math.floor(cy) + y + N) % N) * N + (Math.floor(cx) + x + N) % N] -= d * (1 - q * q); } }
  for (let i = 0; i < N * N; i++) h[i] += (r() - 0.5) * 0.25;
  const cv = document.createElement('canvas'); cv.width = cv.height = N; const c = cv.getContext('2d'); const img = c.createImageData(N, N);
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    const dx = h[y * N + (x + 1) % N] - h[y * N + (x - 1 + N) % N], dy = h[((y + 1) % N) * N + x] - h[((y - 1 + N) % N) * N + x];
    const n = V(-dx, dy, 2.2).normalize(); const o = (y * N + x) * 4;
    img.data[o] = (n.x * 0.5 + 0.5) * 255; img.data[o + 1] = (n.y * 0.5 + 0.5) * 255; img.data[o + 2] = (n.z * 0.5 + 0.5) * 255; img.data[o + 3] = 255; }
  c.putImageData(img, 0, 0);
  _pores = new THREE.CanvasTexture(cv); _pores.wrapS = _pores.wrapT = THREE.RepeatWrapping; _pores.colorSpace = THREE.NoColorSpace;
  return _pores;
}

// ---------------- 머리: 얼굴 + 두개골 (한 지오메트리, 이음매 정점 공유) ----------------
export function buildHead(H, faceTex, skinColor) {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(H.pos, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(H.uv, 2));
  const col = new Float32Array(H.col.length); const c = new THREE.Color();
  for (let i = 0; i < col.length; i += 3) { c.setRGB(H.col[i], H.col[i + 1], H.col[i + 2], THREE.SRGBColorSpace); col[i] = c.r; col[i + 1] = c.g; col[i + 2] = c.b; }
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  g.setIndex(H.idx); const nf = H.faceTris * 3;
  g.addGroup(0, nf, 0); g.addGroup(nf, H.idx.length - nf, 1);
  g.computeVertexNormals();
  faceTex.colorSpace = THREE.SRGBColorSpace; faceTex.flipY = true; faceTex.anisotropy = 8;
  const pores = poreNormalMap().clone(); pores.repeat.set(7, 7); pores.needsUpdate = true;
  const faceMat = skinify(new THREE.MeshStandardMaterial({ map: faceTex, color: 0xe6e6e6, roughness: 0.62, normalMap: pores, normalScale: new THREE.Vector2(0.12, 0.12) }), 0.1);
  const skullMat = skinify(new THREE.MeshStandardMaterial({ vertexColors: true, color: 0xe6e6e6, roughness: 0.62 }), 0.1);
  const mesh = new THREE.Mesh(g, [faceMat, skullMat]); mesh.castShadow = true; mesh.receiveShadow = false;
  const group = new THREE.Group(); group.add(mesh);
  // 귀: 납작한 타원체 + 귓바퀴 테
  const earMat = skinify(new THREE.MeshStandardMaterial({ color: skinColor, roughness: 0.6 }), 0.14);
  const metal = new THREE.MeshStandardMaterial({ color: 0xd8d8de, roughness: 0.2, metalness: 1 });
  H.ears.forEach((p, i) => {
    const s = i === 0 ? 1 : -1; const ear = new THREE.Group();
    const lobe = new THREE.Mesh(new THREE.SphereGeometry(1, 20, 14), earMat); lobe.scale.set(0.006, 0.028, 0.017); ear.add(lobe);
    const rim = new THREE.Mesh(new THREE.TorusGeometry(0.0155, 0.0032, 8, 24, Math.PI * 1.5), earMat); rim.rotation.set(0, s * Math.PI / 2, Math.PI * 0.25); rim.scale.set(1, 1.6, 1); rim.position.set(0.002 * s, 0.003, -0.003); ear.add(rim);
    const hoop = new THREE.Mesh(new THREE.TorusGeometry(0.008, 0.0013, 8, 24), metal); hoop.rotation.y = Math.PI / 2; hoop.position.set(0.002 * s, -0.033, 0.004); ear.add(hoop);
    ear.position.set(p[0] + 0.003 * s, p[1], p[2]); ear.rotation.set(0, -0.25 * s, 0.08 * s);
    ear.traverse(o => { if (o.isMesh) o.castShadow = true; }); group.add(ear);
  });
  return { group, mesh, faceMat, skullMat, earMat };
}

// ---------------- 손: 마디가 있는 가늘어지는 손가락 + 손톱 + 핑거리스 장갑 ----------------
class Geo {
  constructor() { this.pos = []; this.idx = []; this.uv = []; }
  get n() { return this.pos.length / 3; }
  // 경로점(중심선) 리스트 + 반지름 함수로 관 (cols 둘레, 끝은 닫힘)
  tube(pts, radius, ref, { cols = 18, ell = [1, 1] } = {}) {
    const base = this.n; const rows = pts.length;
    for (let r = 0; r < rows; r++) {
      const t = pts[Math.min(rows - 1, r + 1)].clone().sub(pts[Math.max(0, r - 1)]).normalize();
      const a = ref.clone().addScaledVector(t, -ref.dot(t)).normalize(); const b = new THREE.Vector3().crossVectors(t, a);
      const rad = radius(r / (rows - 1));
      for (let k = 0; k <= cols; k++) { const th = 2 * Math.PI * k / cols;
        const p = pts[r].clone().addScaledVector(a, Math.cos(th) * rad * ell[0]).addScaledVector(b, Math.sin(th) * rad * ell[1]);
        this.pos.push(p.x, p.y, p.z); this.uv.push(k / cols, r / (rows - 1)); }
    }
    for (let r = 0; r < rows - 1; r++) for (let k = 0; k < cols; k++) { const a = base + r * (cols + 1) + k, b = a + 1, d = a + cols + 1, e = d + 1; this.idx.push(a, b, d, b, e, d); }
  }
  geometry(mirror) {
    const g = new THREE.BufferGeometry(); const p = this.pos.slice();
    if (mirror) for (let i = 0; i < p.length; i += 3) p[i] = -p[i];
    const idx = this.idx.slice(); if (mirror) for (let i = 0; i < idx.length; i += 3) { const t = idx[i + 1]; idx[i + 1] = idx[i + 2]; idx[i + 2] = t; }
    g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(this.uv, 2));
    g.setIndex(idx); g.computeVertexNormals(); return g;
  }
}
function curvePts(ctrl, n) { const cr = new THREE.CatmullRomCurve3(ctrl, false, 'centripetal'); return cr.getSpacedPoints(n - 1); }

// 왼손 기준(+X가 손등 바깥 = 몸 바깥쪽, 손바닥은 -X 몸쪽을 향함), 손목 원점, 손가락은 -Y
function handGeometry() {
  const skin = new Geo(), glove = new Geo(), nails = [];
  // 손바닥/손등: 초타원 단면을 y를 따라 쌓는다
  {
    const rows = 22, cols = 28;
    const base = glove.n;
    for (let r = 0; r < rows; r++) {
      const f = r / (rows - 1); const y = -0.004 - 0.084 * f;
      const hw = 0.0235 + 0.0115 * sstep(0, 0.6, f) - 0.002 * sstep(0.8, 1, f);
      const ht = 0.0125 - 0.0025 * sstep(0.3, 1, f);
      const end = f > 0.86 ? Math.sqrt(Math.max(0.05, 1 - Math.pow((f - 0.86) / 0.14, 2))) : 1;
      for (let k = 0; k <= cols; k++) { const th = 2 * Math.PI * k / cols; const cs = Math.cos(th), sn = Math.sin(th);
        let x = Math.sign(cs) * Math.pow(Math.abs(cs), 0.7) * ht * end, z = Math.sign(sn) * Math.pow(Math.abs(sn), 0.55) * hw * (0.6 + 0.4 * end);
        if (x < 0) x *= 1 + 0.35 * Math.exp(-Math.pow((z - 0.012) / 0.012, 2)) * (1 - f); // 엄지 두덩
        glove.pos.push(x, y, z); glove.uv.push(k / cols, f); }
    }
    for (let r = 0; r < rows - 1; r++) for (let k = 0; k < cols; k++) { const a = base + r * (cols + 1) + k, b = a + 1, d = a + cols + 1, e = d + 1; glove.idx.push(a, d, b, b, d, e); }
  }
  const back = V(1, 0, 0);
  const fingers = [ // 너클 z, 너클 y, 길이, 벌림, 마디별 굽힘, 반지름
    [0.0235, -0.080, 0.066, 0.07, [0.10, 0.20, 0.12], 0.0080],
    [0.0080, -0.084, 0.073, 0.00, [0.15, 0.26, 0.14], 0.0083],
    [-0.0080, -0.082, 0.069, -0.07, [0.20, 0.30, 0.16], 0.0077],
    [-0.0225, -0.076, 0.055, -0.15, [0.26, 0.36, 0.20], 0.0067],
  ];
  const seg = [0.45, 0.30, 0.25];
  const chain = (start, L, spread, curls, d0) => {
    const pts = [start.clone().addScaledVector(d0, -0.012), start.clone()]; let p = start.clone(); let A = 0;
    for (let j = 0; j < 3; j++) { A += curls[j];
      const d = V(-Math.sin(A), -Math.cos(A), 0); d.applyAxisAngle(V(1, 0, 0), spread); // 손바닥 쪽(-X)으로 굽힘, X축 회전으로 벌림
      if (d0.z !== 0 || d0.x !== 0) d.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(V(0, -1, 0), d0));
      p = p.clone().addScaledVector(d, L * seg[j]); pts.push(p); }
    return pts;
  };
  const addDigit = (ctrl, r0, rTip, gloveTo) => {
    const pts = curvePts(ctrl, 40); let L = 0; const acc = [0]; for (let i = 1; i < pts.length; i++) { L += pts[i].distanceTo(pts[i - 1]); acc.push(L); }
    const radius = (u) => { const s = u * L; const t = s / L;
      let r = r0 + (rTip - r0) * t;
      const capLen = rTip * 1.1; const rem = L - s; if (rem < capLen) r *= Math.sqrt(Math.max(0, 1 - Math.pow(1 - rem / capLen, 2)));
      return r; };
    // 균일 호길이로 다시 샘플
    const N = 40, rs = []; const P = [];
    for (let i = 0; i < N; i++) { const s = L * i / (N - 1); let j = 1; while (j < acc.length - 1 && acc[j] < s) j++; const u = (s - acc[j - 1]) / (acc[j] - acc[j - 1] || 1); P.push(pts[j - 1].clone().lerp(pts[j], u)); }
    // 끝을 둥글게: 마지막 몇 줄은 탄젠트 방향으로 조금 더
    skin.tube(P, radius, back, { cols: 16, ell: [0.88, 1.08] });
    // 손톱: 끝에서 0.1 지점, 손등 쪽
    const i9 = Math.floor(N * 0.88); const t = P[i9 + 1].clone().sub(P[i9 - 1]).normalize();
    const nb = back.clone().addScaledVector(t, -back.dot(t)).normalize();
    nails.push({ p: P[i9].clone().addScaledVector(nb, radius(i9 / (N - 1)) * 0.8), t, nb, w: rTip * 0.82 });
    if (gloveTo > 0) { const n = Math.max(3, Math.floor(N * gloveTo)); glove.tube(P.slice(0, n), (u) => r0 * 1.07 + 0.0005, back, { cols: 16, ell: [0.9, 1.08] }); }
  };
  for (const [z, y, L, spread, curls, r] of fingers) {
    const start = V(0.001, y, z); const ch = chain(start, L, spread, curls, V(0, -1, 0));
    addDigit(ch, r, r * 0.8, 0.17);
  }
  // 엄지
  {
    const b0 = V(-0.004, -0.014, 0.017);
    const pts = [b0, V(-0.011, -0.034, 0.034), V(-0.017, -0.052, 0.046), V(-0.021, -0.068, 0.051), V(-0.023, -0.081, 0.052)];
    addDigit(pts, 0.0118, 0.0078, 0.32);
  }
  const nailGeo = new Geo(); const sp = new THREE.SphereGeometry(1, 12, 8);
  for (const n of nails) {
    const x = new THREE.Vector3().crossVectors(n.t, n.nb);
    const m = new THREE.Matrix4().makeBasis(x, n.t, n.nb).scale(V(n.w, 0.0075, 0.0017)).setPosition(n.p);
    const g = sp.clone().applyMatrix4(m); const base = nailGeo.n;
    nailGeo.pos.push(...g.attributes.position.array); nailGeo.uv.push(...g.attributes.uv.array); nailGeo.idx.push(...Array.from(g.index.array, i => i + base));
  }
  return { skin, glove, nailGeo };
}
export function buildHands(bones, skinMat, gloveMat, armAng) {
  const H = handGeometry();
  const nailMat = new THREE.MeshStandardMaterial({ color: lin(0.93, 0.74, 0.72), roughness: 0.18, metalness: 0 });
  const out = {};
  for (const k of ['L', 'R']) {
    const s = k === 'L' ? 1 : -1; const hand = new THREE.Group();
    const sk = new THREE.Mesh(H.skin.geometry(s < 0), skinMat), gl = new THREE.Mesh(H.glove.geometry(s < 0), gloveMat);
    hand.add(sk, gl);
    hand.add(new THREE.Mesh(H.nailGeo.geometry(s < 0), nailMat));
    hand.rotation.z = armAng * s; hand.scale.setScalar(1.06);
    hand.traverse(o => { if (o.isMesh) o.castShadow = true; });
    bones['wrist' + k].add(hand); out[k] = hand;
  }
  return out;
}

// ---------------- 머리카락 ----------------
function strandTexture(seed) {
  const w = 512, h = 512; const cv = document.createElement('canvas'); cv.width = w; cv.height = h; const c = cv.getContext('2d'); const r = rng(seed);
  c.clearRect(0, 0, w, h);
  const half = (x0, density, sparse) => {
    const hw = w / 2;
    if (!sparse) { const g = c.createLinearGradient(x0, 0, x0 + hw, 0); g.addColorStop(0, 'rgba(40,28,22,0)'); g.addColorStop(0.14, 'rgba(40,28,22,1)'); g.addColorStop(0.86, 'rgba(40,28,22,1)'); g.addColorStop(1, 'rgba(40,28,22,0)');
      c.fillStyle = g; c.fillRect(x0, 0, hw, h * 0.55); }
    for (let i = 0; i < density; i++) {
      const x = x0 + 10 + r() * (hw - 20), len = h * (sparse ? 0.75 + r() * 0.25 : 0.55 + r() * 0.45);
      const l = 22 + r() * 46; c.strokeStyle = `rgb(${l + 12},${l * 0.72},${l * 0.56})`; c.lineWidth = sparse ? 2 + r() * 3.5 : 2 + r() * 6;
      const sway = (r() - 0.5) * (sparse ? 10 : 16);
      c.beginPath(); c.moveTo(x, 0); c.bezierCurveTo(x + sway, h * 0.35, x - sway, h * 0.7, x + sway * 0.6 + (r() - 0.5) * 8, len); c.stroke();
    }
    for (let i = 0; i < density * 0.4; i++) { const x = x0 + 10 + r() * (hw - 20); c.strokeStyle = `rgba(150,110,85,${0.25 + r() * 0.3})`; c.lineWidth = 1 + r() * 1.5;
      c.beginPath(); c.moveTo(x, h * (0.05 + r() * 0.2)); c.lineTo(x + (r() - 0.5) * 6, h * (0.3 + r() * 0.3)); c.stroke(); }
  };
  c.save(); c.beginPath(); c.rect(0, 0, w / 2, h); c.clip(); half(0, 90, false); c.restore();
  c.save(); c.beginPath(); c.rect(w / 2, 0, w / 2, h); c.clip(); half(w / 2, 26, true); c.restore();
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t;
}
function capTexture() {
  const w = 512, h = 512; const cv = document.createElement('canvas'); cv.width = w; cv.height = h; const c = cv.getContext('2d'); const r = rng(5);
  c.fillStyle = '#1d1410'; c.fillRect(0, 0, w, h);
  for (let i = 0; i < 1800; i++) { const x = r() * w; const l = 16 + r() * 36; c.strokeStyle = `rgba(${l + 14},${l * 0.72},${l * 0.55},0.8)`; c.lineWidth = 1 + r() * 2;
    c.beginPath(); c.moveTo(x, 0); c.lineTo(x + (r() - 0.5) * 8, h); c.stroke(); }
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = THREE.RepeatWrapping; return t;
}

export function buildHair(Hd, headMesh) {
  const C = V(...Hd.center); const r = rng(23);
  const SH = { rx: 0.083, ryU: 0.119, ryD: 0.102, rzF: 0.1, rzB: 0.108 };
  const shell = (th, lat, k = 1) => { const x = Math.sin(th) * Math.cos(lat), y = Math.sin(lat), z = Math.cos(th) * Math.cos(lat);
    return V(x * SH.rx * k, y * (y > 0 ? SH.ryU : SH.ryD) * k, z * (z > 0 ? SH.rzF : SH.rzB) * k).add(C); };
  // 얼굴 외곽 반폭 (y별) → 얼굴 옆으로 내려오는 가닥이 얼굴을 파고들지 않게
  const oval = Hd.oval.map(a => V(...a));
  const sideL = oval.filter(p => p.x > 0.002).map(p => [p.y, p.x]).concat(oval.filter(p => p.x < -0.002).map(p => [p.y, -p.x])).sort((a, b) => a[0] - b[0]);
  const faceHalfW = (y) => { // 외곽선 점들을 y로 정렬해 보간 (턱 아래/정수리 위는 0)
    if (y < sideL[0][0] || y > sideL[sideL.length - 1][0]) return 0; let m = 0;
    for (const [py, px] of sideL) m = Math.max(m, px * Math.max(0, 1 - Math.abs(py - y) / 0.02)); return m; };
  // 머리 앞면 레이캐스트 (앞머리를 이마 표면에 얹기)
  headMesh.updateMatrixWorld(true);
  const ray = new THREE.Raycaster(); const inv = new THREE.Matrix4().copy(headMesh.matrixWorld).invert();
  const frontZ = (x, y) => { // headMesh 로컬 = head 뼈 로컬 (메시는 원점, 회전 없음)
    const o = V(x, y, 0.4).applyMatrix4(headMesh.matrixWorld); const d = V(0, 0, -1).transformDirection(headMesh.matrixWorld);
    ray.set(o, d); const hit = ray.intersectObject(headMesh, false)[0]; return hit ? hit.point.applyMatrix4(inv).z : null; };

  const cards = []; // {pts, width, bang, tint}
  // 1) 뒤/옆 덩어리 (clump) — 가르마는 정수리 약간 뒤
  const nClump = 64;
  for (let layer = 0; layer < 3; layer++) for (let i = 0; i < nClump; i++) {
    const th0 = 0.95 + (2 * Math.PI - 1.9) * (i + (layer % 2) * 0.5 + (r() - 0.5) * 0.4) / nClump;
    const front = Math.abs(Math.atan2(Math.sin(th0), Math.cos(th0))); // 0 = 앞, π = 뒤
    const kL = 1.015 + layer * 0.03;
    const latRel = front > 2.3 ? -0.62 : front > 1.45 ? -0.28 : -0.1;
    const yEnd = -0.095 - 0.022 * sstep(1.0, 2.6, front) + (r() - 0.5) * 0.012 - layer * 0.004 + (front < 1.2 ? 0.012 : 0);
    const nCard = 3 + Math.floor(r() * 3); const phase = r() * 6.28; const tint = 0.78 + r() * 0.45;
    for (let j = 0; j < nCard; j++) {
      const th = th0 + (r() - 0.5) * 0.09; const lat0 = (layer === 0 ? 1.5 : 1.3 - layer * 0.08) - r() * 0.1; const k = kL + (r() - 0.5) * 0.012;
      const pts = [];
      const nA = 9; for (let a = 0; a <= nA; a++) { const f = a / nA; pts.push(shell(th, lat0 + (latRel - lat0) * f, k + 0.012 * f)); }
      const pA = pts[pts.length - 1]; const out = V(Math.sin(th), 0, Math.cos(th) * 1.05).normalize(); const tg = V(Math.cos(th), 0, -Math.sin(th));
      const nB = 10; const thTip = th0 + (th - th0) * 0.35;
      for (let b = 1; b <= nB; b++) { const f = b / nB;
        const q = pA.clone(); q.y = pA.y + (yEnd - pA.y) * f;
        q.addScaledVector(out, 0.012 * Math.sin(f * Math.PI * 0.9) + 0.03 * Math.pow(f, 2.6)); // 볼륨 + 끝 바깥으로 뻗침
        q.addScaledVector(tg, 0.007 * Math.sin(f * Math.PI * 2.2 + phase) * f + (Math.sin(thTip) - Math.sin(th)) * 0.08 * f * 0); // 웨이브
        // 얼굴을 파고들지 않게
        if (front < 1.7) { const hw = faceHalfW(q.y) + 0.014; if (Math.abs(q.x) < hw) q.x += Math.sign(q.x || 1) * (hw - Math.abs(q.x)) * sstep(-0.04, 0.02, q.z); }
        pts.push(q); }
      cards.push({ pts, th, width: (0.024 + 0.016 * r()) * (layer === 0 ? 1.5 : 1), tint: tint * (0.92 + r() * 0.16), bang: false, layer });
    }
  }
  // 2) 얼굴 옆선 (관자놀이에서 볼 옆으로)
  for (const sg of [1, -1]) for (let i = 0; i < 9; i++) {
    const th = sg * (0.72 + i * 0.03 + r() * 0.02); const lat0 = 1.1 - r() * 0.1;
    const pts = []; for (let a = 0; a <= 6; a++) { const f = a / 6; pts.push(shell(th, lat0 + (0.32 - lat0) * f, 1.04 + 0.01 * f)); }
    const pA = pts[pts.length - 1]; const yEnd = -0.06 - r() * 0.025; const ph = r() * 6;
    for (let b = 1; b <= 12; b++) { const f = b / 12; const q = pA.clone(); q.y = pA.y + (yEnd - pA.y) * f;
      const hw = faceHalfW(q.y) + 0.01 + 0.004 * f; q.x = sg * Math.max(Math.abs(pA.x), hw); q.z = pA.z - 0.03 * f + 0.003 * Math.sin(f * 6 + ph);
      q.x += sg * 0.012 * Math.pow(f, 2.5); pts.push(q); }
    cards.push({ pts, th, width: 0.014 + 0.01 * r(), tint: 0.85 + r() * 0.35, bang: false, layer: 3 });
  }
  // 3) 시스루 앞머리: 정수리 앞에서 이마 표면을 따라 눈썹 높이까지
  const brow = Math.max(Hd.lm.browL[1], Hd.lm.browR[1]);
  for (let i = 0; i < 38; i++) {
    const u = -1 + 2 * (i + r() * 0.6) / 38; const side = Math.abs(u);
    const x0 = u * 0.04, x1 = u * (0.052 + 0.02 * side) + (r() - 0.5) * 0.006;
    const y0 = 0.172, y1 = brow + 0.006 - 0.03 * Math.pow(side, 3) + (r() - 0.5) * 0.008;
    const pts = [];
    for (let a = 0; a <= 12; a++) { const f = a / 12; const e = 1 - Math.pow(1 - f, 1.6);
      const x = x0 + (x1 - x0) * e, y = y0 + (y1 - y0) * f; const z0 = frontZ(x, y);
      const z = (z0 === null ? 0.07 : z0) + 0.0045 + 0.006 * Math.sin(f * Math.PI) + 0.004 * Math.pow(f, 4);
      pts.push(V(x, y, z)); }
    cards.push({ pts, th: 0, width: 0.016 + 0.01 * r(), tint: 0.85 + r() * 0.3, bang: true, layer: 4 });
  }

  // 리본 지오메트리
  const pos = [], uv = [], col = [], idx = [], F = [];
  const nrmOut = new THREE.Vector3();
  for (const cd of cards) {
    const n = cd.pts.length; const base = pos.length / 3; const u0 = cd.bang ? 0.5 : 0; const uw = 0.5;
    for (let i = 0; i < n; i++) {
      const p = cd.pts[i]; const f = i / (n - 1);
      const tng = cd.pts[Math.min(n - 1, i + 1)].clone().sub(cd.pts[Math.max(0, i - 1)]).normalize();
      nrmOut.copy(p).sub(C);
      const side = new THREE.Vector3().crossVectors(tng, nrmOut).normalize();
      const w = cd.width * (0.65 + 0.35 * Math.sin(Math.min(1, f * 2.2) * Math.PI / 2)) * (1 - 0.35 * Math.pow(f, 3));
      for (const sg of [-0.5, 0.5]) { const q = p.clone().addScaledVector(side, w * sg); pos.push(q.x, q.y, q.z); uv.push(u0 + (sg + 0.5) * uw, 1 - f); }
      const dark = 0.55 + 0.45 * sstep(0, 0.25, f); const c = cd.tint * dark; col.push(c, c * 0.97, c * 0.95, c, c * 0.97, c * 0.95);
      const hf = cd.bang ? f * 0.2 : Math.max(0, (f - 0.4) / 0.6); F.push(hf, hf);
    }
    for (let i = 0; i < n - 1; i++) { const a = base + i * 2; idx.push(a, a + 2, a + 1, a + 1, a + 2, a + 3); }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3)); g.setIndex(idx); g.computeVertexNormals();
  const mat = new THREE.MeshStandardMaterial({ map: strandTexture(3), vertexColors: true, roughness: 0.5, side: THREE.DoubleSide, alphaTest: 0.45 });
  const mesh = new THREE.Mesh(g, mat); mesh.castShadow = true;

  // 두피 캡: 두개골 정점 중 머리카락 영역만 바깥으로 3.5mm 띄워서
  const hp = headMesh.geometry.attributes.position, hn = headMesh.geometry.attributes.normal; const hidx = headMesh.geometry.index.array;
  const cover = (i) => { const y = hp.getY(i), z = hp.getZ(i), x = hp.getX(i);
    if (y < C.y - 0.055) return false; if (y < C.y + 0.034 && z > -0.03) return false; if (Math.abs(x) < 0.05 && y < C.y + 0.07 && z > 0.02) return false; return true; };
  const cpos = [], cuv = [], cidx = [], map = new Map();
  for (let t = Hd.faceTris * 3; t < hidx.length; t += 3) {
    const tri = [hidx[t], hidx[t + 1], hidx[t + 2]]; if (!tri.every(cover)) continue;
    for (const v of tri) { if (!map.has(v)) { map.set(v, cpos.length / 3);
      const p = V(hp.getX(v), hp.getY(v), hp.getZ(v)), nn = V(hn.getX(v), hn.getY(v), hn.getZ(v)); p.addScaledVector(nn, 0.0035);
      cpos.push(p.x, p.y, p.z); const d = p.clone().sub(C); cuv.push(Math.atan2(d.x, d.z) / (2 * Math.PI) * 6, Math.asin(Math.max(-1, Math.min(1, d.y / d.length())))); }
      cidx.push(map.get(v)); }
  }
  const cg = new THREE.BufferGeometry(); cg.setAttribute('position', new THREE.Float32BufferAttribute(cpos, 3)); cg.setAttribute('uv', new THREE.Float32BufferAttribute(cuv, 2)); cg.setIndex(cidx); cg.computeVertexNormals();
  const cap = new THREE.Mesh(cg, new THREE.MeshStandardMaterial({ map: capTexture(), roughness: 0.68 })); cap.castShadow = true;
  return { mesh, cap, rest: g.attributes.position.array.slice(), F: new Float32Array(F) };
}
