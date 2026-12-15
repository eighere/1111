"""코드로 작곡한 앰비언트 배경음 (80초). 장면 전환 시각에 '휘익' 소리를 넣는다.
사용법: python3 music.py music.wav
"""
import sys
import numpy as np
from scipy.io import wavfile
from scipy.signal import fftconvolve, butter, sosfilt

SR, DUR = 44100, 80.0
t = np.arange(int(SR * DUR)) / SR
rng = np.random.default_rng(7)

def note(f):  # MIDI -> Hz
    return 440.0 * 2 ** ((f - 69) / 12)

# 코드 진행 (각 9.75초): Cmaj9 - Am9 - Fmaj7#11 - Gsus4  x2
chords = [[48, 55, 64, 67, 71, 74], [45, 52, 60, 64, 67, 71], [41, 48, 57, 64, 67, 71], [43, 50, 60, 62, 67, 74]] * 2
seg = DUR / len(chords)
pad = np.zeros_like(t)
for i, ch in enumerate(chords):
    s, e = i * seg - 1.5, (i + 1) * seg + 2.5
    m = (t >= s) & (t < e)
    tt = t[m] - s
    env = np.minimum(1, tt / 2.5) * np.minimum(1, (e - s - tt) / 3.0)
    for n in ch:
        for det in (-0.12, 0.0, 0.11):
            f = note(n + det)
            ph = rng.uniform(0, 2 * np.pi)
            pad[m] += env * (np.sin(2 * np.pi * f * tt + ph) + 0.25 * np.sin(4 * np.pi * f * tt + ph)) / (1 + (n > 60))
pad *= 0.5 + 0.5 * np.sin(2 * np.pi * 0.07 * t) ** 2  # 느린 숨결

# 저음 드론
drone = 0.6 * np.sin(2 * np.pi * note(36) * t) + 0.3 * np.sin(2 * np.pi * note(43) * t)

# 장면 전환 휘익 (필터링된 노이즈 스윕)
whoosh = np.zeros_like(t)
for c in [7, 14, 19, 24, 33, 39, 45, 53, 62, 66.5, 71]:
    s = c - 0.6; n = int(SR * 2.2); i0 = int(SR * s)
    noise = rng.standard_normal(n)
    sos = butter(2, [300, 2500], btype='band', fs=SR, output='sos')
    w = sosfilt(sos, noise)
    x = np.linspace(0, 1, n)
    w *= np.sin(np.pi * x) ** 2 * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * x))
    whoosh[i0:i0 + n] += w[: len(whoosh) - i0]

# 반짝이는 고음 아르페지오 (드문드문)
bell = np.zeros_like(t)
for k in range(60):
    st = rng.uniform(3, DUR - 4); f = note(rng.choice([76, 79, 83, 84, 86, 88, 91]))
    i0 = int(st * SR); n = int(3.5 * SR); tt = np.arange(n) / SR
    b = np.sin(2 * np.pi * f * tt) * np.exp(-tt * 1.6) * 0.18
    bell[i0:i0 + n] += b[: len(bell) - i0]

mix = pad / np.abs(pad).max() * 0.45 + drone * 0.12 + whoosh / np.abs(whoosh).max() * 0.22 + bell * 0.5
# 리버브: 지수 감쇠 노이즈 임펄스 응답
ir_n = int(SR * 3.5); ir = rng.standard_normal(ir_n) * np.exp(-np.arange(ir_n) / SR * 1.8)
wet = fftconvolve(mix, ir)[: len(mix)]
out = mix * 0.6 + wet / np.abs(wet).max() * 0.5
fade = np.minimum(1, t / 1.5) * np.minimum(1, (DUR - t) / 3.0)
out *= fade
out = out / np.abs(out).max() * 0.85
stereo = np.stack([out, np.roll(out, int(SR * 0.012))], axis=1)
wavfile.write(sys.argv[1] if len(sys.argv) > 1 else 'music.wav', SR, (stereo * 32767).astype(np.int16))
print('ok')
