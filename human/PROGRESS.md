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
- animate_render.py build_subject uses face_detail.build_face_detail (photo projection removed).

## Test scripts (scratchpad, not in repo)
- t_face2.py (+ EXTRA=fd_extra.py) -> build/face2.png sheet: ref | front | 3/4 | side | eye close-up.

## Round log
### f1 (critic: realism 2, beauty 2, mood 3)
Top defects: hair curtain over the face; buckled knock-kneed crouch walk; waxy skin; small lidless eyes; long face;
slack open mouth; orange flat hair; tube torso; balloon sleeves; skirt/top detail; bag/hand; denoiser smear.
### f2 fixes
- hair.py: face exclusion zone (per-height face half-width from the body surface) during growth + after waves;
  front strands steered to the temples; 22 clumped see-through bang clumps ending above the brows; scalp tinted
  hair-brown under the part (m_scalp); colour melanin .76->.58, redness .14; stronger waves.
- rig_anim.py: ROOT CAUSE of the crouch: ANKLE_Z was 6 cm above the fitted rig's ankle -> feet floated and knees bent.
  Now _fit_ankle() measures the rest ankle; hinge IK (twist bones locked, knee/elbow single axis); FOOT_X .05 (model walk);
  PELVIS_Z0 -0.010. Env overrides: KNEE_POLE_ANG, KNEE_POLE_X, FOOT_X, PELVIS_Z0, NO_HINGE.
- body.py FACE_TARGETS: shorter forehead/midface/philtrum, eye scale .8 + trans-in .45 + slit .25 (almond, less sclera),
  lip compression .25 (closed), fuller upper lip; FACE_OVR=<json> env to test target overrides.
- face_detail.py: lower-lip mask clipped at the geometric border (_lower_lip_clip), crisp vermilion edge, gradient lip,
  larger iris (+13%), lashes rooted on the lid margin (outward ray walk) and clumped, stronger pores; skin warmer + sheen.
- garments.py: fitted sleeves (offset .0055 on arms), procedural elbow/wrist/armpit folds (_sleeve_wrinkles) [after f2 start].
- review_face.py: full_side camera inside the car (x=-1.42, 24 mm).
