"""One-shot build: cutout -> QA render + sheet -> final render -> audio + mux -> stream QA."""
import os, subprocess, sys
ROOT = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(ROOT, ".venv", "bin", "python")          # bpy / numpy<2 / scipy
PY_PREP = os.path.join(ROOT, ".venv_prep", "bin", "python")  # rembg / opencv


def run(*cmd):
    print(">>", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=ROOT)


if __name__ == "__main__":
    skip_render = "--skip-render" in sys.argv
    run(PY_PREP, "prep_subject.py")
    run(PY, "animate_render.py", "--qa")
    run(PY, "qa_sheet.py")
    if not skip_render:
        run(PY, "animate_render.py", "--final")
    run(PY, "audio_mix.py")
    run(PY, "qa_check.py")
