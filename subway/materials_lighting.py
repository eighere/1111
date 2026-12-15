"""Principled-BSDF materials (Blender 5.x) and fluorescent lighting."""
import math
import bpy
import config as C


def kelvin_rgb(k):
    """Approximate blackbody -> linear RGB (Tanner Helland fit, then sRGB->lin)."""
    t = k / 100.0
    r = 255 if t <= 66 else 329.698727446 * ((t - 60) ** -0.1332047592)
    g = 99.4708025861 * math.log(t) - 161.1195681661 if t <= 66 else 288.1221695283 * ((t - 60) ** -0.0755148492)
    b = 255 if t >= 66 else (0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307)
    def lin(c):
        c = max(0, min(255, c)) / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (lin(r), lin(g), lin(b))


def srgb(r, g, b):
    def lin(c):
        c = c / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (lin(r), lin(g), lin(b), 1.0)


def _set(bsdf, name, val):
    if name in bsdf.inputs:
        bsdf.inputs[name].default_value = val


def principled(name, color, rough=0.5, metal=0.0, spec=0.5, emission=None, estr=0.0,
               aniso=0.0, coat=0.0, transmission=0.0, ior=1.45):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    _set(b, "Base Color", color)
    _set(b, "Roughness", rough)
    _set(b, "Metallic", metal)
    _set(b, "Specular IOR Level", spec)
    _set(b, "Anisotropic", aniso)
    _set(b, "Coat Weight", coat)
    _set(b, "Transmission Weight", transmission)
    _set(b, "IOR", ior)
    if emission is not None:
        _set(b, "Emission Color", emission)
        _set(b, "Emission Strength", estr)
    m.diffuse_color = color
    return m


def add_noise_variation(m, scale=40.0, amount=0.15, bump=0.0, stretch=None):
    """Mix a noise texture into base colour (+optional bump) so no surface is flat-grey."""
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    base = tuple(b.inputs["Base Color"].default_value)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    if stretch:
        mp.inputs["Scale"].default_value = stretch
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = 8.0
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = tuple(c * (1 - amount) for c in base[:3]) + (1,)
    ramp.color_ramp.elements[1].color = tuple(min(1, c * (1 + amount)) for c in base[:3]) + (1,)
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    if bump > 0:
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump
        bp.inputs["Distance"].default_value = 0.002
        nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    # roughness variation as well
    rmap = nt.nodes.new("ShaderNodeMapRange")
    r0 = b.inputs["Roughness"].default_value
    rmap.inputs["To Min"].default_value = max(0.02, r0 * 0.75)
    rmap.inputs["To Max"].default_value = min(1.0, r0 * 1.25)
    nt.links.new(nz.outputs["Fac"], rmap.inputs["Value"])
    nt.links.new(rmap.outputs["Result"], b.inputs["Roughness"])
    return m


def _micro_bump(m, scale, strength):
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = 4
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = strength
    bp.inputs["Distance"].default_value = 0.0005
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])


def _floor_seams(m):
    """dark seam lines every 1.25 m along Y + speckle flecks, multiplied into base colour."""
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    src = b.inputs["Base Color"].links[0].from_socket
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["Object"], sep.inputs[0])
    md = nt.nodes.new("ShaderNodeMath"); md.operation = "PINGPONG"; md.inputs[1].default_value = 0.625
    nt.links.new(sep.outputs["Y"], md.inputs[0])
    lt = nt.nodes.new("ShaderNodeMath"); lt.operation = "LESS_THAN"; lt.inputs[1].default_value = 0.003
    nt.links.new(md.outputs[0], lt.inputs[0])
    vor = nt.nodes.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 140
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    fl = nt.nodes.new("ShaderNodeMath"); fl.operation = "LESS_THAN"; fl.inputs[1].default_value = 0.08
    nt.links.new(vor.outputs["Distance"], fl.inputs[0])
    a1 = nt.nodes.new("ShaderNodeMath"); a1.operation = "MULTIPLY_ADD"; a1.inputs[1].default_value = -0.45; a1.inputs[2].default_value = 1.0
    nt.links.new(lt.outputs[0], a1.inputs[0])
    a2 = nt.nodes.new("ShaderNodeMath"); a2.operation = "MULTIPLY_ADD"; a2.inputs[1].default_value = -0.25; a2.inputs[2].default_value = 1.0
    nt.links.new(fl.outputs[0], a2.inputs[0])
    a3 = nt.nodes.new("ShaderNodeMath"); a3.operation = "MULTIPLY"
    nt.links.new(a1.outputs[0], a3.inputs[0]); nt.links.new(a2.outputs[0], a3.inputs[1])
    mul = nt.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs["Factor"].default_value = 1.0
    cmb = nt.nodes.new("ShaderNodeCombineXYZ")
    for i in range(3): nt.links.new(a3.outputs[0], cmb.inputs[i])
    nt.links.new(src, mul.inputs[6]); nt.links.new(cmb.outputs[0], mul.inputs[7])
    nt.links.new(mul.outputs[2], b.inputs["Base Color"])


def build_materials():
    M = {}
    M["steel"] = add_noise_variation(
        principled("BrushedSteel", srgb(200, 202, 205), rough=0.22, metal=1.0, aniso=0.6),
        scale=6, amount=0.06, bump=0.08, stretch=(1, 1, 400))
    M["steel_dark"] = add_noise_variation(
        principled("SteelDark", srgb(150, 152, 156), rough=0.35, metal=1.0, aniso=0.4),
        scale=6, amount=0.05, stretch=(400, 1, 1))
    M["floor"] = add_noise_variation(
        principled("FloorVinyl", srgb(112, 110, 104), rough=0.45, coat=0.1), scale=260, amount=0.30, bump=0.05)
    add_noise_variation(M["floor"], scale=1.5, amount=0.12)  # large-scale grime/wear
    _floor_seams(M["floor"])
    M["floor_strip"] = add_noise_variation(
        principled("FloorStrip", srgb(160, 150, 120), rough=0.3, coat=0.3), scale=180, amount=0.2)
    M["wall"] = add_noise_variation(
        principled("WallFRP", srgb(226, 226, 220), rough=0.35), scale=25, amount=0.04)
    M["ceiling"] = add_noise_variation(
        principled("Ceiling", srgb(235, 236, 233), rough=0.45), scale=20, amount=0.03)
    M["cushion"] = add_noise_variation(
        principled("SeatFabric", srgb(40, 92, 120), rough=0.85, spec=0.2), scale=300, amount=0.25, bump=0.15)
    _set(M["cushion"].node_tree.nodes["Principled BSDF"], "Sheen Weight", 0.12)
    _set(M["cushion"].node_tree.nodes["Principled BSDF"], "Sheen Tint", srgb(90, 160, 190))
    M["cushion_pri"] = add_noise_variation(
        principled("SeatPriority", srgb(150, 62, 66), rough=0.88, spec=0.2), scale=300, amount=0.25, bump=0.15)
    _set(M["cushion_pri"].node_tree.nodes["Principled BSDF"], "Sheen Weight", 0.12)
    _set(M["cushion_pri"].node_tree.nodes["Principled BSDF"], "Sheen Tint", srgb(200, 110, 110))
    M["glass"] = principled("Glass", srgb(220, 235, 230), rough=0.02, transmission=1.0, ior=1.5)
    M["rubber"] = principled("Rubber", srgb(25, 25, 27), rough=0.6)
    M["handle"] = principled("HandlePlastic", srgb(235, 235, 230), rough=0.3, coat=0.2)
    M["strap"] = principled("StrapYellow", srgb(220, 175, 40), rough=0.6)
    M["ad"] = add_noise_variation(principled("AdPanel", srgb(70, 120, 170), rough=0.25, coat=0.5), scale=3, amount=0.4)
    M["ad2"] = add_noise_variation(principled("AdPanel2", srgb(210, 140, 70), rough=0.25, coat=0.5), scale=3, amount=0.4)
    M["routemap"] = principled("RouteMapLED", srgb(20, 20, 20), emission=srgb(60, 180, 90), estr=2.0)
    M["led_amber"] = principled("LED_Amber", srgb(10, 10, 10), emission=srgb(255, 150, 30), estr=3.0)
    M["tunnel"] = add_noise_variation(principled("TunnelConcrete", srgb(45, 44, 42), rough=0.9), scale=4, amount=0.4)
    M["tunnel_lamp"] = principled("TunnelLamp", srgb(255, 230, 190), emission=srgb(255, 215, 160), estr=60.0)
    lk = kelvin_rgb(C.LIGHT_K)
    M["light_panel"] = principled("LightPanel", (1, 1, 1, 1), emission=lk + (1,), estr=3.0)
    # skin / shoes for 3-D legs (tone sampled from photo face/thigh highlights)
    M["skin"] = add_noise_variation(principled("Skin", srgb(198, 154, 133), rough=0.5, spec=0.35), scale=60, amount=0.05)
    b = M["skin"].node_tree.nodes["Principled BSDF"]
    _set(b, "Subsurface Weight", 0.35)
    _set(b, "Subsurface Radius", (1.0, 0.35, 0.2))
    _set(b, "Subsurface Scale", 0.005)
    _set(b, "Roughness", 0.45)
    _micro_bump(M["skin"], 900, 0.06)
    M["shoe"] = add_noise_variation(principled("ShoeLeather", srgb(225, 222, 214), rough=0.5, coat=0.1), scale=400, amount=0.04, bump=0.1)
    M["sole"] = principled("ShoeSole", srgb(232, 226, 210), rough=0.6)
    _set(M["sole"].node_tree.nodes["Principled BSDF"], "Subsurface Weight", 0.1)
    M["sole_line"] = principled("SoleLine", srgb(150, 145, 135), rough=0.6)
    M["lace"] = add_noise_variation(principled("Lace", srgb(235, 233, 228), rough=0.85), scale=900, amount=0.1, bump=0.2)
    M["shoe_accent"] = principled("ShoeAccent", srgb(110, 112, 118), rough=0.5)
    M["sock"] = add_noise_variation(principled("Sock", srgb(238, 236, 232), rough=0.95), scale=700, amount=0.06, bump=0.3)
    M["skirt"] = add_noise_variation(principled("SkirtWool", srgb(62, 64, 70), rough=0.85, spec=0.2), scale=500, amount=0.12, bump=0.1)
    M["cctv"] = principled("CCTVDome", srgb(20, 20, 22), rough=0.08, coat=1.0)
    M["grille"] = principled("Grille", srgb(55, 57, 60), rough=0.5, metal=0.6)
    M["sticker_y"] = principled("StickerYellow", srgb(235, 190, 30), rough=0.4)
    M["sticker_p"] = principled("StickerPriority", srgb(220, 120, 60), rough=0.4)
    M["dest_led"] = principled("DestLED", srgb(5, 5, 5), emission=srgb(255, 120, 20), estr=4.0)
    nt = M["dest_led"].node_tree; b2 = nt.nodes["Principled BSDF"]
    br = nt.nodes.new("ShaderNodeTexBrick"); br.inputs["Scale"].default_value = 60
    br.inputs["Mortar Size"].default_value = 0.35
    tc = nt.nodes.new("ShaderNodeTexCoord"); nt.links.new(tc.outputs["Object"], br.inputs["Vector"])
    ms = nt.nodes.new("ShaderNodeMath"); ms.operation = "MULTIPLY"; ms.inputs[1].default_value = 4.0
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 25
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    gt = nt.nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 0.5
    nt.links.new(nz.outputs["Fac"], gt.inputs[0])
    m2 = nt.nodes.new("ShaderNodeMath"); m2.operation = "MULTIPLY"
    nt.links.new(br.outputs["Fac"], m2.inputs[0]); nt.links.new(gt.outputs[0], m2.inputs[1])
    nt.links.new(m2.outputs[0], ms.inputs[0]); nt.links.new(ms.outputs[0], b2.inputs["Emission Strength"])
    return M


def build_lighting(scene):
    """Ceiling area lights along the aisle + dim fill + world."""
    lk = kelvin_rgb(C.LIGHT_K)
    objs = []
    for side in (-0.55, 0.55):
        y = -C.CAR_LEN / 2 + 1.2
        while y < C.CAR_LEN / 2 - 1.0:
            ld = bpy.data.lights.new(f"Fluo_{side}_{y:.1f}", "AREA")
            ld.shape = "RECTANGLE"; ld.size = 0.18; ld.size_y = 2.2
            ld.energy = 70.0; ld.color = lk
            ld.spread = math.radians(150)
            o = bpy.data.objects.new(ld.name, ld)
            o.location = (side, y, C.CEIL_H - 0.03)
            scene.collection.objects.link(o); objs.append(o)
            y += 2.4
    # soft bounce fill from floor direction to avoid crushed shadows under chin/seats
    fd = bpy.data.lights.new("FloorBounce", "AREA"); fd.size = 2.5; fd.size_y = 16
    fd.shape = "RECTANGLE"; fd.energy = 35; fd.color = (1.0, 0.95, 0.88)
    fo = bpy.data.objects.new("FloorBounce", fd); fo.location = (0, 0, 0.05)
    fo.rotation_euler = (math.pi, 0, 0)
    scene.collection.objects.link(fo)
    w = bpy.data.worlds.new("World"); scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.02, 0.022, 0.025, 1)
    bg.inputs["Strength"].default_value = 1.0
    return objs
