"""One-shot build (v2 rigged human): face landmarks -> QA render + sheet -> final render -> audio + mux -> stream QA.
Venvs: .venv (bpy 5.0.1, numpy<2, scipy, opencv) and .venv_mp (mediapipe). MPFB2 is fetched by fetch_mpfb.sh."""
import os, subprocess, sys
ROOT = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(ROOT, ".venv", "bin", "python")
PY_MP = os.path.join(ROOT, ".venv_mp", "bin", "python")
B = lambda n: os.path.join(ROOT, "build", n)


def run(*cmd):
    print(">>", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=ROOT)


if __name__ == "__main__":
    skip_render = "--skip-render" in sys.argv
    os.makedirs(B(""), exist_ok=True)
    if not os.path.isdir(os.path.join(ROOT, "vendor", "mpfb")):
        run("bash", "fetch_mpfb.sh")
    if not os.path.exists(B("render_lm.json")):
        run(PY, "head_render.py")
        run(PY_MP, "face_landmarks.py", B("head_front.png"), B("render_lm.json"))
    if not os.path.exists(B("photo_lm.json")):
        run(PY_MP, "face_landmarks.py", os.path.join("assets", "subject.jpg"), B("photo_lm.json"))
    run(PY, "make_textures.py")
    run(PY, "animate_render.py", "--qa")
    run(PY, "qa_sheet.py")
    if not skip_render:
        run(PY, "animate_render.py", "--final")
    run(PY, "audio_mix.py")
    run(PY, "qa_check.py")
