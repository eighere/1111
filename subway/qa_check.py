"""Stream/audio QA: durations within 5.0±0.1 s, no silence (< -90 dB), no clipping (> 0 dB), decodes cleanly."""
import json, re, subprocess, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,duration,width,height,r_frame_rate,nb_frames",
                          "-of", "json", path], capture_output=True, text=True, check=True).stdout
    return json.loads(out)["streams"]


def main(path=C.OUTPUT):
    ok = True
    st = probe(path)
    for s in st:
        d = float(s["duration"])
        good = abs(d - C.DURATION) <= 0.1
        ok &= good
        print(f"{s['codec_type']:5s} {s['codec_name']:5s} dur={d:.3f}s {'OK' if good else 'FAIL'}", {k: s.get(k) for k in ('width', 'height', 'r_frame_rate', 'nb_frames')})
    vd = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", "volumedetect", "-vn", "-f", "null", "-"], capture_output=True, text=True).stderr
    mean = float(re.search(r"mean_volume: (-?[\d.]+)", vd).group(1)); mx = float(re.search(r"max_volume: (-?[\d.]+)", vd).group(1))
    aok = mean > -90 and mx <= 0.0
    ok &= aok
    print(f"audio mean={mean} dB max={mx} dB {'OK' if aok else 'FAIL'}")
    dec = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "null", "-"], capture_output=True, text=True).stderr.strip()
    ok &= dec == ""
    print("decode:", "clean" if dec == "" else dec[:300])
    print("STREAM_QA", "PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main(*sys.argv[1:]) else 1)
