# 초상화의 MediaPipe 랜드마크(478점)로 머리 메시를 만든다.
#  - 얼굴: 검출된 랜드마크 위치(정면으로 회전 보정) + canonical_face_model 삼각형, UV = 사진 픽셀
#  - 두개골: 얼굴 외곽선(36점)에서 뒤통수 극점까지 경로를 쓸어서 만든다 → 얼굴과 정점을 공유해 이음매가 없다
# 출력: assets/head.json, assets/face_tex.jpg (head 뼈 로컬 좌표, 미터)
#   python3 build_head.py
import json, numpy as np
from collections import defaultdict
from PIL import Image, ImageFilter

A = 'assets/'
r = json.load(open(A + 'mp/portrait_lm.json')); W, H = r['w'], r['h']
P = np.array([[p['x'] * W, p['y'] * H, p['z'] * W] for p in r['lm']])[:468]
F = []
for l in open(A + 'mp/canonical.obj'):
    s = l.split()
    if s and s[0] == 'f': F.append([int(x.split('/')[0]) - 1 for x in s[1:4]])
F = np.array(F)

# --- 모델 좌표: x = 그녀의 왼쪽(+), y 위, z 앞 ---
M = np.stack([P[:, 0], -P[:, 1], -P[:, 2]], 1)
m = np.array(r['mat']).reshape(4, 4).T  # column-major → 행렬
R = m[:3, :3]
M = (M - M.mean(0)) @ R  # R^T 적용 (행벡터라 @R) → 정면 자세로
WIDTH = 0.142
s = WIDTH / (M[454, 0] - M[234, 0]); M *= s
# 깊이: 검출 깊이를 살짝 강조
M[:, 2] *= 1.08
# 배치: 눈 높이 = head 뼈 +0.095, 코끝 z = +0.112
eye = (M[159] + M[386]) / 2
M += np.array([0, 0.095 - eye[1], 0.112 - M[1, 2]])
M[:, 0] -= (M[454, 0] + M[234, 0]) / 2

# --- 텍스처: 얼굴 bbox 정사각 크롭 ---
im = Image.open(A + 'portrait.png').convert('RGB')
x0, y0 = P[:, :2].min(0); x1, y1 = P[:, :2].max(0)
cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; half = max(x1 - x0, y1 - y0) * 0.56
box = (cx - half, cy - half, cx + half, cy + half)
TEX = 1024
tex = im.crop(tuple(int(round(v)) for v in box)).resize((TEX, TEX), Image.LANCZOS)
UV = np.stack([(P[:, 0] - box[0]) / (2 * half), 1 - (P[:, 1] - box[1]) / (2 * half)], 1)

# --- 외곽선 루프 ---
cnt = defaultdict(int)
for f in F:
    for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])): cnt[(a, b)] += 1
bnd = [(a, b) for (a, b) in cnt if (b, a) not in cnt]  # 방향 있는 경계 간선
nxt = dict(bnd); loop = [bnd[0][0]]
while True:
    n = nxt[loop[-1]]
    if n == loop[0]: break
    loop.append(n)
print('oval', len(loop))
# 외곽 UV를 살짝 안쪽으로 (배경/머리카락 번짐 방지)
cuv = UV[loop].mean(0)
for i in loop: UV[i] = cuv + (UV[i] - cuv) * 0.985

# 경계 색: 텍스처를 블러한 뒤 외곽선에서 조금 안쪽 샘플
blur = np.asarray(tex.filter(ImageFilter.GaussianBlur(6))).astype(float) / 255
def samp(uv):
    x = int(np.clip(uv[0], 0, 1) * (TEX - 1)); y = int(np.clip(1 - uv[1], 0, 1) * (TEX - 1)); return blur[y, x]
SKIN = np.array([228, 192, 176]) / 255.0  # 두피/목 쪽 기본 피부색 (sRGB)

# --- 두개골 스윕 ---
C = np.array([0.0, 0.068, 0.0])  # 머리 중심 (head 뼈 기준)
def ell(d):  # 방향 d의 두개골 반지름 (위는 둥글게, 아래는 턱 쪽으로 좁아짐)
    low = max(0.0, -d[1])
    rx = 0.074 * (1 - 0.35 * low ** 1.5); ry = 0.108 if d[1] > 0 else 0.092; rz = (0.094 if d[2] > 0 else 0.1) * (1 - 0.12 * low ** 2)
    return 1 / np.sqrt((d[0] / rx) ** 2 + (d[1] / ry) ** 2 + (d[2] / rz) ** 2)
BACK = np.array([0, 0.05, -1.0]); BACK /= np.linalg.norm(BACK)
def slerp(a, b, t):
    om = np.arccos(np.clip(a @ b, -1, 1));
    return a if om < 1e-6 else (np.sin((1 - t) * om) * a + np.sin(t * om) * b) / np.sin(om)
K = 26
pos = [p for p in M]; col = [[1, 1, 1]] * len(M); uvs = [u for u in UV]
idx = [list(f) for f in F]
nF = len(idx)
rings = []
for li, vi in enumerate(loop):
    p = M[vi]; d0 = (p - C) / np.linalg.norm(p - C); r0 = np.linalg.norm(p - C)
    inner = cuv + (UV[vi] - cuv) * 0.93
    c0 = samp(inner); col[vi] = list(c0)
    ids = [vi]
    for k in range(1, K):
        t = k / (K - 1)
        d = slerp(d0, BACK, t ** 0.9); d /= np.linalg.norm(d)
        b = min(1, t / 0.35); b = b * b * (3 - 2 * b)
        rad = r0 * (1 - b) + ell(d) * b
        pos.append(C + d * rad); uvs.append(inner)
        cb = min(1, t / 0.25); col.append(list(c0 * (1 - cb) + SKIN * cb)); ids.append(len(pos) - 1)
    rings.append(ids)
# 극점을 공유: 마지막 링 정점을 하나로 합친다
pole = rings[0][-1]
for ids in rings: ids[-1] = pole
n = len(loop)
for i in range(n):
    a, b = rings[i], rings[(i + 1) % n]
    for k in range(K - 1):
        # 루프 방향이 얼굴 앞면 기준 반시계 → 바깥(두개골)도 같은 감김으로
        q = [a[k], b[k], b[k + 1], a[k + 1]]
        if k + 1 == K - 1: idx.append([q[0], q[1], q[3]])
        else: idx.append([q[0], q[1], q[2]]); idx.append([q[0], q[2], q[3]])
pos = np.array(pos)
# 감김 확인: 두개골 삼각형 법선이 중심에서 바깥을 향해야 한다
tri = np.array(idx[nF:]); nrm = np.cross(pos[tri[:, 1]] - pos[tri[:, 0]], pos[tri[:, 2]] - pos[tri[:, 0]])
out = ((pos[tri].mean(1) - C) * nrm).sum(1)
if (out < 0).mean() > 0.5:
    print('flip skull winding'); idx = idx[:nF] + [[t[0], t[2], t[1]] for t in idx[nF:]]
tri = np.array(idx[:nF]); nrm = np.cross(pos[tri[:, 1]] - pos[tri[:, 0]], pos[tri[:, 2]] - pos[tri[:, 0]])
print('face front-facing ratio', (nrm[:, 2] > 0).mean())

# 귀 위치: 두개골 옆면
ears = []
for sx in (1, -1):
    d = np.array([sx, -0.02, -0.12]); d /= np.linalg.norm(d); ears.append(list(C + d * ell(d)))
lm = {k: list(map(float, M[i])) for k, i in dict(top=10, chin=152, nose=1, eyeL=386, eyeR=159, browL=282, browR=52, jawL=454, jawR=234, mouth=13, temL=251, temR=21).items()}
tex.save(A + 'face_tex.jpg', quality=95)
json.dump(dict(pos=pos.round(5).ravel().tolist(), uv=np.array(uvs).round(5).ravel().tolist(), col=np.array(col).round(4).ravel().tolist(),
               idx=np.array(idx).ravel().tolist(), faceTris=nF, center=C.tolist(), ears=ears, lm=lm,
               oval=[list(map(float, M[i])) for i in loop]), open(A + 'head.json', 'w'))
print('verts', len(pos), 'tris', len(idx), 'lm', {k: [round(x, 3) for x in v] for k, v in lm.items()})
