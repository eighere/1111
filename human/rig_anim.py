"""Walk animation on the MPFB 'default' rig: leg IK with planted feet (heel-strike / heel-rise pivots),
pelvis bob/sway/yaw/roll, spine counter-rotation, head stabilisation; arms held in the photo pose by IK
(right hand on hip, left hand holding the bag strap at the chest)."""
import math
import bpy
from mathutils import Vector, Quaternion, Matrix, Euler
import config as C
import os as _os

T_STEP = 1.0 / C.STEP_FREQ
CYCLE = 2 * T_STEP
ST = 0.58                      # stance fraction
REACH = 0.25                   # ankle ahead of pelvis at heel strike (m)
ANKLE_Z = 0.072
HEEL = Vector((0, 0.055, -0.062))
BALL = Vector((0, -0.105, -0.058))
FOOT_X = float(_os.environ.get("FOOT_X", "0.050"))   # feet close to the centre line (model walk)
KNEE_POLE_ANG = float(_os.environ.get("KNEE_POLE_ANG", "-90"))
KNEE_POLE_X = float(_os.environ.get("KNEE_POLE_X", "0.10"))
PELVIS_Z0 = float(_os.environ.get("PELVIS_Z0", "-0.010"))   # pelvis barely lowered: near-straight stance legs


def t_of(f):
    return (f - C.FRAME_START) / C.FPS


def smooth(x):
    x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)


def body_y(t):
    return C.START_Y - C.WALK_SPEED * t


def _rot_about(p_local, pitch):
    return Euler((pitch, 0, 0)).to_matrix() @ p_local


def foot(t, side):
    """ankle world pos and pitch (+ = heel up) for side -1 (R, -x) / +1 (L, +x)."""
    off = 0.0 if side < 0 else 0.5
    u = t / CYCLE - off + 10.0
    k = math.floor(u); ph = u - k
    strike = lambda kk: (kk + off - 10.0) * CYCLE
    plant = lambda kk: body_y(strike(kk)) - REACH
    x = side * FOOT_X
    if ph < ST:
        base = Vector((x, plant(k), ANKLE_Z))
        hs = -math.radians(14) * (1 - smooth(ph / 0.12))           # toe up at heel strike, rolls flat
        hr = math.radians(42) * smooth((ph - 0.40) / (ST - 0.40))  # heel rise about the ball
        if hs < 0:
            piv = base + HEEL
            return piv - _rot_about(HEEL, hs), hs
        piv = base + BALL
        return piv - _rot_about(BALL, hr), hr
    s = (ph - ST) / (1 - ST)
    p0 = Vector((x, plant(k), ANKLE_Z)); p0 = (p0 + BALL) - _rot_about(BALL, math.radians(42))
    p1 = Vector((x, plant(k + 1), ANKLE_Z)); p1 = (p1 + HEEL) - _rot_about(HEEL, -math.radians(14))
    e = smooth(s)
    pos = p0.lerp(p1, e)
    pos.z += 0.075 * math.sin(math.pi * s) ** 1.2
    pos.x += side * 0.012 * math.sin(math.pi * s)   # slight circumduction
    pitch = math.radians(42) * (1 - smooth(s / 0.5)) - math.radians(14) * smooth((s - 0.55) / 0.45)
    return pos, pitch


def pelvis(t):
    """armature-space offsets/rotations of the pelvis."""
    ph_step = 2 * math.pi * (t / T_STEP - ST / 4)
    z = PELVIS_Z0 + 0.013 * math.cos(ph_step)                 # high at mid-stance
    ph_c = 2 * math.pi * t / CYCLE
    x = 0.016 * math.sin(ph_c + math.pi / 2)                  # over the stance leg
    yaw = math.radians(5.0) * math.sin(ph_c)                  # swing-side hip forward
    roll = math.radians(3.5) * math.sin(ph_c + math.pi / 2)   # hip drop on swing side
    return Vector((x, 0, z)), yaw, roll


def _local_axis(bone, world_axis):
    return (bone.matrix_local.to_3x3().inverted() @ Vector(world_axis)).normalized()


def _set_rot(pb, axes_angles):
    q = Quaternion()
    for ax, ang in axes_angles:
        q = Quaternion(_local_axis(pb.bone, ax), ang) @ q
    pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = q


def _empty(name, scene, size=0.03):
    e = bpy.data.objects.new(name, None); e.empty_display_size = size
    scene.collection.objects.link(e); return e


def _bone_parent(e, rig, bone):
    e.parent = rig; e.parent_type = "BONE"; e.parent_bone = bone


def _hinge(pb, upper, upper_tw, lower, lower_tw):
    """IK only in the ball joint and a single-axis hinge: twist bones don't bend (no rubber shins/forearms)."""
    if _os.environ.get("NO_HINGE"):
        return
    for n in (upper_tw, lower_tw):
        b = pb[n]; b.lock_ik_x = b.lock_ik_y = b.lock_ik_z = True
    b = pb[lower]; b.lock_ik_y = True; b.lock_ik_z = True


def _fit_ankle(rig):
    """Ankle target height / foot pivots from the fitted rig (sole on the floor)."""
    global ANKLE_Z
    bpy.context.view_layer.update()
    z = (rig.matrix_world @ rig.data.bones["lowerleg02.L"].tail_local).z
    ANKLE_Z = z + 0.004
    HEEL.z = -ANKLE_Z + 0.006; BALL.z = -ANKLE_Z + 0.008
    print("ankle rest z %.3f -> ANKLE_Z %.3f" % (z, ANKLE_Z))


def setup(scene, rig):
    s = rig.scale[0]
    pb = rig.pose.bones
    _fit_ankle(rig)
    ctr = {}
    # legs
    for side, sfx in ((1, "L"), (-1, "R")):
        tgt = _empty("IK_foot_" + sfx, scene); pole = _empty("Pole_knee_" + sfx, scene)
        ik = pb["lowerleg02." + sfx].constraints.new("IK")
        ik.target = tgt; ik.pole_target = pole; ik.chain_count = 4; ik.pole_angle = math.radians(KNEE_POLE_ANG)
        ik.use_tail = True
        _hinge(pb, "upperleg01." + sfx, "upperleg02." + sfx, "lowerleg01." + sfx, "lowerleg02." + sfx)
        frot = _empty("Rot_foot_" + sfx, scene)
        cr = pb["foot." + sfx].constraints.new("COPY_ROTATION"); cr.target = frot
        cr.target_space = cr.owner_space = "WORLD"
        ctr[sfx] = (tgt, pole, frot)
    # arms: right hand on hip, left hand on strap
    bpy.context.view_layer.update()
    W = lambda v: Vector(v)
    arm = {}
    for sfx, bone_par, hand_w, pole_w in (("R", "root", (-0.172, -0.012, 1.015), (-0.56, 0.06, 1.12)),
                                          ("L", "spine01", (0.095, -0.150, 1.215), (0.30, 0.12, 0.92))):
        tgt = _empty("IK_hand_" + sfx, scene); pole = _empty("Pole_elbow_" + sfx, scene)
        for e, w in ((tgt, hand_w), (pole, pole_w)):
            _bone_parent(e, rig, bone_par); bpy.context.view_layer.update()
            e.matrix_world = Matrix.Translation(rig.matrix_world.translation + Vector(w) * 1.0)
        ik = pb["lowerarm02." + sfx].constraints.new("IK")
        ik.target = tgt; ik.pole_target = pole; ik.chain_count = 4; ik.pole_angle = math.radians(-90); ik.use_tail = True
        _hinge(pb, "upperarm01." + sfx, "upperarm02." + sfx, "lowerarm01." + sfx, "lowerarm02." + sfx)
        arm[sfx] = (tgt, pole)
    # fingers: left grips strap, right rests on the hip
    for fb in [b for b in pb if b.name.startswith("finger") and b.name.endswith(".L") and not b.name.startswith("finger1")]:
        _set_rot(fb, [((1, 0, 0), math.radians(55))])
    for fb in [b for b in pb if b.name.startswith("finger") and b.name.endswith(".R") and not b.name.startswith("finger1")]:
        _set_rot(fb, [((1, 0, 0), math.radians(12))])
    return ctr, arm


def animate(scene, rig, ctr):
    s = rig.scale[0]
    pb = rig.pose.bones
    rest_foot = {sfx: (rig.matrix_world.to_3x3() @ rig.data.bones["foot." + sfx].matrix_local.to_3x3()).normalized() for sfx in ("L", "R")}
    for f in range(C.FRAME_START - 3, C.FRAME_END + 4):
        t = t_of(f)
        off, yaw, roll = pelvis(t)
        rig.location = (0.0, body_y(t), 0.0)
        rig.keyframe_insert("location", frame=f)
        root = pb["root"]
        root.location = _local_axis(root.bone, (1, 0, 0)) * off.x / s * 0 + root.bone.matrix_local.to_3x3().inverted() @ (off / s)
        _set_rot(root, [((0, 0, 1), yaw), ((0, 1, 0), roll)])
        root.keyframe_insert("location", frame=f); root.keyframe_insert("rotation_quaternion", frame=f)
        # spine counter-rotation and head stabilisation (+ the photo's slight head tilt)
        for name, k, lean in (("spine03", -0.35, 1.0), ("spine02", -0.35, 1.5), ("spine01", -0.25, 2.0)):
            _set_rot(pb[name], [((1, 0, 0), math.radians(lean)), ((0, 0, 1), yaw * k), ((0, 1, 0), -roll * 0.4)])
            pb[name].keyframe_insert("rotation_quaternion", frame=f)
        _set_rot(pb["neck01"], [((0, 0, 1), yaw * 0.1), ((0, 1, 0), -roll * 0.2)])
        _set_rot(pb["head"], [((0, 1, 0), math.radians(-4.0)), ((1, 0, 0), math.radians(-3.0)), ((0, 0, 1), math.radians(0.0))])
        pb["neck01"].keyframe_insert("rotation_quaternion", frame=f); pb["head"].keyframe_insert("rotation_quaternion", frame=f)
        for side, sfx in ((1, "L"), (-1, "R")):
            tgt, pole, frot = ctr[sfx]
            a, pitch = foot(t, side)
            tgt.location = a; tgt.keyframe_insert("location", frame=f)
            pole.location = (side * KNEE_POLE_X + off.x, body_y(t) - 1.0, 0.55); pole.keyframe_insert("location", frame=f)
            R = Euler((pitch, 0, side * math.radians(-5))).to_matrix() @ rest_foot[sfx]
            frot.rotation_euler = R.to_euler(); frot.keyframe_insert("rotation_euler", frame=f)
