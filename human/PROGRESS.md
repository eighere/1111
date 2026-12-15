# v2 (rigged human) — PROGRESS / handoff

## User rules (must follow)
- **NEVER render video** (120-frame sequence / mp4 / animate_render.py --final / run_all.py) until the user explicitly allows it.
- Checks are **still images only** (user approved still renders).
- Every round: a FRESH critic agent; criteria include "mood resembles the photo" and "is she beautiful". Report score / fixed / remaining in Korean.
- Goal now: not a clone of the photo — a beautiful Korean woman with similar vibe. Face features, face detail, body detail first.
- Per-round stills: face front / 3/4 / side close-ups, upper-body medium, full-body front + side, 3 main-camera shots in the subway scene, side-by-side sheet with assets/subject.jpg.

## Pipeline / modules
- body.py: MPFB human + FACE_TARGETS / BODY_TARGETS (beauty shaping, smile via expression units) before rig.
- face_detail.py (NEW, replaces photo projection): MediaPipe landmarks of head render (head_render.py + face_landmarks.py in .venv_mp
  -> build/render_lm.json; REGENERATE after any face-target change) -> makeup masks (lips, blush, nose, eyeshadow, liner, T-zone),
  random-walk-skin SSS + pores, eyeballs (iris/pupil) + cornea cap (IOR 1.376), caruncle, tear line, lashes + brows (hair curves).
  Note: never cache evaluated objects across shape_key_add/remove (segfault) — fixed in Head.ray.
- garments.py: tented iso-cut shells (top/jacket + zipper/rib attribute bands), cloth-sim skirt (bake_cloth), sneakers.
- hair.py, bag.py (saddle bag + flap/buckle, strap hooks, earrings), rig_anim.py, subway_geo.py (+ make_textures.py signage).
- animate_render.py build_subject STILL calls face_project (photo projection) — must be switched to face_detail.build_face_detail.

## Test scripts (scratchpad, not in repo)
- t_face2.py (+ EXTRA=fd_extra.py) -> build/face2.png sheet: ref | front | 3/4 | side | eye close-up.

## State at handoff
- Face round in progress. Last fixes: lashes correct, sclera white, iris shrunk; darkening iris + warmer skin (render was running).
- Latest face2.png (800px): eyes read clearly; iris STILL looks grey through the cornea (needs more saturated/darker
  iris or less cornea reflection/whiteness), rectangular catchlight from the test area light; skin still pale-pink.
- TODO: tune face shape (cheeks around mouth fuller than wanted, nose a bit broad), lip mask bleed / tone a bit too pink,
  thinner sleeves + elbow/armpit wrinkles, body detail (collarbones, knees), wire face_detail into animate_render, regenerate
  landmarks, then full still set + fresh critic round.
- Round-2 in-scene stills exist in build/review/r2 (old face, not yet critiqued).
