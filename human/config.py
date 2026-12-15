"""Single source of truth. 1 unit = 1 m."""
import os
ROOT = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(ROOT, "assets")
BUILD = os.path.join(ROOT, "build")
SUBJECT_IMG = os.path.join(ASSETS, "subject.jpg")
CUTOUT = os.path.join(BUILD, "subject_cutout.png")
FRAMES_DIR = os.path.join(BUILD, "frames")
SFX_WAV = os.path.join(BUILD, "subway_sfx.wav")
OUTPUT = os.path.join(ROOT, "output_final.mp4")

FPS = 24
FRAME_START, FRAME_END = 1, 120
DURATION = (FRAME_END - FRAME_START + 1) / FPS  # 5.0 s

# Car interior (Seoul metro-ish: ~3.1 m wide, ~2.1 m ceiling)
CAR_LEN = 19.5
CAR_HALF_W = 1.55
CEIL_H = 2.10
FLOOR_Z = 0.0

# Subject
HEIGHT = 1.65
HEM_Z = 0.66            # skirt hem height (photo crop line)
HIP_Z = 0.86
HIP_HALF = 0.085
THIGH_L = 0.42
SHIN_L = 0.40
ANKLE_Z = 0.075
WALK_SPEED = 0.95       # m/s
STEP_FREQ = 1.85        # steps/s
START_Y = 5.0           # walks toward -Y
END_Y = START_Y - WALK_SPEED * DURATION

# Camera
CAM_LENS = 35
CAM_DIST_START = 3.9
CAM_DIST_END = 3.3
CAM_Z = 1.30
LOOK_Z = 0.92
FSTOP = 2.8

# Light (fluorescent ~ 4300K, photo is neutral-cool)
LIGHT_K = 4800

RES_FINAL = (1280, 720)
SAMPLES_FINAL = 16
RES_QA = (480, 270)
SAMPLES_QA = 16
