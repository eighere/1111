"""Garments built as offset shells of the body's own faces (so every garment vertex inherits the body's
skin weights exactly), plus a pleated mini skirt from the base-mesh skirt helper, sneakers, and the shoulder bag."""
import math
import numpy as np
import bpy
import bmesh
from mathutils import Vector, Matrix
from body import srgb

import config as _C
SIM_START, SIM_END = _C.FRAME_START - 15, _C.FRAME_END + 3
ARM_BONES = ("shoulder01", "upperarm", "lowerarm", "wrist", "finger", "metacarpal")
HAND_BONES = ("wrist", "finger", "metacarpal")


class BodyData:
    """rest-pose (shape-key mix) geometry of the body in rig space + per-vertex bone weights."""

    def __init__(self, body, rig):
        self.body, self.rig = body, rig
        me = body.data
        mix = body.shape_key_add(name="__mix", from_mix=True)
        self.co = np.array([p.co[:] for p in mix.data])
        body.shape_key_remove(mix)
        tmp = bpy.data.meshes.new("tmp"); tmp.from_pydata(self.co.tolist(), [], [list(p.vertices) for p in me.polygons]); tmp.update()
        self.vn = np.array([v.normal[:] for v in tmp.vertices])
        self.fcent = np.array([p.center[:] for p in tmp.polygons]); self.fn = np.array([p.normal[:] for p in tmp.polygons])
        bpy.data.meshes.remove(tmp)
        self.faces = [list(p.vertices) for p in me.polygons]
        self.s = rig.scale[0]  # rig-space -> world scale
        names = [g.name for g in body.vertex_groups]
        self.gnames = names
        self.w = {}  # vertex -> {group: weight}
        for v in me.vertices:
            self.w[v.index] = {names[g.group]: g.weight for g in v.groups}
        bodyg = body.vertex_groups["body"].index
        self.is_body = np.array([any(g.group == bodyg for g in v.groups) for v in me.vertices])
        self.skirt = np.array([any(names[g.group] == "helper-skirt" for g in v.groups) for v in me.vertices])

    def wsum(self, vi, prefixes):
        return sum(w for g, w in self.w[vi].items() if g.startswith(prefixes))

    def face_w(self, fi, prefixes):
        vs = self.faces[fi]
        return sum(self.wsum(v, prefixes) for v in vs) / len(vs)

    def W(self, z):  # world metres -> rig space
        return z / self.s


def _make_obj(name, verts, faces, mat, rig, weights, parent_body):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    for p in me.polygons: p.use_smooth = True
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.parent = rig
    groups = {}
    for i, wd in enumerate(weights):
        for g, w in wd.items():
            if g.startswith(("helper", "joint", "body", "Left", "Right", "Mid", "Helper", "Joint")) or w <= 0:
                continue
            if g not in groups:
                groups[g] = o.vertex_groups.new(name=g)
            groups[g].add([i], w, "REPLACE")
    am = o.modifiers.new("Armature", "ARMATURE"); am.object = rig
    return o


def _tent(P, co, vn, faces, offset, iters):
    """Laplacian smoothing with a keep-outside constraint: fabric bridges over small body detail (nipples,
    navel, ribs) instead of shrink-wrapping it, but never sinks below 'offset' along the body normal."""
    n = len(P); nb = [set() for _ in range(n)]
    for f in faces:
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]; nb[a].add(b); nb[b].add(a)
    bnd = np.zeros(n, bool)
    ecount = {}
    for f in faces:
        for i in range(len(f)):
            e = tuple(sorted((f[i], f[(i + 1) % len(f)]))); ecount[e] = ecount.get(e, 0) + 1
    for (a, b), c in ecount.items():
        if c == 1: bnd[a] = bnd[b] = True
    idx = [np.array(sorted(x)) for x in nb]
    for _ in range(iters):
        Q = np.array([P[ix].mean(0) if len(ix) else P[i] for i, ix in enumerate(idx)])
        Q[bnd] = P[bnd]
        P = P * 0.4 + Q * 0.6
        d = np.einsum("ij,ij->i", P - co, vn)
        lo = d < offset
        P[lo] += (offset[lo] - d[lo])[:, None] * vn[lo]
    return P


def _sleeve_wrinkles(o, bd):
    """Compression folds at the inner elbow, the wrist (bunched sleeve) and the armpit, as rest-pose displacement
    along the normal (rides the armature afterwards)."""
    rb = bd.rig.data.bones
    me = o.data; me.update()
    co = np.array([v.co[:] for v in me.vertices]); nr = np.array([v.normal[:] for v in me.vertices])
    disp = np.zeros(len(co))
    for sfx in ("L", "R"):
        sh = np.array(rb["upperarm01." + sfx].head_local[:]); el = np.array(rb["lowerarm01." + sfx].head_local[:])
        wr = np.array(rb["lowerarm02." + sfx].tail_local[:])
        a_up = (el - sh) / np.linalg.norm(el - sh); a_lo = (wr - el) / np.linalg.norm(wr - el)
        for J, ax, rad, amp, wl, inner_w in ((el, (a_up + a_lo) / 2, 0.075, 0.0030, 0.017, 0.7),
                                              (wr - a_lo * 0.05, a_lo, 0.06, 0.0022, 0.020, 0.3),
                                              (sh + a_up * 0.06 - np.array([0, 0, 0.035]), a_up, 0.05, 0.0018, 0.022, 0.0)):
            ax = ax / np.linalg.norm(ax)
            d = co - J; t = d @ ax
            radial = d - t[:, None] * ax; rl = np.linalg.norm(radial, axis=1) + 1e-9
            m = np.exp(-(np.linalg.norm(d, axis=1) / rad) ** 2) * (rl < 0.07)
            fwd_in = 0.5 + 0.5 * (radial @ np.array([0.0, -1.0, 0.0])) / rl     # inner elbow faces forward in the A-pose
            ang = np.arctan2(radial[:, 1], radial[:, 2])
            wave = np.sin(2 * np.pi * t / wl + 1.3 * np.sin(2 * ang + 0.7))
            disp += amp * m * ((1 - inner_w) + inner_w * fwd_in) * wave
    for v, dv in zip(me.vertices, disp):
        v.co = Vector(v.co) + Vector(nr[v.index]) * float(dv)
    me.update()


def shell(bd, name, face_ok, offset, thickness, mat, subsurf=1, smooth=0, cuts=(), fcut=None, tent=0):
    sel = [fi for fi in range(len(bd.faces)) if bd.is_body[bd.faces[fi]].all() and face_ok(fi)]
    vids = sorted({v for fi in sel for v in bd.faces[fi]})
    remap = {v: i for i, v in enumerate(vids)}
    off = np.array([offset(v) for v in vids]) if callable(offset) else np.full(len(vids), float(offset))
    verts = (bd.co[vids] + bd.vn[vids] * off[:, None]).tolist()
    if tent:
        lf = [[remap[v] for v in bd.faces[fi]] for fi in sel]
        verts = _tent(np.array(verts), bd.co[vids], bd.vn[vids], lf, off, tent).tolist()
    faces = [[remap[v] for v in bd.faces[fi]] for fi in sel]
    o = _make_obj(name, verts, faces, mat, bd.rig, [bd.w[v] for v in vids], bd.body)
    if cuts:
        _bisect(o, cuts)
    if fcut is not None:
        _iso_cut(o, fcut)
        vids = [v for v in vids if fcut(bd.co[v], bd.w[v]) < 0]
    if smooth:
        pin = o.vertex_groups.new(name="smooth_pin")
        bm = bmesh.new(); bm.from_mesh(o.data)
        dist = {v.index: (0 if v.is_boundary else 99) for v in bm.verts}
        for _ in range(3):
            for e in bm.edges:
                a, b = e.verts
                d = min(dist[a.index], dist[b.index] + 1); dist[a.index] = d
                d = min(dist[b.index], dist[a.index] + 1); dist[b.index] = d
        bm.free()
        for i, d in dist.items():
            pin.add([i], min(1.0, d / 3.0), "REPLACE")
        sm = o.modifiers.new("Smooth", "SMOOTH"); sm.factor = 0.6; sm.iterations = smooth; sm.vertex_group = "smooth_pin"
        o.modifiers.move(len(o.modifiers) - 1, 0)
    if thickness:
        so = o.modifiers.new("Solid", "SOLIDIFY"); so.thickness = thickness; so.offset = 1.0
        o.modifiers.move(len(o.modifiers) - 1, 0)
    if subsurf:
        sb = o.modifiers.new("Sub", "SUBSURF"); sb.levels = 1; sb.render_levels = subsurf
        o.modifiers.move(len(o.modifiers) - 1, 1 if thickness else 0)
    o["src_verts"] = len(vids)
    return o, set(vids)


def fabric(name, rgb, rough=0.8, sheen=0.3, scale=900, bump=0.25, weave=True):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = srgb(*rgb); b.inputs["Roughness"].default_value = rough
    b.inputs["Sheen Weight"].default_value = sheen; b.inputs["Sheen Tint"].default_value = srgb(*[min(255, c + 40) for c in rgb])
    b.inputs["Specular IOR Level"].default_value = 0.3
    tc = nt.nodes.new("ShaderNodeTexCoord")
    if weave:
        wv = nt.nodes.new("ShaderNodeTexWave"); wv.inputs["Scale"].default_value = scale; wv.wave_type = "BANDS"
        wv.inputs["Distortion"].default_value = 2.0; nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
        src = wv.outputs["Fac"]
    else:
        nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale; nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        src = nz.outputs["Fac"]
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = 0.0005
    nt.links.new(src, bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    nz2 = nt.nodes.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 40; nt.links.new(tc.outputs["Object"], nz2.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = srgb(*[int(c * 0.95) for c in rgb]); ramp.color_ramp.elements[1].color = srgb(*[min(255, int(c * 1.03)) for c in rgb])
    nt.links.new(nz2.outputs["Fac"], ramp.inputs["Fac"]); nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    return m


def build_garments(body, rig):
    bd = BodyData(body, rig)
    W = bd.W
    co, fc, fn = bd.co, bd.fcent, bd.fn
    mats = {
        "top": fabric("TopCotton", (236, 234, 228), rough=0.7, sheen=0.2, scale=1400, bump=0.12),
        "jacket": fabric("JacketFleece", (122, 123, 128), rough=0.88, sheen=0.25, scale=300, bump=0.3, weave=False),
        "skirt": melange("SkirtMelange", (70, 71, 75)),
    }
    out = {}
    # --- crop top (strapless sweetheart bustier): smooth implicit edges
    def top_ok(fi):
        x, y, z = fc[fi]
        if bd.face_w(fi, ARM_BONES) > 0.25 or bd.face_w(fi, ("neck", "head")) > 0.2:
            return False
        return W(1.06) < z < W(1.31)
    def top_f(c, wd):
        x, y, z = c[0] * bd.s, c[1] * bd.s, c[2] * bd.s
        fr = min(1.0, max(0.0, -y / 0.06 + 0.5))
        ztop = 1.262 + 0.012 * math.exp(-((abs(x) - 0.068) / 0.035) ** 2) - 0.034 * math.exp(-(x / 0.024) ** 2)
        ztop = ztop * fr + 1.245 * (1 - fr)
        return max(1.085 - z, z - ztop)
    out["top"], top_v = shell(bd, "CropTop", top_ok, 0.006, 0.0025, mats["top"], smooth=10, fcut=top_f, tent=60)
    # --- cropped zip jacket: torso + sleeves, open front, stand collar
    def jacket_ok(fi):
        x, y, z = fc[fi]
        arm = bd.face_w(fi, ARM_BONES); hand = bd.face_w(fi, HAND_BONES)
        if hand > 0.35 or bd.face_w(fi, ("head",)) > 0.1:
            return False
        if arm > 0.35:
            return True
        return W(1.04) < z < W(1.47)
    def jk_f(c, wd):
        x, y, z = c[0] * bd.s, c[1] * bd.s, c[2] * bd.s
        arm = sum(w for k, w in wd.items() if k.startswith(ARM_BONES))
        if arm > 0.5:
            return -1.0
        t = min(1.0, max(0.0, (z - 1.20) / 0.22)); t = t * t * (3 - 2 * t)
        opening = 0.076 - 0.026 * t
        f_open = (opening - abs(x)) if y < -0.02 else -1.0
        bk = min(1.0, max(0.0, y / 0.05 + 0.5))
        f_col = z - (1.432 + 0.03 * bk)
        f_hem = 1.068 - z
        return max(f_open, f_col, f_hem)
    jk_off = lambda v: 0.010 - 0.0045 * min(1.0, max(0.0, (bd.wsum(v, ARM_BONES) - 0.3) / 0.5))   # fitted sleeves
    out["jacket"], jk_v = shell(bd, "Jacket", jacket_ok, jk_off, 0.0035, mats["jacket"], smooth=8, fcut=jk_f, tent=40)
    _sleeve_wrinkles(out["jacket"], bd)
    _jacket_bands(out["jacket"], bd)
    # --- pleated mini skirt from the skirt helper
    out["skirt"] = skirt_from_helper(bd, mats["skirt"])
    # --- sneakers
    out.update(sneakers(bd))
    # hide body skin fully covered by clothes (prevents poke-through when deforming)
    hide = set()
    hide |= {v for v in _interior(bd, top_v, 1) if co[v][2] > W(1.15)}
    jk_safe = {v for v in jk_v if co[v][2] > W(1.12) and co[v][2] < W(1.38) and not (co[v][1] < 0 and abs(co[v][0]) < W(0.11))}
    hide |= _interior(bd, jk_safe, 2)
    zs = co[:, 2]
    hide |= {i for i in range(len(co)) if bd.is_body[i] and W(0.80) < zs[i] < W(0.918) and abs(co[i][0]) < W(0.2) and bd.wsum(i, ARM_BONES) < 0.1}
    hide |= {i for i in range(len(co)) if bd.is_body[i] and zs[i] < W(0.045)}
    g = body.vertex_groups["body"]
    g.remove(list(hide))
    print("garments:", {k: len(v.data.vertices) for k, v in out.items() if hasattr(v, "data") and hasattr(v.data, "vertices")}, "hidden skin verts", len(hide))
    return out


def _bisect(o, cuts):
    """cuts: list of (plane_co, plane_no, face_filter(center)->bool). Removes geometry on +normal side."""
    bm = bmesh.new(); bm.from_mesh(o.data)
    dl = bm.verts.layers.deform.verify()
    for co, no, flt in cuts:
        geom = [f for f in bm.faces if flt(f.calc_center_median())]
        gv = {v for f in geom for v in f.verts}; ge = {e for f in geom for e in f.edges}
        if not geom:
            continue
        res = bmesh.ops.bisect_plane(bm, geom=list(gv) + list(ge) + geom, plane_co=co, plane_no=no, clear_outer=True)
        # new verts: copy deform weights from an edge neighbour
        for v in bm.verts:
            if not v[dl] and v.link_edges:
                for e in v.link_edges:
                    ov = e.other_vert(v)
                    if ov[dl]:
                        for k, w in ov[dl].items():
                            v[dl][k] = w
                        break
    bm.to_mesh(o.data); bm.free()


def melange(name, rgb):
    """charcoal melange suiting: twill bump + fine two-tone heather fibres."""
    m = fabric(name, rgb, rough=0.78, sheen=0.2, scale=900, bump=0.25)
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 2200.0; n.inputs["Detail"].default_value = 2
    mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.0, 1.0, 6.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"]); nt.links.new(mp.outputs["Vector"], n.inputs["Vector"])
    r = nt.nodes.new("ShaderNodeValToRGB"); r.color_ramp.elements[0].position = 0.42; r.color_ramp.elements[1].position = 0.6
    r.color_ramp.elements[0].color = srgb(*[int(c * 0.72) for c in rgb]); r.color_ramp.elements[1].color = srgb(*[min(255, int(c * 1.35)) for c in rgb])
    nt.links.new(n.outputs["Fac"], r.inputs["Fac"]); nt.links.new(r.outputs["Color"], b.inputs["Base Color"])
    return m


def _jacket_bands(o, bd):
    """per-vertex distances to the front opening (zipper) and to hem/cuff/collar edges (rib knit), stored as
    attributes and used by the jacket material: silver zipper teeth + dark tape, ribbed bands."""
    from mathutils.kdtree import KDTree
    me = o.data; bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    S = bd.s
    zipv, ribv = [], []
    for v in bm.verts:
        if not v.is_boundary: continue
        x, y, z = (c * S for c in v.co)
        if y < -0.015 and abs(x) < 0.11 and 1.08 < z < 1.425:
            zipv.append(v.co.copy())
        else:
            ribv.append(v.co.copy())
    bm.free()
    def dist(pts):
        if not pts: return [1.0] * len(me.vertices)
        kd = KDTree(len(pts))
        for i, p in enumerate(pts): kd.insert(p, i)
        kd.balance()
        return [kd.find(v.co)[2] * S for v in me.vertices]
    for nm, pts in (("d_zip", zipv), ("d_rib", ribv)):
        a = me.attributes.new(nm, "FLOAT", "POINT"); a.data.foreach_set("value", dist(pts))
    m = o.data.materials[0]; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    out = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    az = nt.nodes.new("ShaderNodeAttribute"); az.attribute_name = "d_zip"
    ar = nt.nodes.new("ShaderNodeAttribute"); ar.attribute_name = "d_rib"
    def band(src, lo, hi):
        mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = lo; mr.inputs["From Max"].default_value = hi
        mr.inputs["To Min"].default_value = 1.0; mr.inputs["To Max"].default_value = 0.0
        nt.links.new(src.outputs["Fac"], mr.inputs["Value"]); return mr
    teeth = band(az, 0.0045, 0.0055); tape = band(az, 0.010, 0.0115); rib = band(ar, 0.024, 0.027)
    # rib knit: darker + vertical ribs bump
    wv = nt.nodes.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "X"; wv.inputs["Scale"].default_value = 260.0
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
    bc_old = b.inputs["Base Color"].links[0].from_socket
    mixc = nt.nodes.new("ShaderNodeMix"); mixc.data_type = "RGBA"
    nt.links.new(rib.outputs["Result"], mixc.inputs["Factor"]); nt.links.new(bc_old, mixc.inputs[6])
    mixc.inputs[7].default_value = srgb(104, 105, 110)
    mixt = nt.nodes.new("ShaderNodeMix"); mixt.data_type = "RGBA"
    nt.links.new(tape.outputs["Result"], mixt.inputs["Factor"]); nt.links.new(mixc.outputs[2], mixt.inputs[6])
    mixt.inputs[7].default_value = srgb(70, 71, 75)
    nt.links.new(mixt.outputs[2], b.inputs["Base Color"])
    nrm_old = b.inputs["Normal"].links[0].from_socket
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = 0.0008
    mm = nt.nodes.new("ShaderNodeMath"); mm.operation = "MULTIPLY"
    nt.links.new(wv.outputs["Fac"], mm.inputs[0]); nt.links.new(rib.outputs["Result"], mm.inputs[1])
    nt.links.new(mm.outputs[0], bp.inputs["Height"]); nt.links.new(nrm_old, bp.inputs["Normal"]); bp.inputs["Strength"].default_value = 0.6
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    # zipper teeth: metal shader mixed on top
    metal = nt.nodes.new("ShaderNodeBsdfPrincipled")
    metal.inputs["Base Color"].default_value = (0.75, 0.75, 0.77, 1); metal.inputs["Metallic"].default_value = 1.0
    metal.inputs["Roughness"].default_value = 0.28
    tw = nt.nodes.new("ShaderNodeTexWave"); tw.wave_type = "BANDS"; tw.bands_direction = "Z"; tw.inputs["Scale"].default_value = 420.0
    nt.links.new(tc.outputs["Object"], tw.inputs["Vector"])
    bpz = nt.nodes.new("ShaderNodeBump"); bpz.inputs["Strength"].default_value = 0.8; bpz.inputs["Distance"].default_value = 0.0006
    nt.links.new(tw.outputs["Fac"], bpz.inputs["Height"]); nt.links.new(bpz.outputs["Normal"], metal.inputs["Normal"])
    ms = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(teeth.outputs["Result"], ms.inputs["Fac"]); nt.links.new(b.outputs[0], ms.inputs[1]); nt.links.new(metal.outputs[0], ms.inputs[2])
    nt.links.new(ms.outputs[0], out.inputs["Surface"])


def _iso_cut(o, fcut, subdiv=2):
    """subdivide, then cut along the zero set of fcut(rest_co, weights) (positive side removed): the plane-bisect
    trick is run in 'f-space' while the real positions ride along in a float-vector layer."""
    bm = bmesh.new(); bm.from_mesh(o.data)
    dl = bm.verts.layers.deform.verify()
    names = {g.index: g.name for g in o.vertex_groups}
    for _ in range(subdiv):
        bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=1, use_grid_fill=True, smooth=0.5)
    org = bm.verts.layers.float_vector.new("orig")
    M = o.matrix_world  # rig-space data -> the fcut works in rig space (same as bd.co)
    for v in bm.verts:
        v[org] = v.co.copy()
        wd = {names[k]: w for k, w in v[dl].items()}
        v.co = Vector((fcut(np.array(v.co), wd), 0.0, 0.0))
    bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces), plane_co=(0, 0, 0), plane_no=(1, 0, 0), clear_outer=True)
    for v in bm.verts:
        v.co = v[org]
        if not v[dl] and v.link_edges:
            for e in v.link_edges:
                ov = e.other_vert(v)
                if ov[dl]:
                    for k, w in ov[dl].items(): v[dl][k] = w
                    break
    bm.verts.layers.float_vector.remove(org)
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(o.data); bm.free()
    for p in o.data.polygons: p.use_smooth = True


def _interior(bd, vset, rings):
    """vertices of vset not on the selection boundary (shrunk by 'rings')."""
    inner = set(vset)
    for _ in range(rings + 1):
        border = set()
        for f in bd.faces:
            if any(v in inner for v in f) and not all(v in inner for v in f):
                border |= set(f)
        inner -= border
    return inner


def skirt_from_helper(bd, mat):
    """pleated mini skirt: cross-section = body hull (no arms) per height, made monotonic so it flares."""
    W = bd.W
    co = bd.co
    torso = np.array([bd.is_body[i] and bd.wsum(i, ARM_BONES) < 0.05 for i in range(len(co))])
    P = co[torso]
    waist, hem = W(0.940), W(0.665)
    cy = float(np.mean(P[(P[:, 2] > hem) & (P[:, 2] < waist)][:, 1]))
    NA, NZ, PLEATS = 200, 16, 20
    ang = np.arctan2(P[:, 1] - cy, P[:, 0]); rad = np.hypot(P[:, 0], P[:, 1] - cy)
    R = np.zeros((NZ + 1, NA))
    from scipy.spatial import ConvexHull
    A = np.array([-math.pi + 2 * math.pi * j / NA for j in range(NA)])
    D = np.stack([np.cos(A), np.sin(A)], 1)
    for k in range(NZ + 1):
        z = waist - (waist - hem) * k / NZ
        band = np.abs(P[:, 2] - z) < W(0.02)
        Q = np.stack([P[band, 0], P[band, 1] - cy], 1)
        hull = Q[ConvexHull(Q).vertices]
        E0, E1 = hull, np.roll(hull, -1, 0)
        for j in range(NA):  # ray from centre vs hull edges
            d = D[j]; best = 0.0
            for p0, p1 in zip(E0, E1):
                e = p1 - p0; den = d[0] * (-e[1]) - d[1] * (-e[0])
                if abs(den) < 1e-12: continue
                tt = (p0[0] * (-e[1]) - p0[1] * (-e[0])) / den
                uu = (d[0] * p0[1] - d[1] * p0[0]) / den
                if tt > 0 and 0 <= uu <= 1: best = max(best, tt)
            R[k, j] = best
    for j in range(NA):  # fill gaps and enforce flare (non-decreasing downwards)
        for k in range(1, NZ + 1):
            R[k, j] = max(R[k, j], R[k - 1, j])
    R = np.maximum(R, 1e-3)
    from scipy.ndimage import uniform_filter1d
    R = uniform_filter1d(R, 9, axis=1, mode="wrap")
    verts, faces, weights = [], [], []
    for k in range(NZ + 1):
        z = waist - (waist - hem) * k / NZ
        t = k / NZ
        for j in range(NA):
            a = -math.pi + 2 * math.pi * j / NA
            u = (PLEATS * a / (2 * math.pi)) % 1.0
            saw = (u if u < 0.8 else (1 - u) * 4) - 0.4   # knife pleat profile
            rr = (R[k, j] + W(0.006)) * (1 + 0.08 * t ** 1.2) + W(0.007 + 0.020 * t) * saw
            verts.append((rr * math.cos(a), cy + rr * math.sin(a), z))
            front = max(0.0, -math.sin(a))
            legw = 0.35 * t ** 1.2 * (0.30 + 0.70 * front)
            fl = min(1.0, max(0.0, 0.5 + math.cos(a) * 1.4)); fr = 1.0 - fl
            wd = {"root": 1 - legw}
            for side, fs in (("L", fl), ("R", fr)):
                if fs > 0:
                    wd[f"upperleg01.{side}"] = legw * fs * 0.3
                    wd[f"upperleg02.{side}"] = legw * fs * 0.7
            weights.append(wd)
    for k in range(NZ):
        for j in range(NA):
            a0 = k * NA + j; a1 = k * NA + (j + 1) % NA
            faces.append([a0, a1, a1 + NA, a0 + NA])
    o = _make_obj("Skirt", verts, faces, mat, bd.rig, weights, bd.body)
    # sharp knife-pleat folds: crease the vertical edges on the fold columns (survives the subsurf)
    per = NA // PLEATS
    fold_cols = {j for j in range(NA) if j % per in (0, int(round(0.8 * per)))}
    cr = o.data.attributes.get("crease_edge") or o.data.attributes.new("crease_edge", "FLOAT", "EDGE")
    vals = np.zeros(len(o.data.edges), np.float32)
    for e in o.data.edges:
        a, b = e.vertices
        if a % NA == b % NA and a % NA in fold_cols:
            vals[e.index] = 0.85
    cr.data.foreach_set("value", vals)
    pin = o.vertex_groups.new(name="pin")
    for k in range(NZ + 1):
        w = 1.0 if k <= 2 else max(0.0, 1.0 - (k - 2) / 5.0) ** 1.5
        pin.add([k * NA + j for j in range(NA)], w, "REPLACE")
    # waistband: smooth tube without pleats sitting on the top edge
    bv, bf, bw = [], [], []
    for k, (z, dr) in enumerate(((waist + W(0.012), 0.004), (waist - W(0.022), 0.008))):
        for j in range(NA):
            a = -math.pi + 2 * math.pi * j / NA
            rr = R[0, j] + W(0.005) + W(dr * 0.5)
            bv.append((rr * math.cos(a), cy + rr * math.sin(a), z)); bw.append({"root": 1.0})
    for j in range(NA):
        bf.append([j, (j + 1) % NA, (j + 1) % NA + NA, j + NA])
    wb = _make_obj("Waistband", bv, bf, mat, bd.rig, bw, bd.body)
    m1 = wb.modifiers.new("Solid", "SOLIDIFY"); m1.thickness = 0.005; m1.offset = 1.0
    m2 = wb.modifiers.new("Sub", "SUBSURF"); m2.levels = 1; m2.render_levels = 2
    o["waistband"] = wb.name
    # cloth: waist pinned (follows the armature), hem free; collides with the body
    cl = o.modifiers.new("Cloth", "CLOTH")
    st = cl.settings
    st.quality = 8; st.mass = 0.12; st.air_damping = 1.5
    st.tension_stiffness = 40; st.compression_stiffness = 40; st.shear_stiffness = 20; st.bending_stiffness = 10.0
    st.tension_damping = 8; st.compression_damping = 8; st.bending_damping = 1.0
    st.vertex_group_mass = "pin"; st.pin_stiffness = 4.0
    cs = cl.collision_settings
    cs.use_collision = True; cs.distance_min = 0.006; cs.collision_quality = 4; cs.use_self_collision = False
    cl.point_cache.frame_start = SIM_START; cl.point_cache.frame_end = SIM_END
    so = o.modifiers.new("Solid", "SOLIDIFY"); so.thickness = 0.004; so.offset = 1.0
    sb = o.modifiers.new("Sub", "SUBSURF"); sb.levels = 1; sb.render_levels = 2
    if "Collision" not in [m.type for m in bd.body.modifiers]:
        co_ = bd.body.modifiers.new("Collision", "COLLISION")
        bd.body.collision.thickness_outer = 0.008; bd.body.collision.cloth_friction = 2.0
    return o


def sneakers(bd):
    """lofted sneaker per foot: cross-sections sampled from the foot mesh along its length (no toe lobes)."""
    W = bd.W
    from bag import leather
    up = leather("SneakerLeather", (242, 241, 237), rough=0.42)
    solem = fabric("SneakerSole", (214, 208, 192), rough=0.7, sheen=0.0, scale=200, bump=0.05, weave=False)
    lace = fabric("Lace", (212, 212, 208), rough=0.8, sheen=0.2, scale=1500, bump=0.1)
    out = {}
    co = bd.co
    for side in ("L", "R"):
        idx = [i for i in range(len(co)) if bd.is_body[i] and co[i][2] < W(0.11) and bd.wsum(i, ("foot." + side, "toe")) + bd.wsum(i, ("lowerleg02." + side,)) > 0.5
               and (co[i][0] > 0) == (side == "L")]
        P = co[idx]
        y0, y1 = P[:, 1].min() - W(0.004), P[:, 1].max() + W(0.010)   # toe (-y) .. heel (+y)
        NS, NA = 28, 28
        verts, faces, wts = [], [], []
        from mathutils.kdtree import KDTree
        kd = KDTree(len(idx))
        for k, i in enumerate(idx): kd.insert(co[i], k)
        kd.balance()
        prm = []
        for k in range(NS + 1):
            y = y0 + (y1 - y0) * k / NS
            band = np.abs(P[:, 1] - y) < W(0.015)
            Q = P[band] if band.sum() > 3 else P[np.argsort(np.abs(P[:, 1] - y))[:8]]
            prm.append(((Q[:, 0].min() + Q[:, 0].max()) / 2, (Q[:, 0].max() - Q[:, 0].min()) / 2 + W(0.005), Q[:, 2].max() + W(0.007)))
        prm = np.array(prm)
        from scipy.ndimage import uniform_filter1d
        prm = uniform_filter1d(prm, 7, axis=0, mode="nearest")
        def endr(t):   # rounded toe / heel in plan view
            e = min(1.0, t / 0.16, (1 - t) / 0.10)
            return math.sqrt(max(0.0, 1 - (1 - max(0.0, e)) ** 2))
        def spring(t):  # toe spring (front lifts)
            return W(0.012) * max(0.0, (0.25 - t) / 0.25) ** 2
        SOLE_H = W(0.021)
        def wfx(k):
            return wts_at(prm[k][0], y0 + (y1 - y0) * k / NS, W(0.03))
        def wts_at(x, y, z):
            _, nk, _ = kd.find((x, y, z)); return bd.w[idx[nk]]
        # --- sole: rounded-rect cross-section slab following the plan outline
        sv, sw_ = [], []
        for k in range(NS + 1):
            t = k / NS; y = y0 + (y1 - y0) * t; xc, hw, top = prm[k]
            hw2 = (hw + W(0.006)) * (0.30 + 0.70 * endr(t))
            for j in range(NA):
                a_ = 2 * math.pi * j / NA
                cx, cz = math.cos(a_), math.sin(a_)
                ex = math.copysign(abs(cx) ** 0.25, cx); ez = math.copysign(abs(cz) ** 0.25, cz)
                sv.append((xc + ex * hw2, y, spring(t) + SOLE_H / 2 + ez * SOLE_H / 2)); sw_.append(wts_at(xc, y, W(0.03)))
        sfaces = []
        for k in range(NS):
            for j in range(NA):
                a0 = k * NA + j; a1 = k * NA + (j + 1) % NA
                sfaces.append([a0, a1, a1 + NA, a0 + NA])
        sfaces.append(list(range(NA))[::-1]); sfaces.append([NS * NA + j for j in range(NA)])
        so = _make_obj("SneakerSole_" + side, sv, sfaces, solem, bd.rig, sw_, bd.body)
        sb = so.modifiers.new("Sub", "SUBSURF"); sb.levels = 1; sb.render_levels = 2
        so.modifiers.move(len(so.modifiers) - 1, 0)
        # --- upper: D-shaped section on top of the sole, open collar at the heel half
        for k in range(NS + 1):
            t = k / NS; y = y0 + (y1 - y0) * t; xc, hw, top = prm[k]
            hw2 = (hw + W(0.002)) * (0.25 + 0.75 * endr(t))
            base = spring(t) + SOLE_H * 0.7
            # height above sole: low toe box -> instep -> collar
            h = W(0.030) + W(0.052) * min(1.0, max(0.0, (t - 0.10) / 0.45)) ** 1.1
            h = max(h, top - base + W(0.006)) if t < 0.62 else h
            h *= (0.45 + 0.55 * endr(t))
            for j in range(NA):
                a_ = 2 * math.pi * j / NA
                cx, cz = math.cos(a_), math.sin(a_)
                if cz >= 0:   # dome
                    ex = math.copysign(abs(cx) ** 0.45, cx); z = base + h * (cz ** 0.55)
                else:         # flat bottom tucked into the sole
                    ex = math.copysign(abs(cx) ** 0.2, cx); z = base + cz * W(0.004)
                verts.append((xc + ex * hw2, y, z)); wts.append(wts_at(xc, y, W(0.03)))
        for k in range(NS):
            for j in range(NA):
                a0 = k * NA + j; a1 = k * NA + (j + 1) % NA
                # ankle opening: drop the top faces of the rear part
                tk = (k + 0.5) / NS; ang = 2 * math.pi * (j + 0.5) / NA
                if tk > 0.72 and math.sin(ang) > 0.62:
                    continue
                faces.append([a0, a1, a1 + NA, a0 + NA])
        faces.append(list(range(NA))[::-1])
        o = _make_obj("Sneaker_" + side, verts, faces, up, bd.rig, wts, bd.body)
        so2 = o.modifiers.new("Solid", "SOLIDIFY"); so2.thickness = W(0.004); so2.offset = -1.0
        sb = o.modifiers.new("Sub", "SUBSURF"); sb.levels = 1; sb.render_levels = 2
        # --- laces: thin bars across the instep
        lv, lf, lw = [], [], []
        for n in range(5):
            t = 0.40 + n * 0.055; k = int(round(t * NS)); y = y0 + (y1 - y0) * t; xc, hw, top = prm[k]
            vi = [p for p in range(k * NA, k * NA + NA)]
            ztop = max(verts[p][2] for p in vi) + W(0.003)
            for dx, dz in ((-1, 0), (1, 0), (1, 1), (-1, 1)):
                lv.append((xc + dx * hw * 0.45, y, ztop - W(0.004) + dz * W(0.004)))
            for dx, dz in ((-1, 0), (1, 0), (1, 1), (-1, 1)):
                lv.append((xc + dx * hw * 0.45, y + W(0.008), ztop - W(0.004) + dz * W(0.004)))
            b0 = n * 8
            lf += [[b0, b0 + 1, b0 + 2, b0 + 3], [b0 + 4, b0 + 7, b0 + 6, b0 + 5], [b0, b0 + 4, b0 + 5, b0 + 1],
                   [b0 + 1, b0 + 5, b0 + 6, b0 + 2], [b0 + 2, b0 + 6, b0 + 7, b0 + 3], [b0 + 3, b0 + 7, b0 + 4, b0]]
            lw += [wts_at(xc, y, W(0.03))] * 8
        la = _make_obj("Laces_" + side, lv, lf, lace, bd.rig, lw, bd.body)
        out["laces_" + side] = la
        out["sneaker_" + side] = o; out["sole_" + side] = so
    return out


def bake_cloth(scene):
    """bake every cloth cache in memory (protects it from depsgraph resets when cameras are added later)."""
    import time
    t = time.time()
    with bpy.context.temp_override(scene=scene):
        bpy.ops.ptcache.bake_all(bake=True)
    print(f"cloth baked {time.time() - t:.1f}s")
