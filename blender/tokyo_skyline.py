# Low poly Tokyo skyline at dusk - cinematic (companion to the NYC scene)
# Builds into its own scene, "Tokyo Dusk", so other scenes in the file are untouched.
import bpy, bmesh, math, random
from mathutils import Matrix, Vector

random.seed(11)

# ---------- fresh scene ----------
old = bpy.data.scenes.get("Tokyo Dusk")
if old:
    for o in list(old.collection.all_objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(old.collection.children_recursive):
        bpy.data.collections.remove(c)
    bpy.data.scenes.remove(old)
scene = bpy.data.scenes.new("Tokyo Dusk")
try:
    bpy.context.window.scene = scene
except Exception:
    pass

col = bpy.data.collections.new("Tokyo Skyline")
scene.collection.children.link(col)

def link(o):
    col.objects.link(o)
    return o

def lin(h):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1.0,)

# ---------- palette (from the Tokyo reference) ----------
SKY_TOP, SKY_MID, SKY_PINK, SKY_HORIZON = "#7E6FA3", "#C98AA6", "#D99AA6", "#F0B7A6"
WINDOW = "#FFD9A0"
VERMILION, VERMILION_DARK = "#C9473B", "#8E3A36"
SLATE, SLATE_DARK = "#36456F", "#262F52"
WATER = "#2F3E68"
FUJI_ROCK, FUJI_SNOW = "#A9738F", "#EED8C8"
BLOSSOM = "#F3B6C8"

def new_mat(name):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    return m, m.node_tree.nodes.get("Principled BSDF")

def mat_basic(name, base, rough=0.8, emit=None, strength=0.0, metallic=0.0):
    m, b = new_mat(name)
    b.inputs["Base Color"].default_value = lin(base)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    if emit:
        b.inputs["Emission Color"].default_value = lin(emit)
        b.inputs["Emission Strength"].default_value = strength
    return m

def mat_building(name, wall, density, strength=5.0):
    """Wall color plus a procedural grid of randomly lit windows on vertical faces."""
    m, b = new_mat(name)
    nt = m.node_tree; N = nt.nodes; L = nt.links.new
    b.inputs["Base Color"].default_value = lin(wall)
    b.inputs["Roughness"].default_value = 0.85
    b.inputs["Emission Color"].default_value = lin(WINDOW)

    geo = N.new("ShaderNodeNewGeometry")
    sep = N.new("ShaderNodeSeparateXYZ"); L(geo.outputs["Position"], sep.inputs[0])
    uadd = N.new("ShaderNodeMath"); uadd.operation = "ADD"
    L(sep.outputs[0], uadd.inputs[0]); L(sep.outputs[1], uadd.inputs[1])
    comb = N.new("ShaderNodeCombineXYZ")
    L(uadd.outputs[0], comb.inputs[0]); L(sep.outputs[2], comb.inputs[1])

    br = N.new("ShaderNodeTexBrick")
    br.offset = 0.0
    L(comb.outputs[0], br.inputs["Vector"])
    br.inputs["Color1"].default_value = (0, 0, 0, 1)
    br.inputs["Color2"].default_value = (1, 1, 1, 1)
    br.inputs["Mortar"].default_value = (0, 0, 0, 1)
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.16
    br.inputs["Mortar Smooth"].default_value = 0.0
    br.inputs["Bias"].default_value = 0.0
    br.inputs["Brick Width"].default_value = 0.55
    br.inputs["Row Height"].default_value = 0.7

    # per-building random shift of how many windows are lit
    info = N.new("ShaderNodeObjectInfo")
    thr = N.new("ShaderNodeMath"); thr.operation = "MULTIPLY_ADD"
    L(info.outputs["Random"], thr.inputs[0])
    thr.inputs[1].default_value = 0.35
    thr.inputs[2].default_value = (1.0 - density) - 0.175
    lit = N.new("ShaderNodeMath"); lit.operation = "GREATER_THAN"
    L(br.outputs["Color"], lit.inputs[0]); L(thr.outputs[0], lit.inputs[1])

    # only on walls, not roofs
    nsep = N.new("ShaderNodeSeparateXYZ"); L(geo.outputs["Normal"], nsep.inputs[0])
    nabs = N.new("ShaderNodeMath"); nabs.operation = "ABSOLUTE"; L(nsep.outputs[2], nabs.inputs[0])
    wall_mask = N.new("ShaderNodeMath"); wall_mask.operation = "LESS_THAN"
    L(nabs.outputs[0], wall_mask.inputs[0]); wall_mask.inputs[1].default_value = 0.5

    m1 = N.new("ShaderNodeMath"); m1.operation = "MULTIPLY"
    L(lit.outputs[0], m1.inputs[0]); L(wall_mask.outputs[0], m1.inputs[1])
    m2 = N.new("ShaderNodeMath"); m2.operation = "MULTIPLY"
    L(m1.outputs[0], m2.inputs[0]); m2.inputs[1].default_value = strength
    L(m2.outputs[0], b.inputs["Emission Strength"])
    return m

# ---------- mesh helpers ----------
def obj_from_bm(name, bm, mat):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    me.materials.append(mat)
    return link(bpy.data.objects.new(name, me))

def add_box(bm, cx, cy, z0, w, d, h):
    bmesh.ops.create_cube(bm, size=1.0,
        matrix=Matrix.Translation((cx, cy, z0 + h / 2)) @ Matrix.Diagonal((w, d, h, 1)))

def box(name, cx, cy, z0, w, d, h, mat, rot=0.0):
    bm = bmesh.new(); add_box(bm, 0, 0, 0, w, d, h)
    o = obj_from_bm(name, bm, mat)
    o.location = (cx, cy, z0); o.rotation_euler.z = rot
    return o

def add_cone(bm, cx, cy, z0, r1, r2, h, segs=4, rot=math.pi / 4):
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=r1, radius2=r2, depth=h,
        matrix=Matrix.Translation((cx, cy, z0 + h / 2)) @ Matrix.Rotation(rot, 4, 'Z'))

def add_ico(bm, p, r, sub=1):
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r, matrix=Matrix.Translation(p))


# ---------- materials ----------
M_WALLS = [mat_building("Tokyo Bldg Dusty Blue", "#7186B0", 0.22, 2.6),
           mat_building("Tokyo Bldg Steel", "#5F739F", 0.28, 2.6),
           mat_building("Tokyo Bldg Slate", "#4C5D88", 0.34, 2.8)]
M_FAR = mat_building("Tokyo Far Bldg", "#8E9CC2", 0.12, 1.4)
M_ROOF = mat_basic("Tokyo Roof", "#3A4772", 0.9)
M_VERM = mat_basic("Vermilion", VERMILION, 0.6, VERMILION, 0.35)
M_VERM_DARK = mat_basic("Vermilion Dark", VERMILION_DARK, 0.7)
M_SLATE = mat_basic("Temple Roof Slate", SLATE, 0.6)
M_SLATE_DARK = mat_basic("Temple Dark", SLATE_DARK, 0.8)
M_TORII_BLACK = mat_basic("Torii Black", "#1C2140", 0.6)
M_STONE = mat_basic("Stone", "#55618A", 0.95)
M_LIGHT = mat_basic("Warm Lights", WINDOW, 0.5, WINDOW, 10.0)
M_SOFT_LIGHT = mat_basic("Soft Warm Lights", WINDOW, 0.5, WINDOW, 2.5)
M_LANTERN = mat_basic("Red Lantern", "#D2483C", 0.6, "#FF6A4A", 3.0)
M_TT_RED = mat_basic("Tokyo Tower Orange", "#C9503E", 0.5, "#FF7A45", 0.45)
M_TT_WHITE = mat_basic("Tokyo Tower White", "#E3D9D2", 0.5, "#FFE6C8", 0.15)
M_SKYTREE = mat_basic("Skytree", "#A9B2D3", 0.4, "#C9B6FF", 0.5)
M_SKYTREE_LED = mat_basic("Skytree LED", "#C6A5FF", 0.4, "#C6A5FF", 6.0)
M_WATER = mat_basic("Tokyo Water", WATER, 0.08)
M_LAND = mat_basic("Tokyo Land", "#2E3B63", 0.95)
M_EMBANK = mat_basic("Embankment", "#4A5784", 0.9)
M_BLOSSOM = mat_basic("Sakura", BLOSSOM, 0.9, BLOSSOM, 0.35)
M_PETAL = mat_basic("Sakura Petals", BLOSSOM, 0.8, BLOSSOM, 0.8)
M_TRUNK = mat_basic("Trunk", "#2B2440", 0.95)
M_GLOW = mat_basic("Tokyo Water Glow", "#F6B98A", 0.5, "#F6B98A", 1.8)
M_RED_BEACON = mat_basic("Aircraft Beacon", "#FF3B3B", 0.5, "#FF3B3B", 12.0)
M_NEON = [mat_basic("Neon Pink", "#FF8FB8", 0.5, "#FF8FB8", 5.0),
          mat_basic("Neon Cyan", "#8FE6FF", 0.5, "#8FE6FF", 4.0),
          mat_basic("Neon Amber", "#FFC36B", 0.5, "#FFC36B", 4.0)]

# ---------- mount fuji ----------
def fuji(x, y, R, H, rings=10, segs=30):
    bm = bmesh.new()
    rtop = R * 0.07
    rows = []
    for k in range(rings + 1):
        t = k / rings
        r = rtop + (R - rtop) * (1 - t) ** 2.2
        z = H * t
        row = []
        for i in range(segs):
            a = 2 * math.pi * i / segs + (k % 2) * math.pi / segs
            jr = r * random.uniform(0.94, 1.05) if 0 < k < rings else r
            jz = z + (random.uniform(-0.02, 0.02) * H if 0 < k < rings else 0)
            row.append(bm.verts.new((math.cos(a) * jr, math.sin(a) * jr, jz)))
        rows.append(row)
    for k in range(rings):
        a, b = rows[k], rows[k + 1]
        for i in range(segs):
            j = (i + 1) % segs
            bm.faces.new((a[i], a[j], b[i]))
            bm.faces.new((a[j], b[j], b[i]))
    bm.faces.new(rows[-1])
    m, bsdf = new_mat("Fuji")
    N = m.node_tree.nodes; L = m.node_tree.links.new
    geo = N.new("ShaderNodeNewGeometry")
    sep = N.new("ShaderNodeSeparateXYZ"); L(geo.outputs["Position"], sep.inputs[0])
    noise = N.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 0.03
    noise.inputs["Detail"].default_value = 1.0
    L(geo.outputs["Position"], noise.inputs["Vector"])
    amp = N.new("ShaderNodeMath"); amp.operation = "MULTIPLY_ADD"
    L(noise.outputs["Fac"], amp.inputs[0]); amp.inputs[1].default_value = H * 0.16
    L(sep.outputs[2], amp.inputs[2])
    snow = N.new("ShaderNodeMath"); snow.operation = "GREATER_THAN"
    L(amp.outputs[0], snow.inputs[0]); snow.inputs[1].default_value = H * 0.80
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"
    L(snow.outputs[0], mix.inputs[0])
    mix.inputs[6].default_value = lin(FUJI_ROCK); mix.inputs[7].default_value = lin(FUJI_SNOW)
    L(mix.outputs[2], bsdf.inputs["Base Color"])
    L(mix.outputs[2], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.45
    bsdf.inputs["Roughness"].default_value = 0.9
    o = obj_from_bm("Mount Fuji", bm, m)
    o.location = (x, y, -1.0)
    return o

fuji(25.0, 1500.0, 1250.0, 560.0)

# ---------- tokyo tower ----------
def tokyo_tower(x, y):
    red, white = bpy.data.meshes, None
    bmr = bmesh.new(); bmw = bmesh.new()
    # four splayed legs
    for sx in (-1, 1):
        for sy in (-1, 1):
            vs = []
            for (cx, cy, z, hw) in ((sx * 5.2, sy * 5.2, 0.0, 0.8), (sx * 2.5, sy * 2.5, 10.0, 0.5)):
                for dx in (-hw, hw):
                    for dy in (-hw, hw):
                        vs.append(bmr.verts.new((cx + dx, cy + dy, z)))
            bmesh.ops.convex_hull(bmr, input=vs)
    # banded tapering body: alternating orange / white sections
    bands = [(10, 13, 3.0, 2.6, bmr), (13, 15.5, 4.2, 4.2, bmw),          # main deck
             (15.5, 21, 2.4, 1.8, bmr), (21, 23, 1.8, 1.6, bmw), (23, 27, 1.6, 1.25, bmr),
             (27, 28.5, 1.25, 1.15, bmw), (28.5, 30, 1.6, 1.6, bmw),       # top deck
             (30, 33.5, 1.0, 0.6, bmr), (33.5, 35, 0.6, 0.5, bmw), (35, 40, 0.5, 0.08, bmr)]
    for z0, z1, r0, r1, b in bands:
        add_cone(b, 0, 0, z0, r0 * 1.414, r1 * 1.414, z1 - z0, 4)
    obj_from_bm("Tokyo Tower", bmr, M_TT_RED).location = (x, y, 0)
    obj_from_bm("Tokyo Tower Bands", bmw, M_TT_WHITE).location = (x, y, 0)
    bm = bmesh.new()
    for z in (14.2, 29.2):
        hw = 4.25 if z < 20 else 1.65
        for i in range(8):
            t = -hw + (i + 0.5) * 2 * hw / 8
            for (px, py) in ((t, -hw - 0.02), (t, hw + 0.02), (-hw - 0.02, t), (hw + 0.02, t)):
                add_box(bm, px, py, z - 0.35, 0.5 if abs(py) > abs(px) else 0.05,
                        0.05 if abs(py) > abs(px) else 0.5, 0.7)
    add_ico(bm, (0, 0, 40.2), 0.25)
    obj_from_bm("Tokyo Tower Deck Lights", bm, M_LIGHT).location = (x, y, 0)

tokyo_tower(-12.0, 34.0)

# ---------- tokyo skytree (distant) ----------
def skytree(x, y):
    bm = bmesh.new()
    add_cone(bm, 0, 0, 0, 4.5, 2.2, 42, 6, 0)
    add_cone(bm, 0, 0, 42, 3.6, 3.6, 3.5, 12, 0)
    add_cone(bm, 0, 0, 45.5, 2.0, 1.4, 12, 6, 0)
    add_cone(bm, 0, 0, 57.5, 2.4, 2.4, 2.2, 12, 0)
    add_cone(bm, 0, 0, 59.7, 1.1, 0.15, 16, 6, 0)
    obj_from_bm("Tokyo Skytree", bm, M_SKYTREE).location = (x, y, 0)
    bm = bmesh.new()
    add_cone(bm, 0, 0, 43.4, 3.7, 3.7, 0.5, 12, 0)
    add_cone(bm, 0, 0, 58.4, 2.5, 2.5, 0.5, 12, 0)
    add_ico(bm, (0, 0, 75.8), 0.5)
    obj_from_bm("Skytree LED Rings", bm, M_SKYTREE_LED).location = (x, y, 0)

skytree(78.0, 210.0)

# ---------- five-story pagoda ----------
def roof(bm, cx, cy, z, half_w, half_d, thick, lift=0.6):
    """Flared hip roof: wide eave base, raised corners, narrow top."""
    vs = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            vs.append(bm.verts.new((cx + sx * half_w, cy + sy * half_d, z + lift)))
            vs.append(bm.verts.new((cx + sx * half_w * 0.92, cy + sy * half_d * 0.92, z)))
            vs.append(bm.verts.new((cx + sx * half_w * 0.45, cy + sy * half_d * 0.45, z + thick)))
    bmesh.ops.convex_hull(bm, input=vs)

def pagoda(x, y):
    bw = bmesh.new(); bs = bmesh.new(); bl = bmesh.new()
    add_box(bs, 0, 0, 0, 9.5, 9.5, 1.2)
    z = 1.2
    for i in range(5):
        hw = 3.0 - 0.32 * i
        h = 2.6 if i == 0 else 2.0
        add_box(bw, 0, 0, z, hw * 2, hw * 2, h)
        add_box(bl, 0, -hw - 0.02, z + h * 0.35, hw * 1.2, 0.05, h * 0.35)
        z += h
        roof(bs, 0, 0, z - 0.1, hw + 2.0, hw + 2.0, 1.0, 0.55)
        z += 0.9
    add_box(bs, 0, 0, z, 1.0, 1.0, 0.6)
    obj_from_bm("Pagoda Body", bw, M_VERM).location = (x, y, 0)
    obj_from_bm("Pagoda Roofs", bs, M_SLATE).location = (x, y, 0)
    obj_from_bm("Pagoda Lights", bl, M_SOFT_LIGHT).location = (x, y, 0)
    bm = bmesh.new()
    add_cone(bm, 0, 0, z + 0.6, 0.18, 0.12, 7.0, 8, 0)
    for k in range(9):
        add_cone(bm, 0, 0, z + 1.0 + k * 0.55, 0.55, 0.55, 0.12, 10, 0)
    obj_from_bm("Pagoda Spire", bm, M_TT_WHITE if False else M_VERM_DARK).location = (x, y, 0)

pagoda(31.0, 22.0)

# ---------- temple gate with giant lantern (Kaminarimon style) ----------
def temple_gate(x, y):
    bp = bmesh.new(); br = bmesh.new(); bd = bmesh.new()
    add_box(bd, 0, 0, 0, 18.0, 8.0, 0.8)                    # stone base
    for px in (-6.2, -2.1, 2.1, 6.2):
        for py in (-2.0, 2.0):
            add_box(bp, px, py, 0.8, 0.75, 0.75, 6.0)
    add_box(bp, 0, -2.0, 5.6, 13.6, 0.6, 1.2)              # beams
    add_box(bp, 0, 2.0, 5.6, 13.6, 0.6, 1.2)
    add_box(bd, 0, 0, 6.8, 14.6, 5.4, 0.9)                 # bracket layer
    roof(br, 0, 0, 7.4, 10.5, 5.8, 3.2, 0.7)
    add_box(br, 0, 0, 10.5, 9.0, 0.6, 0.6)                 # ridge
    obj_from_bm("Temple Gate Pillars", bp, M_VERM).location = (x, y, 0)
    obj_from_bm("Temple Gate Roof", br, M_SLATE).location = (x, y, 0)
    obj_from_bm("Temple Gate Base", bd, M_SLATE_DARK).location = (x, y, 0)
    bm = bmesh.new()
    add_cone(bm, 0, 0, 2.0, 1.0, 1.45, 0.8, 12, 0)
    add_cone(bm, 0, 0, 2.8, 1.45, 1.45, 1.4, 12, 0)
    add_cone(bm, 0, 0, 4.2, 1.45, 1.0, 0.8, 12, 0)
    obj_from_bm("Giant Lantern", bm, M_LANTERN).location = (x, y, 0)
    bm = bmesh.new()
    add_cone(bm, 0, 0, 1.75, 1.05, 1.05, 0.3, 12, 0)
    add_cone(bm, 0, 0, 5.0, 1.05, 1.05, 0.3, 12, 0)
    obj_from_bm("Giant Lantern Caps", bm, M_TORII_BLACK).location = (x, y, 0)

temple_gate(7.0, 15.0)

# ---------- torii standing in the water ----------
def torii(x, y, s=1.0):
    br = bmesh.new(); bk = bmesh.new()
    for px in (-3.6, 3.6):
        add_cone(br, px * s, 0, 0.6 * s, 0.42 * s, 0.38 * s, 9.6 * s, 10, 0)
        add_cone(bk, px * s, 0, -0.5, 0.55 * s, 0.55 * s, 1.1 * s + 0.5, 10, 0)
    add_box(br, 0, 0, 7.3 * s, 10.4 * s, 0.6 * s, 0.7 * s)        # nuki
    add_box(br, 0, 0, 8.0 * s, 0.7 * s, 0.6 * s, 1.6 * s)         # gakuzuka
    add_box(br, 0, 0, 9.6 * s, 11.4 * s, 0.8 * s, 0.6 * s)        # shimaki
    # kasagi: black top beam with upswept ends
    vs = []
    for sx in (-1, 1):
        for dy in (-0.55, 0.55):
            vs += [bk.verts.new((sx * 7.2 * s, dy * s, 10.55 * s)), bk.verts.new((sx * 7.0 * s, dy * s, 11.25 * s)),
                   bk.verts.new((sx * 4.0 * s, dy * s, 10.2 * s)), bk.verts.new((sx * 4.0 * s, dy * s, 10.85 * s))]
    bmesh.ops.convex_hull(bk, input=vs)
    obj_from_bm("Torii", br, M_VERM).location = (x, y, 0)
    obj_from_bm("Torii Kasagi", bk, M_TORII_BLACK).location = (x, y, 0)

torii(-21.0, -12.0, 1.0)

# ---------- city ----------
def generic(name, x, y, w, d, h, mats=M_WALLS):
    mat = random.choice(mats)
    bm = bmesh.new(); add_box(bm, 0, 0, 0, w, d, h)
    top = h
    if random.random() < 0.3 and h > 10:
        hh = h * random.uniform(0.1, 0.2); add_box(bm, 0, 0, top, w * 0.7, d * 0.7, hh); top += hh
    o = obj_from_bm(name, bm, mat); o.location = (x, y, 0)
    return top

keep_clear = [(-12.0, 34.0, 7.0), (31.0, 22.0, 7.5), (7.0, 15.0, 10.5), (-62.0, 40.0, 11.0)]   # last: Shibuya Crossing
def clear(x, y):
    return all(math.hypot(x - lx, y - ly) > r for lx, ly, r in keep_clear)

rows = [((19.0, 28.0), (5.0, 12.0)), ((28.0, 42.0), (8.0, 18.0)),
        ((42.0, 60.0), (9.0, 19.0)), ((60.0, 80.0), (10.0, 21.0)), ((80.0, 98.0), (9.0, 20.0))]
n = 0
tops = []
for (y0, y1), (h0, h1) in rows:
    x = -150.0
    while x < 150.0:
        w = random.uniform(2.6, 6.0); d = random.uniform(2.6, 5.5)
        y = random.uniform(y0, y1)
        if clear(x, y):
            h = random.uniform(h0, h1)
            if abs(x + 12) < 9 and y < 45:
                h = min(h, 14.0)
            if abs(x - 31) < 9 and y < 35:
                h = min(h, 12.0)
            top = generic(f"Tokyo Bldg {n:03d}", x, y, w, d, h)
            tops.append((x, y, w, d, top)); n += 1
        x += w * random.uniform(0.8, 1.15)

# neon signs, rooftop beacons
bms = [bmesh.new() for _ in M_NEON]
bmb = bmesh.new()
for (x, y, w, d, top) in tops:
    if random.random() < 0.28 and top > 7:
        k = random.randrange(len(M_NEON))
        sh = random.uniform(2.0, 4.5)
        side = random.choice((-1, 1))
        add_box(bms[k], x + side * (w / 2 - 0.3), y - d / 2 - 0.12, random.uniform(2.0, max(2.1, top - sh - 0.5)),
                0.6, 0.18, sh)
    if top > 20 and random.random() < 0.7:
        add_ico(bmb, (x, y, top + 0.15), 0.18)
for b, m in zip(bms, M_NEON):
    obj_from_bm("Neon Signs " + m.name.split()[-1], b, m)
obj_from_bm("Rooftop Beacons", bmb, M_RED_BEACON)

for i in range(200):
    x = random.uniform(-280, 280); y = random.uniform(102, 270)
    w = random.uniform(3.5, 8); h = random.uniform(8, 22)
    box(f"Tokyo Far Bldg {i:02d}", x, y, 0, w, w * random.uniform(0.7, 1.2), h, M_FAR)

# ---------- Shibuya Crossing: the scramble, ringed by screens ----------
SX, SY = -62.0, 40.0
M_ASPHALT = mat_basic("Shibuya Asphalt", "#2A2F45", 0.9)
M_ZEBRA = mat_basic("Shibuya Zebra", "#E8E6F0", 0.7)
M_SCREEN = [mat_basic(f"Shibuya Screen {i}", c, 0.4, c, 4.0) for i, c in enumerate(("#7FD8FF", "#FF8FB8", "#FFE08A"))]
box("Shibuya Crossing", SX, SY, 0, 20, 20, 0.35, M_ASPHALT)
bz = bmesh.new()
for side in range(4):                                    # stripes on all four sides
    for k in range(-4, 5):
        off = k * 1.4
        if side == 0: add_box(bz, SX + off, SY - 6.5, 0.35, 0.7, 3.0, 0.03)
        if side == 1: add_box(bz, SX + off, SY + 6.5, 0.35, 0.7, 3.0, 0.03)
        if side == 2: add_box(bz, SX - 6.5, SY + off, 0.35, 3.0, 0.7, 0.03)
        if side == 3: add_box(bz, SX + 6.5, SY + off, 0.35, 3.0, 0.7, 0.03)
for k in range(-3, 4):                                   # the diagonal that makes it a scramble
    add_box(bz, SX + k * 1.3, SY + k * 1.3, 0.36, 0.7, 0.7, 0.03)
obj_from_bm("Shibuya Zebra", bz, M_ZEBRA)
bsc = [bmesh.new() for _ in M_SCREEN]
for i, (bx, by, h) in enumerate(((SX - 13, SY + 4, 20), (SX + 4, SY + 13, 24), (SX + 13, SY - 3, 16), (SX - 6, SY + 14, 18))):
    generic(f"Shibuya Tower {i}", bx, by, 7, 7, h)
    sx = bx + (3.6 if bx < SX else -3.6) if abs(bx - SX) > 9 else bx
    sy = by - 3.6 if abs(bx - SX) <= 9 else by
    w_, d_ = (0.2, 5.0) if abs(bx - SX) > 9 else (5.0, 0.2)
    add_box(bsc[i % 3], sx, sy, h * 0.45, w_, d_, h * 0.35)
for b, m in zip(bsc, M_SCREEN):
    obj_from_bm(m.name, b, m)

# ---------- ground, embankment, sakura, stone lanterns ----------
box("Tokyo Land", 0, 300, -1.0, 600, 590, 1.4, M_LAND)
box("Embankment", 0, 5.5, -0.6, 300, 1.2, 1.2, M_EMBANK)
bmc = bmesh.new(); bmt = bmesh.new()
def sakura(x, y, s):
    add_box(bmt, x, y, 0.3, 0.35 * s, 0.35 * s, 2.2 * s)
    for k in range(random.randint(4, 6)):
        r = random.uniform(0.9, 1.5) * s
        bmesh.ops.create_icosphere(bmc, subdivisions=1, radius=r,
            matrix=Matrix.Translation((x + random.uniform(-1.4, 1.4) * s, y + random.uniform(-1.0, 1.0) * s,
                                       2.4 * s + random.uniform(0, 1.2) * s)) @ Matrix.Diagonal((1.15, 1.0, 0.8, 1)))
for i in range(46):
    x = random.uniform(-70, 70); y = random.uniform(7.0, 11.0)
    if abs(x - 7) < 9.5: continue
    sakura(x, y, random.uniform(0.9, 1.3))
for (x, y) in ((-6.5, 12.0), (20.5, 12.5), (24.0, 26.0), (38.5, 26.0), (-20, 22)):
    sakura(x, y, 1.4)
obj_from_bm("Sakura Blossoms", bmc, M_BLOSSOM)
obj_from_bm("Sakura Trunks", bmt, M_TRUNK)

bms_ = bmesh.new(); bml = bmesh.new()
for i in range(26):
    x = -62 + i * 5.0
    if abs(x - 7) < 3: continue
    add_box(bms_, x, 6.4, 0.6, 0.7, 0.7, 0.3)
    add_box(bms_, x, 6.4, 0.9, 0.25, 0.25, 0.9)
    add_box(bml, x, 6.4, 1.8, 0.55, 0.55, 0.45)
    add_cone(bms_, x, 6.4, 2.25, 0.75, 0.05, 0.45, 4)
obj_from_bm("Stone Lanterns", bms_, M_STONE)
obj_from_bm("Stone Lantern Lights", bml, M_LIGHT)

# ---------- water ----------
bm = bmesh.new()
bmesh.ops.create_grid(bm, x_segments=90, y_segments=50, size=1.0)
for v in bm.verts:
    v.co.x *= 300; v.co.y = v.co.y * 140 - 135
    v.co.z = random.uniform(-0.06, 0.06)
obj_from_bm("Tokyo Water", bm, M_WATER)
bm = bmesh.new()
for i in range(110):
    y = 4.8 - abs(random.gauss(0, 12))
    if y < -45: continue
    x = random.uniform(-60, 60)
    add_box(bm, x, y, 0.06, random.uniform(0.4, 2.2), 0.12, 0.02)
obj_from_bm("Tokyo Water Glints", bm, M_GLOW)
bm = bmesh.new()
for i in range(420):
    x = random.uniform(-55, 55); y = 5.0 - abs(random.gauss(0, 9))
    sz = random.uniform(0.12, 0.22)
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((x, y, 0.08))
                          @ Matrix.Rotation(random.uniform(0, 3.14), 4, 'Z') @ Matrix.Diagonal((sz, sz * 0.6, 0.01, 1)))
obj_from_bm("Petals On Water", bm, M_PETAL)

# ---------- yakatabune (lantern boat) ----------
M_HULL = mat_basic("Boat Hull", "#2A2F52", 0.8)
bm = bmesh.new()
vs = [bm.verts.new(v) for v in ((-5, -1.2, 0), (4.5, -1.2, 0), (6.0, 0, 0.3), (4.5, 1.2, 0), (-5, 1.2, 0),
                                 (-5.2, -1.3, 0.9), (4.7, -1.3, 0.9), (6.6, 0, 1.3), (4.7, 1.3, 0.9), (-5.2, 1.3, 0.9))]
bmesh.ops.convex_hull(bm, input=vs)
hull = obj_from_bm("Yakatabune Hull", bm, M_HULL)
bm = bmesh.new(); add_box(bm, -0.3, 0, 0.9, 8.4, 2.2, 1.4)
roof(bm, -0.3, 0, 2.3, 4.6, 1.5, 0.6, 0.2)
cabin = obj_from_bm("Yakatabune Cabin", bm, M_SLATE_DARK)
bm = bmesh.new()
for i in range(10):
    for side in (-1.12, 1.12):
        add_box(bm, -4.0 + i * 0.8, side, 1.2, 0.55, 0.05, 0.7)
win = obj_from_bm("Yakatabune Windows", bm, M_LIGHT)
bm = bmesh.new()
for i in range(7):
    for side in (-1.55, 1.55):
        add_cone(bm, -3.6 + i * 1.1, side, 2.0, 0.18, 0.18, 0.4, 8, 0)
lan = obj_from_bm("Yakatabune Lanterns", bm, M_LANTERN)
boat = link(bpy.data.objects.new("Yakatabune", None))
for o in (hull, cabin, win, lan):
    o.parent = boat
boat.location = (-6.0, -14.0, 0.0); boat.rotation_euler.z = math.radians(-6)
boat.keyframe_insert("location", frame=1)
boat.location = (4.0, -15.0, 0.0)
boat.keyframe_insert("location", frame=240)

# ---------- sky ----------
world = bpy.data.worlds.new("Tokyo Sky")
scene.world = world
try:
    world.use_nodes = True
except Exception:
    pass
wn = world.node_tree.nodes; wl = world.node_tree.links
for nd in list(wn):
    wn.remove(nd)
tc = wn.new("ShaderNodeTexCoord")
sx = wn.new("ShaderNodeSeparateXYZ"); wl.new(tc.outputs["Generated"], sx.inputs[0])
ramp = wn.new("ShaderNodeValToRGB"); wl.new(sx.outputs[2], ramp.inputs[0])
cr = ramp.color_ramp
cr.elements[0].position = 0.04; cr.elements[0].color = lin(SKY_HORIZON)
cr.elements[1].position = 0.7; cr.elements[1].color = lin(SKY_TOP)
e = cr.elements.new(0.16); e.color = lin(SKY_PINK)
e = cr.elements.new(0.42); e.color = lin(SKY_MID)
bg = wn.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = 1.1
wl.new(ramp.outputs["Color"], bg.inputs["Color"])
out = wn.new("ShaderNodeOutputWorld"); wl.new(bg.outputs[0], out.inputs[0])

# ---------- soft clouds drifting across fuji ----------
m, b = new_mat("Tokyo Clouds")
b.inputs["Base Color"].default_value = lin("#E9B6B8")
b.inputs["Roughness"].default_value = 1.0
b.inputs["Emission Color"].default_value = lin("#F4C2B6")
b.inputs["Emission Strength"].default_value = 0.45
bm = bmesh.new()
for i in range(12):
    cx = random.uniform(-520, 560); cy = random.uniform(900, 1050); cz = random.uniform(90, 300)
    for k in range(random.randint(2, 4)):
        r = random.uniform(8, 16)
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r,
            matrix=Matrix.Translation((cx + random.uniform(-30, 30), cy + random.uniform(-10, 10), cz + random.uniform(-3, 4)))
                   @ Matrix.Diagonal((random.uniform(2.4, 3.6), 1.0, random.uniform(0.12, 0.2), 1)))
obj_from_bm("Tokyo Clouds", bm, m)

# ---------- river haze ----------
m = bpy.data.materials.new("Tokyo Haze")
try:
    m.use_nodes = True
except Exception:
    pass
HN = m.node_tree.nodes; HL = m.node_tree.links.new
for nd in list(HN):
    HN.remove(nd)
hgeo = HN.new("ShaderNodeNewGeometry")
hsep = HN.new("ShaderNodeSeparateXYZ"); HL(hgeo.outputs["Position"], hsep.inputs[0])
hmap = HN.new("ShaderNodeMapRange"); HL(hsep.outputs[2], hmap.inputs["Value"])
hmap.inputs["From Min"].default_value = 0.0; hmap.inputs["From Max"].default_value = 30.0
hmap.inputs["To Min"].default_value = 0.0025; hmap.inputs["To Max"].default_value = 0.0
hv = HN.new("ShaderNodeVolumePrincipled")
hv.inputs["Color"].default_value = lin("#B9BCE0")
hv.inputs["Anisotropy"].default_value = 0.6
HL(hmap.outputs[0], hv.inputs["Density"])
hout = HN.new("ShaderNodeOutputMaterial"); HL(hv.outputs[0], hout.inputs["Volume"])
haze = box("Tokyo Haze", 0, 20, -0.5, 300, 280, 46, m)
haze.display_type = "WIRE"; haze.hide_select = True

# ---------- lights ----------
def sun(name, direction, color, strength, angle=5):
    ld = bpy.data.lights.new(name, "SUN"); ld.energy = strength; ld.color = lin(color)[:3]
    ld.angle = math.radians(angle)
    o = link(bpy.data.objects.new(name, ld))
    o.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
    return o

sun("Sunset Key", (-0.3, -1.0, -0.08), "#FFA98F", 3.0, 3)
sun("Sky Fill", (0.3, 1.0, -0.6), "#8C9BE8", 1.2, 20)
ad = bpy.data.lights.new("City Glow", "AREA"); ad.energy = 30000; ad.size = 90
ad.color = lin("#FFB894")[:3]
glow = link(bpy.data.objects.new("City Glow", ad))
glow.location = (0.0, 35.0, 2.0); glow.rotation_euler = (math.radians(180), 0, 0)

# ---------- camera ----------
cd = bpy.data.cameras.new("Tokyo Camera")
cd.lens = 26; cd.clip_end = 3000; cd.shift_y = 0.1; cd.sensor_fit = "HORIZONTAL"
cam = link(bpy.data.objects.new("Tokyo Camera", cd))
target = link(bpy.data.objects.new("Tokyo Camera Target", None))
tcon = cam.constraints.new("TRACK_TO")
tcon.target = target; tcon.track_axis = "TRACK_NEGATIVE_Z"; tcon.up_axis = "UP_Y"
cam.location = (-2.0, -72.0, 3.0); cam.keyframe_insert("location", frame=1)
cam.location = (1.5, -62.0, 3.8); cam.keyframe_insert("location", frame=240)
target.location = (3.0, 20.0, 10.0); target.keyframe_insert("location", frame=1)
target.location = (2.0, 20.0, 10.6); target.keyframe_insert("location", frame=240)
scene.camera = cam
scene.frame_start, scene.frame_end = 1, 240
scene.render.resolution_x = 1920
scene.render.resolution_y = 804
scene.render.fps = 24
scene.frame_set(1)

# ---------- render settings ----------
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        scene.render.engine = eng; break
    except Exception:
        pass
ee = scene.eevee
for attr, val in (("use_raytracing", True), ("taa_render_samples", 128), ("taa_samples", 32),
                  ("use_shadows", True), ("shadow_ray_count", 2), ("shadow_step_count", 8),
                  ("volumetric_end", 500.0), ("volumetric_tile_size", "4"),
                  ("volumetric_samples", 96), ("use_volumetric_shadows", True)):
    try:
        setattr(ee, attr, val)
    except Exception:
        pass
try:
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
except Exception:
    pass

# ---------- compositor: bloom, lens fringing, vignette, grade ----------
try:
    tree = bpy.data.node_groups.new("Tokyo Cinematic Grade", "CompositorNodeTree")
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    scene.compositing_node_group = tree
    T = tree.nodes; TL = tree.links.new
    rl = T.new("CompositorNodeRLayers"); rl.location = (-900, 0)
    try:
        rl.scene = scene
    except Exception:
        pass
    gl = T.new("CompositorNodeGlare"); gl.location = (-650, 0)
    TL(rl.outputs["Image"], gl.inputs["Image"])
    for k, v in (("Type", "Bloom"), ("Threshold", 0.8), ("Strength", 0.55), ("Size", 0.7), ("Quality", "High")):
        try:
            gl.inputs[k].default_value = v
        except Exception:
            pass
    ld = T.new("CompositorNodeLensdist"); ld.location = (-400, 0)
    TL(gl.outputs["Image"], ld.inputs["Image"])
    ld.inputs["Dispersion"].default_value = 0.012
    ld.inputs["Distortion"].default_value = -0.008
    cb = T.new("CompositorNodeColorBalance"); cb.location = (-180, 0)
    TL(ld.outputs["Image"], cb.inputs["Image"])
    for k, v in (("Type", "Lift/Gamma/Gain"), ("Lift", (0.98, 0.98, 1.05, 1)), ("Gain", (1.04, 1.0, 0.97, 1))):
        try:
            cb.inputs[k].default_value = v
        except Exception:
            pass
    em = T.new("CompositorNodeEllipseMask"); em.location = (-400, -300)
    em.inputs["Size"].default_value = (0.95, 0.9)
    bl = T.new("CompositorNodeBlur"); bl.location = (-180, -300)
    TL(em.outputs["Mask"], bl.inputs["Image"])
    bl.inputs["Size"].default_value = (300, 300)
    mx = T.new("ShaderNodeMix"); mx.location = (60, 0)
    mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"
    mx.inputs[0].default_value = 0.5
    TL(cb.outputs["Image"], mx.inputs[6]); TL(bl.outputs["Image"], mx.inputs[7])
    go = T.new("NodeGroupOutput"); go.location = (300, 0)
    TL(mx.outputs[2], go.inputs[0])
except Exception as err:
    print("Compositor setup skipped:", err)

# ---------- show it ----------
for scr in bpy.data.screens:
    for area in scr.areas:
        if area.type == "VIEW_3D":
            sp = area.spaces.active
            sp.shading.type = "RENDERED"
            sp.region_3d.view_perspective = "CAMERA"
            sp.clip_end = 3000
            try:
                sp.shading.use_compositor = "CAMERA"
            except Exception:
                pass
print("Tokyo skyline built:", n, "buildings")
