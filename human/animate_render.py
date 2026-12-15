"""v2: rigged MPFB human (photo face, modelled clothes, strand hair, bag) walking down the subway car aisle
toward a backward-tracking camera.  usage: python animate_render.py --qa | --final [--frames a-b]"""
import os, sys, math, json, time, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector
import config as C
import materials_lighting as ML
import subway_geo as G
from rig_anim import t_of, body_y


def smooth(x):
    x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)


def build_subject(scene):
    from mpfb_boot import HumanService  # noqa: boots MPFB
    import body as B, garments as GA, rig_anim as RA, hair as HR, face_project as FP, bag as BG
    from PIL import Image
    b, rig, _ = B.build_body(scene); bpy.context.view_layer.update()
    rl = json.load(open(os.path.join(C.BUILD, "render_lm.json")))["pts"]
    pl = json.load(open(os.path.join(C.BUILD, "photo_lm.json")))["pts"]
    FP.project_face(scene, b, rig, rl, pl, Image.open(C.SUBJECT_IMG).size, json.load(open(os.path.join(C.BUILD, "head_cam.json"))))
    FP.add_photo_to_material(b.data.materials[0], C.SUBJECT_IMG)
    FP.add_photo_to_material(bpy.data.materials["Eye"], C.SUBJECT_IMG)
    g = GA.build_garments(b, rig)
    BG.build_bag(scene, b, rig, g["jacket"])
    BG.build_earrings(scene, b, rig)
    ctr, arm = RA.setup(scene, rig); RA.animate(scene, rig, ctr)
    scene.frame_set(C.FRAME_START)
    HR.build_hair(scene, b, rig, [g["jacket"], g["top"]])
    GA.bake_cloth(scene)
    scene.frame_set(C.FRAME_START)
    return b, rig


def build_camera(scene, rig):
    look = bpy.data.objects.new("LookAt", None); scene.collection.objects.link(look)
    focus = bpy.data.objects.new("Focus", None); scene.collection.objects.link(focus)
    cd = bpy.data.cameras.new("Cam"); cd.lens = C.CAM_LENS
    cd.dof.use_dof = True; cd.dof.focus_object = focus; cd.dof.aperture_fstop = C.FSTOP
    cam = bpy.data.objects.new("Camera", cd); scene.collection.objects.link(cam)
    tt = cam.constraints.new("TRACK_TO"); tt.target = look
    tt.track_axis = "TRACK_NEGATIVE_Z"; tt.up_axis = "UP_Y"
    for f in range(C.FRAME_START - 2, C.FRAME_END + 3):
        t = t_of(f); u = t / C.DURATION
        by = body_y(t)
        dist = C.CAM_DIST_START + (C.CAM_DIST_END - C.CAM_DIST_START) * smooth(u)
        sh = (0.003 * math.sin(2 * math.pi * 2.7 * t + 1.3) + 0.002 * math.sin(2 * math.pi * 3.9 * t),
              0.002 * math.sin(2 * math.pi * 3.3 * t + 0.2),
              0.003 * math.sin(2 * math.pi * 2.2 * t + 2.1) + 0.0015 * math.sin(2 * math.pi * 7.1 * t)
              + 0.0012 * math.sin(2 * math.pi * 9.3 * t + 0.7))
        cam.location = (0.04 * math.sin(2 * math.pi * 0.23 * t + 0.4) + sh[0], by - dist + sh[1],
                        C.CAM_Z + 0.008 * math.sin(2 * math.pi * 0.9 * t) + sh[2])
        cam.keyframe_insert("location", frame=f)
        look.location = (0.0, by - 0.05, C.LOOK_Z + 0.04 * smooth(u)); look.keyframe_insert("location", frame=f)
        focus.location = (0.0, by - 0.08, 1.35); focus.keyframe_insert("location", frame=f)
    scene.camera = cam
    return cam, look


def setup_render(scene, quality):
    scene.render.engine = "CYCLES"
    cy = scene.cycles; cy.device = "CPU"
    res, spp = (C.RES_QA, C.SAMPLES_QA) if quality == "qa" else (C.RES_FINAL, C.SAMPLES_FINAL)
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    cy.samples = spp
    cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.03
    cy.use_denoising = True
    try: cy.denoiser = "OPENIMAGEDENOISE"
    except Exception: pass
    cy.max_bounces = 6; cy.diffuse_bounces = 2; cy.glossy_bounces = 2
    cy.transmission_bounces = 4; cy.transparent_max_bounces = 16
    cy.caustics_reflective = False; cy.caustics_refractive = False
    cy.blur_glossy = 1.0
    scene.render.use_persistent_data = False
    scene.render.fps = C.FPS
    scene.frame_start, scene.frame_end = C.FRAME_START, C.FRAME_END
    vs = scene.view_settings; vs.view_transform = "AgX"
    for lk in ("AgX - Medium High Contrast", "Medium High Contrast"):
        try: vs.look = lk; break
        except Exception: pass
    vs.exposure = -0.2
    scene.render.image_settings.file_format = "PNG"
    scene.render.motion_blur_shutter = 0.4
    scene.render.use_motion_blur = quality != "qa"
    print("RENDER CPU", res, spp)
    return "CPU", res


def build_scene(quality="final"):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    M = ML.build_materials()
    G.build_car(M, scene)
    ML.build_lighting(scene)
    b, rig = build_subject(scene)
    cam, look = build_camera(scene, rig)
    dev = setup_render(scene, quality)
    return scene, cam, look, dev


def render_frames(scene, frames, outdir, prefix="f"):
    os.makedirs(outdir, exist_ok=True)
    for f in frames:
        fp = os.path.join(outdir, f"{prefix}{f:04d}.png")
        if os.environ.get("RESUME") and os.path.exists(fp):
            continue
        scene.frame_set(f)
        scene.render.filepath = fp
        t = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"frame {f} {time.time() - t:.1f}s", flush=True)


def qa_views(scene, cam, outdir):
    views = {"side": ((-1.6, 0.0, 1.0), (0, 0.0, 0.85), 28, 60),
             "overhead": ((0.3, -1.4, 2.02), (0, 0.0, 0.0), 18, 45),
             "feet": ((0.25, -1.4, 0.22), (0, 0.0, 0.08), 45, 60)}
    for name, (loc, tgt, lens, f) in views.items():
        by = body_y(t_of(f))
        e = bpy.data.objects.new("T_" + name, None); e.location = (tgt[0], by + tgt[1], tgt[2]); scene.collection.objects.link(e)
        cd = bpy.data.cameras.new(name); cd.lens = lens
        c = bpy.data.objects.new("C_" + name, cd); c.location = (loc[0], by + loc[1], loc[2]); scene.collection.objects.link(c)
        tt = c.constraints.new("TRACK_TO"); tt.target = e; tt.track_axis = "TRACK_NEGATIVE_Z"; tt.up_axis = "UP_Y"
        scene.camera = c; scene.frame_set(f)
        scene.render.filepath = os.path.join(outdir, f"qa_{name}.png")
        bpy.ops.render.render(write_still=True)
    scene.camera = cam


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--qa", action="store_true"); ap.add_argument("--final", action="store_true")
    ap.add_argument("--frames", default=None)
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
    q = "qa" if a.qa else "final"
    scene, cam, look, dev = build_scene(q)
    if a.frames:
        lo, hi = map(int, a.frames.split("-")); frames = range(lo, hi + 1)
    else:
        frames = [1, 30, 60, 90, 120] if q == "qa" else range(C.FRAME_START, C.FRAME_END + 1)
    outdir = os.path.join(C.BUILD, "qa") if q == "qa" else C.FRAMES_DIR
    render_frames(scene, frames, outdir)
    if q == "qa":
        qa_views(scene, cam, outdir)
    json.dump({"device": dev[0], "res": dev[1], "engine": "CYCLES"}, open(os.path.join(C.BUILD, f"render_info_{q}.json"), "w"))
