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


def build_hair(scene, body, rig, colliders, n_strands=22000, n_bangs=520, seed=3):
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
        hairline = -0.075 + 0.135 * max(0.0, min(1.0, (fw + 0.02) / 0.09)) - 0.03 * min(1.0, abs(s) / 0.08) * (fw > 0)
        if u > hairline and not (abs(s) > 0.068 and u < 0.0 and fw > -0.04):
            scalp.append(fa)
    areas = np.array([f.calc_area() for f in scalp]); cum = np.cumsum(areas) / areas.sum()
    print("scalp faces", len(scalp))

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
        margin = 0.0025 + 0.006 * rnd.random() ** 2
        length = (0.40 if fw > -0.02 else 0.50) * (0.9 + 0.2 * rnd.random())
        front_bias = 1.0 if (fw > -0.035 and abs(s) > 0.03) else 0.0
        pts = [p + n * 0.001]
        q = p + n * margin * 0.5; dd = tang; step = 0.012
        L = 0.0
        while L < length:
            dd = (dd * 0.8 + G * 0.2 + fwd * 0.04 * front_bias * (q.z < c.z - 0.08)).normalized()
            q = q + dd * step; q = push_out(q, margin)
            dd = (q - pts[-1]).normalized() if (q - pts[-1]).length > 1e-6 else dd
            pts.append(q.copy()); L += step
        strands.append((pts, int(gtree.query(tuple(p))[1]), margin))
    # bangs: forward-down over the forehead, ending just above the brows
    brow_z = c.z - 0.028
    for i in range(n_bangs):
        for _ in range(50):
            p, n = sample_root(); d = p - c
            if d.dot(fwd) > 0.035 and abs(d.dot(side)) < 0.058:
                break
        sx = d.dot(side)
        pts = [p + n * 0.001]; q = p.copy(); dd = (fwd * 0.9 - up * 0.2 + side * sx * 2).normalized()
        while q.z > brow_z + 0.005 * rnd.random() and len(pts) < 40:
            dd = (dd + G * 0.22).normalized(); q = push_out(q + dd * 0.008, 0.004 + 0.006 * rnd.random())
            pts.append(q.copy())
        strands.append((pts, -1, 0.0))
    # waves + clumping, resample to fixed point count
    NP = 24
    out = []
    centers = {}
    for pts, cl, _ in strands:
        if cl >= 0:
            centers.setdefault(cl, []).append(pts)
    clump_path = {}
    for cl, lst in centers.items():
        ref = lst[0]
        clump_path[cl] = ref
    for pts, cl, _ in strands:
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
                amp = 0.011 * np.clip((tt - 0.35) / 0.4, 0, 1)
                R[k] += perp * amp * math.sin(ts[k] / 0.15 * 2 * math.pi + clump_phase[cl])
                R[k] += rad * 0.005 * amp / 0.011 * math.cos(ts[k] / 0.15 * 2 * math.pi + clump_phase[cl])
        tt_ = np.linspace(0, 1, NP)[:, None]
        jit = np.cumsum(np.random.normal(0, 0.0016, (NP, 3)), 0) * tt_
        if np.random.rand() < 0.03:   # flyaway
            jit += np.cumsum(np.random.normal(0, 0.004, (NP, 3)), 0) * tt_ ** 2
        R = R + jit
        for k in range(1, NP):
            R[k] = tuple(push_out(Vector(R[k]), 0.0035))
        out.append(R)
    # curves datablock
    cv = bpy.data.hair_curves.new("Hair")
    cv.add_curves([NP] * len(out))
    pos = np.concatenate(out).astype(np.float32)
    cv.attributes["position"].data.foreach_set("vector", pos.ravel())
    rad = cv.attributes.get("radius") or cv.attributes.new("radius", "FLOAT", "POINT")
    r1 = np.linspace(0.00009, 0.000025, NP)
    rad.data.foreach_set("value", np.tile(r1, len(out)).astype(np.float32))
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
    mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 0.80; mr.inputs["To Max"].default_value = 0.66
    nt.links.new(ci.outputs["Intercept"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], h.inputs["Melanin"])
    h.inputs["Melanin Redness"].default_value = 0.22
    h.inputs["Roughness"].default_value = 0.32
    h.inputs["Radial Roughness"].default_value = 0.35
    h.inputs["Coat"].default_value = 0.12
    h.inputs["Random Color"].default_value = 0.2
    h.inputs["Random Roughness"].default_value = 0.25
    nt.links.new(h.outputs[0], out.inputs["Surface"])
    return m
