"""Render a multi-angle review set into build/review/<tag>/ (+ contact sheet).
usage: python review_shots.py <tag>"""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector
import config as C
import animate_render as A

# (name, frame, cam offset from subject (dx, dy, z), look offset (dx, dy, z), lens)
SHOTS = [
    ("main_f001", 1, None, None, None),
    ("main_f060", 60, None, None, None),
    ("main_f120", 120, None, None, None),
    ("three_quarter", 50, (1.0, -2.4, 1.35), (0, 0, 0.95), 40),
    ("oblique_40", 70, (-1.0, -1.25, 1.15), (0, 0, 0.85), 30),
    ("low_feet", 80, (0.3, -1.3, 0.18), (0, 0, 0.12), 40),
    ("medium_close", 90, (0.0, -1.5, 1.45), (0, 0, 1.30), 50),
    ("wide_establish", 30, (0.6, -6.0, 1.7), (0, 0, 1.0), 24),
]


def main(tag):
    out = os.path.join(C.BUILD, "review", tag); os.makedirs(out, exist_ok=True)
    scene, cam, look, dev = A.build_scene("final")
    scene.render.resolution_x, scene.render.resolution_y = 960, 540
    scene.cycles.samples = int(os.environ.get("SPP", "24"))
    for name, f, co, lo, lens in SHOTS:
        t = A.t_of(f); by = A.body_y(t)
        if co is None:
            scene.camera = cam
        else:
            e = bpy.data.objects.new("T_" + name, None); scene.collection.objects.link(e)
            e.location = (lo[0], by + lo[1], lo[2])
            cd = bpy.data.cameras.new(name); cd.lens = lens
            cd.dof.use_dof = True; cd.dof.focus_object = e; cd.dof.aperture_fstop = 4.0
            c = bpy.data.objects.new("C_" + name, cd); scene.collection.objects.link(c)
            c.location = (co[0], by + co[1], co[2])
            tt = c.constraints.new("TRACK_TO"); tt.target = e; tt.track_axis = "TRACK_NEGATIVE_Z"; tt.up_axis = "UP_Y"
            scene.camera = c
        scene.frame_set(f)
        scene.render.filepath = os.path.join(out, f"{name}.png")
        bpy.ops.render.render(write_still=True)
        print("shot", name, flush=True)
    # motion strip: main camera, consecutive 3-frame steps (shows bounce/sway/skirt/handle motion)
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = 480, 270
    scene.cycles.samples = 12
    strip = []
    for f in range(40, 64, 3):
        scene.frame_set(f)
        fp = os.path.join(out, f"strip_{f:03d}.png"); scene.render.filepath = fp
        bpy.ops.render.render(write_still=True); strip.append(fp)
    from PIL import Image, ImageDraw
    st = Image.new("RGB", (480 * 4, 270 * 2))
    for i, fp in enumerate(strip):
        st.paste(Image.open(fp).convert("RGB"), ((i % 4) * 480, (i // 4) * 270))
        ImageDraw.Draw(st).text(((i % 4) * 480 + 5, (i // 4) * 270 + 4), os.path.basename(fp), fill=(255, 255, 0))
    st.save(os.path.join(out, "motion_strip.png"))
    ims = [(n, Image.open(os.path.join(out, n + ".png")).convert("RGB")) for n, *_ in SHOTS]
    w, h = 480, 270
    sheet = Image.new("RGB", (w * 4, h * 2))
    for i, (n, im) in enumerate(ims):
        sheet.paste(im.resize((w, h)), ((i % 4) * w, (i // 4) * h))
        ImageDraw.Draw(sheet).text(((i % 4) * w + 5, (i // 4) * h + 4), n, fill=(255, 255, 0))
    sheet.save(os.path.join(out, "sheet.png"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "r1")
