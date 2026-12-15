"""Builds the full scene, animates subject + legs (IK, planted feet) + tracking camera, renders.
usage: python animate_render.py [--qa | --final] [--frames a-b]"""
import argparse, json, math, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import bmesh
from mathutils import Vector, Quaternion, Euler
import config as C
import materials_lighting as ML
import subway_geo as G

FWD = Vector((0, -1, 0))  # walking direction
T_STEP = 1.0 / C.STEP_FREQ
CYCLE = 2 * T_STEP
STANCE = 0.62
L1, L2 = C.THIGH_L, C.SHIN_L
TOE = Vector((0, -0.17, -0.068))   # toe tip relative to ankle (foot local, unpitched)
CARD_OFFSET = -0.10               # photo card sits in front of the leg plane


def t_of(f):
    return (f - C.FRAME_START) / C.FPS


def smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def body_y(t):
    return C.START_Y - C.WALK_SPEED * t


def body_offset(t):
    """vertical bounce (high at mid-stance) and lateral sway (towards stance leg)."""
    ph = 2 * math.pi * t / T_STEP
    z = 0.014 * math.cos(ph - 2 * math.pi * (STANCE / 2 * CYCLE) / T_STEP * 0)  # crude: peak each step
    z = 0.013 * math.cos(2 * math.pi * (t / T_STEP - 0.30))
    x = 0.016 * math.sin(2 * math.pi * (t / CYCLE - 0.30 / 2))
    return x, z


def foot_state(t, side):
    """returns ankle world pos, pitch (rad, + = heel up) for leg side in {-1,+1}."""
    off = 0.0 if side < 0 else 0.5
    u = t / CYCLE - off + 10.0
    k = math.floor(u)
    ph = u - k
    fx = side * 0.095

    def plant_y(kk):
        tk = (kk + off - 10.0) * CYCLE  # heel-strike time of cycle kk
        return body_y(tk + STANCE * CYCLE * 0.5)

    if ph < STANCE:
        py = plant_y(k)
        # heel rise in late stance (toe pivots on floor)
        hr = smooth((ph - 0.40) / (STANCE - 0.40)) * math.radians(38)
        # heel-strike toe-down in first 12% stance
        hs = -(1 - smooth(ph / 0.10)) * math.radians(12)
        pitch = hr + hs
        flat = Vector((fx, py, C.ANKLE_Z))
        if pitch > 0:
            toe_w = flat + TOE
            rot = Euler((pitch, 0, 0)).to_matrix()
            ankle = toe_w - rot @ TOE
        elif pitch < 0:
            heel = Vector((0, 0.06, -0.068))
            heel_w = flat + heel
            ankle = heel_w - Euler((pitch, 0, 0)).to_matrix() @ heel
        else:
            ankle = flat
        return ankle, pitch
    # swing
    s = (ph - STANCE) / (1 - STANCE)
    p0 = Vector((fx, plant_y(k), C.ANKLE_Z))
    p1 = Vector((fx, plant_y(k + 1), C.ANKLE_Z))
    e = smooth(s)
    pos = p0.lerp(p1, e)
    pos.z += 0.10 * math.sin(math.pi * min(1, s * 1.1)) + 0.05 * (1 - s) * (s < 0.4)
    pitch = math.radians(38) * (1 - smooth(s / 0.45)) - math.radians(12) * smooth((s - 0.6) / 0.4)
    return pos, pitch


def two_bone(hip, ankle):
    d = ankle - hip
    D = d.length
    Lmax = (L1 + L2) * 0.997
    dn = d.normalized()
    if D > Lmax:
        ankle = hip + dn * Lmax
        D = Lmax
    cosa = (L1 * L1 + D * D - L2 * L2) / (2 * L1 * D)
    a = math.acos(max(-1, min(1, cosa)))
    f = FWD - FWD.dot(dn) * dn
    f.normalize()
    knee = hip + L1 * (math.cos(a) * dn + math.sin(a) * f)
    return knee, ankle


def taper(name, r0, r1, length, mat, col, seg=24, bulge=0.0):
    """leg segment along local -Z from origin, smooth tapered with optional muscle bulge."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rings = 12
    prev = None
    verts_rings = []
    for i in range(rings + 1):
        v = i / rings
        r = r0 + (r1 - r0) * v + bulge * math.sin(math.pi * min(1, v * 1.3))
        ring = [bm.verts.new((r * math.cos(2 * math.pi * j / seg), r * 0.92 * math.sin(2 * math.pi * j / seg), -length * v)) for j in range(seg)]
        verts_rings.append(ring)
    for i in range(rings):
        for j in range(seg):
            bm.faces.new((verts_rings[i][j], verts_rings[i][(j + 1) % seg], verts_rings[i + 1][(j + 1) % seg], verts_rings[i + 1][j]))
    bm.faces.new(verts_rings[0][::-1]); bm.faces.new(verts_rings[-1])
    bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    o = bpy.data.objects.new(name, me); me.materials.append(mat)
    col.objects.link(o)
    o.rotation_mode = "QUATERNION"
    return o


def shoe(name, M, col):
    """white low sneaker: bevelled upper + flush sole, sizes exact (no subsurf shrink)."""
    def mk(nm, size, off, mat, bev, taper_toe=True):
        me = bpy.data.meshes.new(nm)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
        bmesh.ops.translate(bm, vec=Vector(off), verts=bm.verts)
        if taper_toe:
            for v in bm.verts:
                if v.co.y < off[1] - size[1] * 0.3:
                    v.co.x *= 0.85
                    if v.co.z > off[2]: v.co.z -= size[2] * 0.4
                if v.co.y > off[1] + size[1] * 0.3 and v.co.z > off[2]:
                    v.co.z += 0.015  # heel counter higher
        bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(nm, me); me.materials.append(mat)
        b = o.modifiers.new("Bev", "BEVEL"); b.width = bev; b.segments = 4; b.limit_method = "NONE"
        for p in me.polygons: p.use_smooth = True
        col.objects.link(o)
        return o
    up = mk(name, (0.086, 0.235, 0.075), (0, -0.05, -0.022), M["shoe"], 0.03)
    so = mk(name + "_Sole", (0.092, 0.245, 0.022), (0, -0.05, -0.068 + 0.011), M["sole"], 0.008, taper_toe=False)
    so.parent = up
    # sock cuff hides shin/shoe junction
    cuff = bpy.data.objects.new(name + "_Cuff", bpy.data.meshes.new(name + "_CuffM"))
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=0.038, radius2=0.034, depth=0.05)
    bmesh.ops.translate(bm, vec=Vector((0, 0.005, 0.02)), verts=bm.verts)
    bm.to_mesh(cuff.data); bm.free()
    for p in cuff.data.polygons: p.use_smooth = True
    cuff.data.materials.append(M["shoe"]); col.objects.link(cuff); cuff.parent = up
    up.rotation_mode = "XYZ"
    return up


def sphere(name, r, mat, col):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=r)
    bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    o = bpy.data.objects.new(name, me); me.materials.append(mat); col.objects.link(o)
    return o


def hem_clip_material(skin):
    """skin copy that becomes fully transparent above the (animated) skirt hem height,
    so the swinging 3-D thigh never shows through/in front of the photo skirt."""
    m = skin.copy(); m.name = "SkinThighHemClip"
    nt = m.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    bsdf = nt.nodes["Principled BSDF"]
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    attr = nt.nodes.new("ShaderNodeAttribute"); attr.attribute_type = "OBJECT"; attr.attribute_name = "hem"
    cmp = nt.nodes.new("ShaderNodeMath"); cmp.operation = "GREATER_THAN"
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], cmp.inputs[0])
    nt.links.new(attr.outputs["Fac"], cmp.inputs[1])
    nt.links.new(cmp.outputs[0], mix.inputs[0])
    nt.links.new(bsdf.outputs[0], mix.inputs[1])
    nt.links.new(tr.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return m


LEG_R = (0.080, 0.068, 0.054, 0.047, 0.049, 0.053, 0.038, 0.031)   # hip, mid-thigh, above-knee, knee, below-knee, calf, low-shin, ankle


def leg_curve(name, mat, col):
    """one continuous leg: bezier through hip-midthigh-knee-calf-ankle, round bevel, radius taper."""
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"
    cu.bevel_mode = "ROUND"; cu.bevel_depth = 1.0; cu.bevel_resolution = 6
    cu.resolution_u = 14; cu.use_fill_caps = True
    sp = cu.splines.new("NURBS"); sp.points.add(len(LEG_R) - 1)
    sp.order_u = 3; sp.use_endpoint_u = True; sp.resolution_u = 10
    for bp, r in zip(sp.points, LEG_R):
        bp.radius = r
    cu.materials.append(mat)
    o = bpy.data.objects.new(name, cu); col.objects.link(o)
    return o


def build_subject(M, scene):
    col = bpy.data.collections.new("Subject"); scene.collection.children.link(col)
    meta = json.load(open(os.path.join(C.BUILD, "cutout_meta.json")))
    hgt = C.HEIGHT - C.HEM_Z
    wid = hgt * meta["w"] / meta["h"]
    me = bpy.data.meshes.new("CardMesh")
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in ((-wid / 2, 0, 0), (wid / 2, 0, 0), (wid / 2, 0, hgt), (-wid / 2, 0, hgt))]
    bm.faces.new(vs)
    uv = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for l in f.loops:
            co = l.vert.co
            l[uv].uv = (co.x / wid + 0.5, co.z / hgt)
    bm.to_mesh(me); bm.free()
    card = bpy.data.objects.new("SubjectCard", me); col.objects.link(card)
    mat = bpy.data.materials.new("SubjectCutout"); mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tex = nt.nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.load(C.CUTOUT); img.alpha_mode = "STRAIGHT"; tex.image = img
    tex.interpolation = "Cubic"
    emi = nt.nodes.new("ShaderNodeEmission"); emi.inputs["Strength"].default_value = C_CARD_EMIT
    dif = nt.nodes.new("ShaderNodeBsdfDiffuse")
    add = nt.nodes.new("ShaderNodeAddShader")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    lp = nt.nodes.new("ShaderNodeLightPath")
    # camera sees photo (emission) + a little scene light; shadows/reflections see albedo
    gain = nt.nodes.new("ShaderNodeMix"); gain.data_type = "RGBA"; gain.blend_type = "MULTIPLY"
    gain.inputs["Factor"].default_value = 1.0
    gain.inputs[7].default_value = (C_CARD_TINT[0], C_CARD_TINT[1], C_CARD_TINT[2], 1)
    nt.links.new(tex.outputs["Color"], gain.inputs[6])
    nt.links.new(gain.outputs[2], emi.inputs["Color"])
    nt.links.new(tex.outputs["Color"], dif.inputs["Color"])
    sc = nt.nodes.new("ShaderNodeMixShader"); sc.inputs[0].default_value = C_CARD_DIFFUSE
    nt.links.new(emi.outputs[0], sc.inputs[1]); nt.links.new(dif.outputs[0], sc.inputs[2])
    nt.links.new(tex.outputs["Alpha"], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(sc.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    me.materials.append(mat)
    card.visible_shadow = True

    # legs
    legs = {}
    thigh_mat = hem_clip_material(M["skin"])
    for side in (-1, 1):
        leg = leg_curve(f"Leg_{side}", thigh_mat, col)
        ft = shoe(f"Shoe_{side}", M, col)
        legs[side] = (leg, ft)
    return card, legs, meta, wid, hgt


C_CARD_EMIT = 1.0
C_CARD_DIFFUSE = 0.18
C_CARD_TINT = (1.0, 1.0, 1.0)


def animate_subject(card, legs, meta, wid):
    # hip centre in card space (from photo thigh positions): slightly left of crop centre
    hip_dx = -0.035
    for f in range(C.FRAME_START - 2, C.FRAME_END + 3):
        t = t_of(f)
        bx, bz = body_offset(t)
        by = body_y(t)
        card.location = (bx - hip_dx, by + CARD_OFFSET, C.HEM_Z + bz)
        card.rotation_euler = (0, 0, math.radians(1.2) * math.sin(2 * math.pi * t / CYCLE))
        card.keyframe_insert("location", frame=f); card.keyframe_insert("rotation_euler", frame=f)
        for side in (-1, 1):
            leg, ft = legs[side]
            hip = Vector((bx + side * C.HIP_HALF, by, C.HIP_Z + bz))
            ankle, pitch = foot_state(t, side)
            knee, ankle = two_bone(hip, ankle)
            back = (knee - hip).cross(Vector((1, 0, 0))).normalized()
            if back.y < 0: back = -back
            calf = knee.lerp(ankle, 0.33) + back * 0.008
            ank = ankle + Vector((0, 0.004, 0.01))
            pts = (hip, hip.lerp(knee, 0.5), hip.lerp(knee, 0.88), knee, knee.lerp(ank, 0.12), calf,
                   knee.lerp(ank, 0.72), ank)
            for bp, p in zip(leg.data.splines[0].points, pts):
                bp.co = (p.x, p.y, p.z, 1.0)
                bp.keyframe_insert("co", frame=f)
            leg["hem"] = C.HEM_Z + bz + 0.004
            leg.keyframe_insert('["hem"]', frame=f)
            ft.location = ankle
            ft.rotation_euler = (pitch, 0, side * math.radians(-6))
            ft.keyframe_insert("location", frame=f); ft.keyframe_insert("rotation_euler", frame=f)


def build_camera(scene, card):
    look = bpy.data.objects.new("LookAt", None); scene.collection.objects.link(look)
    cd = bpy.data.cameras.new("Cam"); cd.lens = C.CAM_LENS
    cd.dof.use_dof = True; cd.dof.focus_object = look; cd.dof.aperture_fstop = C.FSTOP
    cam = bpy.data.objects.new("Camera", cd); scene.collection.objects.link(cam)
    tt = cam.constraints.new("TRACK_TO"); tt.target = look
    tt.track_axis = "TRACK_NEGATIVE_Z"; tt.up_axis = "UP_Y"
    for f in range(C.FRAME_START, C.FRAME_END + 1):
        t = t_of(f); u = t / C.DURATION
        by = body_y(t)
        dist = C.CAM_DIST_START + (C.CAM_DIST_END - C.CAM_DIST_START) * smooth(u)
        # gentle steadicam float (low-frequency only)
        cam.location = (0.04 * math.sin(2 * math.pi * 0.23 * t + 0.4), by - dist,
                        C.CAM_Z + 0.008 * math.sin(2 * math.pi * 0.9 * t))
        cam.keyframe_insert("location", frame=f)
        look.location = (0.0, by - 0.05, 0.86 + 0.04 * smooth(u))
        look.keyframe_insert("location", frame=f)
    scene.camera = cam
    return cam, look


def setup_render(scene, quality):
    scene.render.engine = "CYCLES"
    cy = scene.cycles
    prefs = bpy.context.preferences.addons["cycles"].preferences
    device = "CPU"
    for backend in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            if any(d.type != "CPU" for d in prefs.devices):
                for d in prefs.devices: d.use = True
                device = "GPU"; break
        except Exception:
            continue
    cy.device = device
    res, spp = (C.RES_QA, C.SAMPLES_QA) if quality == "qa" else ((1920, 1080), 128) if device == "GPU" else (C.RES_FINAL, C.SAMPLES_FINAL)
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    cy.samples = spp
    cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.03
    cy.use_denoising = True
    try: cy.denoiser = "OPENIMAGEDENOISE"
    except Exception: pass
    cy.max_bounces = 4; cy.diffuse_bounces = 2; cy.glossy_bounces = 2
    cy.transmission_bounces = 2; cy.transparent_max_bounces = 8
    cy.caustics_reflective = False; cy.caustics_refractive = False
    cy.blur_glossy = 1.0
    scene.render.use_persistent_data = False  # True caused black shoes after ~115 frames (state bug)
    scene.render.fps = C.FPS
    scene.frame_start, scene.frame_end = C.FRAME_START, C.FRAME_END
    vs = scene.view_settings
    vs.view_transform = "AgX"
    for look in ("AgX - Medium High Contrast", "Medium High Contrast"):
        try: vs.look = look; break
        except Exception: pass
    vs.exposure = -0.2
    scene.render.image_settings.file_format = "PNG"
    scene.render.motion_blur_shutter = 0.3
    scene.render.use_motion_blur = quality != "qa"
    print("RENDER", device, res, spp)
    return device, res


def build_scene(quality="final"):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    M = ML.build_materials()
    G.build_car(M, scene)
    ML.build_lighting(scene)
    card, legs, meta, wid, hgt = build_subject(M, scene)
    animate_subject(card, legs, meta, wid)
    cam, look = build_camera(scene, card)
    dev = setup_render(scene, quality)
    return scene, cam, look, dev


def render_frames(scene, frames, outdir, prefix="f"):
    os.makedirs(outdir, exist_ok=True)
    for f in frames:
        scene.frame_set(f)
        scene.render.filepath = os.path.join(outdir, f"{prefix}{f:04d}.png")
        t = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"frame {f} {time.time() - t:.1f}s", flush=True)


def qa_views(scene, cam, outdir):
    """extra QA cameras: side, overhead, foot closeup."""
    views = {
        "side": ((-1.05, 2.5, 1.0), (0, 2.5, 0.8), 28, 60),
        "overhead": ((0.3, 1.2, 2.02), (0, 2.6, 0.0), 18, 45),
        "feet": ((0.25, 1.2, 0.22), (0, 2.6, 0.08), 45, 60),
    }
    for name, (loc, tgt, lens, f) in views.items():
        e = bpy.data.objects.new("T_" + name, None); e.location = tgt; scene.collection.objects.link(e)
        cd = bpy.data.cameras.new(name); cd.lens = lens
        c = bpy.data.objects.new("C_" + name, cd); c.location = loc; scene.collection.objects.link(c)
        tt = c.constraints.new("TRACK_TO"); tt.target = e; tt.track_axis = "TRACK_NEGATIVE_Z"; tt.up_axis = "UP_Y"
        scene.camera = c
        scene.frame_set(f)
        scene.render.filepath = os.path.join(outdir, f"qa_{name}.png")
        bpy.ops.render.render(write_still=True)
    scene.camera = cam


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--qa", action="store_true")
    ap.add_argument("--final", action="store_true")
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
