"""Detect 478 MediaPipe face landmarks on an image -> json (pixel coords). Run with .venv_mp."""
import json, sys
import mediapipe as mp
from mediapipe.tasks.python import vision, BaseOptions


def detect(path, model="assets/face_landmarker.task"):
    lm = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=model), num_faces=1))
    img = mp.Image.create_from_file(path)
    res = lm.detect(img)
    if not res.face_landmarks:
        return None
    w, h = img.width, img.height
    return [[p.x * w, p.y * h, p.z * w] for p in res.face_landmarks[0]]


if __name__ == "__main__":
    pts = detect(sys.argv[1])
    json.dump({"size": None, "pts": pts}, open(sys.argv[2], "w"))
    print("landmarks:", None if pts is None else len(pts))
