"""Warehouse club main aisle: procedural Blender scene matched to the concept image (plates/aisle.png).

Run headless:
  blender --factory-startup --background --python blender/warehouse_aisle.py -- <out.png> [eevee|cycles] [samples] [shot] [first last total]

With a frame range, <out.png> is a folder: frames first..last (0-based) of a total-frame camera move are written there.

Everything is generated here: no external assets except the optional ambientCG wood for pallets.
Units: metres. Aisle runs along -Y (away from camera). Racks either side of a 7 m aisle.
Deterministic: all variation comes from a seeded random.Random.
"""
import math
import os
import random
import sys
import time

T0 = time.time()

import bmesh
import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = os.path.abspath(argv[0]) if argv else os.path.abspath("aisle_test.png")
ENGINE = argv[1] if len(argv) > 1 else "eevee"
SAMPLES = int(argv[2]) if len(argv) > 2 else 64
HERE = os.path.dirname(os.path.abspath(__file__))
AMB = os.path.join(HERE, "..", "assets", "cache", "ambientcg")
R = random.Random(2026)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
col = scene.collection

# ------------------------------------------------------------------ materials
def mat(name, color, rough=0.5, metal=0.0, emit=None, emit_strength=0.0, alpha=1.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.05
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_strength
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = "BLENDED"
    return m

def srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)

def noise_mat(name, c1, c2, scale=8.0, rough=(0.25, 0.45), bump=0.05, coat=0.0):
    """Two-tone noise material (concrete, cardboard): colour + roughness variation + bump."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = 8
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*c1, 1)
    ramp.color_ramp.elements[1].color = (*c2, 1)
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = rough[0]
    mr.inputs["To Max"].default_value = rough[1]
    nt.links.new(nz.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], b.inputs["Roughness"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = bump
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.08
    return m

M = {
    "floor": noise_mat("concrete", srgb("#c8b9a2"), srgb("#e0d3bd"), scale=3, rough=(0.12, 0.3), bump=0.02, coat=0.35),
    "line": mat("yellow_line", srgb("#e3b31f"), 0.35),
    "blue": mat("rack_blue", srgb("#2456a6"), 0.35, 0.4),
    "orange": mat("rack_orange", srgb("#e8661f"), 0.35, 0.3),
    "card": noise_mat("cardboard", srgb("#b88a55"), srgb("#cfa575"), scale=14, rough=(0.6, 0.8), bump=0.08),
    "card2": noise_mat("cardboard_light", srgb("#c9a06b"), srgb("#dcbb8a"), scale=14, rough=(0.6, 0.8), bump=0.08),
    "tape": mat("tape", srgb("#a57a45"), 0.4),
    "wrap": mat("shrinkwrap", (0.95, 0.95, 0.97), 0.08, 0.0, alpha=0.18),
    "pallet": noise_mat("pallet_wood", srgb("#a5774a"), srgb("#c49a68"), scale=20, rough=(0.6, 0.85), bump=0.15),
    "rubber": mat("tyre", srgb("#1d1e21"), 0.7),
    "rim": mat("rim", srgb("#9aa0a6"), 0.3, 0.9),
    "mattress": noise_mat("mattress", srgb("#ecebe6"), srgb("#f7f6f2"), scale=30, rough=(0.7, 0.9), bump=0.2),
    "mband": mat("mattress_band", srgb("#3b6fb3"), 0.5),
    "water": mat("water_bottle", srgb("#9cc9e8"), 0.05, 0.0, alpha=0.55, coat=0.5),
    "cap": mat("cap", srgb("#2a5ea8"), 0.4),
    "tvbox": noise_mat("tv_box", srgb("#c8a170"), srgb("#d8b789"), scale=10, rough=(0.6, 0.75), bump=0.05),
    "tvprint": None,
    "steel": mat("steel", srgb("#8a9198"), 0.45, 0.8),
    "roof": mat("roof", srgb("#b8b3aa"), 0.8),
    "truss": mat("truss", srgb("#5d6670"), 0.5, 0.6),
    "sky": mat("skylight", (1, 1, 1), 0.2, emit=srgb("#fff1d6"), emit_strength=30.0),
    "lampshade": mat("lampshade", srgb("#1d2f4f"), 0.4, 0.5),
    "bulb": mat("bulb", (1, 1, 1), 0.2, emit=srgb("#ffd9a0"), emit_strength=40.0),
    "wall": noise_mat("wall", srgb("#d8cfbf"), srgb("#e6ddcd"), scale=2, rough=(0.8, 0.9), bump=0.02),
    "navy": mat("navy", srgb("#1f3459"), 0.6),
    "sack": noise_mat("rice_sack", srgb("#efe9dc"), srgb("#f8f4ea"), scale=25, rough=(0.8, 0.95), bump=0.15),
    "red": mat("red_pack", srgb("#c2453a"), 0.5),
    "green": mat("green_pack", srgb("#5f8f4e"), 0.5),
    "oil": mat("oil", srgb("#e8b52a"), 0.1, 0.0, alpha=0.8, coat=0.6),
}

TEX = os.path.join(HERE, "tex")
def img_mat(name, file, rough=0.6):
    """Image-textured material (packaging prints made from the concept art crops)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(os.path.join(TEX, file))
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    return m

stripe_m = mat("sign_stripe", srgb("#e7b42a"), 0.45)
M["tvprint"] = img_mat("tv_art", "tv_art.png", 0.5)
PRINTS = {k: img_mat(k, k + ".png", 0.55) for k in ("cans", "oil", "rice", "water", "mattress")}
CASES = [img_mat(k, k + ".png", 0.7) for k in ("case_red", "case_blue", "case_green", "case_teal")]
# ------------------------------------------------------------------ helpers
_meshes = {}

def finish_mesh(bm, name, smooth=False):
    me = bpy.data.meshes.new(name)
    if smooth:
        for f in bm.faces:
            f.smooth = True
    bm.to_mesh(me)
    bm.free()
    return me

def cube_mesh(key, sx, sy, sz):
    """Shared bevelled box meshes. Each face carries the whole 0-1 print, upright (v = height on side faces)."""
    k = (key, round(sx, 3), round(sy, 3), round(sz, 3))
    if k not in _meshes:
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co.x *= sx
            v.co.y *= sy
            v.co.z *= sz
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(sx, sy, sz) * 0.04, segments=2, profile=0.5, affect="EDGES")
        bm.normal_update()
        uv = bm.loops.layers.uv.new("UVMap")
        for f in bm.faces:
            n = f.normal
            ax = max(range(3), key=lambda i: abs(n[i]))
            for lp in f.loops:
                c = lp.vert.co
                if ax == 0:
                    u, v_ = (c.y / sy) * (1 if n.x > 0 else -1), c.z / sz
                elif ax == 1:
                    u, v_ = (c.x / sx) * (-1 if n.y > 0 else 1), c.z / sz
                else:
                    u, v_ = c.x / sx, c.y / sy
                lp[uv].uv = (u + 0.5, v_ + 0.5)
        _meshes[k] = finish_mesh(bm, key)
    return _meshes[k]

def box(sx, sy, sz, x, y, z, material, key="b", rot=0.0):
    me = cube_mesh(key + material.name, sx, sy, sz)
    if not me.materials:
        me.materials.append(material)
    o = bpy.data.objects.new("box", me)
    o.location = (x, y, z + sz / 2)
    o.rotation_euler[2] = rot
    col.objects.link(o)
    return o

def place(me, x, y, z, rot=(0, 0, 0)):
    o = bpy.data.objects.new(me.name, me)
    o.location = (x, y, z)
    o.rotation_euler = rot
    col.objects.link(o)
    return o

def cyl_mesh(r, h, material, verts=24):
    k = ("cyl", round(r, 3), round(h, 3), material.name, verts)
    if k not in _meshes:
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=r, radius2=r, depth=h)
        for f in bm.faces:
            f.smooth = len(f.verts) == 4
        me = finish_mesh(bm, "cyl")
        me.materials.append(material)
        _meshes[k] = me
    return _meshes[k]

def cyl(r, h, x, y, z, material, verts=24, rot=(0, 0, 0)):
    return place(cyl_mesh(r, h, material, verts), x, y, z, rot)

def sphere_mesh(r, material):
    k = ("sph", round(r, 3), material.name)
    if k not in _meshes:
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=r)
        me = finish_mesh(bm, "sphere", smooth=True)
        me.materials.append(material)
        _meshes[k] = me
    return _meshes[k]

def torus_mesh(R_, r_, material, nu=32, nv=14):
    k = ("torus", R_, r_, material.name)
    if k not in _meshes:
        vs, fs = [], []
        for i in range(nu):
            a = 2 * math.pi * i / nu
            for j in range(nv):
                b = 2 * math.pi * j / nv
                vs.append(((R_ + r_ * math.cos(b)) * math.cos(a), (R_ + r_ * math.cos(b)) * math.sin(a), r_ * math.sin(b)))
                fs.append((i * nv + j, ((i + 1) % nu) * nv + j, ((i + 1) % nu) * nv + (j + 1) % nv, i * nv + (j + 1) % nv))
        me = bpy.data.meshes.new("torus")
        me.from_pydata(vs, [], fs)
        for p_ in me.polygons:
            p_.use_smooth = True
        me.materials.append(material)
        _meshes[k] = me
    return _meshes[k]

# ------------------------------------------------------------------ shell
L = 90.0           # aisle length (m)
AW = 7.0           # aisle width
H = 13.0           # roof height
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, -L / 2 + 6, 0))
fl = bpy.context.active_object
fl.scale = (60, L + 30, 1)
fl.data.materials.append(M["floor"])
for sx in (-AW / 2 + 0.35, AW / 2 - 0.35):
    box(0.14, L, 0.004, sx, -L / 2 + 6, 0.0, M["line"], key="line")
# roof + skylights + trusses
# The roof has real openings over the aisle so the sun comes through the skylights as shafts in the haze.
SKY_W, SKY_L = 3.4, 4.4
for sx in (-1, 1):
    box(30 - SKY_W / 2, L + 30, 0.2, sx * (SKY_W / 2 + (30 - SKY_W / 2) / 2), -L / 2 + 6, H, M["roof"], key="roofside")
glass = mat("glass", (0.95, 0.97, 1.0), 0.02, alpha=0.08)
frame = mat("skyframe", srgb("#4a525c"), 0.5, 0.6)
for i in range(-3, 16):
    y = 4 - i * 6
    box(SKY_W, 6 - SKY_L, 0.2, 0, y - 3, H, M["roof"], key="roofgap")      # solid roof between skylights
    gp = box(SKY_W, SKY_L, 0.02, 0, y, H + 0.05, glass, key="glass")
    gp.visible_shadow = False
    for k in (-1, 0, 1):
        box(0.06, SKY_L, 0.08, k * SKY_W / 3, y, H, frame, key="mull")       # glazing bars
    box(SKY_W, 0.06, 0.08, 0, y, H, frame, key="mullx")
    box(24, 0.18, 0.6, 0, y - 3, H - 0.8, M["truss"], key="truss")
# bright sky above the openings
skyp = box(40, L + 40, 0.1, 0, -L / 2 + 6, H + 6, M["sky"], key="skyplane")
skyp.visible_shadow = False
for x in (-4.5, 4.5):
    box(0.25, L, 0.35, x, -L / 2 + 6, H - 1.2, M["truss"], key="purlin")
# far wall glow (the warm haze at the end of the aisle)
box(40, 0.3, H, 0, -L + 2, 0, mat("glowwall", srgb("#f0c98f"), 0.9, emit=srgb("#ffcf8a"), emit_strength=3.0), key="farwall")
# side walls behind the racks
for sx in (-28, 28):
    box(0.3, L + 30, H, sx, -L / 2 + 6, 0, M["wall"], key="sidewall")
    box(0.32, L + 30, 2.2, sx, -L / 2 + 6, 0, M["navy"], key="sidenavy")

# pendant lamps over the aisle
for i in range(-3, 14):
    y = 2 - i * 6.5
    for x in (-2.2, 2.2) if i % 2 else (0,):
        cyl(0.012, 3.0, x, y, H - 1.5, M["steel"], 6)
        cyl(0.55, 0.32, x, y, H - 3.1, M["lampshade"], 32)
        place(sphere_mesh(0.16, M["bulb"]), x, y, H - 3.3)
        lt = bpy.data.lights.new("pend", "SPOT")
        lt.energy = 900
        lt.spot_size = math.radians(100)
        lt.spot_blend = 0.8
        lt.color = srgb("#ffd6a0")
        lt.shadow_soft_size = 0.3
        lt.use_shadow = False  # fill light only: keeps Eevee's shadow pool for the sun
        lo = bpy.data.objects.new("pend", lt)
        lo.location = (x, y, H - 3.4)
        col.objects.link(lo)

# ------------------------------------------------------------------ racks (both sides)
BAY = 2.8
LEVELS = [0.0, 2.6, 5.0, 7.4, 9.8]
DEPTH = 1.3

def wrapped_load(x, y, z, w, d, h, light=False, simple=False):
    """A pallet with a stack of cases and a thin shrink-wrap shell. simple=True: one printed block (far rows)."""
    box(w + 0.05, d + 0.05, 0.14, x, y, z, M["pallet"], key="pal")
    if simple:
        rr = (int(abs(y) * 7) + int(abs(x) * 3) + int(z)) % 6
        box(w, d, h, x, y, z + 0.14, CASES[rr % 4] if rr < 4 else M["card"], key="block")
        return
    nx, ny, nz = 2, 2, max(1, int(h / 0.42))
    cw, cd, ch = w / nx, d / ny, h / nz
    for i in range(nx):
        for j in range(ny):
            for k in range(nz):
                rr = (i * 7 + j * 3 + k * 5 + int(abs(y) * 7) + int(abs(x) * 3)) % 9
                m = CASES[rr % 4] if rr < 4 else (M["card2"] if (light or rr % 2) else M["card"])
                box(cw * 0.97, cd * 0.97, ch * 0.96, x - w / 2 + cw * (i + 0.5), y - d / 2 + cd * (j + 0.5), z + 0.14 + k * ch, m, key="case")
    box(w + 0.02, d + 0.02, h, x, y, z + 0.14, M["wrap"], key="wrap")

def rack_side(xc, facing, simple=False):
    n = int(L / BAY)
    for b in range(n + 1):
        y = 4 - b * BAY
        for dx in (-DEPTH / 2, DEPTH / 2):
            box(0.1, 0.1, 11.2, xc + dx, y, 0, M["blue"], key="up")
        if b < n:
            yc = y - BAY / 2
            for lv in LEVELS[1:]:
                for dx in (-DEPTH / 2, DEPTH / 2):
                    box(0.1, BAY, 0.16, xc + dx, yc, lv - 0.16, M["orange"], key="beam")
            for k, lv in enumerate(LEVELS):
                for slot in (-0.68, 0.68):
                    if R.random() < 0.07:
                        continue
                    hh = round(R.uniform(1.2, 1.9), 1)
                    wrapped_load(xc, yc + slot, lv, 1.0, 1.15, min(hh, 2.2), light=R.random() < 0.3, simple=simple)

# Rack rows fill the hall out to the side walls (x = +/-28). Near rows are fully detailed; far rows use printed blocks.
for xc, facing in ((-AW / 2 - DEPTH / 2, 1), (AW / 2 + DEPTH / 2, -1)):
    s = -1 if facing > 0 else 1
    rack_side(xc, facing)
    rack_side(xc + s * 4.5, facing)
    for k in range(2, 6):
        rack_side(xc + s * 4.5 * k, facing, simple=True)

# Roof services: ducts and sprinkler mains run the length of the hall
duct = mat("duct", srgb("#a9b0b8"), 0.35, 0.8)
for x in (-12, 12, -21, 21):
    cyl(0.45, L + 20, x, -L / 2 + 8, H - 1.0, duct, 24, rot=(math.pi / 2, 0, 0))
for x in (-6, 6, -17, 17, -25, 25):
    cyl(0.05, L + 20, x, -L / 2 + 8, H - 0.5, mat("sprinkler", srgb("#b8302a"), 0.5), 8, rot=(math.pi / 2, 0, 0))
# High clerestory windows along both side walls
win = mat("clerestory", srgb("#fbe6c4"), 0.3, emit=srgb("#ffe2b0"), emit_strength=5.0)
for sx in (-27.8, 27.8):
    for i in range(14):
        box(0.05, 4.0, 1.4, sx, 14 - i * 7.5, 9.6, win, key="clere")
# Blank hanging aisle-marker signs (navy with a yellow band) at the front end of each aisle
for k in range(-5, 6):
    if k == 0:
        continue
    x = k * 4.5 + (0.0 if k > 0 else 0.0)
    sg = box(1.6, 0.08, 0.7, x * 1.0, 4.6, 6.2, M["navy"], key="aislesign")
    box(1.62, 0.09, 0.14, x * 1.0, 4.6, 6.2, stripe_m, key="aislesignband")

# ------------------------------------------------------------------ ground-level product displays
def tv_box(x, y, z, rot=0.0):
    o = box(1.45, 0.18, 0.92, x, y, z, M["tvbox"], key="tv", rot=rot)
    # printed TV picture on the box face (a thin dark panel with a warm horizon)
    p = box(1.05, 0.005, 0.6, x, y + 0.093 * (1 if math.cos(rot) > 0 else -1), z + 0.17, M["tvprint"], key="tvp", rot=rot)
    return o

def tyre_stack(x, y, n):
    for k in range(n):
        place(torus_mesh(0.33, 0.13, M["rubber"]), x, y, 0.15 + 0.14 + k * 0.27)

def mattress_rolls(x, y, n):
    for k in range(n):
        for j in range(2):
            o = cyl(0.32, 1.6, x, y - 0.35 + j * 0.7, 0.14 + 0.32 + k * 0.62, M["mattress"], 32, rot=(0, math.pi / 2, 0))
            cyl(0.325, 0.08, x - 0.4, y - 0.35 + j * 0.7, 0.14 + 0.32 + k * 0.62, M["mband"], 32, rot=(0, math.pi / 2, 0))
            cyl(0.325, 0.08, x + 0.4, y - 0.35 + j * 0.7, 0.14 + 0.32 + k * 0.62, M["mband"], 32, rot=(0, math.pi / 2, 0))

# one bottle mesh, instanced
bottle_me = cyl_mesh(0.04, 0.26, M["water"], 12)

def water_pallet(x, y, layers=5):
    box(1.1, 1.2, 0.14, x, y, 0, M["pallet"], key="pal")
    for k in range(layers):
        for i in range(10):
            for j in range(11):
                o = bpy.data.objects.new("bottle", bottle_me)
                o.location = (x - 0.45 + i * 0.1, y - 0.5 + j * 0.1, 0.14 + 0.13 + k * 0.27)
                col.objects.link(o)
        box(1.04, 1.14, 0.012, x, y, 0.14 + 0.265 + k * 0.27, M["card2"], key="tray")
    box(1.06, 1.16, layers * 0.27, x, y, 0.14, M["wrap"], key="wrapw")

def sack_pallet(x, y, mat_):
    mat_ = PRINTS["rice"]
    box(1.1, 1.2, 0.14, x, y, 0, M["pallet"], key="pal")
    for k in range(5):
        for j in range(2):
            o = box(1.0, 0.55, 0.2, x, y - 0.28 + j * 0.56, 0.14 + k * 0.21, mat_, key="sack")

def case_pallet(x, y, mat_, layers=4):
    box(1.1, 1.2, 0.14, x, y, 0, M["pallet"], key="pal")
    pm = {M["red"]: PRINTS["cans"], M["green"]: PRINTS["cans"], M["oil"]: PRINTS["oil"]}.get(mat_, mat_)
    box(1.06, 1.16, layers * 0.31, x, y, 0.14, pm, key="print")
    box(1.08, 1.18, layers * 0.31, x, y, 0.14, M["wrap"], key="wrapp")
# left side (near camera): TVs, tyres, mattresses; right side: water, groceries
ED = AW / 2 - 0.85  # distance from centre to the display line
y = 0.5
left_seq = ["tv", "tyre", "mattress", "tv", "tyre", "case_red", "mattress", "tv", "tyre", "case_green"]
right_seq = ["water", "water", "sack", "case_red", "oil", "water", "case_green", "sack", "water", "case_red"]
for i in range(48):
    yy = 1.0 - i * 1.8
    kind = left_seq[i % len(left_seq)]
    xl = -ED
    if kind == "tv":
        box(1.6, 1.2, 0.14, xl, yy, 0, M["pallet"], key="pal")
        for k in range(3):
            tv_box(xl, yy - 0.3, 0.14 + k * 0.93, rot=math.pi / 2 * 0)
            tv_box(xl, yy + 0.3, 0.14 + k * 0.93, rot=0)
    elif kind == "tyre":
        for j in range(2):
            tyre_stack(xl - 0.0, yy - 0.4 + j * 0.8, 6)
    elif kind == "mattress":
        box(1.7, 1.4, 0.14, xl, yy, 0, M["pallet"], key="palm")
        mattress_rolls(xl, yy, 3)
    else:
        case_pallet(xl, yy, M["red"] if kind == "case_red" else M["green"])
    kind = right_seq[i % len(right_seq)]
    xr = ED
    if kind == "water":
        water_pallet(xr, yy, 5)
    elif kind == "sack":
        sack_pallet(xr, yy, M["sack"])
    elif kind == "oil":
        case_pallet(xr, yy, M["oil"], 4)
    else:
        case_pallet(xr, yy, M["red"] if kind == "case_red" else M["green"])


# ------------------------------------------------------------------ front of store: checkout lanes + entrance
# Customers walk from the aisles (-Y) toward the exit (+Y). Lanes run along Y between y=9 and y=14.
FRONT_Y = 21.0
navy_m = M["navy"]
stripe = mat("yellow_stripe", srgb("#e7b42a"), 0.45)
steel_top = mat("steel_top", srgb("#b9bec4"), 0.25, 0.9)
belt = mat("belt", srgb("#17181b"), 0.55)
screen_dark = mat("screen", srgb("#20262e"), 0.2, emit=srgb("#cfe3ff"), emit_strength=0.6)
plastic_blk = mat("plastic_black", srgb("#2a2d31"), 0.4)
cart_orange = mat("cart_orange", srgb("#e8641c"), 0.35, 0.4)
lane_light = mat("lane_light", srgb("#fff3d6"), 0.3, emit=srgb("#ffe7b8"), emit_strength=6.0)
paper = mat("paper_towel", srgb("#f4f3ef"), 0.8)
ptband = mat("pt_band", srgb("#3a78c0"), 0.5)
coffee = mat("coffee_bag", srgb("#6b4226"), 0.45)

# front wall with a wide entrance/exit opening and daylight outside
for sx in (-1, 1):
    box(12.5, 0.3, H, sx * 9.75, FRONT_Y, 0, M["wall"], key="frontwall")
    box(12.5, 0.32, 2.2, sx * 9.75, FRONT_Y, 0, M["navy"], key="frontnavy")
    box(12.5, 0.34, 0.25, sx * 9.75, FRONT_Y, 2.2, stripe, key="frontstripe")
box(7.0, 0.3, H - 4.5, 0, FRONT_Y, 4.5, M["wall"], key="frontlintel")
outside = mat("outside", srgb("#f6e4c4"), 0.8, emit=srgb("#ffe9c8"), emit_strength=4.0)
box(30, 0.2, 14, 0, FRONT_Y + 14, 0, outside, key="outside")
for x in (-3.3, -1.1, 1.1, 3.3):
    cyl(0.12, 1.1, x, FRONT_Y + 0.8, 0.55, stripe, 20)            # bollards

def flatbed_cart(x, y, rot=0.0, load=True):
    g = []
    g.append(box(0.75, 1.5, 0.05, x, y, 0.28, cart_orange, key="cartdeck", rot=rot))
    for wx, wy in ((-0.3, -0.6), (0.3, -0.6), (-0.3, 0.6), (0.3, 0.6)):
        c = math.cos(rot); s = math.sin(rot)
        cyl(0.08, 0.06, x + wx * c - wy * s, y + wx * s + wy * c, 0.1, plastic_blk, 16, rot=(0, math.pi / 2, rot))
    c = math.cos(rot); s = math.sin(rot)
    hx, hy = x - 0.72 * s, y + 0.72 * c
    for k in (-0.34, 0.34):
        cyl(0.025, 0.95, hx + k * c, hy + k * s, 0.78, cart_orange, 10)
    cyl(0.025, 0.7, hx, hy, 1.24, cart_orange, 10, rot=(0, math.pi / 2, rot))
    if load:
        box(0.6, 0.5, 0.45, x, y - 0.3, 0.31, CASES[1], key="cartcase", rot=rot)
        box(0.55, 0.45, 0.35, x, y + 0.25, 0.31, PRINTS["water"], key="cartwater", rot=rot)

def checkout_lane(x, y0=9.0, y1=14.0):
    L_ = y1 - y0
    yc = (y0 + y1) / 2
    box(0.9, L_, 0.86, x, yc, 0, navy_m, key="lanebody")
    box(0.92, L_, 0.08, x, yc, 0.62, stripe, key="lanestripe")
    box(0.96, L_, 0.04, x, yc, 0.86, steel_top, key="lanetop")
    box(0.62, L_ - 1.2, 0.02, x, yc - 0.4, 0.9, belt, key="belt")
    # till stand at the exit end (+Y), cashier side +X
    box(0.7, 0.9, 1.0, x + 0.95, y1 - 0.8, 0, navy_m, key="till")
    box(0.72, 0.92, 0.04, x + 0.95, y1 - 0.8, 1.0, steel_top, key="tilltop")
    mon = box(0.45, 0.04, 0.32, x + 0.95, y1 - 0.9, 1.18, screen_dark, key="monitor", rot=math.radians(200))
    box(0.06, 0.06, 0.18, x + 0.95, y1 - 0.86, 1.02, plastic_blk, key="monstand")
    box(0.3, 0.22, 0.12, x + 0.75, y1 - 0.45, 1.04, plastic_blk, key="printer")    # receipt printer
    box(0.08, 0.12, 0.004, x + 0.75, y1 - 0.43, 1.16, mat("receipt_paper", (0.95, 0.95, 0.93), 0.6), key="rpaper")
    # card terminal on a post, customer side (-X)
    cyl(0.025, 1.05, x - 0.62, y1 - 1.3, 0.52, plastic_blk, 12)
    box(0.12, 0.2, 0.05, x - 0.62, y1 - 1.3, 1.05, screen_dark, key="term")
    # lane number light
    cyl(0.04, 2.6, x - 0.45, y1 + 0.4, 1.3, M["steel"], 12)
    box(0.42, 0.42, 0.42, x - 0.45, y1 + 0.4, 2.6, lane_light, key="lanelight")
    # big customer-facing screen on a post at the exit end of each lane (data goes here later)
    cyl(0.05, 2.2, x + 0.6, y1 + 0.15, 1.1, M["steel"], 12)
    scr = box(1.3, 0.06, 0.75, x + 0.6, y1 + 0.15, 2.1, mat("lane_screen", srgb("#13233a"), 0.3, emit=srgb("#1f3a62"), emit_strength=0.8), key="lanescreen")
    box(1.38, 0.05, 0.83, x + 0.6, y1 + 0.18, 2.06, plastic_blk, key="lanescreenframe")
    # goods on the belt
    for k, (kind, dy) in enumerate((("pt", -1.6), ("coffee", -0.8), ("rice", -0.1), ("tv", 0.9))):
        yy = yc + dy
        if kind == "pt":
            for a in range(2):
                for b_ in range(3):
                    cyl(0.07, 0.24, x - 0.08 + a * 0.16, yy - 0.16 + b_ * 0.16, 1.04, paper, 16)
            box(0.34, 0.5, 0.07, x, yy, 0.98, ptband, key="ptband")
        elif kind == "coffee":
            box(0.22, 0.14, 0.34, x, yy, 0.91, coffee, key="coffee")
        elif kind == "rice":
            box(0.42, 0.32, 0.18, x, yy, 0.91, PRINTS["rice"], key="ricebag")
        else:
            box(0.18, 1.0, 0.62, x, yy, 0.91, M["tvbox"], key="tvbelt")
            box(0.005, 0.8, 0.42, x - 0.093, yy, 1.0, M["tvprint"], key="tvbeltp")

for x in (-13.0, -9.5, -6.0, 6.0, 9.5, 13.0):
    checkout_lane(x)
# carts waiting at lane ends and parked by the door
for x in (-13.0, -6.0, 9.5):
    flatbed_cart(x - 0.6, 15.4, rot=0.0)
for k in range(5):
    flatbed_cart(-11.5 + k * 0.85, 19.6, rot=0.0, load=False)
# pallets of impulse goods between the lanes and the aisles
for k, x in enumerate((-14, -10.5, -7, 7, 10.5, 14)):
    case_pallet(x, 6.6, M["oil"] if k % 2 else M["red"], 3)
# ------------------------------------------------------------------ light
sun_d = bpy.data.lights.new("sun", "SUN")
sun_d.energy = 7.0
sun_d.color = srgb("#ffcf94")
sun_d.angle = math.radians(1.5)
sun = bpy.data.objects.new("sun", sun_d)
sun.rotation_euler = (math.radians(55), math.radians(6), math.radians(8))
col.objects.link(sun)
world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = (*srgb("#f3dcb8"), 1)
bg.inputs["Strength"].default_value = 0.7
# volumetric haze (warm, thin)
vol = bpy.data.materials.new("haze")
vol.use_nodes = True
vn = vol.node_tree
vn.nodes.remove(vn.nodes["Principled BSDF"])
pv = vn.nodes.new("ShaderNodeVolumePrincipled")
pv.inputs["Density"].default_value = 0.022
pv.inputs["Anisotropy"].default_value = 0.55
pv.inputs["Color"].default_value = (*srgb("#ffe2b8"), 1)
vn.links.new(pv.outputs["Volume"], vn.nodes["Material Output"].inputs["Volume"])
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -L / 2 + 6, H / 2))
hz = bpy.context.active_object
hz.scale = (56, L + 28, H - 0.3)
hz.data.materials.append(vol)
hz.name = "haze"

# ------------------------------------------------------------------ camera
SHOT = argv[3] if len(argv) > 3 else "aisle"
CAMS = {
    "aisle": ((0.0, 9.0, 1.75), (0.0, -60.0, 2.6), 22),
    "checkout": ((-2.4, 19.6, 2.9), (-7.5, 7.0, 1.1), 24),
    "entrance": ((2.5, 2.0, 2.2), (0.0, 21.0, 2.4), 24),
}
# where the camera ends up by the last frame of the move: (location, look-at)
CAM_END = {
    "aisle": ((0.0, 2.5, 1.75), (0.0, -60.0, 2.6)),
    "checkout": ((-3.4, 17.6, 2.5), (-7.8, 6.0, 1.1)),
    "entrance": ((1.2, 6.0, 2.0), (0.0, 21.0, 2.2)),
}
cam_d = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cam_d)
col.objects.link(cam)
loc, tgt, lens = CAMS[SHOT]
def set_camera(u):
    """Pose at u in 0..1 along the move, eased; depends only on u, so any job can draw any frame."""
    k = u * u * (3 - 2 * u)
    a = Vector(loc).lerp(Vector(CAM_END[SHOT][0]), k)
    b = Vector(tgt).lerp(Vector(CAM_END[SHOT][1]), k)
    cam.location = a
    cam.rotation_euler = (b - a).to_track_quat("-Z", "Y").to_euler()

set_camera(0.0)
cam_d.lens = lens
scene.camera = cam

# ------------------------------------------------------------------ render
r = scene.render
r.resolution_x, r.resolution_y, r.resolution_percentage = 1920, 1080, 100
r.filepath = OUT
r.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = 0.35
if ENGINE == "fast":
    r.engine = "CYCLES"
    c = scene.cycles
    c.device = "CPU"
    c.samples = SAMPLES
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.05
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.max_bounces = 4
    c.diffuse_bounces = 2
    c.glossy_bounces = 2
    c.transmission_bounces = 2
    c.transparent_max_bounces = 6
    c.caustics_reflective = c.caustics_refractive = False
    c.sample_clamp_indirect = 4.0
    c.use_light_tree = True
    r.use_persistent_data = True
    # the pendant spots add 40-odd lamps to sample for almost no visible light next to the skylights
    for o in list(bpy.data.objects):
        if o.type == "LIGHT" and o.data.type == "SPOT":
            bpy.data.objects.remove(o)
    # see-through surfaces make the distance haze grainy: drop the thin shrink-wrap, make bottles and oil solid
    for o in list(bpy.data.objects):
        if o.type == "MESH" and o.data.materials and o.data.materials[0] == M["wrap"]:
            bpy.data.objects.remove(o)
    for k_, c_ in (("water", "#8fc3e6"), ("oil", "#e8b52a")):
        bs = M[k_].node_tree.nodes["Principled BSDF"]
        bs.inputs["Alpha"].default_value = 1.0
        bs.inputs["Base Color"].default_value = (*srgb(c_), 1)
        bs.inputs["Roughness"].default_value = 0.18
    # haze: a warm tint by distance, composited from the mist pass
    bpy.data.objects.remove(hz)
    M["sky"].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = float(os.environ.get("SKY", "8"))
    scene.view_settings.exposure = float(os.environ.get("EXPOSURE", "-0.1"))
    bpy.context.view_layer.use_pass_mist = True
    world.mist_settings.start = 12.0
    world.mist_settings.depth = 95.0
    world.mist_settings.falloff = "LINEAR"
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    mul = nt.nodes.new("CompositorNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = float(os.environ.get("HAZE", "0.7"))
    mix = nt.nodes.new("CompositorNodeMixRGB")
    mix.inputs[2].default_value = (*(v * 1.5 for v in srgb("#ffd9a0")), 1)
    out = nt.nodes.new("CompositorNodeComposite")
    nt.links.new(rl.outputs["Mist"], mul.inputs[0])
    nt.links.new(mul.outputs[0], mix.inputs[0])
    nt.links.new(rl.outputs["Image"], mix.inputs[1])
    nt.links.new(mix.outputs[0], out.inputs[0])
elif ENGINE == "cycles":
    r.engine = "CYCLES"
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = True
    scene.cycles.device = "CPU"
    scene.cycles.max_bounces = 6
    r.use_persistent_data = True  # keep the scene loaded between frames
else:
    r.engine = "BLENDER_EEVEE_NEXT"
    e = scene.eevee
    e.taa_render_samples = SAMPLES
    for attr, val in (("use_raytracing", True), ("use_shadows", True), ("volumetric_tile_size", "4"), ("volumetric_samples", 64), ("use_volumetric_shadows", True)):
        if hasattr(e, attr):
            setattr(e, attr, val)
    if hasattr(e, "ray_tracing_options"):
        e.ray_tracing_options.resolution_scale = "2"
    if hasattr(e, "fast_gi_method"):
        pass
print("OBJECTS", len(bpy.data.objects), "MESHES", len(bpy.data.meshes), "BUILD_S", round(time.time() - T0, 1), flush=True)
if len(argv) > 6:
    first, last, total = (int(v) for v in argv[4:7])
    os.makedirs(OUT, exist_ok=True)
    for f in range(first, last + 1):
        t0 = time.time()
        set_camera(f / max(1, total - 1))
        r.filepath = os.path.join(OUT, f"{SHOT}_{f:05d}.png")
        bpy.ops.render.render(write_still=True)
        print("FRAME", f, "S", round(time.time() - t0, 1), flush=True)
else:
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    print("WROTE", OUT, "S", round(time.time() - t0, 1), flush=True)
