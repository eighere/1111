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


def build_materials():
    M = {}
    M["steel"] = add_noise_variation(
        principled("BrushedSteel", srgb(200, 202, 205), rough=0.22, metal=1.0, aniso=0.6),
        scale=6, amount=0.06, bump=0.08, stretch=(1, 1, 400))
    M["steel_dark"] = add_noise_variation(
        principled("SteelDark", srgb(150, 152, 156), rough=0.35, metal=1.0, aniso=0.4),
        scale=6, amount=0.05, stretch=(400, 1, 1))
    M["floor"] = add_noise_variation(
        principled("FloorVinyl", srgb(105, 104, 100), rough=0.2, coat=0.5), scale=180, amount=0.25, bump=0.05)
    M["floor_strip"] = add_noise_variation(
        principled("FloorStrip", srgb(160, 150, 120), rough=0.3, coat=0.3), scale=180, amount=0.2)
    M["wall"] = add_noise_variation(
        principled("WallFRP", srgb(226, 226, 220), rough=0.35), scale=25, amount=0.04)
    M["ceiling"] = add_noise_variation(
        principled("Ceiling", srgb(235, 236, 233), rough=0.45), scale=20, amount=0.03)
    M["cushion"] = add_noise_variation(
        principled("SeatFabric", srgb(40, 92, 120), rough=0.85, spec=0.2), scale=300, amount=0.25, bump=0.15)
    M["cushion_pri"] = add_noise_variation(
        principled("SeatPriority", srgb(170, 45, 55), rough=0.85, spec=0.2), scale=300, amount=0.25, bump=0.15)
    M["glass"] = principled("Glass", srgb(220, 235, 230), rough=0.02, transmission=1.0, ior=1.5)
    M["rubber"] = principled("Rubber", srgb(25, 25, 27), rough=0.6)
    M["handle"] = principled("HandlePlastic", srgb(235, 235, 230), rough=0.3, coat=0.2)
    M["strap"] = principled("StrapYellow", srgb(220, 175, 40), rough=0.6)
    M["ad"] = add_noise_variation(principled("AdPanel", srgb(70, 120, 170), rough=0.25, coat=0.5), scale=3, amount=0.4)
    M["ad2"] = add_noise_variation(principled("AdPanel2", srgb(210, 140, 70), rough=0.25, coat=0.5), scale=3, amount=0.4)
    M["routemap"] = principled("RouteMapLED", srgb(20, 20, 20), emission=srgb(60, 180, 90), estr=2.0)
    M["led_amber"] = principled("LED_Amber", srgb(10, 10, 10), emission=srgb(255, 150, 30), estr=3.0)
    M["tunnel"] = add_noise_variation(principled("TunnelConcrete", srgb(45, 44, 42), rough=0.9), scale=4, amount=0.4)
    M["tunnel_lamp"] = principled("TunnelLamp", srgb(255, 230, 190), emission=srgb(255, 215, 160), estr=25.0)
    lk = kelvin_rgb(C.LIGHT_K)
    M["light_panel"] = principled("LightPanel", (1, 1, 1, 1), emission=lk + (1,), estr=3.0)
    # skin / shoes for 3-D legs (tone sampled from photo face/thigh highlights)
    M["skin"] = add_noise_variation(principled("Skin", srgb(214, 170, 148), rough=0.5, spec=0.35), scale=60, amount=0.04)
    b = M["skin"].node_tree.nodes["Principled BSDF"]
    _set(b, "Subsurface Weight", 0.15)
    _set(b, "Subsurface Radius", (0.8, 0.35, 0.2))
    _set(b, "Subsurface Scale", 0.02)
    M["shoe"] = principled("ShoeLeather", srgb(225, 222, 214), rough=0.35, coat=0.2)
    M["sole"] = principled("ShoeSole", srgb(200, 195, 185), rough=0.7)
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
