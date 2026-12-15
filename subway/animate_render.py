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
TOE = Vector((0, -0.115, -0.068))  # ball of foot: pivot for heel rise   # toe tip relative to ankle (foot local, unpitched)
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
    z = 0.024 * math.cos(2 * math.pi * (t / T_STEP - 0.30))
    x = 0.016 * math.sin(2 * math.pi * (t / CYCLE - 0.30 / 2))
    return x, z


def foot_state(t, side):
    """returns ankle world pos, pitch (rad, + = heel up) for leg side in {-1,+1}."""
    off = 0.0 if side < 0 else 0.5
    u = t / CYCLE - off + 10.0
    k = math.floor(u)
    ph = u - k
    fx = side * 0.100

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


def ph_stance(t, side):
    off = 0.0 if side < 0 else 0.5
    u = t / CYCLE - off + 10.0
    return (u - math.floor(u)) < STANCE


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


def _bbox(nm, size, off, mat, bev, col, taper_toe=0.0, raise_heel=0.0):
    me = bpy.data.meshes.new(nm); bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(off), verts=bm.verts)
    for v in bm.verts:
        if taper_toe and v.co.y < off[1]:
            v.co.x *= (1 - taper_toe)
            if v.co.z > off[2]: v.co.z -= size[2] * 0.45
        if raise_heel and v.co.y > off[1] and v.co.z > off[2]:
            v.co.z += raise_heel
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(nm, me); me.materials.append(mat)
    b = o.modifiers.new("Bev", "BEVEL"); b.width = bev; b.segments = 4; b.limit_method = "NONE"
    for p in me.polygons: p.use_smooth = True
    col.objects.link(o)
    return o


BALL_Y = -0.115


def shoe(name, M, col):
    """white sneaker in two parts (rear + toe box hinged at the ball) so the toe stays flat on heel rise."""
    rear = _bbox(name, (0.088, 0.19, 0.078), (0, -0.02, -0.022), M["shoe"], 0.028, col, raise_heel=0.012)
    so = _bbox(name + "_Sole", (0.094, 0.195, 0.024), (0, -0.02, -0.056), M["sole"], 0.008, col)
    so.parent = rear
    stripe = _bbox(name + "_SoleStripe", (0.096, 0.19, 0.005), (0, -0.02, -0.050), M["sole_line"], 0.002, col)
    stripe.parent = rear
    for k in range(4):   # laces
        lc = _bbox(f"{name}_Lace{k}", (0.05, 0.008, 0.006), (0, -0.095 + k * 0.022, 0.017 - k * 0.002), M["lace"], 0.002, col)
        lc.parent = rear
    tab = _bbox(name + "_HeelTab", (0.03, 0.012, 0.03), (0, 0.075, 0.02), M["shoe_accent"], 0.004, col)
    tab.parent = rear
    pivot = bpy.data.objects.new(name + "_Ball", None); col.objects.link(pivot)
    pivot.parent = rear; pivot.location = (0, BALL_Y, -0.068)
    toe = _bbox(name + "_Toe", (0.084, 0.085, 0.07), (0, -0.032, 0.042), M["shoe"], 0.03, col, taper_toe=0.18)
    toe.parent = pivot
    tsole = _bbox(name + "_ToeSole", (0.09, 0.088, 0.024), (0, -0.032, 0.012), M["sole"], 0.008, col)
    tsole.parent = pivot
    cuff = bpy.data.objects.new(name + "_Cuff", bpy.data.meshes.new(name + "_CuffM"))
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=0.037, radius2=0.033, depth=0.05)
    bmesh.ops.translate(bm, vec=Vector((0, 0.005, 0.025)), verts=bm.verts)
    bm.to_mesh(cuff.data); bm.free()
    for p in cuff.data.polygons: p.use_smooth = True
    cuff.data.materials.append(M["sock"]); col.objects.link(cuff); cuff.parent = rear
    rear.rotation_mode = "XYZ"
    rear["toe"] = pivot.name
    return rear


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
    # contact occlusion just below the skirt: darken base colour within 9 cm of the hem
    d = nt.nodes.new("ShaderNodeMath"); d.operation = "SUBTRACT"
    nt.links.new(attr.outputs["Fac"], d.inputs[0]); nt.links.new(sep.outputs["Z"], d.inputs[1])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.0; mr.inputs["From Max"].default_value = 0.09
    mr.inputs["To Min"].default_value = 0.55; mr.inputs["To Max"].default_value = 1.0
    nt.links.new(d.outputs[0], mr.inputs["Value"])
    src = bsdf.inputs["Base Color"].links[0].from_socket if bsdf.inputs["Base Color"].is_linked else None
    mul = nt.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"
    mul.inputs["Factor"].default_value = 1.0
    if src is not None:
        nt.links.new(src, mul.inputs[6])
    else:
        mul.inputs[6].default_value = bsdf.inputs["Base Color"].default_value
    cmb = nt.nodes.new("ShaderNodeCombineXYZ")
    for i in range(3): nt.links.new(mr.outputs["Result"], cmb.inputs[i])
    nt.links.new(cmb.outputs[0], mul.inputs[7])
    nt.links.new(mul.outputs[2], bsdf.inputs["Base Color"])
    return m


LEG_R = (0.090, 0.076, 0.058, 0.050, 0.052, 0.056, 0.039, 0.031)   # hip, mid-thigh, above-knee, knee, below-knee, calf, low-shin, ankle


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


def contact_blob(name, col):
    """soft dark ellipse on the floor under a shoe; opacity falls off with foot height (contact shadow / AO)."""
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
    bm.to_mesh(me); bm.free()
    uvl = me.uv_layers.new(name="UVMap")
    for lp in me.loops:
        co = me.vertices[lp.vertex_index].co
        uvl.data[lp.index].uv = (co.x + 0.5, co.y + 0.5)
    o = bpy.data.objects.new(name, me); o.scale = (0.16, 0.34, 1)
    m = bpy.data.materials.new(name + "_mat"); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    uv = nt.nodes.new("ShaderNodeTexCoord")
    g = nt.nodes.new("ShaderNodeTexGradient"); g.gradient_type = "SPHERICAL"
    mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (0.5, 0.5, 0)
    sub = nt.nodes.new("ShaderNodeVectorMath"); sub.operation = "SUBTRACT"; sub.inputs[1].default_value = (0.5, 0.5, 0)
    sc = nt.nodes.new("ShaderNodeVectorMath"); sc.operation = "SCALE"; sc.inputs["Scale"].default_value = 2.0
    nt.links.new(uv.outputs["UV"], sub.inputs[0]); nt.links.new(sub.outputs[0], sc.inputs[0]); nt.links.new(sc.outputs[0], g.inputs["Vector"])
    pw = nt.nodes.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = 2.2
    nt.links.new(g.outputs["Fac"], pw.inputs[0])
    attr = nt.nodes.new("ShaderNodeAttribute"); attr.attribute_type = "OBJECT"; attr.attribute_name = "strength"
    mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
    nt.links.new(pw.outputs[0], mul.inputs[0]); nt.links.new(attr.outputs["Fac"], mul.inputs[1])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent"); dk = nt.nodes.new("ShaderNodeBsdfDiffuse")
    dk.inputs["Color"].default_value = (0.02, 0.02, 0.02, 1)
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mul.outputs[0], mx.inputs[0]); nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(dk.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    me.materials.append(m)
    o.visible_shadow = False
    col.objects.link(o)
    return o


def build_subject(M, scene):
    col = bpy.data.collections.new("Subject"); scene.collection.children.link(col)
    meta = json.load(open(os.path.join(C.BUILD, "cutout_meta.json")))
    hgt = C.HEIGHT - C.HEM_Z
    wid = hgt * meta["w"] / meta["h"]
    me = bpy.data.meshes.new("CardMesh")
    bm = bmesh.new()
    NX, NZ = 16, 48
    grid = [[bm.verts.new((-wid / 2 + wid * i / NX, 0, hgt * k / NZ)) for i in range(NX + 1)] for k in range(NZ + 1)]
    for k in range(NZ):
        for i in range(NX):
            bm.faces.new((grid[k][i], grid[k][i + 1], grid[k + 1][i + 1], grid[k + 1][i]))
    uv = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for l in f.loops:
            co = l.vert.co
            l[uv].uv = (co.x / wid + 0.5, co.z / hgt)
    bm.to_mesh(me); bm.free()
    card = bpy.data.objects.new("SubjectCard", me); col.objects.link(card)
    # skirt sway shape key: lower 0.24 m of the card (the skirt) swings sideways, hem most
    card.shape_key_add(name="Basis")
    sk = card.shape_key_add(name="SkirtSway"); sk.slider_min = -1.0; sk.slider_max = 1.0
    for i, v in enumerate(me.vertices):
        z = v.co.z
        w = smooth((SKIRT_TOP - z) / SKIRT_TOP) if z < SKIRT_TOP else 0.0
        sk.data[i].co.x = v.co.x + 0.014 * w + 0.006 * w * (v.co.x / (wid / 2))
    br = card.shape_key_add(name="Breath"); br.slider_min = -1.0; br.slider_max = 1.0
    for i, v in enumerate(me.vertices):
        z = v.co.z
        w = math.exp(-((z - 0.62) / 0.12) ** 2)   # chest band
        br.data[i].co.z = v.co.z + 0.004 * w
        br.data[i].co.x = v.co.x * (1 + 0.006 * w)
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
    hs = nt.nodes.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = 0.90
    hs.inputs["Value"].default_value = 1.0
    nt.links.new(tex.outputs["Color"], hs.inputs["Color"])
    nt.links.new(hs.outputs["Color"], gain.inputs[6])
    nt.links.new(gain.outputs[2], emi.inputs["Color"])
    nt.links.new(tex.outputs["Color"], dif.inputs["Color"])
    sc = nt.nodes.new("ShaderNodeMixShader"); sc.inputs[0].default_value = C_CARD_DIFFUSE
    nt.links.new(emi.outputs[0], sc.inputs[1]); nt.links.new(dif.outputs[0], sc.inputs[2])
    # backfaces see nothing (no reversed photo from behind / oblique edges)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    inv = nt.nodes.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
    nt.links.new(geo.outputs["Backfacing"], inv.inputs[1])
    am = nt.nodes.new("ShaderNodeMath"); am.operation = "MULTIPLY"
    nt.links.new(tex.outputs["Alpha"], am.inputs[0]); nt.links.new(inv.outputs[0], am.inputs[1])
    nt.links.new(am.outputs[0], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(sc.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    me.materials.append(mat)
    card.visible_shadow = True

    # 3-D skirt shell behind the card (hides leg tops from oblique views)
    from PIL import Image as _I
    import numpy as _np
    a = _np.array(_I.open(C.CUTOUT))[..., 3]
    hem_row = a[-6] > 128
    xs = _np.where(hem_row)[0]
    hem_half = (xs[-1] - xs[0]) / 2 * hgt / meta["h"]
    hem_cx = ((xs[-1] + xs[0]) / 2 - meta["w"] / 2) * hgt / meta["h"]
    shell = skirt_shell(hem_half * 0.92, M, col)
    # legs
    legs = {}
    thigh_mat = hem_clip_material(M["skin"])
    for side in (-1, 1):
        leg = leg_curve(f"Leg_{side}", thigh_mat, col)
        ft = shoe(f"Shoe_{side}", M, col)
        legs[side] = (leg, ft)
        ft["blob"] = contact_blob(f"Blob_{side}", col).name
    card["hem_cx"] = hem_cx
    return card, legs, meta, wid, hgt, shell


C_CARD_EMIT = 0.92
C_CARD_DIFFUSE = 0.35
C_CARD_TINT = (0.97, 0.985, 1.0)
SKIRT_TOP = 0.24   # card-local height of the skirt waistband


def skirt_shell(hx, M, col):
    """pleated elliptical skirt volume: waist (z=+0.30) to hem (z=0), front shallow, back deeper."""
    me = bpy.data.meshes.new("SkirtShell"); bm = bmesh.new()
    seg, rings = 64, 10
    R = []
    for k in range(rings + 1):
        v = k / rings                        # 0 hem -> 1 waist
        z = 0.30 * v
        rx = hx * (1 - 0.28 * v)
        ring = []
        for j in range(seg):
            a = 2 * math.pi * j / seg
            ry = (0.072 if math.sin(a) < 0 else 0.135) * (1 - 0.2 * v)
            pleat = 1 + 0.035 * (1 - v) * math.sin(24 * a)
            ring.append(bm.verts.new((rx * math.cos(a) * pleat, ry * math.sin(a) * pleat, z)))
        R.append(ring)
    for k in range(rings):
        for j in range(seg):
            bm.faces.new((R[k][j], R[k][(j + 1) % seg], R[k + 1][(j + 1) % seg], R[k + 1][j]))
    bm.faces.new(R[-1])
    bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    o = bpy.data.objects.new("SkirtShell", me); me.materials.append(M["skirt"])
    sol = o.modifiers.new("Solid", "SOLIDIFY"); sol.thickness = 0.004
    col.objects.link(o)
    return o


def animate_subject(card, legs, meta, wid, shell=None):
    # hip centre in card space (from photo thigh positions): slightly left of crop centre
    hip_dx = -0.035
    for f in range(C.FRAME_START - 2, C.FRAME_END + 3):
        t = t_of(f)
        bx, bz = body_offset(t)
        by = body_y(t)
        card.location = (bx - hip_dx, by + CARD_OFFSET, C.HEM_Z + bz)
        ph = 2 * math.pi * t / CYCLE
        card.rotation_euler = (0, math.radians(1.2) * math.sin(ph + 0.6), math.radians(2.5) * math.sin(ph))
        card.keyframe_insert("location", frame=f); card.keyframe_insert("rotation_euler", frame=f)
        kb = card.data.shape_keys.key_blocks
        kb["SkirtSway"].value = math.sin(ph - 1.1)          # lags the hips
        kb["SkirtSway"].keyframe_insert("value", frame=f)
        kb["Breath"].value = math.sin(2 * math.pi * t / 1.6)
        kb["Breath"].keyframe_insert("value", frame=f)
        if shell is not None:
            shell.location = (bx + card["hem_cx"] - hip_dx, by, C.HEM_Z + bz - 0.006)
            shell.rotation_euler = (0, 0, card.rotation_euler.z)
            shell.keyframe_insert("location", frame=f); shell.keyframe_insert("rotation_euler", frame=f)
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
            bl = bpy.data.objects[ft["blob"]]
            bl.location = (ankle.x, ankle.y - 0.05, 0.0015)
            bl.rotation_euler = (0, 0, side * math.radians(-6))
            bl["strength"] = 0.55 * max(0.0, 1 - (ankle.z - C.ANKLE_Z) / 0.08)
            bl.keyframe_insert("location", frame=f); bl.keyframe_insert('["strength"]', frame=f)
            tp = bpy.data.objects[ft["toe"]]
            tp.rotation_euler = (-max(0.0, pitch) if ph_stance(t, side) else -0.35 * max(0.0, pitch), 0, 0)
            tp.keyframe_insert("rotation_euler", frame=f)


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
        sh = (0.003 * math.sin(2 * math.pi * 2.7 * t + 1.3) + 0.002 * math.sin(2 * math.pi * 3.9 * t),
              0.002 * math.sin(2 * math.pi * 3.3 * t + 0.2),
              0.003 * math.sin(2 * math.pi * 2.2 * t + 2.1) + 0.0015 * math.sin(2 * math.pi * 7.1 * t)
              + 0.0012 * math.sin(2 * math.pi * 9.3 * t + 0.7) + 0.0008 * math.sin(2 * math.pi * 11.7 * t))
        cam.location = (0.04 * math.sin(2 * math.pi * 0.23 * t + 0.4) + sh[0], by - dist + sh[1],
                        C.CAM_Z + 0.008 * math.sin(2 * math.pi * 0.9 * t) + sh[2])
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
    scene.render.motion_blur_shutter = 0.4
    scene.render.use_motion_blur = quality != "qa"
    print("RENDER", device, res, spp)
    return device, res


def build_scene(quality="final"):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    M = ML.build_materials()
    G.build_car(M, scene)
    ML.build_lighting(scene)
    card, legs, meta, wid, hgt, shell = build_subject(M, scene)
    animate_subject(card, legs, meta, wid, shell)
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
