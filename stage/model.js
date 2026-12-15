// 모델 검수용: t가 정수(0~3)면 정면/측면/후면/얼굴 클로즈업, 4 이상이면 안무 시각 t-4초의 포즈
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { buildCharacter } from './character.js';
import { pose } from './choreo.js';
const W = 1920, H = 1080;
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true }); renderer.setSize(W, H);
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.shadowMap.enabled = true; document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene(); scene.background = new THREE.Color(0x9a9aa0);
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture; scene.environmentIntensity = 0.5;
const key = new THREE.DirectionalLight(0xffffff, 2.2); key.position.set(2, 4, 5); scene.add(key);
const rim = new THREE.DirectionalLight(0xffffff, 1.2); rim.position.set(-3, 3, -4); scene.add(rim);
scene.add(new THREE.HemisphereLight(0xffffff, 0x444444, 0.8));
const floor = new THREE.Mesh(new THREE.PlaneGeometry(20, 20), new THREE.MeshStandardMaterial({ color: 0x8a8a90 })); floor.rotation.x = -Math.PI / 2; scene.add(floor);
const tl = new THREE.TextureLoader(); const face = await tl.loadAsync('assets/face_tex.jpg'); face.colorSpace = THREE.SRGBColorSpace;
const head = await (await fetch('assets/head.json')).json();
const ch = buildCharacter({ face, head }); scene.add(ch.group);
const cam = new THREE.PerspectiveCamera(30, W / H, 0.05, 100);
window.renderAt = (t) => {
  const P = pose(t >= 4 ? t - 4 : 0); if (t < 4) { Object.assign(P, { rootX: 0, rootZ: 0, rootYaw: 0, footLX: 0.1, footLZ: 0, footRX: -0.1, footRZ: 0, footLYaw: 0.12, footRYaw: -0.12, footLPitch: 0, footRPitch: 0, footLLift: 0, footRLift: 0, kneeLOut: 0, kneeROut: 0, hipX: 0, hipRoll: 0, hipYaw: 0, hipPitch: 0, headPitch: 0, headYaw: 0, headRoll: 0, chestRoll: 0, chestPitch: 0, shrugL: 0, shrugR: 0, handLX: 0.27, handLY: -0.33, handLZ: 0.0, handRX: 0.27, handRY: -0.33, handRZ: 0.0 }); }
  ch.update(t >= 4 ? t - 4 : 0, () => P);
  const c = ch.bones.chest.getWorldPosition(new THREE.Vector3());
  if (t < 3) { const a = [0, Math.PI / 2, Math.PI][Math.floor(t)]; cam.position.set(c.x + Math.sin(a) * 4.2, 0.95, c.z + Math.cos(a) * 4.2); cam.lookAt(c.x, 0.86, c.z); }
  else if (t < 4) { // 3.0 3/4 얼굴, 3.1 정면, 3.2 옆, 3.3 뒤통수, 3.4 왼손, 3.5 위
    const h = ch.bones.head.getWorldPosition(new THREE.Vector3()); const sub = Math.round((t - 3) * 10);
    const tgt = h.clone().add(new THREE.Vector3(0, 0.07, 0));
    const views = [[0.3, 0.06, 0.62], [0, 0.03, 0.7], [0.7, 0.03, 0], [-0.25, 0.1, -0.65], null, [0.15, 0.55, 0.45]];
    if (sub === 4) { const w = ch.bones.wristL.getWorldPosition(new THREE.Vector3()); cam.position.set(w.x + 0.32, w.y - 0.02, w.z + 0.18); cam.lookAt(w.x, w.y - 0.06, w.z); }
    else { const v = views[sub]; cam.position.set(tgt.x + v[0], tgt.y + v[1], tgt.z + v[2]); cam.lookAt(tgt); } }
  else { cam.position.set(c.x + 2.2, 1.2, c.z + 3.6); cam.lookAt(c.x, 0.9, c.z); }
  renderer.render(scene, cam);
};
window.pose = pose; window.ch = ch; window.THREE = THREE; window.DURATION = 10; window.sceneReady = true;
