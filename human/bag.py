"""White leather shoulder bag on her left hip; strap is a bevelled curve hooked to empties that ride on bones
(bag -> pelvis root, grip point -> left hand, shoulder point -> left clavicle)."""
import math
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler
from body import srgb


def leather(name, rgb, rough=0.38):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = srgb(*rgb); b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = 0.15; b.inputs["Coat Roughness"].default_value = 0.25
    tc = nt.nodes.new("ShaderNodeTexCoord"); n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 900.0; n.inputs["Detail"].default_value = 6
    bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.12; bump.inputs["Distance"].default_value = 0.0005
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"]); nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def _bone_empty(scene, rig, bone, world_pt, name):
    e = bpy.data.objects.new(name, None); scene.collection.objects.link(e)
    e.location = world_pt
    pb = rig.pose.bones[bone]
    M = rig.matrix_world @ pb.matrix @ Matrix.Translation(Vector((0, pb.length, 0)))
    e.parent = rig; e.parent_type = "BONE"; e.parent_bone = bone
    e.matrix_parent_inverse = M.inverted()
    return e


CENTER_X = 0.215


def build_bag(scene, body, rig, jacket):
    """call at rest pose, rig at the origin, before rig_anim.setup()."""
    bpy.context.view_layer.update()
    mat = leather("BagLeather", (236, 234, 228))
    # --- bag body: rounded box, wide face toward +x (against the hip), tilted a little to the front
    # saddle profile in local YZ (Y = width, Z = height): flat top, round belly
    bm = bmesh.new()
    Wd, Hd, Dp = 0.225, 0.165, 0.062
    prof = []
    for i in range(33):
        u = math.pi * i / 32                       # bottom half-ellipse
        prof.append((0.0, -math.cos(u) * Wd / 2, -math.sin(u) * Hd * 0.78 + Hd * 0.22))
    prof += [(0.0, Wd / 2 * 0.86, Hd * 0.30), (0.0, -Wd / 2 * 0.86, Hd * 0.30)]
    vs = [bm.verts.new(p) for p in prof]
    f = bm.faces.new(vs)
    ext = bmesh.ops.extrude_face_region(bm, geom=[f])
    nv = [e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, vec=(Dp, 0, 0), verts=nv)
    bmesh.ops.translate(bm, vec=(-Dp / 2, 0, -0.02), verts=bm.verts)
    # gusset: taper the top so the bag is thinner at the opening
    for v in bm.verts:
        v.co.x *= 1.0 - 0.45 * max(0.0, (v.co.z + 0.06) / 0.14)
    bmesh.ops.bevel(bm, geom=[e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > 0.6],
                    offset=0.012, segments=3, affect="EDGES", clamp_overlap=True)
    me = bpy.data.meshes.new("Bag"); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    me.materials.append(mat)
    bag = bpy.data.objects.new("Bag", me); scene.collection.objects.link(bag)
    sb = bag.modifiers.new("Sub", "SUBSURF"); sb.levels = 1; sb.render_levels = 2
    # flap: thin curved plate over the outer (+x) face, down to ~60% height, with a metal buckle
    fb = bmesh.new()
    rows, cols = 8, 16
    grid = []
    for r_ in range(rows + 1):
        z = 0.045 - 0.11 * r_ / rows
        row = []
        for c_ in range(cols + 1):
            y = -0.108 + 0.216 * c_ / cols
            ell = (y / 0.108) ** 2
            zc = z if r_ < rows else min(z, 0.045 - 0.11 + 0.035 * ell)   # rounded flap edge
            xx = 0.031 * (1.0 - 0.45 * max(0.0, (zc + 0.06) / 0.14)) + 0.004
            row.append(fb.verts.new((xx, y * (1 - 0.15 * (r_ / rows) * ell), zc)))
        grid.append(row)
    for r_ in range(rows):
        for c_ in range(cols):
            fb.faces.new((grid[r_][c_], grid[r_][c_ + 1], grid[r_ + 1][c_ + 1], grid[r_ + 1][c_]))
    fme = bpy.data.meshes.new("BagFlap"); fb.to_mesh(fme); fb.free()
    for p in fme.polygons: p.use_smooth = True
    fme.materials.append(mat)
    flap = bpy.data.objects.new("BagFlap", fme); scene.collection.objects.link(flap)
    so = flap.modifiers.new("Solid", "SOLIDIFY"); so.thickness = 0.003; so.offset = 1.0
    fs = flap.modifiers.new("Sub", "SUBSURF"); fs.levels = 1; fs.render_levels = 2
    flap.parent = bag
    metal = bpy.data.materials.new("Silver"); metal.use_nodes = True
    pb_ = metal.node_tree.nodes["Principled BSDF"]
    pb_.inputs["Base Color"].default_value = (0.8, 0.8, 0.82, 1); pb_.inputs["Metallic"].default_value = 1.0; pb_.inputs["Roughness"].default_value = 0.22
    bk = bmesh.new(); bmesh.ops.create_cube(bk, size=1.0); bmesh.ops.scale(bk, vec=(0.005, 0.022, 0.014), verts=bk.verts)
    bmesh.ops.bevel(bk, geom=list(bk.edges), offset=0.002, segments=2, affect="EDGES", clamp_overlap=True)
    bme = bpy.data.meshes.new("Buckle"); bk.to_mesh(bme); bk.free(); bme.materials.append(metal)
    buckle = bpy.data.objects.new("Buckle", bme); scene.collection.objects.link(buckle)
    buckle.location = (0.031 * (1 - 0.45 * max(0.0, (-0.05 + 0.06) / 0.14)) + 0.009, 0.0, -0.045); buckle.parent = flap
    center = Vector((CENTER_X, 0.035, 0.985))
    bag.matrix_world = Matrix.Translation(center) @ Euler((0, math.radians(-6), math.radians(-14))).to_matrix().to_4x4()
    # flap seam: a thin dark-ish torus-like band = separate curve along the front
    pb = rig.pose.bones["root"]
    Mb = rig.matrix_world @ pb.matrix
    bag.parent = rig; bag.parent_type = "BONE"; bag.parent_bone = "root"
    bpy.context.view_layer.update()
    bag.matrix_parent_inverse = (Mb @ Matrix.Translation(Vector((0, pb.length, 0)))).inverted()
    bag.matrix_world = Matrix.Translation(center) @ Euler((0, math.radians(-6), math.radians(-14))).to_matrix().to_4x4()
    # --- strap points (world, rest): bag front-top -> hand grip -> over the shoulder -> down the back -> bag back-top
    dg = bpy.context.evaluated_depsgraph_get()
    jev = jacket.evaluated_get(dg)
    def on_jacket(p, lift=0.008):
        ok, loc, nrm, idx = jev.closest_point_on_mesh(jev.matrix_world.inverted() @ p)
        w = jev.matrix_world @ loc; n = (jev.matrix_world.to_3x3() @ nrm).normalized()
        return w + n * lift
    wr = rig.pose.bones["wrist.L"]; hand = rig.matrix_world @ (wr.head + (wr.tail - wr.head) * 1.6)
    pts = [
        (center + Vector((-0.02, -0.095, 0.075)), "root"),
        (center + Vector((-0.06, -0.12, 0.15)), "root"),
        (Vector((0.104, -0.176, 1.225)), "spine01"),   # through the left fist (IK wrist target + palm offset)
        (Vector((0.108, -0.168, 1.288)), "spine01"),
        (on_jacket(Vector((0.11, -0.075, 1.36))), "spine01"),
        (on_jacket(Vector((0.135, -0.02, 1.43)), 0.006), "clavicle.L"),
        (on_jacket(Vector((0.13, 0.06, 1.38))), "spine01"),
        (on_jacket(Vector((0.14, 0.11, 1.22))), "spine03"),
        (center + Vector((-0.03, 0.10, 0.12)), "root"),
        (center + Vector((-0.02, 0.095, 0.075)), "root"),
    ]
    cd = bpy.data.curves.new("Strap", "CURVE"); cd.dimensions = "3D"
    sp = cd.splines.new("NURBS"); sp.points.add(len(pts) - 1)
    for i, (p, _) in enumerate(pts):
        sp.points[i].co = (p.x, p.y, p.z, 1.0)
    sp.use_endpoint_u = True; sp.order_u = 3; sp.resolution_u = 12
    prof = bpy.data.curves.new("StrapProf", "CURVE"); prof.dimensions = "2D"
    ps = prof.splines.new("POLY"); ps.points.add(3)
    for i, (x, y) in enumerate(((-0.011, -0.0016), (0.011, -0.0016), (0.011, 0.0016), (-0.011, 0.0016))):
        ps.points[i].co = (x, y, 0, 1)
    ps.use_cyclic_u = True
    po = bpy.data.objects.new("StrapProf", prof); scene.collection.objects.link(po); po.hide_render = True; po.hide_viewport = True
    cd.bevel_mode = "OBJECT"; cd.bevel_object = po; cd.twist_mode = "MINIMUM"
    cd.materials.append(mat)
    strap = bpy.data.objects.new("Strap", cd); scene.collection.objects.link(strap)
    empties = [_bone_empty(scene, rig, bone, p, f"strap_h{i}") for i, (p, bone) in enumerate(pts)]
    bpy.context.view_layer.update()
    for i, e in enumerate(empties):
        hk = strap.modifiers.new(f"h{i}", "HOOK"); hk.object = e
        hk.vertex_indices_set([i]); hk.matrix_inverse = e.matrix_world.inverted()
    return bag, strap


def build_earrings(scene, body, rig):
    """small silver hoops hanging from each earlobe (lowest outer ear vertex), parented to the head bone."""
    import numpy as np
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg); me = ev.to_mesh()
    hg = body.vertex_groups["head"].index
    pts = []
    for v in body.data.vertices:
        if any(g.group == hg and g.weight > 0.8 for g in v.groups):
            pts.append(body.matrix_world @ me.vertices[v.index].co)
    ev.to_mesh_clear()
    P = np.array([tuple(p) for p in pts])
    metal = bpy.data.materials.get("Silver")
    out = []
    for side in (1, -1):
        Q = P[P[:, 0] * side > 0]
        xmax = np.abs(Q[:, 0]).max()
        ear = Q[np.abs(Q[:, 0]) > xmax - 0.012]
        lobe = ear[np.argmin(ear[:, 2])]
        bpy.ops.mesh.primitive_torus_add(major_radius=0.0105, minor_radius=0.0011, major_segments=40, minor_segments=8)
        t = bpy.context.active_object; t.name = f"Hoop_{'L' if side > 0 else 'R'}"
        t.rotation_euler = (0, math.radians(90), math.radians(-10 * side))
        t.location = Vector((lobe[0] + 0.001 * side, lobe[1] + 0.002, lobe[2] - 0.0095))
        t.data.materials.append(metal)
        for p in t.data.polygons: p.use_smooth = True
        pb = rig.pose.bones["head"]
        M = rig.matrix_world @ pb.matrix @ Matrix.Translation(Vector((0, pb.length, 0)))
        mw = t.matrix_world.copy()
        t.parent = rig; t.parent_type = "BONE"; t.parent_bone = "head"
        t.matrix_parent_inverse = M.inverted(); t.matrix_world = mw
        out.append(t)
    return out
