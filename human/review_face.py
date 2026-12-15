"""Per-round STILL set (no video): face close-ups (front / 3/4 / side), upper-body medium, full body front + side,
3 main-camera frames, and a side-by-side sheet with the reference photo.  usage: python review_face.py <tag>"""
import os, sys, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector
import config as C
import animate_render as A

F_POSE = 60


def cam_at(scene, name, loc, tgt, lens, fstop=None, focus=None):
    e = bpy.data.objects.new("T_" + name, None); e.location = tgt; scene.collection.objects.link(e)
    cd = bpy.data.cameras.new(name); cd.lens = lens
    if fstop:
        cd.dof.use_dof = True; cd.dof.aperture_fstop = fstop
        fo = bpy.data.objects.new("F_" + name, None); fo.location = focus or tgt; scene.collection.objects.link(fo)
        cd.dof.focus_object = fo
    c = bpy.data.objects.new("C_" + name, cd); c.location = loc; scene.collection.objects.link(c)
    tt = c.constraints.new("TRACK_TO"); tt.target = e; tt.track_axis = "TRACK_NEGATIVE_Z"; tt.up_axis = "UP_Y"
    return c


def quality(scene, res, spp, thr):
    scene.render.resolution_x, scene.render.resolution_y = res
    cy = scene.cycles; cy.samples = spp; cy.adaptive_threshold = thr; cy.use_denoising = True
    try:
        cy.denoiser = "OPENIMAGEDENOISE"; cy.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        cy.denoising_prefilter = "ACCURATE"; cy.denoising_quality = "HIGH"
    except Exception as ex:
        print("denoise opts:", ex)
    scene.render.use_motion_blur = False
    cy.sample_clamp_indirect = 5.0; cy.blur_glossy = 1.0


def main(tag):
    out = os.path.join(C.BUILD, "review", tag); os.makedirs(out, exist_ok=True)
    only = os.environ.get("ONLY")
    scene, cam, look, dev = A.build_scene("final")
    rig = bpy.data.objects["Rig"]
    scene.frame_set(F_POSE)
    hb = rig.pose.bones["head"]
    H = rig.matrix_world @ hb.head
    up = (rig.matrix_world.to_3x3() @ (hb.tail - hb.head)).normalized()
    face = H + up * 0.075 + Vector((0, -0.07, 0))         # roughly between the eyes
    eye = face + Vector((0, -0.02, 0.0))
    by = face.y + 0.07
    shots = [
        ("face_front", (face.x, face.y - 0.75, face.z + 0.02), face - Vector((0, 0, 0.02)), 85, (720, 720), 256, 0.006, 2.8, eye),
        ("face_34", (face.x + 0.50, face.y - 0.55, face.z + 0.03), face - Vector((0, 0, 0.02)), 85, (720, 720), 256, 0.006, 2.8, eye),
        ("face_side", (face.x + 0.75, face.y + 0.02, face.z + 0.02), face - Vector((0, 0, 0.02)), 85, (720, 720), 256, 0.006, 2.8, eye),
        ("upper_body", (0.25, by - 1.5, 1.35), (0, by, 1.25), 50, (720, 900), 128, 0.01, 4.0, eye),
        ("full_front", (0.0, by - 3.6, 1.05), (0, by, 0.86), 45, (600, 900), 96, 0.015, None, None),
        ("full_side", (-1.42, by, 0.95), (0, by, 0.86), 24, (600, 900), 96, 0.015, None, None),
    ]
    for name, loc, tgt, lens, res, spp, thr, fs, foc in shots:
        if only and name not in only.split(","): continue
        c = cam_at(scene, name, Vector(loc), Vector(tgt), lens, fs, foc)
        scene.camera = c; quality(scene, res, spp, thr); scene.frame_set(F_POSE)
        scene.render.filepath = os.path.join(out, name + ".png"); t = time.time()
        bpy.ops.render.render(write_still=True); print("shot", name, f"{time.time() - t:.0f}s", flush=True)
    scene.camera = cam
    for f in (1, 60, 120):
        name = f"main_f{f:03d}"
        if only and name not in only.split(","): continue
        quality(scene, (960, 540), 96, 0.015); scene.frame_set(f)
        scene.render.filepath = os.path.join(out, name + ".png"); bpy.ops.render.render(write_still=True); print("shot", name, flush=True)
    sheets(out)


def sheets(out):
    from PIL import Image, ImageDraw
    def ld(n, h):
        p = os.path.join(out, n + ".png")
        if not os.path.exists(p): return None
        im = Image.open(p).convert("RGB"); return im.resize((int(im.width * h / im.height), h))
    ref = Image.open(C.SUBJECT_IMG).convert("RGB")
    ref = ref.resize((int(ref.width * 720 / ref.height), 720))
    row = [("reference", ref)] + [(n, ld(n, 720)) for n in ("face_front", "face_34", "upper_body", "full_front")]
    row = [(n, im) for n, im in row if im is not None]
    W = sum(im.width for _, im in row); S = Image.new("RGB", (W, 720)); x = 0
    for n, im in row:
        S.paste(im, (x, 0)); ImageDraw.Draw(S).text((x + 6, 4), n, fill=(255, 255, 0)); x += im.width
    S.save(os.path.join(out, "compare.png"))
    names = ["face_front", "face_34", "face_side", "upper_body", "full_front", "full_side", "main_f001", "main_f060", "main_f120"]
    ims = [(n, ld(n, 400)) for n in names]; ims = [(n, im) for n, im in ims if im is not None]
    W = sum(im.width for _, im in ims[:5]); W2 = sum(im.width for _, im in ims[5:])
    S = Image.new("RGB", (max(W, W2), 800)); x = 0
    for i, (n, im) in enumerate(ims):
        if i == 5: x = 0
        y = 0 if i < 5 else 400
        S.paste(im, (x, y)); ImageDraw.Draw(S).text((x + 6, y + 4), n, fill=(255, 255, 0)); x += im.width
    S.save(os.path.join(out, "sheet.png"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "f1")
