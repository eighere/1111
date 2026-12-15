"""Face detail without photo projection:
 - 3-D landmarks: MediaPipe landmarks of a front render of the (target-shaped) head, ray-cast onto the skin.
 - Makeup / skin-tone masks as vertex attributes (lips, blush, nose redness, eyeshadow, liner, T-zone).
 - Eyes: eyeball with iris/pupil + refractive cornea (IOR 1.376), caruncle, tear line.
 - Lashes (upper/lower) and brows as hair curves on the lid margins / brow band.
Everything rides on the head bone."""
import math, json, os
import numpy as np
import cv2
import bpy
import bmesh
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view
from body import srgb

LIPS_OUT = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146]
UPPER_LID = {"R": [33, 246, 161, 160, 159, 158, 157, 173, 133], "L": [263, 466, 388, 387, 386, 385, 384, 398, 362]}
LOWER_LID = {"R": [33, 7, 163, 144, 145, 153, 154, 155, 133], "L": [263, 249, 390, 373, 374, 380, 381, 382, 362]}
BROW_UP = {"R": [107, 66, 105, 63, 70], "L": [336, 296, 334, 293, 300]}     # inner -> outer
BROW_LO = {"R": [55, 65, 52, 53, 46], "L": [285, 295, 282, 283, 276]}
CHEEK = {"R": 205, "L": 425}


class Head:
    """camera of the landmark render + skin-only ray casting (evaluated body: Mask keeps only 'body' skin)."""

    def __init__(self, scene, body, rig, render_lm, head_cam):
        self.scene, self.body, self.rig = scene, body, rig
        self.lm = np.array(render_lm)[:, :2]
        cd = bpy.data.cameras.new("lmcam"); cd.lens = head_cam["lens"]
        self.cam = bpy.data.objects.new("lmcam", cd); scene.collection.objects.link(self.cam)
        self.cam.location = head_cam["cam_loc"]; self.cam.rotation_euler = head_cam["cam_rot"]
        self.res = head_cam["res"]
        scene.render.resolution_x = scene.render.resolution_y = self.res
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        self.ev = body.evaluated_get(dg)
        self.inv = self.ev.matrix_world.inverted()
        fr = [self.cam.matrix_world @ v for v in self.cam.data.view_frame(scene=scene)]
        self.tr, self.br, self.bl, self.tl = fr
        self.o = self.cam.matrix_world.translation.copy()
        hb = rig.pose.bones["head"]
        self.HM = rig.matrix_world @ hb.matrix @ Matrix.Translation(Vector((0, hb.length, 0)))

    def ray(self, x, y):
        u, v = x / self.res, y / self.res
        p = self.tl.lerp(self.tr, u).lerp(self.bl.lerp(self.br, u), v)
        d = (p - self.o).normalized()
        self.ev = self.body.evaluated_get(bpy.context.evaluated_depsgraph_get())   # never cache: mesh edits free it
        lo = self.inv @ self.o; ld = (self.inv.to_3x3() @ d).normalized()
        hit, loc, nrm, idx = self.ev.ray_cast(lo, ld)
        if not hit:
            return None, None
        return self.ev.matrix_world @ loc, (self.ev.matrix_world.to_3x3() @ nrm).normalized()

    def lm3(self, i):
        return self.ray(*self.lm[i])

    def pix(self, P):
        """world points -> landmark-image pixels."""
        out = []
        for p in P:
            c = world_to_camera_view(self.scene, self.cam, Vector(p))
            out.append((c.x * self.res, (1 - c.y) * self.res))
        return np.array(out)

    def done(self):
        bpy.data.objects.remove(self.cam)


def _bone_parent(o, rig, HM):
    mw = o.matrix_world.copy()
    o.parent = rig; o.parent_type = "BONE"; o.parent_bone = "head"
    o.matrix_parent_inverse = HM.inverted(); o.matrix_world = mw


# ------------------------------------------------------------------ makeup / tone masks
def _lower_lip_clip(hd, co, nrm):
    """MediaPipe tends to put the lower-lip outline too low on a CG head: clip the lower vermilion at the
    geometric border, i.e. just above the most downward-facing band (lower lip underside -> mentolabial sulcus)."""
    pts = [hd.lm3(i)[0] for i in (61, 291, 13, 14)]
    if any(p is None for p in pts):
        return np.ones(len(co))
    cl, cr, up_in, lo_in = [np.array(p) for p in pts]
    zc = 0.5 * (up_in[2] + lo_in[2]); xc = 0.5 * (cl[0] + cr[0]); hw = abs(cr[0] - cl[0]) * 0.5
    keep = np.ones(len(co))
    region = (np.abs(co[:, 0] - xc) < hw * 1.05) & (co[:, 2] < zc + 0.001) & (co[:, 2] > zc - 0.03) & (co[:, 1] < lo_in[1] + 0.02)
    edges = np.linspace(xc - hw * 1.05, xc + hw * 1.05, 25)
    zb = []
    for a, b in zip(edges[:-1], edges[1:]):
        m = region & (co[:, 0] >= a) & (co[:, 0] < b) & (nrm[:, 1] < -0.2) & (co[:, 2] < lo_in[2] - 0.0015)
        if m.sum() < 3:
            zb.append(np.nan); continue
        idx = np.where(m)[0]; k = idx[np.argmin(nrm[idx, 2])]
        zb.append(co[k, 2] + 0.25 * (zc - co[k, 2]))
    zb = np.array(zb); xs = 0.5 * (edges[:-1] + edges[1:]); ok = ~np.isnan(zb)
    if ok.sum() < 4:
        return keep
    dep = zc - zb; cen = ok & (np.abs(xs - xc) < hw * 0.5)
    D = float(np.median(dep[cen])) if cen.any() else 0.008
    D = min(max(D * 1.1, 0.006), 0.0115)
    zb_v = zc - D * np.clip(1 - ((co[:, 0] - xc) / (hw * 1.02)) ** 2, 0, 1) ** 0.75
    soft = np.clip((co[:, 2] - zb_v) / 0.0016 + 0.5, 0, 1)
    keep = np.where(region, soft, 1.0)
    lat = np.clip((hw * 1.0 - np.abs(co[:, 0] - xc)) / 0.0015 + 0.5, 0, 1)      # nothing past the mouth corners
    keep = keep * np.where(np.abs(co[:, 2] - zc) < 0.02, lat, 1.0)
    print("lower-lip border depth below contact (mm):", np.round(dep[ok] * 1000, 1), "-> D", round(D * 1000, 1))
    return keep


def paint_masks(hd):
    body = hd.body; me = body.data
    mix = body.shape_key_add(name="__mix", from_mix=True)
    co = np.array([body.matrix_world @ p.co for p in mix.data]); body.shape_key_remove(mix)
    tmp = bpy.data.meshes.new("tmpn"); tmp.from_pydata([tuple(c) for c in co], [], [list(p.vertices) for p in me.polygons]); tmp.update()
    nrm = np.array([v.normal[:] for v in tmp.vertices]); bpy.data.meshes.remove(tmp)
    view = np.array(hd.o) - co; view /= np.linalg.norm(view, axis=1)[:, None]
    facing = np.einsum("ij,ij->i", nrm, view)
    px = hd.pix(co)
    L = hd.lm
    fw = np.linalg.norm(L[234] - L[454])        # face width in px
    chin = hd.lm3(152)[0]
    chin_z = chin.z if chin is not None else co[:, 2].max() - 0.25
    isbody = np.zeros(len(co)); gi = body.vertex_groups["body"].index
    for v in me.vertices:
        if any(g.group == gi for g in v.groups): isbody[v.index] = 1
    front = np.clip((facing - 0.05) / 0.25, 0, 1) * np.clip((co[:, 2] - chin_z + 0.01) / 0.02, 0, 1) * isbody

    def gauss(c, sx, sy=None):
        sy = sy or sx
        d = ((px[:, 0] - c[0]) / sx) ** 2 + ((px[:, 1] - c[1]) / sy) ** 2
        return np.exp(-0.5 * d)

    def poly(idx, feather):
        cnt = L[idx].astype(np.float32).reshape(-1, 1, 2)
        sd = np.array([cv2.pointPolygonTest(cnt, (float(x), float(y)), True) for x, y in px])
        return np.clip((sd + feather * 0.3) / feather, 0, 1)

    def polyline_dist(idx):
        P = L[idx]; d = np.full(len(px), 1e9)
        for a, b in zip(P[:-1], P[1:]):
            ab = b - a; t = np.clip(((px - a) @ ab) / (ab @ ab), 0, 1)
            d = np.minimum(d, np.linalg.norm(px - (a + t[:, None] * ab), axis=1))
        return d

    m = {}
    m["m_lip"] = poly(LIPS_OUT, fw * 0.012) * front * _lower_lip_clip(hd, co, nrm)
    m["m_blush"] = (gauss(L[CHEEK["R"]], fw * 0.10, fw * 0.075) + gauss(L[CHEEK["L"]], fw * 0.10, fw * 0.075)) * front
    m["m_nose"] = gauss(L[4], fw * 0.045) * front
    sh = np.zeros(len(px)); ln = np.zeros(len(px))
    for s in ("R", "L"):
        up, br = L[UPPER_LID[s]], L[BROW_LO[s]]
        lid_c = L[UPPER_LID[s][4]]; brow_c = br.mean(0)
        ew = np.linalg.norm(up[0] - up[-1])
        c = lid_c + (brow_c - lid_c) * 0.25
        above = np.clip((lid_c[1] + 2 - px[:, 1]) / 4.0, 0, 1)
        sh += gauss(c, ew * 0.55, np.linalg.norm(brow_c - lid_c) * 0.32) * above
        d = polyline_dist(UPPER_LID[s])
        outer = np.clip((np.abs(px[:, 0] - L[UPPER_LID[s][-1]][0]) / max(ew, 1)), 0, 1)   # thicker towards outer corner
        ln += np.clip(1.4 - d / (1.6 + 2.6 * outer), 0, 1) * above
    m["m_shadow"] = np.clip(sh, 0, 1) * front
    m["m_liner"] = np.clip(ln, 0, 1) * front
    tz = gauss(L[151], fw * 0.16, fw * 0.10) + gauss(L[6], fw * 0.05, fw * 0.12) + gauss(L[195], fw * 0.04, fw * 0.08)
    m["m_tzone"] = np.clip(tz, 0, 1) * front
    m["m_face"] = front
    for k, v in m.items():
        a = me.attributes.get(k) or me.attributes.new(k, "FLOAT", "POINT")
        a.data.foreach_set("value", v.astype(np.float32))
    print("face masks:", {k: round(float(v.max()), 2) for k, v in m.items()})


def makeup_skin(mat):
    """skin shader: random-walk skin SSS + makeup layers from the vertex masks."""
    nt = mat.node_tree; b = nt.nodes["Principled BSDF"]
    try: b.subsurface_method = "RANDOM_WALK_SKIN"
    except Exception: b.subsurface_method = "RANDOM_WALK"
    b.inputs["Subsurface Weight"].default_value = 0.35
    b.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.2)
    b.inputs["Subsurface Scale"].default_value = 0.0045
    def attr(n):
        a = nt.nodes.new("ShaderNodeAttribute"); a.attribute_name = n
        if n != "m_lip":
            return a.outputs["Fac"]
        mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 0.16; mr.inputs["From Max"].default_value = 0.80
        mr.interpolation_type = "SMOOTHSTEP"
        nt.links.new(a.outputs["Fac"], mr.inputs["Value"]); return mr.outputs["Result"]   # crisp vermilion border
    col = b.inputs["Base Color"].links[0].from_socket
    def layer(src, mask, rgb, amt, blend="MIX"):
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = blend
        mm = nt.nodes.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; mm.inputs[1].default_value = amt
        nt.links.new(mask, mm.inputs[0]); nt.links.new(mm.outputs[0], mx.inputs["Factor"])
        nt.links.new(src, mx.inputs[6]); mx.inputs[7].default_value = srgb(*rgb)
        return mx.outputs[2]
    col = layer(col, attr("m_nose"), (214, 132, 122), 0.42)
    col = layer(col, attr("m_blush"), (232, 138, 138), 0.45)
    col = layer(col, attr("m_shadow"), (196, 140, 120), 0.32)
    col = layer(col, attr("m_liner"), (56, 36, 28), 0.6)
    col = layer(col, attr("m_lip"), (204, 104, 106), 0.85)
    pw = nt.nodes.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = 2.5
    nt.links.new(attr("m_lip"), pw.inputs[0])
    col = layer(col, pw.outputs[0], (172, 66, 76), 0.5)          # gradient lip: deeper rose at the centre
    nt.links.new(col, b.inputs["Base Color"])
    rough_src = b.inputs["Roughness"].links[0].from_socket
    def rmix(src, mask, val):
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "FLOAT"
        nt.links.new(mask, mx.inputs["Factor"]); nt.links.new(src, mx.inputs[2]); mx.inputs[3].default_value = val
        return mx.outputs[0]
    r = rmix(rough_src, attr("m_tzone"), 0.30)
    r = rmix(r, attr("m_lip"), 0.30)
    nt.links.new(r, b.inputs["Roughness"])
    cw = nt.nodes.new("ShaderNodeMath"); cw.operation = "MULTIPLY"; cw.inputs[1].default_value = 0.28
    nt.links.new(attr("m_lip"), cw.inputs[0]); nt.links.new(cw.outputs[0], b.inputs["Coat Weight"]); b.inputs["Coat Roughness"].default_value = 0.14
    # pores: fine voronoi bump on the face, added to the existing bump chain
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vo = nt.nodes.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 2600.0
    nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
    pm = nt.nodes.new("ShaderNodeMath"); pm.operation = "MULTIPLY"
    nt.links.new(vo.outputs["Distance"], pm.inputs[0]); nt.links.new(attr("m_face"), pm.inputs[1])
    old_n = b.inputs["Normal"].links[0].from_socket
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.22; bp.inputs["Distance"].default_value = 0.0003
    nt.links.new(pm.outputs[0], bp.inputs["Height"]); nt.links.new(old_n, bp.inputs["Normal"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])


# ------------------------------------------------------------------ eyes
def _eye_center(body, group):
    mix = body.shape_key_add(name="__mix", from_mix=True)
    gi = body.vertex_groups[group].index
    P = np.array([tuple(body.matrix_world @ mix.data[v.index].co) for v in body.data.vertices
                  if any(g.group == gi and g.weight > 0.5 for g in v.groups)])
    body.shape_key_remove(mix)
    c = P.mean(0); r = np.linalg.norm(P - c, axis=1).max()
    return Vector(c), float(r)


def iris_material():
    m = bpy.data.materials.new("EyeBall"); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["Object"], sep.inputs[0])
    # local -Y is the gaze; angle from the pole ~ atan2(sqrt(x^2+z^2), -y)
    nl = nt.nodes.new("ShaderNodeVectorMath"); nl.operation = "NORMALIZE"; nt.links.new(tc.outputs["Object"], nl.inputs[0])
    dot = nt.nodes.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"; dot.inputs[1].default_value = (0, -1, 0)
    nt.links.new(nl.outputs[0], dot.inputs[0])
    ac = nt.nodes.new("ShaderNodeMath"); ac.operation = "ARCCOSINE"; nt.links.new(dot.outputs["Value"], ac.inputs[0])
    ang = nt.nodes.new("ShaderNodeMath"); ang.operation = "DIVIDE"; ang.inputs[1].default_value = math.pi
    nt.links.new(ac.outputs[0], ang.inputs[0])
    # radial fibres: wave over the azimuth
    az = nt.nodes.new("ShaderNodeMath"); az.operation = "ARCTAN2"
    nt.links.new(sep.outputs["X"], az.inputs[0]); nt.links.new(sep.outputs["Z"], az.inputs[1])
    cmb = nt.nodes.new("ShaderNodeCombineXYZ"); nt.links.new(az.outputs[0], cmb.inputs[0]); nt.links.new(ang.outputs[0], cmb.inputs[1])
    # radial fibres (noise stretched along the radius) + crypts (voronoi) -> brightness modulation inside the iris
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.0; nz.inputs["Detail"].default_value = 12
    nz.inputs["Roughness"].default_value = 0.7
    mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (14.0, 40.0, 1.0)
    nt.links.new(cmb.outputs[0], mp.inputs["Vector"]); nt.links.new(mp.outputs[0], nz.inputs["Vector"])
    vo = nt.nodes.new("ShaderNodeTexVoronoi"); vo.feature = "F1"
    mp2 = nt.nodes.new("ShaderNodeMapping"); mp2.inputs["Scale"].default_value = (5.0, 160.0, 1.0)
    nt.links.new(cmb.outputs[0], mp2.inputs["Vector"]); nt.links.new(mp2.outputs[0], vo.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB"); cr = ramp.color_ramp; cr.interpolation = "LINEAR"
    stops = [(0.0, (2, 2, 2)), (0.036, (2, 2, 2)), (0.043, (92, 58, 30)), (0.068, (70, 42, 22)), (0.095, (46, 27, 14)),
             (0.110, (20, 12, 7)), (0.119, (30, 22, 18)), (0.132, (222, 214, 206)), (0.35, (238, 234, 228)), (1.0, (222, 204, 200))]
    cr.elements[0].position, cr.elements[0].color = stops[0][0], srgb(*stops[0][1])
    cr.elements[1].position, cr.elements[1].color = stops[-1][0], srgb(*stops[-1][1])
    for p_, c_ in stops[1:-1]:
        e = cr.elements.new(p_); e.color = srgb(*c_)
    nt.links.new(ang.outputs[0], ramp.inputs["Fac"])
    irism = nt.nodes.new("ShaderNodeMapRange"); irism.inputs["From Min"].default_value = 0.108; irism.inputs["From Max"].default_value = 0.117
    irism.inputs["To Min"].default_value = 1.0; irism.inputs["To Max"].default_value = 0.0
    nt.links.new(ang.outputs[0], irism.inputs["Value"])
    pupm = nt.nodes.new("ShaderNodeMapRange"); pupm.inputs["From Min"].default_value = 0.036; pupm.inputs["From Max"].default_value = 0.043
    nt.links.new(ang.outputs[0], pupm.inputs["Value"])
    fib = nt.nodes.new("ShaderNodeMapRange"); fib.inputs["From Min"].default_value = 0.3; fib.inputs["From Max"].default_value = 0.7
    fib.inputs["To Min"].default_value = 0.45; fib.inputs["To Max"].default_value = 1.6
    nt.links.new(nz.outputs["Fac"], fib.inputs["Value"])
    cry = nt.nodes.new("ShaderNodeMapRange"); cry.inputs["From Min"].default_value = 0.0; cry.inputs["From Max"].default_value = 0.35
    cry.inputs["To Min"].default_value = 0.55; cry.inputs["To Max"].default_value = 1.0
    nt.links.new(vo.outputs["Distance"], cry.inputs["Value"])
    mod = nt.nodes.new("ShaderNodeMath"); mod.operation = "MULTIPLY"; nt.links.new(fib.outputs[0], mod.inputs[0]); nt.links.new(cry.outputs[0], mod.inputs[1])
    msk = nt.nodes.new("ShaderNodeMath"); msk.operation = "MULTIPLY"; nt.links.new(irism.outputs[0], msk.inputs[0]); nt.links.new(pupm.outputs[0], msk.inputs[1])
    one = nt.nodes.new("ShaderNodeMix"); one.data_type = "FLOAT"
    nt.links.new(msk.outputs[0], one.inputs["Factor"]); one.inputs[2].default_value = 1.0; nt.links.new(mod.outputs[0], one.inputs[3])
    mul = nt.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs["Factor"].default_value = 1.0
    nt.links.new(ramp.outputs["Color"], mul.inputs[6])
    cv = nt.nodes.new("ShaderNodeCombineColor"); [nt.links.new(one.outputs[0], cv.inputs[i]) for i in range(3)]
    nt.links.new(cv.outputs[0], mul.inputs[7])
    nt.links.new(mul.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.45
    b.inputs["Subsurface Weight"].default_value = 0.0; b.inputs["Subsurface Radius"].default_value = (1.0, 0.4, 0.3)
    b.inputs["Subsurface Scale"].default_value = 0.002
    return m


def cornea_material():
    """wet cornea: Fresnel(IOR 1.376)-weighted mirror gloss over a transparent surface (no refraction through the open
    cap -> no milky iris); iris depth comes from the recessed, flattened iris geometry under it."""
    m = bpy.data.materials.new("Cornea"); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    fr = nt.nodes.new("ShaderNodeFresnel"); fr.inputs["IOR"].default_value = 1.376
    gl = nt.nodes.new("ShaderNodeBsdfGlossy"); gl.inputs["Roughness"].default_value = 0.0
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    ms = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fr.outputs[0], ms.inputs["Fac"]); nt.links.new(tr.outputs[0], ms.inputs[1]); nt.links.new(gl.outputs[0], ms.inputs[2])
    lp = nt.nodes.new("ShaderNodeLightPath"); ms2 = nt.nodes.new("ShaderNodeMixShader"); tr2 = nt.nodes.new("ShaderNodeBsdfTransparent")
    nt.links.new(lp.outputs["Is Shadow Ray"], ms2.inputs["Fac"]); nt.links.new(ms.outputs[0], ms2.inputs[1]); nt.links.new(tr2.outputs[0], ms2.inputs[2])
    nt.links.new(ms2.outputs[0], out.inputs["Surface"])
    return m


def wet_material(name, rgb, rough=0.12):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = srgb(*rgb); b.inputs["Roughness"].default_value = rough
    b.inputs["Subsurface Weight"].default_value = 0.4; b.inputs["Coat Weight"].default_value = 0.6
    return m


def build_eyes(hd, parts):
    scene = hd.scene; out = []
    im, cm = iris_material(), cornea_material()
    car = wet_material("Caruncle", (214, 132, 128))
    tear = bpy.data.materials.new("TearLine"); tear.use_nodes = True
    tb = tear.node_tree.nodes["Principled BSDF"]; tb.inputs["Transmission Weight"].default_value = 1.0
    tb.inputs["Roughness"].default_value = 0.0; tb.inputs["IOR"].default_value = 1.33
    for s, grp in (("L", "helper-l-eye"), ("R", "helper-r-eye")):
        c, r = _eye_center(hd.body, grp)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=48, radius=r * 0.985, location=c)
        eb = bpy.context.active_object; eb.name = "EyeBall_" + s
        eb.data.transform(Matrix.Rotation(math.radians(90), 4, "X"))   # poles on the gaze axis -> circular rings
        # flatten the iris region slightly (anterior chamber depth under the cornea)
        for v in eb.data.vertices:
            d = v.co.normalized(); th = math.acos(max(-1, min(1, -d.y)))
            if th < math.radians(21.5):
                v.co = d * (r * 0.985) * (math.cos(math.radians(21.5)) / max(math.cos(th), 1e-3))
        eb.data.materials.append(im)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=64, radius=r, location=c)
        co_ = bpy.context.active_object; co_.name = "Cornea_" + s
        co_.data.transform(Matrix.Rotation(math.radians(90), 4, "X"))
        for v in co_.data.vertices:
            d = v.co.normalized(); th = math.acos(max(-1, min(1, -d.y)))
            bulge = 0.06 * max(0.0, 1 - th / math.radians(27)) ** 1.6
            v.co = d * r * (0.992 + bulge)
        bm = bmesh.new(); bm.from_mesh(co_.data)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if math.acos(max(-1, min(1, -v.co.normalized().y))) > math.radians(30)], context="VERTS")
        bm.to_mesh(co_.data); bm.free()
        co_.data.materials.append(cm)
        for o in (eb, co_):
            for p in o.data.polygons: p.use_smooth = True
            _bone_parent(o, hd.rig, hd.HM); out.append(o)
        parts["eye_" + s.lower()].hide_render = True; parts["eye_" + s.lower()].hide_viewport = True
        # caruncle at the inner corner, tucked towards the eyeball
        ic, n_ = hd.lm3(UPPER_LID[s][-1])
        if ic is not None:
            p = ic + (c - ic).normalized() * 0.0026
            bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=0.0011, location=p)
            ca = bpy.context.active_object; ca.name = "Caruncle_" + s; ca.scale = (0.8, 0.6, 1.0)
            ca.data.materials.append(car)
            for pg in ca.data.polygons: pg.use_smooth = True
            _bone_parent(ca, hd.rig, hd.HM); out.append(ca)
        # tear line: thin wet tube along the lower lid margin
        pts = [hd.lm3(i)[0] for i in LOWER_LID[s]]
        pts = [p + (c - p).normalized() * 0.0006 for p in pts if p is not None]
        if len(pts) > 3:
            cd = bpy.data.curves.new("Tear_" + s, "CURVE"); cd.dimensions = "3D"; cd.bevel_depth = 0.00035
            sp = cd.splines.new("NURBS"); sp.points.add(len(pts) - 1)
            for i, p in enumerate(pts): sp.points[i].co = (p.x, p.y, p.z, 1)
            sp.use_endpoint_u = True; sp.order_u = 3
            cd.materials.append(tear)
            to = bpy.data.objects.new("Tear_" + s, cd); scene.collection.objects.link(to)
            _bone_parent(to, hd.rig, hd.HM); out.append(to)
    return out


# ------------------------------------------------------------------ lashes / brows (hair curves)
def _hair_obj(name, strands, r0, r1, mat, hd):
    NP = len(strands[0])
    cv = bpy.data.hair_curves.new(name); cv.add_curves([NP] * len(strands))
    cv.attributes["position"].data.foreach_set("vector", np.concatenate(strands).astype(np.float32).ravel())
    rad = cv.attributes.get("radius") or cv.attributes.new("radius", "FLOAT", "POINT")
    rad.data.foreach_set("value", np.tile(np.linspace(r0, r1, NP), len(strands)).astype(np.float32))
    cv.materials.append(mat)
    ob = bpy.data.objects.new(name, cv); hd.scene.collection.objects.link(ob)
    _bone_parent(ob, hd.rig, hd.HM)
    return ob


def hair_mat(name, melanin, redness=0.3, rough=0.4):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    o = nt.nodes.new("ShaderNodeOutputMaterial"); h = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
    try: h.parametrization = "MELANIN"
    except Exception: pass
    h.inputs["Melanin"].default_value = melanin; h.inputs["Melanin Redness"].default_value = redness
    h.inputs["Roughness"].default_value = rough; h.inputs["Random Color"].default_value = 0.1
    nt.links.new(h.outputs[0], o.inputs["Surface"])
    return m


def _interp_lm(hd, idx, n):
    P = hd.lm[idx]; seg = np.linalg.norm(np.diff(P, axis=0), axis=1); s = np.concatenate([[0], np.cumsum(seg)])
    t = np.linspace(0, s[-1], n)
    return np.stack([np.interp(t, s, P[:, 0]), np.interp(t, s, P[:, 1])], 1), t / s[-1]


def build_lashes(hd, parts, seed=5):
    rng = np.random.default_rng(seed)
    for k in ("lash_l1", "lash_r1", "lash_l2", "lash_r2"):
        parts[k].hide_render = True; parts[k].hide_viewport = True
    up_ax = (hd.HM.to_3x3() @ Vector((0, 1, 0))).normalized()
    fwd = Vector((0, -1, 0)); fwd = (fwd - up_ax * fwd.dot(up_ax)).normalized()
    strands = []; clumps = {}
    NP = 7
    for s in ("R", "L"):
        ec, er = _eye_center(hd.body, "helper-l-eye" if s == "L" else "helper-r-eye")
        c2 = np.mean(np.concatenate([hd.lm[UPPER_LID[s]], hd.lm[LOWER_LID[s]]]), 0)
        for lid, n, sign in ((UPPER_LID[s], 85, 1.0), (LOWER_LID[s], 28, -1.0)):
            P2, tt = _interp_lm(hd, lid, n)        # outer -> inner
            inner3 = hd.lm3(lid[-1])[0]
            for (x, y), t in zip(P2, tt):
                x += rng.normal(0, 0.4)
                o2 = np.array([x, y]) - c2; o2 /= np.linalg.norm(o2) + 1e-9
                root = None
                for k in np.arange(0.0, 9.0, 0.75):      # walk outward until the ray lands on the lid (not the socket)
                    h, _n = hd.ray(x + o2[0] * k, y + o2[1] * k)
                    if h is not None and (h - ec).length < er * 1.5 and (h - ec).dot(fwd) > 0.0:
                        root = h; break
                if root is None: continue
                rad = (root - ec).normalized()
                root = ec + rad * max((root - ec).length, er * 1.035)
                outer = 1 - t
                if sign > 0:
                    L = 0.0048 + 0.0030 * outer ** 1.3 + rng.normal(0, 0.0005)
                else:
                    L = 0.0020 + 0.0012 * outer + rng.normal(0, 0.0003)
                lat = (root - inner3).normalized() if inner3 is not None else Vector()
                d = (rad * 0.35 + fwd * 0.85 + up_ax * sign * 0.05 + lat * 0.45 * outer).normalized()
                d = (d + Vector(rng.normal(0, 0.06, 3))).normalized()
                ck = math.floor(t * (14 if sign > 0 else 6) + 0.5)          # clumps: tips converge
                pts = []
                for i in range(NP):
                    u = i / (NP - 1)
                    p = root + d * L * u + up_ax * sign * L * (0.32 if sign > 0 else 0.08) * u ** 2.2
                    pts.append(p)
                clumps.setdefault((s, sign, ck), []).append(pts)
                strands.append(np.array(pts))
    for key, grp in clumps.items():
        tip = sum((g[-1] for g in grp), Vector()) / len(grp)
        for g in grp:
            out = []
            for i, p in enumerate(g):
                w = 0.45 * (i / (NP - 1)) ** 1.5
                out.append(tuple(p.lerp(tip + (g[-1] - tip) * 0.4, w)))
            strands.append(np.array(out))
    print("lashes", len(strands))
    return _hair_obj("Lashes", strands, 0.00009, 0.000012, hair_mat("LashMat", 0.95, 0.2, 0.35), hd)


def build_brows(hd, seed=9):
    rng = np.random.default_rng(seed)
    up_ax = (hd.HM.to_3x3() @ Vector((0, 1, 0))).normalized()
    strands = []
    NP = 5
    for s in ("R", "L"):
        U, _ = _interp_lm(hd, BROW_UP[s], 60); Lo, _ = _interp_lm(hd, BROW_LO[s], 60)
        # Korean straight brow: flatten the arch halfway toward the inner->outer chord, slightly lower the tail
        rise = 0.004 * hd.res        # outer end slightly HIGHER than the inner end (no sad slope)
        for B_ in (U, Lo):
            y_out = B_[0, 1] - rise
            lin = B_[0, 1] + np.linspace(0, 1, len(B_)) * (y_out - B_[0, 1])
            B_[:, 1] = 0.2 * B_[:, 1] + 0.8 * lin
        inner3 = hd.lm3(BROW_UP[s][0])[0]; outer3 = hd.lm3(BROW_UP[s][-1])[0]
        if inner3 is None or outer3 is None: continue
        along = (outer3 - inner3).normalized()
        for _ in range(520):
            t = rng.random() ** 0.9; w = rng.random()
            k = min(59, int(t * 59))
            # slimmer brow: use 85% of the landmark band, tapered at the tail
            taper = 1.0 - 0.55 * t
            wm = 0.5 + (w - 0.5) * taper * 0.62
            x, y = U[k] * (1 - wm) + Lo[k] * wm
            root, nrm = hd.ray(x, y)
            if root is None: continue
            # head strands point up-out at the inner end, then lie along the brow towards the tail
            d = (along * (0.35 + 0.65 * min(1, t * 3)) + up_ax * (0.9 * (1 - min(1, t * 3)) + 0.25 * (0.5 - w))).normalized()
            d = (d - nrm * d.dot(nrm)).normalized()
            L = 0.0055 + 0.002 * rng.random()
            pts = [tuple(root + nrm * 0.0002 + d * L * (i / (NP - 1)) + nrm * 0.0006 * math.sin(math.pi * i / (NP - 1))) for i in range(NP)]
            strands.append(np.array(pts))
    return _hair_obj("Brows", strands, 0.00004, 0.00001, hair_mat("BrowMat", 0.70, 0.18, 0.45), hd)


def build_face_detail(scene, body, rig, parts, render_lm, head_cam):
    hd = Head(scene, body, rig, render_lm, head_cam)
    paint_masks(hd)
    makeup_skin(body.data.materials[0])
    objs = build_eyes(hd, parts)
    objs.append(build_lashes(hd, parts))
    objs.append(build_brows(hd))
    hd.done()
    return objs
