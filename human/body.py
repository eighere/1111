"""Rigged female body from MPFB2 (MakeHuman base mesh + 'default' skeleton), skin and eye shaders."""
import math
import bpy
import bmesh
from mathutils import Vector
from mpfb_boot import HumanService, TargetService
import config as C

HELPERS = {
    "eye_l": "helper-l-eye", "eye_r": "helper-r-eye",
    "lash_l1": "helper-l-eyelashes-1", "lash_l2": "helper-l-eyelashes-2",
    "lash_r1": "helper-r-eyelashes-1", "lash_r2": "helper-r-eyelashes-2",
    "teeth_u": "helper-upper-teeth", "teeth_l": "helper-lower-teeth", "tongue": "helper-tongue",
}


def srgb(r, g, b):
    f = lambda c: (c / 255) / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4
    return (f(r), f(g), f(b), 1.0)


def skin_material():
    m = bpy.data.materials.new("Skin"); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = srgb(232, 196, 176)
    b.inputs["Roughness"].default_value = 0.42
    b.inputs["Subsurface Weight"].default_value = 0.35
    b.inputs["Subsurface Radius"].default_value = (1.0, 0.38, 0.22)
    b.inputs["Subsurface Scale"].default_value = 0.006
    b.inputs["Specular IOR Level"].default_value = 0.45
    # pore-scale bump + mottling
    tc = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = 1400; n1.inputs["Detail"].default_value = 6
    n2 = nt.nodes.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 18; n2.inputs["Detail"].default_value = 4
    for n in (n1, n2): nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.12; bp.inputs["Distance"].default_value = 0.0004
    nt.links.new(n1.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = srgb(222, 180, 160); ramp.color_ramp.elements[1].color = srgb(238, 204, 186)
    nt.links.new(n2.outputs["Fac"], ramp.inputs["Fac"])
    m["base_color_socket"] = "ramp"
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    rr = nt.nodes.new("ShaderNodeMapRange"); rr.inputs["To Min"].default_value = 0.36; rr.inputs["To Max"].default_value = 0.52
    nt.links.new(n2.outputs["Fac"], rr.inputs["Value"]); nt.links.new(rr.outputs["Result"], b.inputs["Roughness"])
    return m


def eye_material():
    m = bpy.data.materials.new("Eye"); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = "iris_d"
    ramp = nt.nodes.new("ShaderNodeValToRGB"); cr = ramp.color_ramp
    cr.interpolation = "EASE"
    cr.elements[0].position = 0.0; cr.elements[0].color = srgb(8, 6, 5)
    cr.elements[1].position = 1.0; cr.elements[1].color = srgb(236, 232, 228)
    for pos, col in ((0.085, srgb(10, 7, 5)), (0.11, srgb(70, 42, 26)), (0.20, srgb(52, 30, 18)), (0.235, srgb(25, 15, 10)), (0.27, srgb(226, 220, 214))):
        e = cr.elements.new(pos); e.color = col
    nt.links.new(at.outputs["Fac"], ramp.inputs["Fac"]); nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.3
    b.inputs["Coat Weight"].default_value = 1.0; b.inputs["Coat Roughness"].default_value = 0.02
    b.inputs["Subsurface Weight"].default_value = 0.1
    return m


def simple_material(name, color, rough=0.5, **kw):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = color; b.inputs["Roughness"].default_value = rough
    for k, v in kw.items():
        b.inputs[k].default_value = v
    return m


def _vg_verts(obj, group):
    gi = obj.vertex_groups[group].index
    return [v.index for v in obj.data.vertices if any(g.group == gi and g.weight > 0.5 for g in v.groups)]


def build_body(scene):
    m = TargetService.get_default_macro_info_dict()
    m.update(gender=0.0, age=0.42, muscle=0.45, weight=0.38, proportions=0.9, height=0.55, cupsize=0.62, firmness=0.6)
    m["race"] = {"african": 0.0, "asian": 0.92, "caucasian": 0.08}
    body = HumanService.create_human(macro_detail_dict=m, scale=0.1)
    body.name = "Body"
    rig = HumanService.add_builtin_rig(body, "default")
    rig.name = "Rig"
    if body.name not in scene.collection.all_objects:
        pass
    # bake shape keys into the mesh so the helpers keep the fitted shape (keeps object copies simple)
    # eye iris attribute: normalized distance from the eye's forward pole
    me = body.data
    co = [v.co.copy() for v in me.vertices]
    if me.shape_keys:
        mix = body.shape_key_add(name="__mix", from_mix=True)
        co = [p.co.copy() for p in mix.data]
        body.shape_key_remove(mix)
    attr = me.attributes.new("iris_d", "FLOAT", "POINT")
    for side in ("helper-l-eye", "helper-r-eye"):
        idx = _vg_verts(body, side)
        c = sum((co[i] for i in idx), Vector()) / len(idx)
        r = max((co[i] - c).length for i in idx)
        for i in idx:
            d = (co[i] - c).normalized()
            ang = math.acos(max(-1, min(1, d.dot(Vector((0, -1, 0))))))
            attr.data[i].value = ang / math.pi  # 0 at front pole
    # materials: body uses slot 0 (skin); helpers become separate objects sharing the mesh
    me.materials.clear()
    skin = skin_material(); me.materials.append(skin)
    parts = {}
    mats = {
        "eye": eye_material(),
        "lash": simple_material("Lash", srgb(40, 28, 22), 0.6),
        "teeth": simple_material("Teeth", srgb(235, 230, 215), 0.25, **{"Subsurface Weight": 0.2}),
        "tongue": simple_material("Tongue", srgb(170, 80, 80), 0.4),
    }
    for key, grp in HELPERS.items():
        o = body.copy(); o.name = "Body_" + key
        for md in list(o.modifiers):
            if md.type == "MASK":
                md.vertex_group = grp
        scene.collection.objects.link(o)
        o.material_slots[0].link = "OBJECT"
        o.material_slots[0].material = mats["eye" if key.startswith("eye") else "lash" if key.startswith("lash") else "teeth" if key.startswith("teeth") else "tongue"]
        parts[key] = o
        if key in ("lash_l2", "lash_r2"):
            o.hide_render = True; o.hide_viewport = True
    sub = body.modifiers.new("Subsurf", "SUBSURF"); sub.levels = 1; sub.render_levels = 2
    for k in ("eye_l", "eye_r"):
        s2 = parts[k].modifiers.new("Subsurf", "SUBSURF"); s2.levels = 1; s2.render_levels = 2
    # scale whole character to target height (feet are on z=0)
    bpy.context.view_layer.update()
    zs = [ (body.matrix_world @ co[i]).z for i in _vg_verts(body, "body") ]
    h = max(zs) - min(zs)
    s = C.HEIGHT / h
    rig.scale = (s, s, s)
    print(f"body height {h:.3f} -> scale {s:.3f}")
    return body, rig, parts
