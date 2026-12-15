// 섹시 콘셉트 안무: 100 BPM, 20마디(80박 = 48초).
// 키프레임(박 단위) + 절차적 레이어(바디웨이브, 힙롤, 그루브)로 포즈 파라미터를 만든다.
// 발 위치/방향은 월드 좌표(무대 바닥에 고정), 손 목표는 가슴 뼈 공간(좌우 대칭: X는 바깥쪽이 +).
export const BPM = 100, B = 60 / BPM, BEATS = 80, DURATION = BEATS * B;

const D = {
  rootX: 0, rootZ: 0, rootYaw: 0,
  hipX: 0, hipY: -0.004, hipZ: 0, hipPitch: 0, hipYaw: 0, hipRoll: 0,
  spinePitch: 0, spineYaw: 0, spineRoll: 0, chestPitch: 0, chestYaw: 0, chestRoll: 0,
  neckPitch: 0, headPitch: 0, headYaw: 0, headRoll: 0, shrugL: 0, shrugR: 0,
  footLX: 0.1, footLZ: 0, footLYaw: 0.12, footLLift: 0, footLPitch: 0, kneeLOut: 0,
  footRX: -0.1, footRZ: 0, footRYaw: -0.12, footRLift: 0, footRPitch: 0, kneeROut: 0,
  handLX: 0.24, handLY: -0.33, handLZ: 0.03, elbowLOut: 0.4, wristLPitch: 0, wristLTwist: 0, wristLRoll: 0,
  handRX: 0.24, handRY: -0.33, handRZ: 0.03, elbowROut: 0.4, wristRPitch: 0, wristRTwist: 0, wristRRoll: 0,
  wave: 0, roll: 0, groove: 0, shimmy: 0, sway: 0,
};
// 손 위치 프리셋 (가슴 공간)
const H = {
  relax: { X: 0.24, Y: -0.33, Z: 0.03, Out: 0.4 },
  hip: { X: 0.19, Y: -0.2, Z: -0.01, Out: 1.6 },
  neck: { X: 0.05, Y: 0.19, Z: 0.07, Out: 0.9 },
  chest: { X: 0.08, Y: 0.02, Z: 0.15, Out: 0.6 },
  thigh: { X: 0.15, Y: -0.42, Z: 0.09, Out: 0.5 },
  hair: { X: 0.17, Y: 0.32, Z: -0.04, Out: 1.7 },
  overhead: { X: 0.06, Y: 0.6, Z: 0.04, Out: 1.0 },
  out: { X: 0.55, Y: 0.25, Z: 0.3, Out: 0.3 },
  outLow: { X: 0.5, Y: -0.3, Z: 0.26, Out: 0.3 },
  point: { X: 0.18, Y: 0.08, Z: 0.5, Out: 0.2 },
  knee: { X: 0.13, Y: -0.55, Z: 0.22, Out: 0.6 },
  chin: { X: 0.02, Y: 0.27, Z: 0.12, Out: 0.6 },
};
const hand = (side, name, extra = {}) => { const h = H[name]; const o = {}; for (const k of ['X', 'Y', 'Z']) o[`hand${side}${k}`] = h[k]; o[`elbow${side}Out`] = h.Out; return Object.assign(o, extra); };

// ---------- 키프레임 ----------
const keys = []; // [beat, params, ease]
const key = (b, p, e = 'io') => keys.push([b, p, e]);
const EASE = {
  io: u => u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2,
  out: u => 1 - Math.pow(1 - u, 3),
  hit: u => 1 - Math.pow(1 - u, 5),
  in: u => u * u * u,
  lin: u => u,
};
// 발을 루트 주변에 놓는다 (월드)
function stance(yaw, x, z, w = 0.1, fwdL = 0, fwdR = 0) {
  const c = Math.cos(yaw), s = Math.sin(yaw);
  const pt = (lx, lz) => [x + lx * c + lz * s, z - lx * s + lz * c];
  const [lx1, lz1] = pt(w, fwdL), [rx1, rz1] = pt(-w, fwdR);
  return { footLX: lx1, footLZ: lz1, footRX: rx1, footRZ: rz1, footLYaw: yaw + 0.12, footRYaw: yaw - 0.12 };
}
// 제자리 피벗 턴: 발이 루트 주위를 돌도록 중간 키를 촘촘히 넣는다
function turn(b0, b1, y0, y1, x, z, w = 0.1, n = 8) {
  for (let i = 0; i <= n; i++) { const a = y0 + (y1 - y0) * EASE.io(i / n); key(b0 + (b1 - b0) * i / n, { rootYaw: a, ...stance(a, x, z, w) }, 'lin'); }
}
// 캣워크: 시작 박, 걸음 수, 시작 위치, 진행 방향(yaw), 보폭, 첫 발
function walk(b0, n, x0, z0, yaw, len, first = 'L', cross = 0.03) {
  const fx = Math.sin(yaw), fz = Math.cos(yaw), rx = Math.cos(yaw), rz = -Math.sin(yaw);
  key(b0, { rootX: x0, rootZ: z0 }, 'lin'); key(b0 + n, { rootX: x0 + fx * len * n, rootZ: z0 + fz * len * n }, 'lin');
  for (let i = 0; i < n; i++) {
    const side = (i % 2 === 0) === (first === 'L') ? 'L' : 'R'; const sg = side === 'L' ? 1 : -1;
    const along = len * (i + 1) + 0.1; const lat = sg * cross;
    const px = x0 + fx * along + rx * lat, pz = z0 + fz * along + rz * lat;
    key(b0 + i + 0.5, { [`foot${side}Lift`]: 0.09, [`foot${side}Pitch`]: 0.35, kneeLOut: 0, kneeROut: 0 }, 'out');
    key(b0 + i + 1, { [`foot${side}X`]: px, [`foot${side}Z`]: pz, [`foot${side}Lift`]: 0, [`foot${side}Pitch`]: 0, [`foot${side}Yaw`]: yaw + sg * 0.15 }, 'io');
    // 골반은 디딤발 쪽으로 흔들린다
    key(b0 + i + 0.85, { hipX: sg * 0.05, hipRoll: -sg * 0.11, hipYaw: sg * 0.12, chestRoll: sg * 0.05, chestYaw: -sg * 0.1, headRoll: -sg * 0.05 }, 'io');
  }
}

// --- 0-8: 뒤돌아 선 실루엣 ---
key(0, { rootYaw: Math.PI, ...stance(Math.PI, 0, 0, 0.1, 0.0, 0.06), hipX: -0.05, hipRoll: 0.1, headPitch: 0.3, footLPitch: 0.28, footLLift: 0.025, kneeLOut: -0.3,
  ...hand('L', 'hip'), ...hand('R', 'relax') });
key(4, { headPitch: 0.25, shrugL: 0 });
key(5.5, { shrugL: 0.08, chestRoll: 0.05 }, 'io'); key(6.5, { shrugL: 0, chestRoll: -0.03 }, 'io');
key(7, { headPitch: 0.25 }); key(8, { headPitch: -0.05, headYaw: 0.4, headRoll: -0.1 }, 'io');
// --- 8-16: 돌아서며 손이 목을 타고 오르내린다 ---
turn(8, 10, Math.PI, 0, 0, 0);
key(10, { headYaw: 0, headRoll: 0.1, headPitch: 0.05, hipX: 0.05, hipRoll: -0.1, footLPitch: 0, footLLift: 0, kneeLOut: 0,
  footRPitch: 0.28, footRLift: 0.025, kneeROut: -0.3, ...hand('R', 'chest'), ...hand('L', 'hip') }, 'io');
key(12, { ...hand('R', 'neck', { wristRPitch: -0.4 }), headPitch: -0.28, headRoll: 0.18, chestPitch: -0.08 }, 'io');
key(13.5, { ...hand('R', 'chest'), headPitch: 0.05, headRoll: 0.05 }, 'io');
key(15, { ...hand('R', 'thigh'), wave: 1, hipX: 0.05 }, 'io');
key(15.5, { hipX: -0.07, hipRoll: 0.14, wave: 0 }, 'hit');
key(16, { ...hand('R', 'relax'), ...hand('L', 'relax'), hipX: 0, hipRoll: 0, footRPitch: 0, footRLift: 0, kneeROut: 0, headRoll: 0, headPitch: 0, chestPitch: 0 }, 'io');
// --- 16-20: 드롭, 카메라를 향해 캣워크 4보 ---
walk(16, 4, 0, 0, 0, 0.3, 'L');
key(16, { ...stance(0, 0, 0, 0.1) });
key(20, { hipX: 0, hipRoll: 0, hipYaw: 0, chestRoll: 0, chestYaw: 0, headRoll: 0, ...hand('L', 'hip'), ...hand('R', 'hip') }, 'io');
// --- 20-24: 손은 골반, 박자마다 힙 팝 ---
const Z1 = 1.2;
key(20.3, { footLLift: 0.05 }, 'out'); key(20.6, { footLX: 0.17, footLZ: 1.25, footLLift: 0 }, 'io');
for (let i = 0; i < 4; i++) { const sg = i % 2 ? 1 : -1; key(20 + i + 0.25, { hipX: sg * 0.07, hipRoll: -sg * 0.15, chestRoll: sg * 0.06, headRoll: sg * 0.1, groove: 1 }, 'hit'); }
key(24, { hipX: 0, hipRoll: 0, chestRoll: 0, headRoll: 0 }, 'io');
// --- 24-28: 바디웨이브 x2, 손이 몸을 타고 내려간다 ---
key(24, { ...hand('L', 'chest'), ...hand('R', 'chest'), wave: 0 });
key(24.5, { wave: 1 }); key(27.5, { wave: 1, ...hand('L', 'thigh'), ...hand('R', 'thigh'), hipY: -0.05 }, 'io');
key(28, { wave: 0, hipY: -0.004 }, 'io');
// --- 28-32: 힙 롤, 한 손은 머리카락 ---
key(28, { ...hand('L', 'hip'), roll: 0 }); key(28.6, { roll: 1, ...hand('R', 'hair', { wristRPitch: -0.3 }), headRoll: -0.12, headPitch: -0.1 }, 'io');
key(31.5, { roll: 1 }); key(32, { roll: 0, headRoll: 0, headPitch: 0 }, 'io');
// --- 32-36: 포인트 팔 동작 ---
key(32, { ...hand('R', 'out', { wristRPitch: 0.3 }), hipX: -0.06, hipRoll: 0.13, headYaw: -0.4 }, 'hit');
key(33, { ...hand('R', 'chest'), hipX: 0.06, hipRoll: -0.13, headYaw: 0 }, 'hit');
key(34, { ...hand('R', 'outLow'), hipX: -0.06, hipRoll: 0.13, headYaw: -0.3, headPitch: 0.15 }, 'hit');
key(35, { ...hand('R', 'hip'), hipX: 0.05, hipRoll: -0.1, headYaw: 0, headPitch: 0 }, 'hit');
key(36, { hipX: 0, hipRoll: 0 }, 'io');
// --- 36-40: 헤어 플립 ---
key(36.5, { headPitch: 0.45, headRoll: 0.35, spinePitch: 0.15, chestPitch: 0.1, ...hand('L', 'hair'), ...hand('R', 'hair'), hipY: -0.05 }, 'io');
key(37.6, { headPitch: -0.4, headRoll: -0.3, spinePitch: -0.08, chestPitch: -0.12, hipY: -0.004 }, 'hit');
key(39, { headPitch: -0.1, headRoll: -0.1, ...hand('L', 'neck'), ...hand('R', 'chest') }, 'io');
key(40, { headPitch: 0, headRoll: 0, spinePitch: 0, chestPitch: 0, ...hand('L', 'hip'), ...hand('R', 'relax') }, 'io');
// --- 40-44: 360° 턴 후 뒤로 기대며 손짓 ---
key(39.5, { ...stance(0, 0, Z1 + 0.1, 0.09) }, 'io');
for (let i = 0; i <= 8; i++) { const a = EASE.io(i / 8) * Math.PI * 2; key(40 + i * 0.25, { rootYaw: a, ...stance(a, 0, Z1 + 0.1, 0.09) }, 'lin'); }
key(42.5, { spinePitch: -0.12, chestPitch: -0.1, headPitch: -0.12, headRoll: 0.12, ...hand('R', 'point', { wristRPitch: -0.6 }), hipX: 0.05, hipRoll: -0.1 }, 'io');
key(43.5, { ...hand('R', 'chest', { wristRPitch: -0.2 }) }, 'io');
key(44, { spinePitch: 0, chestPitch: 0, headPitch: 0, headRoll: 0, rootYaw: Math.PI * 2, ...stance(Math.PI * 2, 0, Z1 + 0.1, 0.09) }, 'io');
// --- 44-48: 무릎 모아 앉았다가 웨이브로 일어난다 ---
key(44.001, { rootYaw: 0, ...stance(0, 0, Z1 + 0.1, 0.09) }, 'lin'); key(44.6, { ...stance(0, 0, Z1 + 0.1, 0.075) }, 'io');
key(46, { hipY: -0.24, kneeLOut: -0.9, kneeROut: -0.9, spinePitch: 0.22, headPitch: -0.2, ...hand('L', 'knee'), ...hand('R', 'knee'), hipZ: -0.06 }, 'io');
key(46.5, { wave: 1 }); key(47.8, { hipY: -0.004, kneeLOut: 0, kneeROut: 0, spinePitch: 0, headPitch: 0, hipZ: 0, ...hand('L', 'thigh'), ...hand('R', 'thigh') }, 'io');
key(48, { wave: 0, ...hand('L', 'hip'), ...hand('R', 'hip') }, 'io');
// --- 48-52: 힙 팝 + 숄더 쉬미 ---
key(48, { shimmy: 0, rootYaw: 0 }); key(48.5, { shimmy: 1 }, 'io');
for (let i = 0; i < 4; i++) { const sg = i % 2 ? -1 : 1; key(48 + i + 0.25, { hipX: sg * 0.07, hipRoll: -sg * 0.15, headRoll: sg * 0.08 }, 'hit'); }
key(51.8, { shimmy: 1 }); key(52, { shimmy: 0, hipX: 0, hipRoll: 0, headRoll: 0 }, 'io');
// --- 52-56: 옆으로 2보 + 헤어 플립 ---
turn(52, 52.6, 0, Math.PI / 2, 0, Z1 + 0.05, 0.1, 4);
walk(52.6, 2, 0, Z1 + 0.05, Math.PI / 2, 0.32, 'R');
turn(54.8, 55.3, Math.PI / 2, 0.25, 0.64, Z1 + 0.05, 0.1, 4);
key(55.3, { headPitch: 0.4, headRoll: 0.3, ...hand('R', 'hair') }, 'io');
key(56, { headPitch: -0.3, headRoll: -0.25 }, 'hit');
// --- 56-60: 두 손을 머리카락에, 웨이브 + 롤 ---
key(56.5, { ...hand('L', 'hair'), ...hand('R', 'hair'), headPitch: -0.15, headRoll: 0 }, 'io');
key(57, { wave: 1, roll: 0.6 }); key(59.6, { wave: 1, roll: 0.6 }); key(60, { wave: 0, roll: 0 }, 'io');
// --- 60-64: 무릎 짚고 앞으로 숙였다가 스냅 업 ---
key(60, { rootYaw: 0.25, ...hand('L', 'hip'), ...hand('R', 'hip') }, 'io');
key(61.5, { spinePitch: 0.35, chestPitch: 0.15, hipZ: -0.08, hipY: -0.08, ...hand('L', 'knee'), ...hand('R', 'knee'), headPitch: -0.35 }, 'io');
key(62.8, { spinePitch: 0.3 });
key(63.2, { spinePitch: -0.1, chestPitch: -0.1, hipZ: 0, hipY: -0.004, headPitch: -0.25, headRoll: 0.2, ...hand('L', 'hip'), ...hand('R', 'neck') }, 'hit');
key(64, { spinePitch: 0, chestPitch: 0, headPitch: 0, headRoll: 0 }, 'io');
// --- 64-72: 브리지. 옆선(S라인)으로 돌아 느린 스웨이, 팔을 머리 위로 ---
turn(64, 66, 0.25, -Math.PI / 2 + 0.3, 0.64, Z1 + 0.05, 0.1, 8);
key(64, { rootX: 0.64, rootZ: Z1 + 0.05 }); key(66, { rootX: 0.64, rootZ: Z1 + 0.05, sway: 1, ...hand('L', 'hip'), ...hand('R', 'overhead', { wristRPitch: 0.4 }), headYaw: 0.5 }, 'io');
key(69, { ...hand('R', 'neck'), headPitch: -0.2, sway: 1 }, 'io');
key(71, { ...hand('R', 'thigh'), headPitch: 0, sway: 0.5 }, 'io');
key(71.9, { sway: 0, headYaw: 0, ...hand('R', 'relax'), ...hand('L', 'relax') }, 'io');
turn(70.6, 71.9, -Math.PI / 2 + 0.3, 0, 0.64, Z1 + 0.05, 0.1, 6);
// --- 72-80: 카메라를 향해 2보, 엔딩 포즈 ---
walk(72, 2, 0.64, Z1 + 0.05, 0, 0.3, 'L', 0.025);
key(74, { hipX: 0.06, hipRoll: -0.14, ...hand('L', 'hip'), ...hand('R', 'chin', { wristRPitch: -0.5 }), headRoll: 0.16, headPitch: 0.05, chestRoll: -0.04, footRPitch: 0.25, footRLift: 0.02, kneeROut: -0.35 }, 'io');
key(80, { hipX: 0.06, hipRoll: -0.14, headRoll: 0.18 }, 'io');

// 트랙 구성
const tracks = {};
keys.sort((a, b) => a[0] - b[0]);
for (const [b, p, e] of keys) for (const k in p) (tracks[k] ||= []).push([b, p[k], e]);
function sample(k, beat) {
  const tr = tracks[k]; if (!tr) return D[k];
  if (beat <= tr[0][0]) return tr[0][1];
  for (let i = 1; i < tr.length; i++) if (beat < tr[i][0]) {
    const [b0, v0] = tr[i - 1], [b1, v1, e] = tr[i]; const u = (beat - b0) / (b1 - b0); return v0 + (v1 - v0) * EASE[e](u);
  }
  return tr[tr.length - 1][1];
}

export function pose(t) {
  const beat = t / B; const P = {};
  for (const k in D) P[k] = sample(k, beat);
  const TAU = Math.PI * 2;
  // 숨쉬기 + 그루브 (박마다 무릎이 살짝 눌린다)
  P.chestPitch += 0.012 * Math.sin(t * 2.2);
  const g = Math.max(P.groove, beat >= 16 && beat < 64 ? 0.6 : 0.2);
  P.hipY -= g * 0.012 * (0.5 - 0.5 * Math.cos(beat * TAU));
  // 바디웨이브 (2박 주기, 골반 → 허리 → 가슴 → 머리 순서로 위상 지연)
  if (P.wave > 0) { const ph = beat * TAU / 2, w = P.wave;
    P.hipZ += w * 0.035 * Math.sin(ph); P.hipPitch -= w * 0.12 * Math.sin(ph);
    P.spinePitch += w * 0.16 * Math.sin(ph - 0.9); P.chestPitch += w * 0.18 * Math.sin(ph - 1.8); P.headPitch += w * 0.14 * Math.sin(ph - 2.6);
    P.hipY -= w * 0.025 * (0.5 + 0.5 * Math.sin(ph + 0.6)); }
  // 힙 롤 (1마디에 2바퀴)
  if (P.roll > 0) { const ph = beat * TAU / 2, r = P.roll;
    P.hipX += r * 0.055 * Math.cos(ph); P.hipZ += r * 0.04 * Math.sin(ph); P.hipRoll -= r * 0.14 * Math.cos(ph); P.hipPitch += r * 0.1 * Math.sin(ph);
    P.chestRoll += r * 0.07 * Math.cos(ph); P.headRoll += r * 0.05 * Math.cos(ph - 0.5); }
  // 느린 스웨이 (2박 주기)
  if (P.sway > 0) { const ph = beat * TAU / 4, s = P.sway;
    P.hipX += s * 0.07 * Math.sin(ph); P.hipRoll -= s * 0.16 * Math.sin(ph); P.chestRoll += s * 0.08 * Math.sin(ph); P.headRoll += s * 0.06 * Math.sin(ph - 0.6); }
  // 숄더 쉬미 (8분음표)
  if (P.shimmy > 0) { P.chestYaw += P.shimmy * 0.13 * Math.sin(beat * TAU * 2); P.shrugL += P.shimmy * 0.05 * Math.max(0, Math.sin(beat * TAU * 2)); P.shrugR += P.shimmy * 0.05 * Math.max(0, -Math.sin(beat * TAU * 2)); }
  return P;
}
