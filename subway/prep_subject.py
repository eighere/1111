"""Path B: remove background -> build/subject_cutout.png (cropped at skirt hem).
Run with ./.venv_prep/bin/python (rembg needs numpy>=2.3)."""
import sys, json, os
import numpy as np, cv2
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C

def main():
    os.makedirs(C.BUILD, exist_ok=True)
    img = Image.open(C.SUBJECT_IMG).convert("RGB")
    try:
        from rembg import remove, new_session
        rgba = remove(img, session=new_session("isnet-general-use"), alpha_matting=True,
                      alpha_matting_foreground_threshold=240, alpha_matting_background_threshold=15,
                      alpha_matting_erode_size=8)
        method = "rembg isnet + alpha matting"
    except Exception as e:  # fallback
        print("rembg failed:", e)
        a = np.array(img); mask = np.zeros(a.shape[:2], np.uint8)
        h, w = mask.shape; rect = (int(w*.15), int(h*.05), int(w*.6), int(h*.94))
        bg = np.zeros((1, 65), np.float64); fg = np.zeros((1, 65), np.float64)
        cv2.grabCut(a, mask, rect, bg, fg, 6, cv2.GC_INIT_WITH_RECT)
        alpha = np.where((mask == 1) | (mask == 3), 255, 0).astype(np.uint8)
        rgba = Image.fromarray(np.dstack([a, alpha])); method = "grabcut"
    a = np.array(rgba).astype(np.float32)
    alpha = a[..., 3] / 255.0
    # keep largest component (drop bag strap fragments / wall bits)
    m = (alpha > 0.5).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m)
    big = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
    keep = cv2.dilate((lab == big).astype(np.uint8), np.ones((9, 9), np.uint8))
    alpha *= keep
    # edge defringe: erode 1px, feather, and decontaminate colour near edge
    alpha = cv2.erode(alpha, np.ones((3, 3), np.uint8))
    alpha = cv2.GaussianBlur(alpha, (3, 3), 0)
    rgb = a[..., :3]
    inner = cv2.erode((alpha > 0.95).astype(np.uint8), np.ones((3, 3), np.uint8))
    # pull edge colours from interior (removes white/tile halo)
    fill = cv2.inpaint(rgb.clip(0, 255).astype(np.uint8), (1 - inner).astype(np.uint8), 5, cv2.INPAINT_TELEA).astype(np.float32)
    edge = (alpha < 0.98)[..., None]
    rgb = np.where(edge, fill, rgb)
    # crop: rows down to skirt hem (last row where skirt is wide), find via width profile
    rows = (alpha > 0.5).sum(1)
    h = alpha.shape[0]
    lo = int(h * 0.70)
    # skirt hem = row of max width in lower part, then the sharp width drop after it
    sk = lo + int(np.argmax(rows[lo:]))
    hem = sk
    for y in range(sk, h):
        if rows[y] < rows[sk] * 0.80:
            hem = y; break
    hem = hem - 4
    top = int(np.argmax(rows > 0))
    cols = np.where((alpha[top:hem] > 0.5).any(0))[0]
    x0, x1 = max(cols[0] - 8, 0), min(cols[-1] + 8, alpha.shape[1])
    out = np.dstack([rgb, alpha * 255])[top:hem, x0:x1]
    # remove thigh sliver below the hem: fade alpha over the last 8 rows, then soften photo sharpness (0.6 px)
    fade = np.linspace(1, 0, 8)[:, None]
    out[-8:, :, 3] *= fade
    out[..., :3] = cv2.GaussianBlur(out[..., :3], (0, 0), 0.6)
    # soft fade on bottom 3 rows so the hem edge isn't a hard cut
    Image.fromarray(out.clip(0, 255).astype(np.uint8), "RGBA").save(C.CUTOUT)
    # skin colour sample from thighs (below hem in original)
    thigh = np.array(img)[hem + 40:hem + 120]
    tm = (alpha[hem + 40:hem + 120] > 0.9)
    skin = thigh[tm].mean(0).tolist() if tm.any() else [225, 190, 170]
    # thigh centre x positions at hem+60 relative to crop
    meta = dict(method=method, top=top, hem=hem, x0=int(x0), x1=int(x1), w=int(x1 - x0), h=int(hem - top),
                skin_rgb=skin, orig=[alpha.shape[1], alpha.shape[0]])
    json.dump(meta, open(os.path.join(C.BUILD, "cutout_meta.json"), "w"), indent=1)
    print(meta)

if __name__ == "__main__":
    main()
