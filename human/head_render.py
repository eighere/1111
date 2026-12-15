"""Front render of the bare MPFB head (for landmark detection -> face projection). Writes build/head_front.png + head_cam.json."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
from mpfb_boot import *  # noqa
import config as C
import body as B

sc = bpy.context.scene
b, r, p = B.build_body(sc)
bpy.context.view_layer.update()
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.6, 0.6, 0.6, 1)
l = bpy.data.lights.new("k", "AREA"); l.size = 2; l.energy = 150
o = bpy.data.objects.new("k", l); o.location = (0, -1.5, 1.9); o.rotation_euler = (1.2, 0, 0); sc.collection.objects.link(o)
hc = r.matrix_world @ r.pose.bones["head"].head
cd = bpy.data.cameras.new("hc"); cd.lens = 85
cam = bpy.data.objects.new("hc", cd); sc.collection.objects.link(cam)
cam.location = (hc.x, hc.y - 1.0, hc.z + 0.08); cam.rotation_euler = (1.5708, 0, 0)
sc.camera = cam
sc.render.engine = "CYCLES"; sc.cycles.samples = 16; sc.cycles.use_denoising = True
sc.render.resolution_x = sc.render.resolution_y = 1024; sc.view_settings.view_transform = "Standard"
sc.render.filepath = os.path.join(C.BUILD, "head_front.png"); bpy.ops.render.render(write_still=True)
json.dump({"cam_loc": list(cam.location), "cam_rot": list(cam.rotation_euler), "lens": 85, "sensor": cd.sensor_width, "res": 1024},
          open(os.path.join(C.BUILD, "head_cam.json"), "w"))
