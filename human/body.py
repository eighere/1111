"""Rigged female body from MPFB2 (MakeHuman base mesh + 'default' skeleton), skin and eye shaders."""
import math, os
import bpy
import bmesh
from mathutils import Vector
from mpfb_boot import HumanService, TargetService
import config as C

HELPERS = {
    "eye_l": "helper-l-eye", "eye_r": "helper-r-eye",
    "lash_l1": "helper-l-eyelashes-1", "lash_l2": "helper-l-eyelashes-2",
    "lash_r1": "helper-r-eyelashes-1", "lash_r2": "helper-r-eyelashes-2",
    "teeth_u": "helper-upper-teeth", "teeth_l": "helper-lower-teeth", "tongue": "helper-tongue",
}


def srgb(r, g, b):
    f = lambda c: (c / 255) / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4
    return (f(r), f(g), f(b), 1.0)


def skin_material():
    m = bpy.data.materials.new("Skin"); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = srgb(232, 196, 176)
    b.inputs["Roughness"].default_value = 0.42
    b.inputs["Subsurface Weight"].default_value = 0.35
    b.inputs["Subsurface Radius"].default_value = (1.0, 0.38, 0.22)
    b.inputs["Subsurface Scale"].default_value = 0.006
    b.inputs["Specular IOR Level"].default_value = 0.45
    # pore-scale bump + mottling
    tc = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = 1400; n1.inputs["Detail"].default_value = 6
    n2 = nt.nodes.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 18; n2.inputs["Detail"].default_value = 4
    for n in (n1, n2): nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.12; bp.inputs["Distance"].default_value = 0.0004
    nt.links.new(n1.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = srgb(204, 148, 122); ramp.color_ramp.elements[1].color = srgb(232, 184, 158)
    n3 = nt.nodes.new("ShaderNodeTexNoise"); n3.inputs["Scale"].default_value = 140; n3.inputs["Detail"].default_value = 3
    nt.links.new(tc.outputs["Object"], n3.inputs["Vector"])
    mixf = nt.nodes.new("ShaderNodeMix"); mixf.data_type = "FLOAT"; mixf.inputs["Factor"].default_value = 0.35
    nt.links.new(n2.outputs["Fac"], mixf.inputs["A"]); nt.links.new(n3.outputs["Fac"], mixf.inputs["B"])
    nt.links.new(mixf.outputs["Result"], ramp.inputs["Fac"])
    b.inputs["Sheen Weight"].default_value = 0.12; b.inputs["Sheen Roughness"].default_value = 0.45
    b.inputs["Sheen Tint"].default_value = (1.0, 0.92, 0.88, 1)
    m["base_color_socket"] = "ramp"
    # blotchy redness (capillaries / uneven tone): broad noise pushed toward a rosy tint
    n4 = nt.nodes.new("ShaderNodeTexNoise"); n4.inputs["Scale"].default_value = 45; n4.inputs["Detail"].default_value = 5
    nt.links.new(tc.outputs["Object"], n4.inputs["Vector"])
    r4 = nt.nodes.new("ShaderNodeMapRange"); r4.inputs["From Min"].default_value = 0.45; r4.inputs["From Max"].default_value = 0.75
    r4.inputs["To Max"].default_value = 0.22
    nt.links.new(n4.outputs["Fac"], r4.inputs["Value"])
    mr4 = nt.nodes.new("ShaderNodeMix"); mr4.data_type = "RGBA"; mr4.blend_type = "MULTIPLY"
    nt.links.new(r4.outputs["Result"], mr4.inputs["Factor"]); nt.links.new(ramp.outputs["Color"], mr4.inputs[6])
    mr4.inputs[7].default_value = srgb(238, 176, 168)
    nt.links.new(mr4.outputs[2], b.inputs["Base Color"])
    rr = nt.nodes.new("ShaderNodeMapRange"); rr.inputs["To Min"].default_value = 0.36; rr.inputs["To Max"].default_value = 0.52
    nt.links.new(n2.outputs["Fac"], rr.inputs["Value"]); nt.links.new(rr.outputs["Result"], b.inputs["Roughness"])
    return m


def eye_material():
    m = bpy.data.materials.new("Eye"); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = "iris_d"
    ramp = nt.nodes.new("ShaderNodeValToRGB"); cr = ramp.color_ramp
    cr.interpolation = "EASE"
    cr.elements[0].position = 0.0; cr.elements[0].color = srgb(8, 6, 5)
    cr.elements[1].position = 1.0; cr.elements[1].color = srgb(236, 232, 228)
    for pos, col in ((0.085, srgb(10, 7, 5)), (0.11, srgb(70, 42, 26)), (0.20, srgb(52, 30, 18)), (0.235, srgb(25, 15, 10)), (0.27, srgb(226, 220, 214))):
        e = cr.elements.new(pos); e.color = col
    nt.links.new(at.outputs["Fac"], ramp.inputs["Fac"]); nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.3
    b.inputs["Coat Weight"].default_value = 1.0; b.inputs["Coat Roughness"].default_value = 0.02
    b.inputs["Subsurface Weight"].default_value = 0.1
    return m


def simple_material(name, color, rough=0.5, **kw):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = color; b.inputs["Roughness"].default_value = rough
    for k, v in kw.items():
        b.inputs[k].default_value = v
    return m


def _vg_verts(obj, group):
    gi = obj.vertex_groups[group].index
    return [v.index for v in obj.data.vertices if any(g.group == gi and g.weight > 0.5 for g in v.groups)]


TDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor", "mpfb", "data", "targets")

# face: soft oval V-line, slim cheekbones, large soft eyes with aegyo-sal, small straight nose, full lips, gentle smile
FACE_TARGETS = {
    "head/head-oval": 0.35, "head/head-scale-horiz-decr": 0.12, "head/head-fat-decr": 0.25, "head/head-round": 0.0,
    "head/head-scale-vert-decr": 0.12,
    "chin/chin-width-decr": 0.75, "head/head-invertedtriangular": 0.25, "mouth/mouth-scale-depth-decr": 0.3, "chin/chin-triangle": 0.35, "chin/chin-prominent-incr": 0.35,
    "chin/chin-bones-decr": 0.35, "chin/chin-height-decr": 0.45,
    "cheek/l-cheek-bones-decr": 0.35, "cheek/r-cheek-bones-decr": 0.35, "cheek/l-cheek-inner-incr": 0.0,
    "cheek/r-cheek-inner-incr": 0.0,
    "eyes/l-eye-scale-incr": 1.0, "eyes/r-eye-scale-incr": 1.0, "eyes/l-eye-height2-incr": 0.15,
    "eyes/r-eye-height2-incr": 0.15, "eyes/l-eye-corner2-up": 0.15, "eyes/r-eye-corner2-up": 0.15,
    "eyes/l-eye-bag-height-incr": 0.55, "eyes/r-eye-bag-height-incr": 0.55, "eyes/l-eye-bag-incr": 0.25,
    "eyes/r-eye-bag-incr": 0.25, "eyes/l-eye-eyefold-up": 0.3, "eyes/r-eye-eyefold-up": 0.3,
    "eyes/l-eye-epicanthus-out": 0.2, "eyes/r-eye-epicanthus-out": 0.2, "eyes/l-eye-trans-in": 0.45,
    "eyes/r-eye-trans-in": 0.45,
    "nose/nose-scale-horiz-decr": 0.5, "nose/nose-flaring-decr": 0.45, "nose/nose-nostrils-width-decr": 0.35,
    "nose/nose-point-width-decr": 0.6, "nose/nose-hump-decr": 0.3, "nose/nose-point-up": 0.2,
    "nose/nose-scale-vert-decr": 0.25, "nose/nose-width1-decr": 0.2, "nose/nose-trans-up": 0.12,
    "mouth/mouth-upperlip-volume-incr": 0.45, "mouth/mouth-lowerlip-volume-incr": 0.12,
    "mouth/mouth-cupidsbow-incr": 0.45, "mouth/mouth-scale-horiz-decr": 0.05, "mouth/mouth-angles-up": 0.45,
    "mouth/mouth-trans-up": 0.35, "mouth/mouth-upperlip-height-incr": 0.25,
    "expression/units/asian/mouth-corner-puller": 0.32, "expression/units/asian/mouth-compression": 0.25,
    "expression/units/asian/eye-left-slit": 0.25, "expression/units/asian/eye-right-slit": 0.25,
    "forehead/forehead-scale-vert-decr": 0.25,
}
# body: slim, small waist, natural hip line, slender arms, long straight legs, slim long neck
BODY_TARGETS = {
    "torso/measure-waist-circ-decr": 0.55, "torso/measure-hips-circ-incr": 0.12, "hip/hip-waist-up": 0.15,
    "torso/measure-shoulder-dist-decr": 0.15,
    "arms/l-upperarm-fat-decr": 0.6, "arms/r-upperarm-fat-decr": 0.6, "arms/l-lowerarm-fat-decr": 0.4, "arms/r-lowerarm-fat-decr": 0.4,
    "arms/l-upperarm-scale-horiz-decr": 0.15, "arms/r-upperarm-scale-horiz-decr": 0.15,
    "legs/upperlegs-height-incr": 0.25, "legs/lowerlegs-height-incr": 0.25,
    "legs/l-upperleg-fat-decr": 0.25, "legs/r-upperleg-fat-decr": 0.25, "legs/l-lowerleg-fat-decr": 0.3, "legs/r-lowerleg-fat-decr": 0.3,
    "legs/measure-knee-circ-decr": 0.3, "legs/measure-calf-circ-decr": 0.15,
    "neck/neck-scale-horiz-decr": 0.15, "neck/measure-neck-height-incr": 0.2,
}


def apply_targets(body, table):
    ovr = os.environ.get("FACE_OVR")
    if ovr and table is FACE_TARGETS:
        import json
        table = dict(table); table.update(json.load(open(ovr)))
        table = {k: v for k, v in table.items() if v}
    for rel, w in table.items():
        if not w:
            continue
        p = os.path.join(TDIR, rel + ".target.gz")
        if not os.path.exists(p):
            print("missing target", rel); continue
        TargetService.load_target(body, p, weight=w, name="x_" + rel.replace("/", "_"))


def _anatomy_detail(body, rig):
    """Bony landmarks the base mesh lacks, as one extra shape key (rig space, metres before height scaling):
    clavicle ridges with supra/infraclavicular hollows, suprasternal notch, linea alba, patella, malleoli."""
    import numpy as np
    me = body.data
    mix = body.shape_key_add(name="__mix", from_mix=True)
    co = np.array([p.co[:] for p in mix.data]); body.shape_key_remove(mix)
    tmp = bpy.data.meshes.new("tmpn"); tmp.from_pydata([tuple(c) for c in co], [], [list(p.vertices) for p in me.polygons]); tmp.update()
    nr = np.array([v.normal[:] for v in tmp.vertices]); bpy.data.meshes.remove(tmp)
    isb = np.zeros(len(co), bool); gi = body.vertex_groups["body"].index
    for v in me.vertices:
        if any(g.group == gi for g in v.groups): isb[v.index] = True
    bn = rig.data.bones
    g = lambda d, s: np.exp(-(d / s) ** 2)
    disp = np.zeros(len(co))
    front = isb & (nr[:, 1] < -0.25)
    for sfx in ("L", "R"):
        a = np.array(bn["clavicle." + sfx].head_local[:]); b = np.array(bn["clavicle." + sfx].tail_local[:])
        b = a + (b - a) * 1.35                                    # bone stops short of the acromion
        ab = b - a; t = np.clip(((co - a)[:, [0, 2]] @ ab[[0, 2]]) / (ab[[0, 2]] @ ab[[0, 2]]), 0, 1)
        q = a + t[:, None] * ab; dz = co[:, 2] - (q[:, 2] + 0.004); dxz = np.hypot(co[:, 0] - q[:, 0], dz)
        span = np.clip(t / 0.12, 0, 1) * np.clip((1 - t) / 0.15, 0, 1)
        d = 0.0024 * g(dxz, 0.0065) - 0.0018 * g(dz - 0.017, 0.008) - 0.0009 * g(dz + 0.022, 0.011)
        disp += np.where(front & (np.abs(co[:, 1] - a[1]) < 0.12), d * span, 0)
        # patella + hollows beside it, malleoli
        kj = np.array(bn["lowerleg01." + sfx].head_local[:])
        near = isb & (np.linalg.norm(co - kj, axis=1) < 0.08) & (nr[:, 1] < -0.5)
        if near.any():
            pc = co[near][np.argmin(co[near][:, 1])] + np.array([0, 0, 0.008])
            r = np.linalg.norm(co - pc, axis=1)
            disp += np.where(isb, 0.0028 * g(r, 0.017) - 0.0012 * g(r - 0.034, 0.008) * (np.abs(co[:, 0] - pc[0]) > 0.012), 0)
        aj = np.array(bn["lowerleg02." + sfx].tail_local[:])
        band = isb & (np.abs(co[:, 2] - (aj[2] + 0.055)) < 0.02) & (np.linalg.norm((co - aj)[:, :2], axis=1) < 0.07)
        if band.sum() > 4:
            for k in (np.argmax(co[band][:, 0]), np.argmin(co[band][:, 0])):
                mp = co[band][k]
                disp += np.where(isb, 0.0022 * g(np.linalg.norm(co - mp, axis=1), 0.009), 0)
    # soften the nipples (no points through the crop top)
    # find the nipple as the sharpest local bump (Laplacian height) on each breast, then Taubin-smooth around it
    E = np.array([e.vertices[:] for e in me.edges])
    nb = [[] for _ in range(len(co))]
    for a_, b_ in E: nb[a_].append(b_); nb[b_].append(a_)
    def lap(P, idx):
        return np.array([P[nb[i]].mean(0) - P[i] for i in idx])
    for sfx in ("L", "R"):
        bt = np.array(bn["breast." + sfx].tail_local[:])
        near = np.where(isb & (np.linalg.norm(co - bt, axis=1) < 0.10) & (nr[:, 1] < -0.2))[0]
        if not len(near):
            continue
        hgt = -(lap(co, near) * nr[near]).sum(1)
        tip = co[near[np.argmax(hgt)]]
        reg = np.where(isb & (np.linalg.norm(co - tip, axis=1) < 0.035))[0]
        P = co.copy()
        for it in range(4):
            P[reg] = P[reg] + 0.5 * lap(P, reg)
        wgt = g(np.linalg.norm(co[reg] - tip, axis=1), 0.016)
        dn = ((P[reg] - co[reg]) * nr[reg]).sum(1) * np.clip(wgt * 2.0, 0, 1) * 0.85
        disp[reg] += np.where(isb[reg], dn, 0)
        print("nipple %s: bump %.4f  smoothed %d verts, max |dn| %.4f" % (sfx, hgt.max(), len(reg), np.abs(dn).max()))
    # suprasternal notch + linea alba
    ca = np.array(bn["clavicle.L"].head_local[:])
    sn = np.array([0.0, 0, ca[2] + 0.012]); r = np.hypot(co[:, 0], co[:, 2] - sn[2])
    disp -= np.where(front & (co[:, 1] < ca[1] + 0.02), 0.0035 * g(r, 0.011), 0)
    z0 = bn["spine02"].head_local[2]; z1 = bn["spine01"].head_local[2] + 0.02
    zr = np.clip((co[:, 2] - z0) / 0.03, 0, 1) * np.clip((z1 - co[:, 2]) / 0.04, 0, 1)
    disp -= np.where(isb & (nr[:, 1] < -0.6), 0.0011 * g(co[:, 0], 0.0065) * zr, 0)
    kb = body.shape_key_add(name="x_anatomy", from_mix=False)
    basis = body.data.shape_keys.reference_key
    for i, dv in enumerate(disp):
        if dv:
            kb.data[i].co = basis.data[i].co + Vector(nr[i]) * float(dv)
    kb.value = 1.0
    print("anatomy detail: displaced verts", int((np.abs(disp) > 1e-5).sum()))


def build_body(scene):
    m = TargetService.get_default_macro_info_dict()
    m.update(gender=0.0, age=0.40, muscle=0.42, weight=0.33, proportions=1.0, height=0.55, cupsize=0.6, firmness=0.65)
    m["race"] = {"african": 0.0, "asian": 0.92, "caucasian": 0.08}
    body = HumanService.create_human(macro_detail_dict=m, scale=0.1)
    body.name = "Body"
    apply_targets(body, FACE_TARGETS); apply_targets(body, BODY_TARGETS)
    rig = HumanService.add_builtin_rig(body, "default")
    rig.name = "Rig"
    _anatomy_detail(body, rig)
    if body.name not in scene.collection.all_objects:
        pass
    # bake shape keys into the mesh so the helpers keep the fitted shape (keeps object copies simple)
    # eye iris attribute: normalized distance from the eye's forward pole
    me = body.data
    co = [v.co.copy() for v in me.vertices]
    if me.shape_keys:
        mix = body.shape_key_add(name="__mix", from_mix=True)
        co = [p.co.copy() for p in mix.data]
        body.shape_key_remove(mix)
    attr = me.attributes.new("iris_d", "FLOAT", "POINT")
    for side in ("helper-l-eye", "helper-r-eye"):
        idx = _vg_verts(body, side)
        c = sum((co[i] for i in idx), Vector()) / len(idx)
        r = max((co[i] - c).length for i in idx)
        for i in idx:
            d = (co[i] - c).normalized()
            ang = math.acos(max(-1, min(1, d.dot(Vector((0, -1, 0))))))
            attr.data[i].value = ang / math.pi  # 0 at front pole
    # materials: body uses slot 0 (skin); helpers become separate objects sharing the mesh
    me.materials.clear()
    skin = skin_material(); me.materials.append(skin)
    parts = {}
    mats = {
        "eye": eye_material(),
        "lash": simple_material("Lash", srgb(40, 28, 22), 0.6),
        "teeth": simple_material("Teeth", srgb(235, 230, 215), 0.25, **{"Subsurface Weight": 0.2}),
        "tongue": simple_material("Tongue", srgb(170, 80, 80), 0.4),
    }
    for key, grp in HELPERS.items():
        o = body.copy(); o.name = "Body_" + key
        for md in list(o.modifiers):
            if md.type == "MASK":
                md.vertex_group = grp
        scene.collection.objects.link(o)
        o.material_slots[0].link = "OBJECT"
        o.material_slots[0].material = mats["eye" if key.startswith("eye") else "lash" if key.startswith("lash") else "teeth" if key.startswith("teeth") else "tongue"]
        parts[key] = o
        if key in ("lash_l2", "lash_r2"):
            o.hide_render = True; o.hide_viewport = True
    sub = body.modifiers.new("Subsurf", "SUBSURF"); sub.levels = 1; sub.render_levels = 2
    for k in ("eye_l", "eye_r"):
        s2 = parts[k].modifiers.new("Subsurf", "SUBSURF"); s2.levels = 1; s2.render_levels = 2
    # scale whole character to target height (feet are on z=0)
    bpy.context.view_layer.update()
    zs = [ (body.matrix_world @ co[i]).z for i in _vg_verts(body, "body") ]
    h = max(zs) - min(zs)
    s = C.HEIGHT / h
    rig.scale = (s, s, s)
    print(f"body height {h:.3f} -> scale {s:.3f}")
    return body, rig, parts
