// 코드로 모델링한 아이돌 캐릭터: 스키닝된 몸 + 의상 + 머리카락 + 사진 얼굴 + 뼈대/IK + 2차 모션(머리카락, 스커트)
// 바인드 포즈: +Z를 바라보고 서 있으며 팔은 A 포즈. 모든 뼈의 바인드 월드 회전은 단위 회전이다.
import * as THREE from 'three';

const V = (x, y, z) => new THREE.Vector3(x, y, z);
const sstep = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
export const SKIN = new THREE.Color().setRGB(214 / 255, 178 / 255, 162 / 255, THREE.SRGBColorSpace);

function canvasTex(w, h, draw, opts = {}) {
  const cv = document.createElement('canvas'); cv.width = w; cv.height = h; draw(cv.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(cv); t.colorSpace = opts.linear ? THREE.NoColorSpace : THREE.SRGBColorSpace;
  t.anisotropy = 8; if (opts.wrap) t.wrapS = t.wrapT = THREE.RepeatWrapping; return t;
}

// ---------------- 뼈대 ----------------
const ARM_ANG = THREE.MathUtils.degToRad(13);
const J = {}; // 바인드 월드 위치
J.hips = V(0, 0.95, 0); J.spine = V(0, 1.06, -0.005); J.chest = V(0, 1.22, 0); J.neck = V(0, 1.43, -0.012); J.head = V(0, 1.505, -0.004);
for (const s of [1, -1]) {
  const k = s > 0 ? 'L' : 'R'; // L = 캐릭터의 왼쪽(+X)
  J['clav' + k] = V(0.03 * s, 1.385, -0.01);
  J['arm' + k] = V(0.163 * s, 1.385, -0.012);
  const dir = V(Math.sin(ARM_ANG) * s, -Math.cos(ARM_ANG), 0);
  J['elbow' + k] = J['arm' + k].clone().addScaledVector(dir, 0.27);
  J['wrist' + k] = J['elbow' + k].clone().addScaledVector(dir, 0.235);
  J['thigh' + k] = V(0.088 * s, 0.935, 0);
  J['knee' + k] = V(0.094 * s, 0.522, 0.006);
  J['ankle' + k] = V(0.1 * s, 0.107, -0.005);
}
export const LEN = { upper: 0.27, fore: 0.235, thigh: J.thighL.distanceTo(J.kneeL), shin: J.kneeL.distanceTo(J.ankleL) };

function buildSkeleton() {
  const bones = {}; const list = [];
  const mk = (name, parent) => { const b = new THREE.Bone(); b.name = name; const p = J[name === 'root' ? 'hips' : name] || V(0, 0, 0);
    if (name === 'root') b.position.set(0, 0, 0); else { const pp = parent.name === 'root' ? V(0, 0, 0) : J[parent.name]; b.position.copy(p).sub(pp); }
    if (parent) parent.add(b); bones[name] = b; list.push(b); return b; };
  const root = mk('root', null);
  const hips = mk('hips', root); const spine = mk('spine', hips); const chest = mk('chest', spine);
  const neck = mk('neck', chest); mk('head', neck);
  for (const k of ['L', 'R']) {
    const clav = mk('clav' + k, chest); const arm = mk('arm' + k, clav); const elbow = mk('elbow' + k, arm); mk('wrist' + k, elbow);
    const thigh = mk('thigh' + k, hips); const knee = mk('knee' + k, thigh); mk('ankle' + k, knee);
  }
  return { bones, list, root };
}

// ---------------- 지오메트리 도우미 ----------------
class Builder {
  constructor() { this.pos = []; this.uv = []; this.idx = []; this.si = []; this.sw = []; this.nrm = []; }
  get count() { return this.pos.length / 3; }
  add(p, uv, w) { // w: [[boneIndex, weight], ...]
    this.pos.push(p.x, p.y, p.z); this.uv.push(uv[0], uv[1]);
    const ww = (w || [[0, 1]]).slice().sort((a, b) => b[1] - a[1]).slice(0, 4); const s = ww.reduce((a, b) => a + b[1], 0) || 1;
    for (let i = 0; i < 4; i++) { this.si.push(ww[i] ? ww[i][0] : 0); this.sw.push(ww[i] ? ww[i][1] / s : 0); }
  }
  grid(rows, cols, closed) { // 정점이 rows x (cols+1) 격자로 쌓였다고 가정
    const base = this.count - rows * (cols + 1);
    for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols; c++) {
      const a = base + r * (cols + 1) + c, b = a + 1, d = a + cols + 1, e = d + 1;
      if (closed) this.idx.push(a, b, d, b, e, d); else this.idx.push(a, d, b, b, d, e);
    }
  }
  geometry(skinned = true) {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(this.pos, 3));
    g.setAttribute('uv', new THREE.Float32BufferAttribute(this.uv, 2));
    if (skinned) { g.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(this.si, 4)); g.setAttribute('skinWeight', new THREE.Float32BufferAttribute(this.sw, 4)); }
    g.setIndex(this.idx); g.computeVertexNormals(); return g;
  }
}

// 몸통 단면 (y, 반폭 a, 앞 깊이 bf, 뒤 깊이 bb, 중심 z)
const TORSO = [
  [0.84, 0.080, 0.060, 0.070, -0.01], [0.88, 0.140, 0.085, 0.105, -0.015], [0.93, 0.168, 0.092, 0.118, -0.018],
  [0.98, 0.165, 0.088, 0.105, -0.012], [1.03, 0.145, 0.082, 0.088, -0.006], [1.08, 0.124, 0.078, 0.080, 0.0],
  [1.14, 0.128, 0.084, 0.082, 0.003], [1.20, 0.140, 0.098, 0.084, 0.008], [1.25, 0.148, 0.118, 0.086, 0.012],
  [1.29, 0.150, 0.124, 0.088, 0.012], [1.33, 0.150, 0.104, 0.090, 0.006], [1.37, 0.150, 0.082, 0.083, 0.0],
  [1.405, 0.112, 0.068, 0.070, -0.008], [1.43, 0.062, 0.052, 0.050, -0.010], [1.47, 0.053, 0.048, 0.048, -0.008],
  [1.53, 0.050, 0.046, 0.046, -0.004],
];
function torsoSection(y) {
  let i = 0; while (i < TORSO.length - 2 && TORSO[i + 1][0] < y) i++;
  const p0 = TORSO[Math.max(0, i - 1)], p1 = TORSO[i], p2 = TORSO[i + 1], p3 = TORSO[Math.min(TORSO.length - 1, i + 2)];
  const u = Math.min(1, Math.max(0, (y - p1[0]) / (p2[0] - p1[0])));
  const cr = (a, b, c, d) => 0.5 * ((2 * b) + (-a + c) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (-a + 3 * b - 3 * c + d) * u * u * u);
  return [1, 2, 3, 4].map(k => cr(p0[k], p1[k], p2[k], p3[k]));
}
function torsoPoint(y, th, off = 0) { // th: 0 = 정면, +는 캐릭터 왼쪽(+X) 방향
  const [a, bf, bb, zc] = torsoSection(y); const e = 2.6;
  const s = Math.sin(th), c = Math.cos(th);
  const x = (a + off) * Math.sign(s) * Math.pow(Math.abs(s), 2 / e);
  const z = ((c > 0 ? bf : bb) + off) * Math.sign(c) * Math.pow(Math.abs(c), 2 / e) + zc;
  return V(x, y, z);
}

export function buildCharacter(textures) {
  const { bones, list, root } = buildSkeleton();
  const BI = Object.fromEntries(list.map((b, i) => [b.name, i]));
  const skeleton = new THREE.Skeleton(list);
  const group = new THREE.Group(); group.add(root);
  root.updateMatrixWorld(true);

  // 몸통 가중치
  function torsoWeights(p) {
    const w = []; const y = p.y;
    const hs = sstep(0.99, 1.11, y), sc = sstep(1.13, 1.25, y), nk = sstep(1.40, 1.45, y), hd = sstep(1.50, 1.54, y);
    let rest = 1;
    const add = (b, v) => { if (v > 0.001) w.push([BI[b], v]); };
    const hw = (1 - hs); add('hips', hw);
    const sw = hs * (1 - sc); add('spine', sw);
    let cw = sc * (1 - nk);
    const side = p.x > 0 ? 'L' : 'R';
    const sh = sstep(0.10, 0.15, Math.abs(p.x)) * sstep(1.30, 1.37, y) * (1 - nk);
    add('clav' + side, cw * sh * 0.8); cw *= 1 - sh * 0.8; add('chest', cw);
    add('neck', nk * (1 - hd)); add('head', nk * hd);
    return w;
  }
  function lathe(b, y0, y1, rows, cols, off, uvFn) {
    for (let r = 0; r < rows; r++) {
      const y = y0 + (y1 - y0) * r / (rows - 1);
      for (let c = 0; c <= cols; c++) {
        const th = -Math.PI + 2 * Math.PI * c / cols; const p = torsoPoint(y, th, off);
        b.add(p, uvFn ? uvFn(r / (rows - 1), c / cols) : [c / cols, r / (rows - 1)], torsoWeights(p));
      }
    }
    b.grid(rows, cols, true);
  }
  // 팔다리 튜브 (점 목록 + 반지름 함수 + 가중치 함수)
  function tube(b, pts, radius, weights, cols = 24, rows = 40, ell = [1, 1], start = 0, end = 1) {
    const segs = []; let L = 0; for (let i = 0; i < pts.length - 1; i++) { const l = pts[i].distanceTo(pts[i + 1]); segs.push([L, l]); L += l; }
    const at = (s) => { s = Math.max(0, Math.min(L, s)); let i = 0; while (i < segs.length - 1 && s > segs[i][0] + segs[i][1]) i++;
      const u = (s - segs[i][0]) / segs[i][1]; return [pts[i].clone().lerp(pts[i + 1], u), pts[i + 1].clone().sub(pts[i]).normalize()]; };
    for (let r = 0; r < rows; r++) {
      const s = L * (start + (end - start) * r / (rows - 1));
      const [c, tng] = at(s); const ref = Math.abs(tng.z) < 0.9 ? V(0, 0, 1) : V(1, 0, 0);
      const n1 = new THREE.Vector3().crossVectors(tng, ref).normalize(); const n2 = new THREE.Vector3().crossVectors(n1, tng).normalize();
      const rad = radius(s / L, s);
      for (let k = 0; k <= cols; k++) { const a = 2 * Math.PI * k / cols;
        const p = c.clone().addScaledVector(n1, Math.cos(a) * rad * ell[0]).addScaledVector(n2, Math.sin(a) * rad * ell[1]);
        b.add(p, [k / cols, s / L], weights(s / L, s, p)); }
    }
    b.grid(rows, cols); return L;
  }

  // ---- 텍스처 ----
  const stitch = (c, x0, y0, x1, y1, w = 5) => { c.strokeStyle = '#3f86e0'; c.lineWidth = w; c.setLineDash([14, 7]); c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1, y1); c.stroke(); c.setLineDash([]); };
  const topTex = canvasTex(1024, 512, (c, w, h) => {
    c.fillStyle = '#141416'; c.fillRect(0, 0, w, h);
    for (let i = 0; i < 3000; i++) { c.fillStyle = `rgba(255,255,255,${Math.random() * 0.03})`; c.fillRect(Math.random() * w, Math.random() * h, 2, 2); }
    // u: 0=뒤(-π) .. 0.5=정면 .. 1=뒤. v: 0 = 밑단(텍스처 아래), 1 = 목
    stitch(c, 0, h - 14, w, h - 14, 6); stitch(c, 0, 12, w, 12, 6); // 밑단, 목둘레
    for (const u of [0.38, 0.62, 0.12, 0.88]) { c.beginPath(); stitch(c, u * w, h, u * w + (u < 0.5 ? 18 : -18), 60, 5); }
    c.strokeStyle = '#9a9aa2'; c.lineWidth = 4; for (const u of [0.31, 0.69]) { c.beginPath(); c.moveTo(u * w, h - 70); c.lineTo(u * w + (u < 0.5 ? -10 : 10), h - 190); c.stroke(); } // 어깨 지퍼
  });
  const sleeveTex = canvasTex(512, 1024, (c, w, h) => {
    c.fillStyle = '#141416'; c.fillRect(0, 0, w, h);
    stitch(c, w * 0.25, 0, w * 0.25, h * 0.80, 5); // 바깥쪽 솔기
    c.fillStyle = '#6cb2f0'; c.fillRect(0, h * 0.80, w, h * 0.085); // 하늘색 니트 커프스
    for (let x = 0; x < w; x += 10) { c.fillStyle = 'rgba(0,0,0,.18)'; c.fillRect(x, h * 0.80, 4, h * 0.085); }
    c.fillStyle = '#18181b'; c.fillRect(0, h * 0.885, w, h * 0.115); // 검정 니트 장갑부
    for (let x = 0; x < w; x += 10) { c.fillStyle = 'rgba(255,255,255,.05)'; c.fillRect(x, h * 0.885, 4, h * 0.115); }
  });
  const legTex = canvasTex(256, 1024, (c, w, h) => {
    c.fillStyle = '#' + SKIN.getHexString(THREE.SRGBColorSpace); c.fillRect(0, 0, w, h);
    const y0 = h * 0.76; c.fillStyle = '#79b7ec'; c.fillRect(0, y0, w, h - y0); // 하늘색 양말 (발목 위)
    for (let x = 0; x < w; x += 8) { c.fillStyle = 'rgba(0,0,0,.15)'; c.fillRect(x, y0, 3, h - y0); }
    c.fillStyle = 'rgba(0,0,0,.12)'; c.fillRect(0, y0, w, 10);
  });
  [topTex, sleeveTex, legTex].forEach(t => { t.flipY = false; });

  const M = {
    skin: new THREE.MeshStandardMaterial({ color: SKIN, roughness: 0.62, metalness: 0 }),
    leg: new THREE.MeshStandardMaterial({ map: legTex, roughness: 0.62 }),
    top: new THREE.MeshStandardMaterial({ map: topTex, roughness: 0.85 }),
    sleeve: new THREE.MeshStandardMaterial({ map: sleeveTex, roughness: 0.85 }),
    skirt: new THREE.MeshStandardMaterial({ color: 0x121215, roughness: 0.8, side: THREE.DoubleSide }),
    leather: new THREE.MeshStandardMaterial({ color: 0x0c0c0e, roughness: 0.28, metalness: 0.15 }),
    sole: new THREE.MeshStandardMaterial({ color: 0x161412, roughness: 0.7 }),
    metal: new THREE.MeshStandardMaterial({ color: 0xd8d8de, roughness: 0.22, metalness: 1.0 }),
    hair: new THREE.MeshStandardMaterial({ color: 0x2a1c16, roughness: 0.5, side: THREE.DoubleSide, alphaTest: 0.35, transparent: false }),
  };

  // ---- 몸 (스킨) ----
  const body = new Builder();
  lathe(body, 0.84, 1.53, 70, 48, 0);
  const legW = (k) => (u, s) => {
    const top = sstep(0.0, 0.14, u); const kn = sstep(0.48, 0.6, u);
    return [[BI.hips, 1 - top], [BI['thigh' + k], top * (1 - kn)], [BI['knee' + k], top * kn]];
  };
  for (const k of ['L', 'R']) {
    const pts = [J['thigh' + k].clone().add(V(0, 0.07, -0.01)), J['thigh' + k], J['knee' + k], J['ankle' + k]];
    tube(body, pts, (u, s) => {
      if (s < 0.07) return 0.08; const l = s - 0.07; // 허벅지 ~ 발목
      const x = l / (LEN.thigh + LEN.shin);
      return 0.079 - 0.024 * sstep(0, 0.45, x) - 0.005 * sstep(0.45, 0.5, x) + 0.012 * Math.exp(-Math.pow((x - 0.66) / 0.09, 2)) - 0.022 * sstep(0.7, 1.0, x);
    }, legW(k), 28, 60, [1, 1.05]);
  }
  const bodyGeo = body.geometry();
  // 다리 UV 재매핑: 다리 튜브에는 양말 텍스처가 필요하므로 별도 메시로 분리하는 대신 그룹으로 나눈다
  const torsoCount = 70 * 49 * 6 * 0; // (사용 안 함, 아래 그룹 지정)
  const torsoIdx = 69 * 48 * 6;
  bodyGeo.addGroup(0, torsoIdx, 0); bodyGeo.addGroup(torsoIdx, bodyGeo.index.count - torsoIdx, 1);
  const bodyMesh = new THREE.SkinnedMesh(bodyGeo, [M.skin, M.leg]);

  // ---- 크롭 상의 ----
  const top = new Builder();
  lathe(top, 1.155, 1.435, 40, 64, 0.007, (v, u) => [u, v]);
  const topMesh = new THREE.SkinnedMesh(top.geometry(), M.top);

  // ---- 소매 (팔 전체를 덮는다) ----
  const sl = new Builder();
  for (const k of ['L', 'R']) {
    const s = k === 'L' ? 1 : -1;
    const dir = J['wrist' + k].clone().sub(J['elbow' + k]).normalize();
    const pts = [J['arm' + k].clone().add(V(-0.05 * s, 0.01, 0)), J['arm' + k], J['elbow' + k], J['wrist' + k], J['wrist' + k].clone().addScaledVector(dir, 0.06)];
    tube(sl, pts, (u, sArc) => {
      if (sArc < 0.05) return 0.058; const x = (sArc - 0.05) / 0.565;
      return 0.056 - 0.012 * sstep(0, 0.4, x) - 0.004 * sstep(0.4, 0.48, x) + 0.004 * Math.exp(-Math.pow((x - 0.6) / 0.1, 2)) - 0.01 * sstep(0.7, 0.88, x) + 0.004 * sstep(0.88, 0.95, x);
    }, (u, sArc) => {
      const a = sstep(0.0, 0.1, sArc), e = sstep(0.23, 0.31, sArc - 0.05), wr = sstep(0.5, 0.56, sArc - 0.05);
      return [[BI['clav' + k], 1 - a], [BI['arm' + k], a * (1 - e)], [BI['elbow' + k], a * e * (1 - wr)], [BI['wrist' + k], a * e * wr]];
    }, 24, 50);
  }
  const sleeveMesh = new THREE.SkinnedMesh(sl.geometry(), M.sleeve);

  const skinned = [bodyMesh, topMesh, sleeveMesh];
  for (const m of skinned) { m.bind(skeleton, new THREE.Matrix4()); m.castShadow = true; m.frustumCulled = false; group.add(m); }
  // bind 시 루트를 기준으로: 메시는 group 원점에 있고, 뼈 바인드 역행렬은 현재 월드 행렬에서 계산된다
  skeleton.calculateInverses();

  // ---- 손 (손목 뼈에 강체로) ----
  for (const k of ['L', 'R']) {
    const s = k === 'L' ? 1 : -1; const hand = new THREE.Group();
    const palm = new THREE.Mesh(new THREE.BoxGeometry(0.026, 0.085, 0.075, 2, 2, 2), M.leather.clone()); palm.material.color.set(0x151517); palm.material.roughness = 0.9;
    palm.position.set(0, -0.06, 0.004); hand.add(palm);
    for (let i = 0; i < 4; i++) {
      const f = new THREE.Mesh(new THREE.CapsuleGeometry(0.0078, 0.055 - Math.abs(i - 1.5) * 0.008, 4, 8), M.skin);
      f.position.set(-0.004 * s, -0.125 + Math.abs(i - 1.5) * 0.004, 0.028 - i * 0.019); f.rotation.x = 0; f.rotation.z = 0.25 * s; hand.add(f);
    }
    const th = new THREE.Mesh(new THREE.CapsuleGeometry(0.009, 0.04, 4, 8), M.skin); th.position.set(-0.016 * s, -0.07, 0.04); th.rotation.set(0.6, 0, 0.4 * s); hand.add(th);
    hand.rotation.z = ARM_ANG * s; hand.scale.setScalar(1.15); // 바인드 팔 방향에 맞춘다
    hand.traverse(o => { if (o.isMesh) o.castShadow = true; });
    bones['wrist' + k].add(hand);
  }

  // ---- 부츠 ----
  for (const k of ['L', 'R']) {
    const boot = new THREE.Group();
    const shape = new THREE.Shape(); // 옆에서 본 발 모양 (z, y)
    shape.moveTo(-0.055, -0.06); shape.lineTo(0.15, -0.06); shape.quadraticCurveTo(0.2, -0.055, 0.195, -0.005);
    shape.quadraticCurveTo(0.185, 0.035, 0.12, 0.04); shape.lineTo(0.04, 0.07); shape.lineTo(-0.05, 0.07); shape.quadraticCurveTo(-0.07, 0.0, -0.055, -0.06);
    const g = new THREE.ExtrudeGeometry(shape, { depth: 0.07, bevelEnabled: true, bevelSize: 0.014, bevelThickness: 0.016, bevelSegments: 4, curveSegments: 12 });
    g.translate(0, 0, -0.035); g.scale(0.9, 1, 1); g.rotateY(-Math.PI / 2); // shape의 x → 월드 z
    const upper = new THREE.Mesh(g, M.leather); upper.position.y = -0.0; boot.add(upper);
    const sole = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.034, 0.24, 2, 1, 4), M.sole); sole.position.set(0, -0.09, 0.06); boot.add(sole);
    const welt = new THREE.Mesh(new THREE.BoxGeometry(0.104, 0.005, 0.244), new THREE.MeshStandardMaterial({ color: 0xc9a640, roughness: 0.6 })); welt.position.set(0, -0.072, 0.06); boot.add(welt);
    for (let i = 0; i < 5; i++) { const lace = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.005, 0.006), M.sole); lace.position.set(0, 0.03 + i * 0.0, 0.085 - i * 0.018); lace.position.y = 0.04 + i * 0.012; lace.rotation.x = -0.6; boot.add(lace); }
    boot.traverse(o => { if (o.isMesh) o.castShadow = true; });
    bones['ankle' + k].add(boot);
    // 부츠 목 (정강이 뼈에 고정)
    const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.052, 0.058, 0.16, 24, 1, true), M.leather); shaft.material.side = THREE.DoubleSide;
    const kneeToAnkle = J['ankle' + k].clone().sub(J['knee' + k]);
    shaft.position.copy(kneeToAnkle).addScaledVector(kneeToAnkle.clone().normalize(), -0.06);
    shaft.castShadow = true; bones['knee' + k].add(shaft);
    const lacesShaft = new THREE.Mesh(new THREE.PlaneGeometry(0.03, 0.14), new THREE.MeshStandardMaterial({ map: canvasTex(32, 128, (c) => { c.fillStyle = '#0c0c0e'; c.fillRect(0, 0, 32, 128); c.strokeStyle = '#2b2b30'; c.lineWidth = 3; for (let y = 4; y < 128; y += 14) { c.beginPath(); c.moveTo(2, y); c.lineTo(30, y + 7); c.moveTo(30, y); c.lineTo(2, y + 7); c.stroke(); } }), roughness: 0.6 }));
    lacesShaft.position.copy(shaft.position).add(V(0, 0, 0.056)); bones['knee' + k].add(lacesShaft);
  }

  // ---- 머리 ----
  const headCenter = V(0, 0.085, 0.012); // head 뼈 기준
  const headGeo = new THREE.SphereGeometry(1, 64, 48);
  { const p = headGeo.attributes.position, uv = headGeo.attributes.uv; const v = new THREE.Vector3();
    for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i);
      const low = sstep(0.0, -1.0, v.y);
      let x = v.x * 0.074 * (1 - 0.42 * Math.pow(low, 1.4)), y = v.y * (v.y > 0 ? 0.108 : 0.106), z = v.z * 0.088 * (1 - 0.15 * Math.pow(low, 2));
      if (v.z > 0) z *= 0.94; z += 0.012 * low * Math.max(0, v.z);
      p.setXYZ(i, x, y, z);
      // 얼굴 평면 투영 UV: 크롭 폭 0.155m, 눈 높이 +0.01, 크롭 위쪽 +0.0427
      if (v.z > -0.1) uv.setXY(i, 0.5 + x / 0.155, 1 - (0.0427 - y) / 0.155); else uv.setXY(i, 0.02, 0.98);
    }
    headGeo.computeVertexNormals(); }
  textures.face.flipY = true;
  const head = new THREE.Mesh(headGeo, new THREE.MeshStandardMaterial({ map: textures.face, roughness: 0.6, emissiveMap: textures.face, emissive: 0xffffff, emissiveIntensity: 0.22 }));
  head.position.copy(headCenter); head.castShadow = true; bones.head.add(head);
  for (const s of [1, -1]) {
    const ear = new THREE.Mesh(new THREE.SphereGeometry(1, 16, 12), M.skin); ear.scale.set(0.012, 0.028, 0.02); ear.position.set(0.072 * s, 0.0, -0.005); head.add(ear);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.009, 0.0015, 8, 20), M.metal); ring.position.set(0.075 * s, -0.03, 0.0); ring.rotation.y = Math.PI / 2; head.add(ring);
  }

  // ---- 머리카락: 두피 캡 + 두개골을 따라 내려와 떨어지는 가닥 리본 (머리 뼈 기준) ----
  const strandTex = canvasTex(128, 256, (c, w, h) => {
    c.clearRect(0, 0, w, h);
    for (let i = 0; i < 70; i++) { const x = 3 + Math.random() * (w - 6), len = h * (0.8 + Math.random() * 0.2);
      const l = 30 + Math.random() * 40; c.strokeStyle = `rgb(${l + 8},${l * 0.68},${l * 0.52})`; c.lineWidth = 1.5 + Math.random() * 3;
      c.beginPath(); c.moveTo(x, 0); c.bezierCurveTo(x + 4, h * 0.3, x - 4, h * 0.6, x + (Math.random() - 0.5) * 8, len); c.stroke(); }
  });
  const hairMat = new THREE.MeshStandardMaterial({ map: strandTex, roughness: 0.45, side: THREE.DoubleSide, alphaTest: 0.35 });
  const capAlpha = canvasTex(256, 128, (c, w, h) => { c.fillStyle = '#fff'; c.fillRect(0, 0, w, h);
    const g = c.createLinearGradient(0, h * 0.24, 0, h * 0.34); g.addColorStop(0, 'rgba(0,0,0,0)'); g.addColorStop(1, '#000');
    c.fillStyle = g; c.fillRect(w * 0.1, 0, w * 0.3, h); }, { linear: true });
  const capGeo = new THREE.SphereGeometry(1, 48, 32, 0, Math.PI * 2, 0, Math.PI * 0.66);
  { const p = capGeo.attributes.position; const v = new THREE.Vector3();
    for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i); p.setXYZ(i, v.x * 0.079, v.y * 0.113 + 0.004, v.z * 0.093 - 0.003); }
    capGeo.computeVertexNormals(); }
  const cap = new THREE.Mesh(capGeo, new THREE.MeshStandardMaterial({ color: 0x2a1b14, roughness: 0.6, alphaMap: capAlpha, alphaTest: 0.5, side: THREE.DoubleSide }));
  cap.position.copy(headCenter); bones.head.add(cap);
  // 두개골 셸 위의 점 (방위 th: 0=정면, +는 왼쪽 / 위도 lat)
  const SH = { rx: 0.083, ry: 0.117, rz: 0.097, cy: 0.004, cz: -0.003 };
  const shell = (th, lat, k = 1) => V(Math.sin(th) * Math.cos(lat) * SH.rx * k, Math.sin(lat) * SH.ry * k + SH.cy, Math.cos(th) * Math.cos(lat) * SH.rz * k + SH.cz);
  const strands = [];
  const rnd = (() => { let s = 7; return () => { s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 4294967296; }; })();
  function addHair(th, layer) {
    const front = Math.abs(Math.atan2(Math.sin(th), Math.cos(th)));
    const k = 1.03 + layer * 0.03;
    const latEnd = front > 2.2 ? -0.55 : front > 1.3 ? -0.15 : -0.05; // 뒤는 목덜미까지, 옆은 귀 위까지 두개골을 따른다
    const yEnd = -0.128 - 0.01 * rnd() + (front < 1.3 ? 0.01 : 0); // 턱선 길이 단발
    const pts = []; const n = 14;
    const lat0 = 1.25 - 0.15 * rnd();
    const nA = 8;
    for (let i = 0; i <= nA; i++) pts.push(shell(th, lat0 + (latEnd - lat0) * (i / nA), k));
    const pA = pts[pts.length - 1]; const out = V(Math.sin(th), 0, Math.cos(th) * 1.1).normalize();
    for (let i = 1; i <= n - nA; i++) { const f = i / (n - nA);
      const q = pA.clone(); q.y = pA.y + (yEnd - pA.y) * f; q.addScaledVector(out, 0.008 * Math.sin(f * Math.PI) + 0.022 * Math.pow(f, 3)); pts.push(q); }
    strands.push({ pts, th, width: 0.03 + 0.012 * rnd(), w0: 0.55, bang: false });
  }
  function addBang(th) {
    const pts = []; const lat0 = 1.2, lat1 = 0.29 + 0.05 * rnd();
    for (let i = 0; i <= 10; i++) { const f = i / 10; const lat = lat0 + (lat1 - lat0) * f; pts.push(shell(th, lat, 1.06 + 0.04 * Math.pow(f, 2))); }
    const last = pts[pts.length - 1]; last.addScaledVector(V(Math.sin(th), 0, Math.cos(th)), 0.004);
    strands.push({ pts, th, width: 0.02 + 0.008 * rnd(), w0: 0.6, bang: true });
  }
  for (let layer = 0; layer < 2; layer++) for (let i = 0; i < 80; i++) { const th = 0.95 + (2 * Math.PI - 1.9) * (i + 0.5 * layer) / 80 + (rnd() - 0.5) * 0.04; addHair(th, layer); }
  for (const sg of [1, -1]) for (let i = 0; i < 7; i++) addHair(sg * (0.72 + i * 0.035), 1); // 얼굴 옆선
  for (let i = 0; i < 30; i++) addBang(-0.7 + 1.4 * i / 29 + (rnd() - 0.5) * 0.03);
  const hb = new Builder(); const hairFArr = [];
  for (const st of strands) {
    const n = st.pts.length;
    for (let i = 0; i < n; i++) {
      const p = st.pts[i]; const tang = V(Math.cos(st.th), 0, -Math.sin(st.th)); const f = i / (n - 1);
      const w = st.width * (st.w0 + (1 - st.w0) * Math.sin(Math.min(1, f * 2) * Math.PI / 2)) * (1 - 0.4 * Math.pow(f, 3));
      hb.add(p.clone().addScaledVector(tang, -w / 2), [0, 1 - f]); hb.add(p.clone().addScaledVector(tang, w / 2), [1, 1 - f]);
      const hf = st.bang ? f * 0.25 : Math.max(0, (f - 0.5) / 0.5); hairFArr.push(hf, hf);
    }
    const base = hb.count - n * 2;
    for (let i = 0; i < n - 1; i++) { const a = base + i * 2; hb.idx.push(a, a + 2, a + 1, a + 1, a + 2, a + 3); }
  }
  const hairGeo = hb.geometry(false);
  const hairRest = hairGeo.attributes.position.array.slice();
  const hairF = new Float32Array(hairFArr);
  const hair = new THREE.Mesh(hairGeo, hairMat); hair.position.copy(headCenter); hair.castShadow = true; bones.head.add(hair);

  // ---- 스커트 (골반 뼈 기준, 주름 + 2차 모션 + 허벅지 충돌) ----
  const SK = { rows: 14, cols: 144, pleats: 24, yTop: 1.035, yHem: 0.775 };
  const skGeo = new THREE.BufferGeometry();
  const skRest = []; const skF = [];
  for (let r = 0; r < SK.rows; r++) { const f = r / (SK.rows - 1); const y = SK.yTop + (SK.yHem - SK.yTop) * f;
    for (let c = 0; c <= SK.cols; c++) { const th = -Math.PI + 2 * Math.PI * c / SK.cols;
      const p = torsoPoint(Math.max(y, 0.96), th, 0.012 + 0.085 * Math.pow(f, 1.15));
      const saw = Math.abs(((c / SK.cols) * SK.pleats) % 1 - 0.5) * 2; const pleat = (0.004 + 0.014 * sstep(0.08, 0.5, f)) * (saw - 0.5);
      const rad = V(p.x, 0, p.z - (-0.01)).normalize();
      p.addScaledVector(rad, pleat); p.y = y; p.sub(J.hips);
      skRest.push(p.x, p.y, p.z); skF.push(f); } }
  { const idx = []; for (let r = 0; r < SK.rows - 1; r++) for (let c = 0; c < SK.cols; c++) { const a = r * (SK.cols + 1) + c; idx.push(a, a + SK.cols + 1, a + 1, a + 1, a + SK.cols + 1, a + SK.cols + 2); }
    skGeo.setIndex(idx); }
  skGeo.setAttribute('position', new THREE.Float32BufferAttribute(skRest.slice(), 3)); skGeo.computeVertexNormals();
  const skirt = new THREE.Mesh(skGeo, M.skirt); skirt.castShadow = true; skirt.frustumCulled = false; bones.hips.add(skirt);

  // 벨트 + 버클 + 체인
  const beltTex = canvasTex(1024, 32, (c, w, h) => { c.fillStyle = '#0d0d0f'; c.fillRect(0, 0, w, h);
    for (let x = 12; x < w; x += 34) { c.fillStyle = '#c8c8d0'; c.beginPath(); c.arc(x, h / 2, 6, 0, 7); c.fill(); c.fillStyle = '#0d0d0f'; c.beginPath(); c.arc(x, h / 2, 3, 0, 7); c.fill(); } });
  const bb = new Builder();
  for (let r = 0; r < 2; r++) { const y = 1.02 + r * 0.038; for (let c = 0; c <= 96; c++) { const th = -Math.PI + 2 * Math.PI * c / 96; const p = torsoPoint(1.045, th, 0.02); p.y = y; p.sub(J.hips); bb.add(p, [c / 96, r]); } }
  bb.grid(2, 96);
  const belt = new THREE.Mesh(bb.geometry(false), new THREE.MeshStandardMaterial({ map: beltTex, roughness: 0.35, metalness: 0.1, side: THREE.DoubleSide })); bones.hips.add(belt);
  const buckle = new THREE.Mesh(new THREE.TorusGeometry(0.018, 0.0035, 6, 4), M.metal); buckle.scale.set(1.3, 1, 1); buckle.rotation.z = Math.PI / 4;
  { const p = torsoPoint(1.04, 0, 0.024); buckle.position.copy(p).sub(J.hips); } bones.hips.add(buckle);
  { const curve = new THREE.CatmullRomCurve3([torsoPoint(1.03, -1.2, 0.03), torsoPoint(0.95, -1.35, 0.06), torsoPoint(0.99, -1.7, 0.04)].map(p => p.sub(J.hips)));
    const chain = new THREE.Mesh(new THREE.TubeGeometry(curve, 30, 0.002, 5), M.metal); bones.hips.add(chain); }

  // 목걸이 (가슴 뼈): 목 뒤를 돌아 앞쪽으로 늘어지는 두 줄
  for (const [off, drop] of [[0.0, 0.065], [0.005, 0.115]]) {
    const pts = [];
    for (let i = 0; i < 48; i++) { const th = -Math.PI + 2 * Math.PI * i / 48; const c = Math.max(0, Math.cos(th));
      const y = 1.425 - drop * Math.pow(c, 1.6);
      const ring = V(Math.sin(th) * 0.062, y, Math.cos(th) * 0.058 - 0.01); const surf = torsoPoint(Math.min(1.40, y), th * 0.35, 0.012 + off); surf.y = y;
      const p = ring.lerp(surf, sstep(0.2, 0.65, c));
      pts.push(p.sub(J.chest)); }
    const curve = new THREE.CatmullRomCurve3(pts, true);
    bones.chest.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 120, 0.0016, 5, true), M.metal));
    const pend = new THREE.Mesh(new THREE.OctahedronGeometry(0.008), M.metal); pend.position.copy(pts[24]).add(V(0, -0.01, 0.004)); pend.scale.set(1, 1.5, 0.4); bones.chest.add(pend);
  }

  // ---------------- 포즈 적용 / IK / 2차 모션 ----------------
  const tmpQ = new THREE.Quaternion(), tmpM = new THREE.Matrix4();
  const restDir = (a, b) => J[b].clone().sub(J[a]).normalize();
  function frameQuat(dir, pole) { // dir = 뼈 방향(Y축이 -dir), pole = 굽힘 방향(Z축)
    const y = dir.clone().negate().normalize(); const z = pole.clone().addScaledVector(y, -pole.dot(y)).normalize(); const x = new THREE.Vector3().crossVectors(y, z);
    return new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(x, y, z));
  }
  const REST = {};
  for (const k of ['L', 'R']) {
    REST['arm' + k] = frameQuat(restDir('arm' + k, 'elbow' + k), V(0, 0, -1)).invert();
    REST['elbow' + k] = frameQuat(restDir('elbow' + k, 'wrist' + k), V(0, 0, -1)).invert();
    REST['thigh' + k] = frameQuat(restDir('thigh' + k, 'knee' + k), V(0, 0, 1)).invert();
    REST['knee' + k] = frameQuat(restDir('knee' + k, 'ankle' + k), V(0, 0, 1)).invert();
  }
  function setWorldQuat(bone, q) { bone.parent.getWorldQuaternion(tmpQ); bone.quaternion.copy(tmpQ.invert().multiply(q)); bone.updateMatrixWorld(true); }
  function twoBone(upper, lower, rootPos, target, l1, l2, pole, restKeyU, restKeyL) {
    const d = Math.min(target.distanceTo(rootPos), (l1 + l2) * 0.999); const dir = target.clone().sub(rootPos).normalize();
    const a = (l1 * l1 - l2 * l2 + d * d) / (2 * d); const h = Math.sqrt(Math.max(0, l1 * l1 - a * a));
    const perp = pole.clone().addScaledVector(dir, -pole.dot(dir)).normalize();
    const mid = rootPos.clone().addScaledVector(dir, a).addScaledVector(perp, h);
    const end = rootPos.clone().addScaledVector(dir, d);
    setWorldQuat(upper, frameQuat(mid.clone().sub(rootPos), perp).multiply(REST[restKeyU]));
    setWorldQuat(lower, frameQuat(end.clone().sub(mid), perp).multiply(REST[restKeyL]));
  }
  const eul = (x, y, z) => new THREE.Quaternion().setFromEuler(new THREE.Euler(x, y, z, 'YXZ'));

  // 2차 모션 상태
  const sim = { t: null, hairOff: V(0, 0, 0), hairVel: V(0, 0, 0), headPrev: null, skOff: V(0, 0, 0), skVel: V(0, 0, 0), hipsPrev: null, spin: 0, spinVel: 0, yawPrev: null };

  function applyPose(P) {
    // 루트 + 골반
    root.position.set(P.rootX, 0, P.rootZ); root.quaternion.copy(eul(0, P.rootYaw, 0));
    bones.hips.position.set(P.hipX, 0.95 + P.hipY, P.hipZ);
    bones.hips.quaternion.copy(eul(P.hipPitch, P.hipYaw, P.hipRoll));
    bones.spine.quaternion.copy(eul(P.spinePitch, P.spineYaw, P.spineRoll));
    bones.chest.quaternion.copy(eul(P.chestPitch, P.chestYaw, P.chestRoll));
    bones.neck.quaternion.copy(eul(P.neckPitch, P.headYaw * 0.4, P.headRoll * 0.3));
    bones.head.quaternion.copy(eul(P.headPitch, P.headYaw * 0.6, P.headRoll * 0.7));
    for (const k of ['L', 'R']) bones['clav' + k].quaternion.copy(eul(0, 0, (k === 'L' ? 1 : -1) * P['shrug' + k]));
    root.updateMatrixWorld(true);
    // 다리 IK (발 목표는 루트 공간)
    const rootQ = root.quaternion;
    for (const k of ['L', 'R']) {
      const s = k === 'L' ? 1 : -1;
      const hipW = bones['thigh' + k].getWorldPosition(new THREE.Vector3());
      const foot = V(P['foot' + k + 'X'], 0.107 + P['foot' + k + 'Lift'], P['foot' + k + 'Z']); // 월드 좌표
      const pole = V(0.06 * s + P['knee' + k + 'Out'] * s, 0, 1).applyQuaternion(eul(0, P['foot' + k + 'Yaw'], 0)).normalize();
      twoBone(bones['thigh' + k], bones['knee' + k], hipW, foot, LEN.thigh, LEN.shin, pole, 'thigh' + k, 'knee' + k);
      setWorldQuat(bones['ankle' + k], eul(P['foot' + k + 'Pitch'], P['foot' + k + 'Yaw'], 0));
    }
    // 팔 IK (손 목표는 가슴 뼈 공간)
    for (const k of ['L', 'R']) {
      const s = k === 'L' ? 1 : -1;
      const sh = bones['arm' + k].getWorldPosition(new THREE.Vector3());
      const target = V(P['hand' + k + 'X'] * s, P['hand' + k + 'Y'], P['hand' + k + 'Z']).applyMatrix4(bones.chest.matrixWorld);
      const cq = bones.chest.getWorldQuaternion(new THREE.Quaternion());
      const pole = V(P['elbow' + k + 'Out'] * s, -0.3, -1).applyQuaternion(cq).normalize();
      twoBone(bones['arm' + k], bones['elbow' + k], sh, target, LEN.upper, LEN.fore, pole, 'arm' + k, 'elbow' + k);
      bones['wrist' + k].quaternion.copy(eul(P['wrist' + k + 'Pitch'], P['wrist' + k + 'Twist'] * s, P['wrist' + k + 'Roll'] * s));
    }
    root.updateMatrixWorld(true);
  }

  const hp = new THREE.Vector3(), hq = new THREE.Quaternion(), inv = new THREE.Quaternion();
  function secondary(dt) {
    // 머리카락: 머리 뼈의 가속에 뒤처지는 스프링
    bones.head.getWorldPosition(hp); bones.head.getWorldQuaternion(hq);
    const tip = V(0, -0.12, 0).applyQuaternion(hq).add(hp);
    if (!sim.headPrev) sim.headPrev = tip.clone();
    const vel = tip.clone().sub(sim.headPrev).divideScalar(Math.max(dt, 1e-4)); sim.headPrev.copy(tip);
    const kS = 90, kD = 9;
    sim.hairVel.addScaledVector(vel, -dt * 3.5); // 관성
    sim.hairVel.addScaledVector(sim.hairOff, -kS * dt).multiplyScalar(Math.max(0, 1 - kD * dt));
    sim.hairOff.addScaledVector(sim.hairVel, dt); sim.hairOff.y = Math.min(sim.hairOff.y, 0.01);
    if (sim.hairOff.length() > 0.045) sim.hairOff.setLength(0.045);
    // 스커트: 골반의 수평 가속 + 회전 속도로 흔들림/퍼짐
    const hipsW = bones.hips.getWorldPosition(new THREE.Vector3());
    if (!sim.hipsPrev) sim.hipsPrev = hipsW.clone();
    const hv = hipsW.clone().sub(sim.hipsPrev).divideScalar(Math.max(dt, 1e-4)); sim.hipsPrev.copy(hipsW);
    sim.skVel.addScaledVector(hv, -dt * 7.0); sim.skVel.addScaledVector(sim.skOff, -120 * dt).multiplyScalar(Math.max(0, 1 - 10 * dt));
    sim.skOff.addScaledVector(sim.skVel, dt); if (sim.skOff.length() > 0.08) sim.skOff.setLength(0.08);
    const yaw = new THREE.Euler().setFromQuaternion(bones.hips.getWorldQuaternion(new THREE.Quaternion()), 'YXZ').y;
    if (sim.yawPrev === null) sim.yawPrev = yaw;
    let dy = yaw - sim.yawPrev; dy = Math.atan2(Math.sin(dy), Math.cos(dy)); sim.yawPrev = yaw;
    const w = dy / Math.max(dt, 1e-4);
    sim.spinVel += (Math.min(1, Math.abs(w) / 8) - sim.spin) * 30 * dt - sim.spinVel * 8 * dt; sim.spin += sim.spinVel * dt;
  }
  function deform() {
    // 머리카락 정점
    bones.head.getWorldQuaternion(hq); inv.copy(hq).invert();
    const off = sim.hairOff.clone().applyQuaternion(inv);
    const pa = hair.geometry.attributes.position; const a = pa.array;
    for (let i = 0; i < pa.count; i++) { const f = hairF[i]; const k = f * f;
      a[i * 3] = hairRest[i * 3] + off.x * k; a[i * 3 + 1] = hairRest[i * 3 + 1] + Math.min(0, off.y) * k; a[i * 3 + 2] = hairRest[i * 3 + 2] + off.z * k; }
    pa.needsUpdate = true; hair.geometry.computeVertexNormals();
    // 스커트 정점 (골반 공간): 흔들림 + 회전 퍼짐 + 허벅지 충돌
    bones.hips.getWorldQuaternion(hq); inv.copy(hq).invert();
    const so = sim.skOff.clone().applyQuaternion(inv);
    const hipsInv = new THREE.Matrix4().copy(bones.hips.matrixWorld).invert();
    const caps = ['L', 'R'].map(k => [bones['thigh' + k].getWorldPosition(new THREE.Vector3()).applyMatrix4(hipsInv), bones['knee' + k].getWorldPosition(new THREE.Vector3()).applyMatrix4(hipsInv)]);
    const sp = skirt.geometry.attributes.position; const s = sp.array; const q = new THREE.Vector3(), ab = new THREE.Vector3(), cp = new THREE.Vector3();
    for (let i = 0; i < sp.count; i++) {
      const f = skF[i]; const k = Math.pow(f, 1.6);
      q.set(skRest[i * 3], skRest[i * 3 + 1], skRest[i * 3 + 2]);
      const rx = q.x, rz = q.z + 0.01; const rl = Math.hypot(rx, rz) || 1;
      q.x += so.x * k + rx / rl * sim.spin * 0.07 * k; q.z += so.z * k + rz / rl * sim.spin * 0.07 * k; q.y += sim.spin * 0.04 * k + Math.max(0, -so.y) * 0;
      for (const [A, B] of caps) { ab.subVectors(B, A); const tt = Math.min(1, Math.max(0, q.clone().sub(A).dot(ab) / ab.lengthSq())); cp.copy(A).addScaledVector(ab, tt);
        const r = 0.085 - 0.03 * tt + 0.012; const d = q.clone().sub(cp); d.y *= 0.3; const dl = d.length();
        if (dl < r && dl > 1e-5) { const push = (r - dl); const dirv = q.clone().sub(cp); dirv.y = 0; dirv.normalize(); q.addScaledVector(dirv, push); } }
      s[i * 3] = q.x; s[i * 3 + 1] = q.y; s[i * 3 + 2] = q.z;
    }
    sp.needsUpdate = true; skirt.geometry.computeVertexNormals();
  }

  // t 기반 결정론적 업데이트: 순차 렌더 시 1/120초 단위로 적분, 임의 시각은 1초 워밍업
  function update(t, poseFn) {
    const step = 1 / 120;
    if (sim.t === null || t < sim.t || t - sim.t > 1.0) {
      sim.t = Math.max(0, t - 1.0); sim.headPrev = null; sim.hipsPrev = null; sim.yawPrev = null;
      sim.hairOff.set(0, 0, 0); sim.hairVel.set(0, 0, 0); sim.skOff.set(0, 0, 0); sim.skVel.set(0, 0, 0); sim.spin = 0; sim.spinVel = 0;
      applyPose(poseFn(sim.t)); secondary(step);
    }
    while (sim.t + step <= t + 1e-6) { sim.t += step; applyPose(poseFn(sim.t)); secondary(step); }
    applyPose(poseFn(t)); deform();
  }

  return { group, bones, update, materials: M, skinned };
}
