"""Synthesise subway ambience (rumble, rail clacks, footsteps) -> build/subway_sfx.wav, then mux final mp4."""
import os, subprocess, sys
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C

SR = 48000


def bp(x, lo, hi, order=4):
    sos = butter(order, [lo, hi], btype="band", fs=SR, output="sos")
    return sosfilt(sos, x)


def lp(x, hi, order=4):
    return sosfilt(butter(order, hi, btype="low", fs=SR, output="sos"), x)


def synth():
    rng = np.random.default_rng(7)
    n = int(SR * C.DURATION)
    t = np.arange(n) / SR
    # 1) low rumble: filtered brown noise + motor hum harmonics with slow wobble
    brown = np.cumsum(rng.standard_normal(n)); brown -= lp(brown, 5); brown /= np.abs(brown).max() + 1e-9
    rumble = lp(brown, 180) * 0.9
    hum = sum(a * np.sin(2 * np.pi * f * t + 0.6 * np.sin(2 * np.pi * 0.3 * t)) for f, a in ((42, .35), (84, .18), (126, .08), (510, .015)))
    wind = bp(rng.standard_normal(n), 300, 2500) * 0.06 * (1 + 0.3 * np.sin(2 * np.pi * 0.17 * t))
    # 2) rail joint clacks: double-hit (bogie pair) every ~0.9 s
    clacks = np.zeros(n)
    for t0 in np.arange(0.35, C.DURATION, 0.92):
        for dt in (0.0, 0.11):
            i = int((t0 + dt) * SR)
            L = int(0.09 * SR)
            if i + L >= n: continue
            env = np.exp(-np.arange(L) / (0.018 * SR))
            burst = bp(rng.standard_normal(L), 120, 1800) * env + 0.6 * np.sin(2 * np.pi * 95 * np.arange(L) / SR) * env
            clacks[i:i + L] += burst * 0.55
    # 3) soft footsteps (sneaker on vinyl) at heel-strike times of the animation
    steps = np.zeros(n)
    T = 1 / C.STEP_FREQ
    for k in range(20):
        ts = k * T
        if ts >= C.DURATION - 0.05: break
        i = int(ts * SR); L = int(0.12 * SR)
        if i + L >= n: continue
        env = np.exp(-np.arange(L) / (0.022 * SR))
        thud = lp(rng.standard_normal(L), 400) * env * 0.8 + bp(rng.standard_normal(L), 1500, 5000) * env * 0.12
        steps[i:i + L] += thud * (0.32 + 0.04 * (k % 2))
    mix = rumble * 0.55 + hum * 0.5 + wind + clacks * 0.6 + steps
    # stereo: slight decorrelation, steps centred
    left = mix + 0.03 * bp(rng.standard_normal(n), 200, 1200)
    right = mix + 0.03 * bp(rng.standard_normal(n), 200, 1200)
    st = np.stack([left, right], 1)
    fade = int(0.08 * SR)
    st[:fade] *= np.linspace(0, 1, fade)[:, None]; st[-fade:] *= np.linspace(1, 0, fade)[:, None]
    st *= 10 ** (-1.5 / 20) / np.abs(st).max()   # peak -1.5 dBFS, no clipping
    wavfile.write(C.SFX_WAV, SR, (st * 32767).astype(np.int16))
    print("wrote", C.SFX_WAV, st.shape[0] / SR, "s")


def mux():
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(C.FPS), "-start_number", str(C.FRAME_START),
           "-i", os.path.join(C.FRAMES_DIR, "f%04d.png"), "-i", C.SFX_WAV,
           "-vf", "lenscorrection=k1=-0.02:k2=0,vignette=angle=0.35,noise=alls=4:allf=t+u", "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           "-c:a", "aac", "-b:a", "192k", "-t", f"{C.DURATION:.3f}", C.OUTPUT]
    subprocess.run(cmd, check=True)
    print("wrote", C.OUTPUT)


if __name__ == "__main__":
    if "--mux-only" not in sys.argv:
        synth()
    if "--synth-only" not in sys.argv:
        mux()
