"""Long wavy light-brown hair with a centre part and see-through bangs, grown as curve strands from the
scalp and collided (BVH push-out) against the posed body + clothes; parented rigidly to the head bone."""
import math, random
import numpy as np
import bpy
import bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from body import srgb


def _world_mesh(obj, dg):
    ev = obj.evaluated_get(dg); me = ev.to_mesh()
    V = [obj.matrix_world @ v.co for v in me.vertices]; F = [list(p.vertices) for p in me.polygons]
    ev.to_mesh_clear(); return V, F


def build_hair(scene, body, rig, colliders, n_strands=22000, n_bangs=1300, seed=3):
    rnd = random.Random(seed); np.random.seed(seed)
    dg = bpy.context.evaluated_depsgraph_get()
    V, F = [], []
    for o in [body] + colliders:
        v, f = _world_mesh(o, dg); off = len(V); V += v; F += [[i + off for i in p] for p in f]
    bvh = BVHTree.FromPolygons(V, F)
    hb = rig.pose.bones["head"]; HM = rig.matrix_world @ hb.matrix
    up = (HM.to_3x3() @ Vector((0, 1, 0))).normalized()       # bone Y axis = head up
    c = HM.translation + up * 0.085
    fwd = Vector((0, -1, 0)); fwd = (fwd - up * fwd.dot(up)).normalized()
    side = up.cross(fwd).normalized() * -1   # +x side
    # scalp faces (evaluated body, head region, above the hairline)
    ev = body.evaluated_get(dg); me = ev.to_mesh()
    bm = bmesh.new(); bm.from_mesh(me); ev.to_mesh_clear()
    bm.transform(body.matrix_world); bm.faces.ensure_lookup_table()
    scalp = []
    for fa in bm.faces:
        p = fa.calc_center_median(); d = p - c
        u, fw, s = d.dot(up), d.dot(fwd), d.dot(side)
        if d.length > 0.16:
            continue
        hairline = -0.075 + 0.122 * max(0.0, min(1.0, (fw + 0.02) / 0.09)) - 0.03 * min(1.0, abs(s) / 0.08) * (fw > 0)
        if u > hairline and not (abs(s) > 0.068 and u < 0.0 and fw > -0.04):
            scalp.append(fa)
    areas = np.array([f.calc_area() for f in scalp]); cum = np.cumsum(areas) / areas.sum()
    print("scalp faces", len(scalp))
    _scalp_paint(body, scalp, bm)
    # face exclusion zone: per height slice, the half-width of the face surface in front of the ears
    nb = len(body.data.vertices)
    Vb = np.array([tuple(v) for v in V[:nb]]); D = Vb - np.array(c)
    U = D @ np.array(up); FW = D @ np.array(fwd); S = D @ np.array(side)
    near = np.linalg.norm(D, axis=1) < 0.24
    cm = near & (FW > 0.05) & (np.abs(S) < 0.015)
    u_chin = float(U[cm].min()) if cm.any() else -0.17
    bins = np.arange(u_chin - 0.04, 0.03, 0.01)
    wf_tab = []
    for b0 in bins:
        m = near & (FW > 0.0) & (U >= b0) & (U < b0 + 0.01)
        wf_tab.append(float(np.percentile(np.abs(S[m]), 98)) + 0.009 if m.sum() > 5 else 0.07)
    print("face zone u_chin %.3f  half-widths" % u_chin, np.round(wf_tab, 3))
    U_TOP = -0.015

    def face_clear(q, part=1.0, st=None):
        # st: per-strand sticky side, so consecutive points never flip sides (no strands across the face)
        d = q - c; u = d.dot(up); fw = d.dot(fwd)
        if fw < -0.012 or u > U_TOP or u < u_chin - 0.035:
            return q
        w = float(np.interp(u, bins + 0.005, wf_tab)); sv = d.dot(side)
        if abs(sv) >= w:
            if st is not None and st[0] is None:
                st[0] = math.copysign(1.0, sv)
            return q
        if st is not None and st[0] is not None:
            sg = st[0]
        else:
            sg = math.copysign(1.0, sv) if abs(sv) > 0.004 else part
            if st is not None:
                st[0] = sg
        return q + side * (sg * w - sv)

    def sample_root():
        fa = scalp[int(np.searchsorted(cum, rnd.random()))]
        vs = [v.co for v in fa.verts]
        a, b = rnd.random(), rnd.random()
        if a + b > 1: a, b = 1 - a, 1 - b
        p = vs[0] + (vs[1] - vs[0]) * a + (vs[-1] - vs[0]) * b
        return p, fa.normal.copy()

    def push_out(p, margin):
        loc, nrm, idx, dist = bvh.find_nearest(p, margin + 0.03)
        if loc is None:
            return p
        dvec = p - loc
        if dvec.dot(nrm) < 0 or dvec.length < margin:
            return loc + nrm * margin
        return p

    strands = []
    G = Vector((0, 0, -1))
    from scipy.spatial import cKDTree
    guides = np.array([tuple(sample_root()[0]) for _ in range(420)]); gtree = cKDTree(guides)
    n_clumps = 420
    clump_phase = [rnd.random() * 6.28 for _ in range(n_clumps)]
    for i in range(n_strands):
        p, n = sample_root()
        d = p - c; s = d.dot(side); fw = d.dot(fwd); u = d.dot(up)
        part = 1.0 if s >= 0 else -1.0
        pw = max(0.0, min(1.0, (fw + 0.05) / 0.07))
        tang = (-up * 0.8 + side * part * (0.55 if u > 0.06 else 0.15) * pw - fwd * (0.15 + 0.5 * (1 - pw) * (u > 0.02)))
        tang = (tang - n * tang.dot(n)).normalized()
        margin = 0.0018 + 0.0035 * rnd.random() ** 2
        length = (0.40 if fw > -0.02 else 0.50) * (0.9 + 0.2 * rnd.random())
        front_bias = 1.0 if (fw > -0.035 and abs(s) > 0.03) else 0.0
        pts = [p + n * 0.001]
        q = p + n * margin * 0.5; dd = tang; step = 0.012
        L = 0.0; st = [None]
        while L < length:
            if q.z < c.z - 0.36 and (q - c).dot(fwd) > -0.04:
                break                       # don't hang down over the belly
            dq = q - c; steer = Vector((0, 0, 0))
            if dq.dot(fwd) > -0.02 and U_TOP - 0.01 < dq.dot(up) < 0.06 and abs(dq.dot(side)) < 0.08:
                steer = side * (math.copysign(1.0, dq.dot(side)) if abs(dq.dot(side)) > 0.004 else part) * 0.35
            dd = (dd * 0.8 + G * 0.2 + steer + fwd * 0.04 * front_bias * (q.z < c.z - 0.08)).normalized()
            q = q + dd * step; q = face_clear(push_out(q, margin), part, st)
            dd = (q - pts[-1]).normalized() if (q - pts[-1]).length > 1e-6 else dd
            pts.append(q.copy()); L += step
        strands.append((pts, int(gtree.query(tuple(p))[1]), margin, part))
    # see-through bangs: ~22 thin clumps across the forehead, tips converge per clump, ending just above the brows
    brow_z = c.z - 0.026
    NCL = 13
    cl_tip = {}
    for i in range(n_bangs):
        # roots gathered around each clump's centre line (gaps of bare forehead between clumps)
        k = rnd.randrange(NCL); kc = ((k + 0.5) / NCL * 2 - 1) * 0.062
        for _ in range(200):
            p, n = sample_root(); d = p - c
            if d.dot(fwd) > 0.03 and abs(d.dot(side) - kc) < 0.0022:
                break
        sx = d.dot(side)
        pts = [p + n * 0.001]; q = p.copy(); dd = (fwd * 0.85 - up * 0.25 + side * sx * 1.5).normalized()
        end_z = brow_z + 0.004 * rnd.random() + 0.006 * (abs(sx) / 0.062) ** 2
        while q.z > end_z and len(pts) < 45:
            dd = (dd + G * 0.20).normalized(); q = push_out(q + dd * 0.006, 0.003 + 0.004 * rnd.random())
            pts.append(q.copy())
        if len(pts) < 4:
            continue
        cl_tip.setdefault(k, []).append(pts)
    for k, grp in cl_tip.items():
        tip = sum((g[-1] for g in grp), Vector()) / len(grp)
        for g in grp:
            m = len(g); out_ = []
            for j, q in enumerate(g):
                w = 0.92 * (j / (m - 1)) ** 0.9
                out_.append(q.lerp(tip + (g[-1] - tip) * 0.25, w))
            strands.append((out_, -1, 0.0, 0.0))
    # waves + clumping, resample to fixed point count
    NP = 40
    out = []
    centers = {}
    for pts, cl, _, _p in strands:
        if cl >= 0:
            centers.setdefault(cl, []).append(pts)
    clump_path = {}
    for cl, lst in centers.items():
        ref = lst[0]
        clump_path[cl] = ref
    for pts, cl, _, prt in strands:
        P = np.array([tuple(v) for v in pts])
        seg = np.linalg.norm(np.diff(P, axis=0), axis=1); s_ = np.concatenate([[0], np.cumsum(seg)]); Ltot = s_[-1] or 1e-6
        ts = np.linspace(0, Ltot, NP)
        R = np.stack([np.interp(ts, s_, P[:, k]) for k in range(3)], 1)
        if cl >= 0:
            ref = np.array([tuple(v) for v in clump_path[cl]])
            sr = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ref, axis=0), axis=1))])
            Rr = np.stack([np.interp(np.minimum(ts, sr[-1]), sr, ref[:, k]) for k in range(3)], 1)
            w = np.clip((ts / Ltot - 0.15) / 0.6, 0, 1) ** 1.2 * 0.85
            R = R * (1 - w[:, None]) + Rr * w[:, None]
            # S-waves in the plane perpendicular to the strand and the head radial
            for k in range(1, NP):
                tan = R[min(k + 1, NP - 1)] - R[k - 1]; tan /= np.linalg.norm(tan) + 1e-9
                rad = R[k] - np.array(c); rad /= np.linalg.norm(rad) + 1e-9
                perp = np.cross(tan, rad); perp /= np.linalg.norm(perp) + 1e-9
                tt = ts[k] / Ltot
                amp = 0.024 * np.clip((tt - 0.28) / 0.35, 0, 1)
                R[k] += perp * amp * math.sin(ts[k] / 0.15 * 2 * math.pi + clump_phase[cl])
                R[k] += rad * 0.008 * amp / 0.024 * math.cos(ts[k] / 0.15 * 2 * math.pi + clump_phase[cl])
        tt_ = np.linspace(0, 1, NP)[:, None]
        jit = np.cumsum(np.random.normal(0, 0.00124, (NP, 3)), 0) * tt_
        if np.random.rand() < 0.008 and cl >= 0 and (Vector(R[0]) - c).dot(fwd) < -0.02:   # flyaway (none at the face)
            jit += np.cumsum(np.random.normal(0, 0.0019, (NP, 3)), 0) * tt_ ** 2
        R = R + jit
        st = [None]
        for k in range(1, NP):
            q = push_out(Vector(R[k]), 0.0035)
            R[k] = tuple(face_clear(q, prt, st) if cl >= 0 else q)
        out.append(R)
    # curves datablock
    cv = bpy.data.hair_curves.new("Hair")
    cv.add_curves([NP] * len(out))
    pos = np.concatenate(out).astype(np.float32)
    cv.attributes["position"].data.foreach_set("vector", pos.ravel())
    rad = cv.attributes.get("radius") or cv.attributes.new("radius", "FLOAT", "POINT")
    r1 = np.linspace(0.00009, 0.000025, NP); rb = np.linspace(0.00015, 0.00005, NP)
    is_bang = [cl < 0 for _, cl, _, _ in strands]
    rad.data.foreach_set("value", np.concatenate([rb if bg else r1 for bg in is_bang]).astype(np.float32))
    cv.materials.append(hair_material())
    ob = bpy.data.objects.new("Hair", cv); scene.collection.objects.link(ob)
    # rigid follow of the head bone
    ob.parent = rig; ob.parent_type = "BONE"; ob.parent_bone = "head"
    bpy.context.view_layer.update()
    ob.matrix_parent_inverse = (rig.matrix_world @ hb.matrix @ Matrix.Translation(Vector((0, hb.length, 0)))).inverted()
    print("hair strands", len(out))
    return ob


def hair_material():
    m = bpy.data.materials.new("HairLightBrown"); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    h = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
    try: h.parametrization = "MELANIN"
    except Exception: pass
    ci = nt.nodes.new("ShaderNodeHairInfo")
    mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 0.70; mr.inputs["To Max"].default_value = 0.46
    nt.links.new(ci.outputs["Intercept"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], h.inputs["Melanin"])
    h.inputs["Melanin Redness"].default_value = 0.06
    h.inputs["Roughness"].default_value = 0.32
    h.inputs["Radial Roughness"].default_value = 0.35
    h.inputs["Coat"].default_value = 0.12
    h.inputs["Random Color"].default_value = 0.2
    h.inputs["Random Roughness"].default_value = 0.25
    nt.links.new(h.outputs[0], out.inputs["Surface"])
    return m


def _scalp_paint(body, scalp, bm):
    """Hair-coloured scalp under the strands (no bare shiny skin at the part). The scalp faces come from the
    evaluated (subdivided, masked) mesh, so map them back to original vertices by position."""
    from scipy.spatial import cKDTree
    me = body.data
    a = me.attributes.get("m_scalp") or me.attributes.new("m_scalp", "FLOAT", "POINT")
    mods = [m for m in body.modifiers if m.type in ("SUBSURF", "MASK") and m.show_viewport]
    for m in mods: m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get(); dg.update()
    ev = body.evaluated_get(dg); em = ev.to_mesh()
    P = np.array([tuple(body.matrix_world @ v.co) for v in em.vertices]); ev.to_mesh_clear()
    for m in mods: m.show_viewport = True
    vals = np.zeros(len(me.vertices), np.float32)
    if len(P) == len(vals) and scalp:
        C = np.array([tuple(f.calc_center_median()) for f in scalp])
        d, _ = cKDTree(C).query(P)
        vals = np.clip(1.0 - (d - 0.006) / 0.008, 0, 1).astype(np.float32)
    else:
        print("scalp paint skipped: vertex count mismatch", len(P), len(vals))
    a.data.foreach_set("value", vals)
    for mat in me.materials:
        if mat is None or not mat.use_nodes:
            continue
        nt = mat.node_tree
        bs = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bs is None or "ScalpMix" in nt.nodes:
            continue
        at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = "m_scalp"
        mx = nt.nodes.new("ShaderNodeMix"); mx.name = "ScalpMix"; mx.data_type = "RGBA"
        mx.inputs["B"].default_value = (0.10, 0.065, 0.04, 1)
        nt.links.new(at.outputs["Fac"], mx.inputs["Factor"])
        inp = bs.inputs["Base Color"]
        if inp.is_linked:
            nt.links.new(inp.links[0].from_socket, mx.inputs["A"])
        else:
            mx.inputs["A"].default_value = inp.default_value
        nt.links.new(mx.outputs["Result"], inp)
        rr = nt.nodes.new("ShaderNodeMix"); rr.data_type = "FLOAT"; rr.inputs["B"].default_value = 0.8
        rin = bs.inputs["Roughness"]
        if rin.is_linked:
            nt.links.new(rin.links[0].from_socket, rr.inputs["A"])
        else:
            rr.inputs["A"].default_value = rin.default_value
        nt.links.new(at.outputs["Fac"], rr.inputs["Factor"]); nt.links.new(rr.outputs["Result"], rin)
