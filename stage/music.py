"""코드로 만든 120 BPM 무대 트랙 (46초). 영상의 섹션(8초 단위)과 박자가 맞는다.
0-8 인트로(패드+라이저) / 8-40 메인 비트 / 40-46 아웃트로, 45초 블랙아웃 임팩트.
사용법: python3 music.py music.wav
"""
import sys
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, fftconvolve

SR, DUR, BPM = 44100, 46.0, 120
BEAT = 60 / BPM
N = int(SR * DUR)
t = np.arange(N) / SR
rng = np.random.default_rng(3)
hz = lambda m: 440 * 2 ** ((m - 69) / 12)

def lp(x, f, order=2): return sosfilt(butter(order, f, 'low', fs=SR, output='sos'), x)
def hp(x, f, order=2): return sosfilt(butter(order, f, 'high', fs=SR, output='sos'), x)
def place(buf, sig, at, gain=1.0):
    i = int(at * SR)
    if i >= len(buf): return
    n = min(len(sig), len(buf) - i); buf[i:i + n] += sig[:n] * gain
def saw(f, n, ph=0.0):
    x = (np.arange(n) / SR * f + ph) % 1.0; return 2 * x - 1

# 소리 재료
def kick_s():
    n = int(0.45 * SR); tt = np.arange(n) / SR
    f = 50 + 110 * np.exp(-tt * 28); ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.exp(-tt * 7) + 0.3 * np.exp(-tt * 200) * rng.standard_normal(n) * 0.3
def clap_s():
    n = int(0.3 * SR); tt = np.arange(n) / SR; nz = rng.standard_normal(n)
    env = sum(np.exp(-np.maximum(tt - d, 0) * 60) * (tt >= d) for d in (0, 0.01, 0.022)) + np.exp(-tt * 14) * 0.6
    return sosfilt(butter(2, [900, 4000], 'band', fs=SR, output='sos'), nz) * env * 0.8
def hat_s(open_=False):
    n = int((0.25 if open_ else 0.05) * SR); tt = np.arange(n) / SR
    return hp(rng.standard_normal(n), 7000) * np.exp(-tt * (12 if open_ else 80))
def stab_s(notes, length=0.22):
    n = int(length * SR); tt = np.arange(n) / SR; x = np.zeros(n)
    for m in notes:
        for d in (-0.15, -0.07, 0, 0.07, 0.15): x += saw(hz(m + d), n, rng.random())
    return lp(x / (len(notes) * 5), 3200) * np.minimum(1, tt / 0.004) * np.exp(-tt * 9)
def pluck_s(m, length=0.25):
    n = int(length * SR); tt = np.arange(n) / SR
    return lp(saw(hz(m), n) * 0.6 + np.sign(np.sin(2 * np.pi * hz(m + 12) * tt)) * 0.25, 2600) * np.exp(-tt * 10)

prog = [(45, [57, 60, 64]), (41, [53, 57, 60]), (48, [55, 60, 64]), (43, [55, 59, 62])]  # Am F C G
bar = 4 * BEAT
drums, bass, synth, pad, fx = (np.zeros(N) for _ in range(5))

# 패드 (전 구간, 인트로에서는 필터가 서서히 열림)
for b in range(int(DUR / bar) + 1):
    root, ch = prog[b % 4]; s = b * bar; n = int((bar + 0.3) * SR); tt = np.arange(n) / SR
    x = sum(saw(hz(m + d), n, rng.random()) for m in ch + [ch[0] + 12] for d in (-0.1, 0.1))
    env = np.minimum(1, tt / 0.3) * np.minimum(1, (n / SR - tt) / 0.3)
    place(pad, x * env / 8, s)
cut = np.where(t < 8, 300 + 2500 * (t / 8) ** 2, 2800)
pad_f = np.zeros(N)
for i in range(0, N, 4410):  # 블록 단위 가변 필터
    pad_f[i:i + 4410] = lp(pad[max(0, i - 2000):i + 4410], float(cut[i]))[-len(pad[i:i + 4410]):]
pad = pad_f

# 인트로 라이저 + 스네어 롤
n = int(3 * SR); tt = np.arange(n) / SR
place(fx, hp(rng.standard_normal(n), 1500) * (tt / 3) ** 2 * 0.35, 5.0)
for i, s in enumerate(np.concatenate([np.arange(6, 7, BEAT / 2), np.arange(7, 7.5, BEAT / 4), np.arange(7.5, 8, BEAT / 8)])):
    place(drums, clap_s(), s, 0.25 + 0.5 * (s - 6) / 2)

# 메인 비트 8-40
for k in range(int((40 - 8) / BEAT)):
    s = 8 + k * BEAT; beat_in_bar = k % 4; b = int((s - 0) / bar); root, ch = prog[b % 4]
    place(drums, kick_s(), s, 1.0)
    if beat_in_bar in (1, 3): place(drums, clap_s(), s, 0.8)
    place(drums, hat_s(open_=s >= 32), s + BEAT / 2, 0.35 if s >= 32 else 0.25)
    for q in (0.25, 0.75): place(drums, hat_s(), s + BEAT * q, 0.1)
    for e in (0, 0.5):  # 베이스 8분 음표 (킥 뒤로 살짝 눌림)
        nb = int(BEAT / 2 * SR); tb = np.arange(nb) / SR
        bx = lp(saw(hz(root - 12 + (12 if e and k % 2 else 0)), nb), 700) * np.minimum(1, tb / 0.01) * np.exp(-tb * 3)
        place(bass, bx, s + e * BEAT, 0.55)
    if s >= 8: place(synth, stab_s(ch), s + BEAT / 2, 0.5 if (s < 16 or s >= 24) else 0.35)
    if s >= 24:  # 아르페지오
        arp = [ch[0] + 12, ch[1] + 12, ch[2] + 12, ch[1] + 24]
        for q in range(4): place(synth, pluck_s(arp[(k * 4 + q) % 4]), s + q * BEAT / 4, 0.18)
# 섹션 경계 크래시
for s in (8, 16, 24, 32, 40):
    n = int(2.5 * SR); tt = np.arange(n) / SR
    place(fx, hp(rng.standard_normal(n), 5000) * np.exp(-tt * 1.6) * 0.3, s)
# 아웃트로: 40초 임팩트, 45초 블랙아웃 붐
for s, g in ((40, 1.0), (45, 1.2)):
    n = int(2.5 * SR); tt = np.arange(n) / SR
    place(fx, np.sin(2 * np.pi * np.cumsum(40 + 60 * np.exp(-tt * 6)) / SR) * np.exp(-tt * 2) * g, s)

# 사이드체인 (킥에 맞춰 패드/신스가 숨 쉰다)
ph = ((t - 8) / BEAT) % 1
duck = np.where((t >= 8) & (t < 40), 1 - 0.65 * np.exp(-ph * 7), 1.0)
pad *= duck * np.where(t >= 40, np.exp(-(t - 40) * 0.35), 1.0)
synth *= duck

# 리버브 버스
ir_n = int(SR * 2.2); ir = rng.standard_normal(ir_n) * np.exp(-np.arange(ir_n) / SR * 2.6)
wet_in = pad * 0.5 + synth * 0.6 + fx * 0.3
wet = fftconvolve(wet_in, ir)[:N]; wet /= np.abs(wet).max() + 1e-9

mix = (drums * 0.8 + bass * 0.7 + synth * 0.6 + pad / (np.abs(pad).max() + 1e-9) * 0.35 + fx * 0.6 + wet * 0.25)
mix *= np.minimum(1, t / 0.5)
mix[t >= 45.9] *= np.linspace(1, 0, (t >= 45.9).sum())
mix = np.tanh(mix / np.abs(mix).max() * 1.6) / np.tanh(1.6) * 0.89  # 소프트 리미터
st = np.stack([mix, np.roll(mix, int(SR * 0.008))], 1)
wavfile.write(sys.argv[1] if len(sys.argv) > 1 else 'music.wav', SR, (st * 32767).astype(np.int16))
print('ok')
