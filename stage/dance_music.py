"""댄스 영상용 트랙: 100 BPM, D단조 R&B/트랩 (48초, 80박).
0-16박 인트로(키즈+패드, 필터) / 16-64박 메인(808, 하프타임 스네어, 16분 하이햇+롤, 스냅)
64-72박 브리지(드럼 빠짐) / 72-78박 엔딩 비트 / 78박 블랙아웃 임팩트.
사용법: python3 dance_music.py dance_music.wav
"""
import sys
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, fftconvolve

SR, BPM, BEATS = 44100, 100, 80
B = 60 / BPM; DUR = BEATS * B + 1.0
N = int(SR * DUR); t = np.arange(N) / SR
rng = np.random.default_rng(11)
hz = lambda m: 440 * 2 ** ((m - 69) / 12)
lp = lambda x, f: sosfilt(butter(2, f, 'low', fs=SR, output='sos'), x)
hp = lambda x, f: sosfilt(butter(2, f, 'high', fs=SR, output='sos'), x)
def place(buf, sig, at, g=1.0):
    i = int(at * SR)
    if 0 <= i < len(buf): n = min(len(sig), len(buf) - i); buf[i:i + n] += sig[:n] * g

def kick():
    n = int(0.5 * SR); tt = np.arange(n) / SR
    return np.sin(2 * np.pi * np.cumsum(45 + 120 * np.exp(-tt * 30)) / SR) * np.exp(-tt * 6)
def snare():
    n = int(0.35 * SR); tt = np.arange(n) / SR
    body = np.sin(2 * np.pi * 190 * tt) * np.exp(-tt * 25) * 0.5
    nz = sosfilt(butter(2, [1200, 7000], 'band', fs=SR, output='sos'), rng.standard_normal(n)) * np.exp(-tt * 14)
    return body + nz
def snap():
    n = int(0.12 * SR); tt = np.arange(n) / SR
    return sosfilt(butter(2, [1800, 6000], 'band', fs=SR, output='sos'), rng.standard_normal(n)) * np.exp(-tt * 55)
def hat(open_=False):
    n = int((0.22 if open_ else 0.045) * SR); tt = np.arange(n) / SR
    return hp(rng.standard_normal(n), 8000) * np.exp(-tt * (14 if open_ else 90))
def b808(m, dur, glide_from=None):
    n = int(dur * SR); tt = np.arange(n) / SR
    f = np.full(n, hz(m)) if glide_from is None else hz(m) + (hz(glide_from) - hz(m)) * np.exp(-tt * 18)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR)
    return np.tanh(x * 1.8) * np.minimum(1, tt / 0.005) * np.exp(-tt * 1.2) * np.minimum(1, (dur - tt) / 0.03)
def epiano(notes, dur):  # FM 일렉트릭 피아노
    n = int(dur * SR); tt = np.arange(n) / SR; x = np.zeros(n)
    for m in notes:
        f = hz(m); mod = np.sin(2 * np.pi * f * tt) * 1.2 * np.exp(-tt * 3)
        x += np.sin(2 * np.pi * f * tt + mod) * np.exp(-tt * 1.3)
    return x / len(notes) * np.minimum(1, tt / 0.004)
def pad(notes, dur):
    n = int(dur * SR); tt = np.arange(n) / SR; x = np.zeros(n)
    for m in notes:
        for d in (-0.08, 0.08):
            ph = (tt * hz(m + d) + rng.random()) % 1; x += 2 * ph - 1
    return lp(x / (len(notes) * 2), 1400) * np.minimum(1, tt / 0.6) * np.minimum(1, (dur - tt) / 0.6)

# Dm9 - Bbmaj7 - Gm9 - A7sus→A7 (마디당 하나)
prog = [(38, [53, 57, 60, 64]), (34, [50, 53, 57, 62]), (31, [50, 53, 58, 62]), (33, [52, 55, 57, 61])]
drums, bass, keys, pads, fx = (np.zeros(N) for _ in range(5))
bar = 4 * B
for b in range(BEATS // 4):
    s = b * bar; root, ch = prog[b % 4]
    place(pads, pad(ch, bar + 0.4), s, 1.0)
    if not (16 <= b * 4 < 64) or True:
        for off, notes in ((0, ch), (1.5, ch[1:]), (2.5, ch[:3])):
            place(keys, epiano(notes, 1.4), s + off * B, 0.8 if b * 4 >= 16 else 1.0)
    beat0 = b * 4
    main = 16 <= beat0 < 64 or 72 <= beat0 < 78
    if main:
        # 808 리듬: 1, 2.75(&), 3.5
        place(drums, kick(), s, 1.0); place(drums, kick(), s + 1.75 * B, 0.8); place(drums, kick(), s + 2.5 * B, 0.7)
        place(bass, b808(root - 12 + 12, 1.6 * B), s, 0.9)
        place(bass, b808(root - 12 + 12, 0.7 * B, glide_from=root + 7), s + 1.75 * B, 0.8)
        place(bass, b808(root - 12 + 12 + (3 if b % 2 else 0), 1.4 * B), s + 2.5 * B, 0.8)
        place(drums, snare(), s + 2 * B, 0.9)              # 하프타임 스네어 (3박)
        for q in (1, 3): place(drums, snap(), s + q * B, 0.45)
        for i in range(16):
            roll = (b % 2 == 1) and i >= 12
            if roll:
                for j in range(3): place(drums, hat(), s + (i + j / 3) * B / 4, 0.18)
            else: place(drums, hat(open_=(i == 6)), s + i * B / 4, 0.22 if i % 2 == 0 else 0.13)
    elif 64 <= beat0 < 72:
        for q in (1, 3): place(drums, snap(), s + q * B, 0.5)
        place(bass, b808(root, 3.5 * B), s, 0.5)
# 인트로: 라이저 + 리버스 심벌 → 16박 드롭
n = int(4 * B * SR); tt = np.arange(n) / SR
place(fx, hp(rng.standard_normal(n), 2000) * (tt / tt[-1]) ** 3 * 0.4, 12 * B)
for i, s in enumerate(np.arange(14 * B, 16 * B, B / 4)): place(drums, snare(), s, 0.15 + 0.4 * i / 8)
# 섹션 임팩트 / 크래시
for bt in (16, 32, 48, 64, 72):
    n = int(2.5 * SR); tt = np.arange(n) / SR
    place(fx, hp(rng.standard_normal(n), 4500) * np.exp(-tt * 1.8) * 0.35, bt * B)
    place(fx, np.sin(2 * np.pi * np.cumsum(38 + 50 * np.exp(-tt * 8)) / SR) * np.exp(-tt * 3) * 0.6, bt * B)
n = int(3 * SR); tt = np.arange(n) / SR
place(fx, np.sin(2 * np.pi * np.cumsum(35 + 70 * np.exp(-tt * 5)) / SR) * np.exp(-tt * 1.4) * 1.2, 78 * B)  # 블랙아웃 붐
# 키즈/패드 필터: 인트로에서 열린다
open_ = np.clip(t / (16 * B), 0, 1)
k_f = np.zeros(N)
for i in range(0, N, 4410):
    seg = keys[max(0, i - 3000):i + 4410]; k_f[i:i + 4410] = lp(seg, 500 + 4000 * float(open_[i]) ** 2)[-len(keys[i:i + 4410]):]
keys = k_f
# 사이드체인 (킥 위치에 패드/키즈가 눌린다)
duck = np.ones(N)
for b in range(BEATS // 4):
    if 16 <= b * 4 < 64 or 72 <= b * 4 < 78:
        for off in (0, 1.75, 2.5):
            i0 = int((b * bar + off * B) * SR); n = int(0.35 * SR); env = 1 - 0.55 * np.exp(-np.arange(n) / SR * 9)
            duck[i0:i0 + n] = np.minimum(duck[i0:i0 + n], env[: len(duck[i0:i0 + n])])
pads *= duck; keys *= duck
# 끝: 78박 이후 음악 정지 (붐 꼬리만)
cut = t >= 78 * B; pads[cut] *= np.exp(-(t[cut] - 78 * B) * 6); keys[cut] *= np.exp(-(t[cut] - 78 * B) * 6)
ir_n = int(SR * 2.4); ir = rng.standard_normal(ir_n) * np.exp(-np.arange(ir_n) / SR * 2.3)
wet = fftconvolve(keys * 0.6 + pads * 0.4 + snap() .sum() * 0 + drums * 0.08, ir)[:N]; wet /= np.abs(wet).max() + 1e-9
mix = drums * 0.85 + bass * 0.75 + keys * 0.45 + pads / (np.abs(pads).max() + 1e-9) * 0.25 + fx * 0.6 + wet * 0.22
mix *= np.minimum(1, t / 0.3)
mix = np.tanh(mix / np.abs(mix).max() * 1.7) / np.tanh(1.7) * 0.89
mix = mix[: int(SR * BEATS * B)]
st = np.stack([mix, np.roll(mix, int(SR * 0.009))], 1)
wavfile.write(sys.argv[1] if len(sys.argv) > 1 else 'dance_music.wav', SR, (st * 32767).astype(np.int16))
print('ok', len(mix) / SR)
