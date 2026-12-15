"""Korean metro car interior as real 3-D meshes (1 unit = 1 m). X across, Y along, Z up."""
import math
import bmesh
import bpy
from mathutils import Vector, Matrix
import config as C

HANDLE_PIVOTS = []
DOORS = [-7.2, -2.4, 2.4, 7.2]   # door centre Y on both sides
DOOR_W = 1.30
DOOR_H = 1.86
WIN_Z0, WIN_Z1 = 0.88, 1.62
HW = C.CAR_HALF_W
Y0, Y1 = -C.CAR_LEN / 2, C.CAR_LEN / 2


def _link(obj, col):
    col.objects.link(obj)
    return obj


def box(name, center, size, mat, col, bevel=0.0, segs=2):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me)
    o.location = center
    me.materials.append(mat)
    if bevel > 0:
        md = o.modifiers.new("Bevel", "BEVEL"); md.width = bevel; md.segments = segs
        md.limit_method = "NONE"
    for p in me.polygons:
        p.use_smooth = bevel > 0
    return _link(o, col)


def cyl(name, p0, p1, r, mat, col, seg=20, r1=None):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r1 is None else r1,
                          depth=d.length)
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = (p0 + p1) / 2
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d.normalized())
    me.materials.append(mat)
    return _link(o, col)


def torus(name, center, R, r, mat, col, rot=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    segs, rs = 24, 8
    rings = []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        ring = []
        for j in range(rs):
            b = 2 * math.pi * j / rs
            x = (R + r * math.cos(b)) * math.cos(a)
            y = (R + r * math.cos(b)) * math.sin(a)
            z = r * math.sin(b)
            ring.append(bm.verts.new((x, y, z)))
        rings.append(ring)
    for i in range(segs):
        for j in range(rs):
            a, b_ = rings[i][j], rings[(i + 1) % segs][j]
            c, d = rings[(i + 1) % segs][(j + 1) % rs], rings[i][(j + 1) % rs]
            bm.faces.new((a, b_, c, d))
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = center; o.rotation_euler = rot
    me.materials.append(mat)
    return _link(o, col)


def bench_spans():
    """Y-intervals for longitudinal benches between doors and at car ends."""
    edges = [Y0 + 0.15] + sum(([d - DOOR_W / 2 - 0.12, d + DOOR_W / 2 + 0.12] for d in DOORS), []) + [Y1 - 0.15]
    spans = [(edges[i], edges[i + 1]) for i in range(0, len(edges), 2)]
    return spans  # first/last are short priority benches


_IMG = {}


def img_mat(fname, sx, emit=0.0, rough=0.3, axis="Y"):
    """image-textured panel material using Generated coords (u along the panel's long axis, v up);
    mirrored per wall side so text reads correctly from inside the car."""
    key = (fname, sx, axis)
    if key in _IMG:
        return _IMG[key]
    import os
    path = os.path.join(C.BUILD, "tex", fname)
    m = bpy.data.materials.new(f"IMG_{fname}_{sx}"); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord"); sp = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sp.inputs[0])
    u = nt.nodes.new("ShaderNodeMath")
    src = sp.outputs["Y" if axis == "Y" else "X"]
    if sx > 0:
        u.operation = "SUBTRACT"; u.inputs[0].default_value = 1.0; nt.links.new(src, u.inputs[1])
    else:
        u.operation = "ADD"; u.inputs[1].default_value = 0.0; nt.links.new(src, u.inputs[0])
    cmb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(u.outputs[0], cmb.inputs[0]); nt.links.new(sp.outputs["Z"], cmb.inputs[1])
    tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = bpy.data.images.load(path, check_existing=True)
    tx.extension = "EXTEND"
    nt.links.new(cmb.outputs[0], tx.inputs["Vector"])
    nt.links.new(tx.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = 0.4; b.inputs["Coat Roughness"].default_value = 0.08
    if emit:
        nt.links.new(tx.outputs["Color"], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = emit
    _IMG[key] = m
    return m


def build_car(M, scene):
    col = bpy.data.collections.new("SubwayCar")
    scene.collection.children.link(col)
    L = C.CAR_LEN
    # floor + aisle tone strip + door thresholds
    box("Floor", (0, 0, -0.02), (2 * HW, L, 0.04), M["floor"], col)
    for d in DOORS:
        for sx in (-1, 1):
            box(f"Threshold_{sx}_{d}", (sx * (HW - 0.18), d, 0.003), (0.36, DOOR_W, 0.006), M["led_amber" if False else "floor_strip"], col)
    # ceiling: flat centre, sloped coves, light diffuser strips
    box("CeilingCenter", (0, 0, C.CEIL_H + 0.02), (1.6, L, 0.04), M["ceiling"], col)
    for sx in (-1, 1):
        c = box(f"CeilingCove_{sx}", (sx * 1.18, 0, C.CEIL_H - 0.08), (0.85, L, 0.04), M["ceiling"], col)
        c.rotation_euler = (0, sx * math.radians(14), 0)
        box(f"LightDiffuser_{sx}", (sx * 0.55, 0, C.CEIL_H - 0.005), (0.22, L - 1.0, 0.02), M["light_panel"], col, bevel=0.008)
    box("ACDuct", (0, 0, C.CEIL_H - 0.02), (0.6, L - 1.2, 0.05), M["steel_dark"], col, bevel=0.01)
    # end walls with gangway door + glass
    for sy, yy in ((1, Y1), (-1, Y0)):
        box(f"EndWallL_{sy}", (-0.95, yy, C.CEIL_H / 2), (1.2, 0.08, C.CEIL_H), M["wall"], col)
        box(f"EndWallR_{sy}", (0.95, yy, C.CEIL_H / 2), (1.2, 0.08, C.CEIL_H), M["wall"], col)
        box(f"EndWallTop_{sy}", (0, yy, 1.98), (0.7, 0.08, 0.3), M["wall"], col)
        box(f"GangDoor_{sy}", (0, yy + sy * 0.02, 0.92), (0.66, 0.05, 1.84), M["steel"], col, bevel=0.01)
        box(f"GangGlass_{sy}", (0, yy - sy * 0.01, 1.35), (0.42, 0.02, 0.6), M["glass"], col)
        box(f"EndLED_{sy}", (0, yy - sy * 0.05, 1.96), (0.62, 0.02, 0.1), M["led_amber"], col)
    # side walls: lower panel, window band (glass between pillars), upper ad band, doors
    for sx in (-1, 1):
        x = sx * HW
        # solid lower + upper across the whole length except door openings
        segs = [Y0] + sum(([d - DOOR_W / 2, d + DOOR_W / 2] for d in DOORS), []) + [Y1]
        for i in range(0, len(segs), 2):
            a, b = segs[i], segs[i + 1]
            ln, cy = b - a, (a + b) / 2
            box(f"WallLow_{sx}_{i}", (x, cy, WIN_Z0 / 2), (0.06, ln, WIN_Z0), M["wall"], col)
            box(f"WallUp_{sx}_{i}", (x, cy, (WIN_Z1 + C.CEIL_H) / 2), (0.06, ln, C.CEIL_H - WIN_Z1), M["wall"], col)
            # windows: glass panes separated by mullions
            n = max(1, round(ln / 1.6))
            for k in range(n + 1):
                yy = a + ln * k / n
                box(f"Mullion_{sx}_{i}_{k}", (x, yy, (WIN_Z0 + WIN_Z1) / 2), (0.07, 0.1, WIN_Z1 - WIN_Z0), M["wall"], col)
            box(f"Window_{sx}_{i}", (x + sx * 0.01, cy, (WIN_Z0 + WIN_Z1) / 2), (0.012, ln, WIN_Z1 - WIN_Z0), M["glass"], col)
            # ad frames in upper band
            nad = max(1, int(ln // 1.1))
            for k in range(nad):
                yy = a + (k + 0.5) * ln / nad
                box(f"Ad_{sx}_{i}_{k}", (x - sx * 0.035, yy, 1.86), (0.01, ln / nad - 0.12, 0.30),
                    img_mat(f"ad_{(k * 3 + i + (sx > 0) * 2) % 6}.png", sx, emit=0.6), col, bevel=0.003)
        for d in DOORS:
            # door leaves: stainless with tall glass window
            for k, off in enumerate((-DOOR_W / 4, DOOR_W / 4)):
                box(f"DoorLeaf_{sx}_{d}_{k}", (x + sx * 0.03, d + off, DOOR_H / 2), (0.04, DOOR_W / 2 - 0.01, DOOR_H), M["steel"], col)
                box(f"DoorGlass_{sx}_{d}_{k}", (x, d + off, 1.25), (0.05, DOOR_W / 2 - 0.2, 0.9), M["glass"], col)
                box(f"DoorRubber_{sx}_{d}_{k}", (x, d, DOOR_H / 2), (0.05, 0.02, DOOR_H), M["rubber"], col)
            box(f"DoorHeader_{sx}_{d}", (x, d, (DOOR_H + C.CEIL_H) / 2), (0.06, DOOR_W, C.CEIL_H - DOOR_H), M["wall"], col)
            box(f"RouteMap_{sx}_{d}", (x - sx * 0.04, d, 1.98), (0.01, 0.9, 0.12), img_mat("routemap.png", sx, emit=0.4), col)
            # door-side partition with glass windscreen and vertical pole
            for sy in (-1, 1):
                py = d + sy * (DOOR_W / 2 + 0.10)
                cyl(f"DoorPole_{sx}_{d}_{sy}", (sx * 1.08, py, 0), (sx * 1.08, py, C.CEIL_H), 0.018, M["steel"], col)
                box(f"Windscreen_{sx}_{d}_{sy}", (sx * 1.32, py, 1.15), (0.44, 0.012, 0.7), M["glass"], col, bevel=0.004)
                box(f"WindscreenFrame_{sx}_{d}_{sy}", (sx * 1.32, py, 1.51), (0.46, 0.03, 0.03), M["steel"], col, bevel=0.01)
    # benches, backrests, rails, handles, racks
    for sx in (-1, 1):
        for bi, (a, b) in enumerate(bench_spans()):
            ln, cy = b - a, (a + b) / 2
            pri = bi in (0, len(bench_spans()) - 1)
            seat_x = sx * (HW - 0.25)
            box(f"SeatBase_{sx}_{bi}", (seat_x + sx * 0.02, cy, 0.24), (0.44, ln, 0.34), M["steel"], col, bevel=0.03, segs=3)
            # individual cushions (7 per long bench)
            nseat = max(2, round(ln / 0.46))
            for k in range(nseat):
                yy = a + (k + 0.5) * ln / nseat
                box(f"Cushion_{sx}_{bi}_{k}", (seat_x, yy, 0.445), (0.44, ln / nseat - 0.025, 0.07),
                    M["cushion_pri" if pri else "cushion"], col, bevel=0.025, segs=3)
                bk = box(f"Back_{sx}_{bi}_{k}", (sx * (HW - 0.07), yy, 0.67), (0.07, ln / nseat - 0.025, 0.38),
                         M["cushion_pri" if pri else "cushion"], col, bevel=0.025, segs=3)
                bk.rotation_euler = (0, -sx * math.radians(8), 0)
            # luggage rack: steel shelf + brackets
            box(f"Rack_{sx}_{bi}", (sx * (HW - 0.16), cy, 1.70), (0.28, ln - 0.1, 0.02), M["steel_dark"], col, bevel=0.005)
            box(f"RackLip_{sx}_{bi}", (sx * (HW - 0.30), cy, 1.71), (0.02, ln - 0.1, 0.04), M["steel"], col, bevel=0.005)
            # horizontal grab rail with hanging handles
            rx = sx * 1.12
            cyl(f"Rail_{sx}_{bi}", (rx, a + 0.05, 1.86), (rx, b - 0.05, 1.86), 0.016, M["steel"], col)
            nh = max(2, int(ln / 0.34))
            for k in range(nh):
                yy = a + (k + 0.5) * ln / nh
                pv = bpy.data.objects.new(f"HPivot_{sx}_{bi}_{k}", None); col.objects.link(pv)
                pv.location = (rx, yy, 1.86)
                st = box(f"Strap_{sx}_{bi}_{k}", (0, 0, -0.10), (0.025, 0.006, 0.19), M["strap"], col, bevel=0.002)
                hd = torus(f"Handle_{sx}_{bi}_{k}", (0, 0, -0.24), 0.055, 0.011, M["handle"], col, rot=(0, math.pi / 2, 0))
                st.parent = pv; hd.parent = pv
                HANDLE_PIVOTS.append(pv)
            # bench-end armrest pole
            for yy in (a + 0.04, b - 0.04):
                cyl(f"ArmPole_{sx}_{bi}_{yy:.2f}", (sx * 1.10, yy, 0.0), (sx * 1.10, yy, 0.86), 0.017, M["steel"], col)
    # ceiling details: AC grille slots, CCTV domes, speaker grilles
    for k in range(int((L - 2) / 0.12)):
        y = Y0 + 1.0 + k * 0.12
        box(f"ACSlot_{k}", (0, y, C.CEIL_H - 0.046), (0.42, 0.035, 0.004), M["grille"], col)
    for yy in (-5.0, 0.0, 5.0):
        ob = bpy.data.objects.new(f"CCTV_{yy}", bpy.data.meshes.new(f"CCTVm_{yy}"))
        bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=0.06)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z > 0.001], context="VERTS")
        bm.to_mesh(ob.data); bm.free()
        for p in ob.data.polygons: p.use_smooth = True
        ob.data.materials.append(M["cctv"]); ob.location = (0.0, yy + 1.2, C.CEIL_H - 0.045); col.objects.link(ob)
    for sx in (-1, 1):
        for d in DOORS:
            box(f"Speaker_{sx}_{d}", (sx * 0.95, d, C.CEIL_H - 0.08), (0.14, 0.14, 0.01), M["grille"], col, bevel=0.01)
            # LED destination display above each door
            box(f"DestLED_{sx}_{d}", (sx * (HW - 0.06), d, C.CEIL_H - 0.20), (0.01, 0.75, 0.09), img_mat("dest_led.png", sx, emit=4.0, rough=0.2), col)
            # yellow caution stickers on door glass + floor door-zone line
            for off in (-DOOR_W / 4, DOOR_W / 4):
                box(f"Sticker_{sx}_{d}_{off:.2f}", (sx * (HW - 0.03), d + off, 0.95), (0.006, 0.16, 0.05), M["sticker_y"], col)
        # priority-seat emblem above the end benches
        for yy in (Y0 + 1.0, Y1 - 1.0):
            box(f"PriSign_{sx}_{yy}", (sx * (HW - 0.04), yy, 1.62), (0.006, 0.36, 0.12), img_mat("sticker_p.png", sx), col, bevel=0.003)
    # outside tunnel walls + moving lamps (car moving)
    tcol = bpy.data.collections.new("Tunnel")
    scene.collection.children.link(tcol)
    for sx in (-1, 1):
        box(f"TunnelWall_{sx}", (sx * (HW + 0.95), 0, 1.5), (0.1, 140, 4.0), M["tunnel"], tcol)
    lamps = bpy.data.objects.new("TunnelLamps", None)
    tcol.objects.link(lamps)
    for sx in (-1, 1):
        for k in range(36):
            y = -100 + k * 4.0
            lo = box(f"Lamp_{sx}_{k}", (sx * (HW + 0.88), y, 1.35), (0.04, 1.6, 0.06), M["tunnel_lamp"], tcol)
            lo.parent = lamps
    # car runs toward +Y visually: lamps stream backwards (−Y relative)  ~16 m/s
    lamps.location = (0, 20, 0)
    lamps.keyframe_insert("location", index=1, frame=C.FRAME_START)
    lamps.location = (0, 20 - 16 * C.DURATION, 0)
    lamps.keyframe_insert("location", index=1, frame=C.FRAME_END)
    _linear(lamps)
    # strap handles swing like pendulums with the car's motion (+/-4 deg, ~0.7 Hz, per-handle phase)
    for i, pv in enumerate(HANDLE_PIVOTS):
        ph = (i * 0.37) % (2 * math.pi)
        for f in range(C.FRAME_START, C.FRAME_END + 1, 3):
            t = (f - C.FRAME_START) / C.FPS
            pv.rotation_euler = (math.radians(4.0) * math.sin(2 * math.pi * 0.7 * t + ph) + math.radians(1.5),
                                 math.radians(1.2) * math.sin(2 * math.pi * 1.1 * t + ph * 1.7), 0)
            pv.keyframe_insert("rotation_euler", frame=f)
    return col


def _linear(obj):
    ad = obj.animation_data
    if not ad or not ad.action:
        return
    try:
        curves = ad.action.fcurves
    except AttributeError:  # Blender 5 layered actions
        curves = [fc for layer in ad.action.layers for strip in layer.strips
                  for cb in strip.channelbags for fc in cb.fcurves]
    for fc in curves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
