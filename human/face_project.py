"""Project the photo's face onto the 3-D head.
1) 3-D landmark points: MediaPipe landmarks of a front render of the head, ray-cast back onto the mesh.
2) Photo camera: cv2.solvePnP (focal searched) from those 3-D points to the photo landmarks.
3) Residual warp: RBF on landmark residuals so eyes / nose / mouth land exactly.
4) Per-vertex UV 'photo' + feathered 'face_mask' (face oval, below the fringe, facing the camera)."""
import json, math, os
import numpy as np
import cv2
import bpy
from mathutils import Vector
from scipy.interpolate import RBFInterpolator

FACE_OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152,
             148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
HERE = os.path.dirname(os.path.abspath(__file__))


def _ray_points(scene, cam, lm2d, res):
    dg = bpy.context.evaluated_depsgraph_get()
    frame = [cam.matrix_world @ v for v in cam.data.view_frame(scene=scene)]  # tr, br, bl, tl
    tr, br, bl, tl = frame
    o = cam.matrix_world.translation
    pts, ok = [], []
    for x, y, _ in lm2d:
        u, v = x / res, y / res
        top = tl.lerp(tr, u); bot = bl.lerp(br, u)
        p = top.lerp(bot, v)
        hit, loc, *_ = scene.ray_cast(dg, o, (p - o).normalized())
        pts.append(tuple(loc) if hit else (0, 0, 0)); ok.append(hit)
    return np.array(pts), np.array(ok)


def project_face(scene, body, rig, render_lm, photo_lm, photo_size, head_cam):
    W, H = photo_size
    cd = bpy.data.cameras.new("lmcam"); cd.lens = head_cam["lens"]
    cam = bpy.data.objects.new("lmcam", cd); scene.collection.objects.link(cam)
    cam.location = head_cam["cam_loc"]; cam.rotation_euler = head_cam["cam_rot"]
    scene.render.resolution_x = scene.render.resolution_y = head_cam["res"]
    bpy.context.view_layer.update()
    P3, ok = _ray_points(scene, cam, render_lm, head_cam["res"])
    bpy.data.objects.remove(cam)
    P2 = np.array(photo_lm)[:, :2]
    sel = np.where(ok)[0]
    best = None
    for f in np.linspace(0.8, 4.0, 33) * max(W, H):
        K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1]], float)
        r, rv, tv = cv2.solvePnP(P3[sel].astype(float), P2[sel].astype(float), K, None, flags=cv2.SOLVEPNP_ITERATIVE)
        pr, _ = cv2.projectPoints(P3[sel].astype(float), rv, tv, K, None)
        err = np.linalg.norm(pr[:, 0] - P2[sel], axis=1).mean()
        if best is None or err < best[0]:
            best = (err, K, rv, tv)
    err, K, rv, tv = best
    print(f"photo camera fit: mean reprojection error {err:.1f}px, f={K[0,0]:.0f}")
    pr, _ = cv2.projectPoints(P3[sel].astype(float), rv, tv, K, None)
    resid = P2[sel] - pr[:, 0]
    rbf = RBFInterpolator(P3[sel], resid, kernel="thin_plate_spline", smoothing=2.0, degree=1)
    # world-space rest vertex positions (shape-key mix) and normals
    me = body.data
    mix = body.shape_key_add(name="__mix", from_mix=True)
    co = np.array([body.matrix_world @ p.co for p in mix.data])
    body.shape_key_remove(mix)
    tmp = bpy.data.meshes.new("tmp"); tmp.from_pydata(co.tolist(), [], [list(p.vertices) for p in me.polygons])
    tmp.update()
    nrm = np.array([v.normal[:] for v in tmp.vertices]); bpy.data.meshes.remove(tmp)
    uvpx, _ = cv2.projectPoints(co.astype(float), rv, tv, K, None)
    uvpx = uvpx[:, 0]
    near = np.linalg.norm(co[:, None, :] - P3[sel][None, ::8, :], axis=2).min(1) < 0.12
    uvpx[near] += rbf(co[near])
    # mask: inside face oval (feathered), below fringe, facing the photo camera
    R, _ = cv2.Rodrigues(rv)
    cam_dir = -(R.T @ np.array([0, 0, 1.0]))  # direction from subject toward camera (world)
    facing = nrm @ cam_dir
    oval = P2[FACE_OVAL].astype(np.float32)
    d = np.array([cv2.pointPolygonTest(oval, (float(x), float(y)), True) for x, y in uvpx])
    m_oval = np.clip(d / 30.0, 0, 1)
    brow_y = min(P2[105][1], P2[334][1])
    m_fringe = np.clip((uvpx[:, 1] - (brow_y + 2)) / 28.0, 0, 1)
    m_face = np.clip((facing - 0.15) / 0.35, 0, 1)
    mask = m_oval * m_fringe * m_face * near
    # write attributes
    uvl = me.uv_layers.get("photo") or me.uv_layers.new(name="photo")
    U = np.stack([uvpx[:, 0] / W, 1 - uvpx[:, 1] / H], 1)
    li = np.array([l.vertex_index for l in me.loops])
    uvl.data.foreach_set("uv", U[li].ravel())
    me.uv_layers.active_index = 0
    at = me.attributes.get("face_mask") or me.attributes.new("face_mask", "FLOAT", "POINT")
    at.data.foreach_set("value", mask.astype(np.float32))
    print("face verts masked:", int((mask > 0.5).sum()))
    return K, rv, tv


def add_photo_to_material(mat, photo_path, strength=1.0):
    """base colour := mix(original, photo, face_mask)."""
    nt = mat.node_tree; b = nt.nodes["Principled BSDF"]
    src = b.inputs["Base Color"].links[0].from_socket if b.inputs["Base Color"].is_linked else None
    uv = nt.nodes.new("ShaderNodeUVMap"); uv.uv_map = "photo"
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = bpy.data.images.load(photo_path, check_existing=True)
    tex.extension = "EXTEND"; tex.interpolation = "Cubic"
    nt.links.new(uv.outputs["UV"], tex.inputs["Vector"])
    # photo has its own (soft, bright) lighting baked in: slightly darken & desaturate to act as albedo
    hs = nt.nodes.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = 0.95; hs.inputs["Value"].default_value = 0.92
    nt.links.new(tex.outputs["Color"], hs.inputs["Color"])
    at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = "face_mask"
    mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"
    nt.links.new(at.outputs["Fac"], mx.inputs["Factor"])
    if src is not None:
        nt.links.new(src, mx.inputs[6])
    else:
        mx.inputs[6].default_value = b.inputs["Base Color"].default_value
    nt.links.new(hs.outputs["Color"], mx.inputs[7])
    nt.links.new(mx.outputs[2], b.inputs["Base Color"])
    return tex
