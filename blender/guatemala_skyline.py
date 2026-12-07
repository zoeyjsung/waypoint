# Low poly Lake Atitlan, Guatemala, at dusk - cinematic (companion to the NYC, Tokyo and Madrid scenes)
# Builds into its own scene, "Guatemala Dusk", so other scenes in the file are untouched.
import bpy, bmesh, math, random
from mathutils import Matrix, Vector

random.seed(502)

# ---------- fresh scene ----------
old = bpy.data.scenes.get("Guatemala Dusk")
if old:
    for o in list(old.collection.all_objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(old.collection.children_recursive):
        bpy.data.collections.remove(c)
    bpy.data.scenes.remove(old)
scene = bpy.data.scenes.new("Guatemala Dusk")
try:
    bpy.context.window.scene = scene
except Exception:
    pass

col = bpy.data.collections.new("Atitlan Lake")
scene.collection.children.link(col)

def link(o):
    col.objects.link(o)
    return o

def lin(h):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1.0,)

WINDOW = "#FFD9A0"
PANE = "#3F4A6A"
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


def roof(bm, cx, cy, z, half_w, half_d, thick, lift=0.0, ridge=0.45):
    """Hip roof: eave rectangle up to a shorter ridge."""
    vs = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            vs.append(bm.verts.new((cx + sx * half_w, cy + sy * half_d, z + lift)))
            vs.append(bm.verts.new((cx + sx * half_w * ridge, cy + sy * half_d * 0.08, z + thick)))
    bmesh.ops.convex_hull(bm, input=vs)

def mat_facade(name, wall, win_w=1.0, row=1.25, mortar=0.36, pane=PANE):
    """Daylight facade: wall color with a grid of dark window panes on vertical faces."""
    m, b = new_mat(name)
    N = m.node_tree.nodes; L = m.node_tree.links.new
    b.inputs["Roughness"].default_value = 0.85
    geo = N.new("ShaderNodeNewGeometry")
    sep = N.new("ShaderNodeSeparateXYZ"); L(geo.outputs["Position"], sep.inputs[0])
    uadd = N.new("ShaderNodeMath"); uadd.operation = "ADD"
    L(sep.outputs[0], uadd.inputs[0]); L(sep.outputs[1], uadd.inputs[1])
    comb = N.new("ShaderNodeCombineXYZ")
    L(uadd.outputs[0], comb.inputs[0]); L(sep.outputs[2], comb.inputs[1])
    br = N.new("ShaderNodeTexBrick"); br.offset = 0.0
    L(comb.outputs[0], br.inputs["Vector"])
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = mortar
    br.inputs["Mortar Smooth"].default_value = 0.0
    br.inputs["Brick Width"].default_value = win_w
    br.inputs["Row Height"].default_value = row
    nsep = N.new("ShaderNodeSeparateXYZ"); L(geo.outputs["Normal"], nsep.inputs[0])
    nabs = N.new("ShaderNodeMath"); nabs.operation = "ABSOLUTE"; L(nsep.outputs[2], nabs.inputs[0])
    flat = N.new("ShaderNodeMath"); flat.operation = "GREATER_THAN"
    L(nabs.outputs[0], flat.inputs[0]); flat.inputs[1].default_value = 0.5
    wallf = N.new("ShaderNodeMath"); wallf.operation = "MAXIMUM"
    L(br.outputs["Fac"], wallf.inputs[0]); L(flat.outputs[0], wallf.inputs[1])
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"
    L(wallf.outputs[0], mix.inputs[0])
    mix.inputs[6].default_value = lin(pane); mix.inputs[7].default_value = lin(wall)
    L(mix.outputs[2], b.inputs["Base Color"])
    rough = N.new("ShaderNodeMapRange"); L(wallf.outputs[0], rough.inputs["Value"])
    rough.inputs["To Min"].default_value = 0.15; rough.inputs["To Max"].default_value = 0.85
    L(rough.outputs[0], b.inputs["Roughness"])
    return m


# ---------- palette (from the Acatenango and San Pedro posters) ----------
SKY = ["#FBE3A0", "#F7C08F", "#EE9AA6", "#B67FB4", "#6A5A9E", "#3B3A78"]
WATER = "#5E86B0"
WALLS = ["#F29BB0", "#5CC8C0", "#F6D14F", "#F6F1E4", "#E8734A", "#8FD18A", "#6E8FE0", "#F7B267"]
ROOF_TIN, ROOF_TILE = "#A9A3A6", "#C4553A"

M_HOUSES = [mat_building(f"Atitlan House {i}", c, 0.35, 4.0) for i, c in enumerate(WALLS)]
M_TIN = mat_basic("Tin Roof", ROOF_TIN, 0.45, metallic=0.4)
M_TILE = mat_basic("Clay Roof", ROOF_TILE, 0.85)
M_CHURCH = mat_basic("Church Whitewash", "#FBF6EC", 0.75)
M_CHURCH_TRIM = mat_basic("Church Trim", "#E25B5B", 0.7)
M_DOOR = mat_basic("Church Door", "#3A2A40", 0.8)
M_LAMP = mat_basic("Lamp Glow", "#FFD9A0", 0.3, "#FFD9A0", 3.0)

# volcano bands: [color, upper height fraction]
NEAR_BANDS = [("#3F7F3A", 0.28), ("#6FA048", 0.5), ("#A58A4E", 0.72), ("#9A6650", 1.1)]
MID_BANDS = [("#6E78A6", 0.45), ("#8B80B4", 0.75), ("#B18DB2", 1.1)]
FAR_BANDS = [("#8B7FB2", 0.55), ("#A693C0", 0.85), ("#B9A1C6", 1.1)]
LIT = "#E6A3A8"          # pink rim on faces that look toward the low sun

M_LAVA = mat_basic("Fuego Lava", "#FF6A1F", 0.6, "#FF7A2A", 9.0)
M_LAVA_GLOW = mat_basic("Fuego Crater Glow", "#FF9A3A", 0.6, "#FFB04A", 6.0)
M_SMOKE = mat_basic("Fuego Ash", "#6E5A78", 1.0, "#6E5A78", 0.25)
M_SMOKE_LIT = mat_basic("Fuego Ash Lit", "#7A4C55", 1.0, "#FF8A4A", 0.6)
M_LAKE = mat_basic("Lake Atitlan", WATER, 0.06)
M_GLINT = mat_basic("Lake Glints", "#FFFFFF", 0.3, "#FFD8C8", 1.2)
M_SUN = mat_basic("Pink Sun", "#F27C95", 1.0, "#F48AA0", 1.6)
M_CLOUD = mat_basic("Dusk Clouds", "#F6B8B0", 1.0, "#F9C4B4", 1.1)
M_CLOUD_DARK = mat_basic("Dusk Clouds Shade", "#C59AC4", 1.0, "#C9A0C8", 0.8)
M_STAR = mat_basic("Stars", "#FFFFFF", 1.0, "#FFF4E8", 4.0)
M_AGAVE = mat_basic("Agave", "#4F8A86", 0.7)
M_AGAVE_TIP = mat_basic("Agave Tips", "#7FB3A0", 0.7)
M_ROCK = mat_basic("Shore Rock", "#5E4F66", 0.9)
M_TREE = mat_basic("Avocado Trees", "#3D6B3A", 0.95)
M_TREE2 = mat_basic("Coffee Shrubs", "#2F5A3A", 0.95)
M_TRUNK = mat_basic("Trunks", "#4A3A2E", 0.95)
M_BOAT_BLUE = mat_basic("Lancha Blue", "#2F6FD0", 0.5)
M_BOAT_WHITE = mat_basic("Lancha White", "#F4F1EA", 0.5)
M_BOAT_RED = mat_basic("Lancha Red", "#D9443A", 0.5)
M_CANOE = mat_basic("Cayuco Wood", "#5A3B2C", 0.8)
M_PERSON = mat_basic("Fisherman", "#2B2235", 0.8)
M_DOCK = mat_basic("Dock Planks", "#6B4E3A", 0.9)
M_MURAL = [mat_basic(f"Mural {i}", c, 0.8) for i, c in enumerate(("#E2457A", "#2BB3A3", "#F4C430", "#5B5FD6"))]


def smooth(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def vnoise(x, y, s):
    return (math.sin(x * 0.071 + s) * math.cos(y * 0.053 - s * 1.7) + 0.5 * math.sin((x + y) * 0.19 + s * 3.1))


# ---------- volcano cone with banded low poly faces ----------
def volcano(name, cx, cy, H, R, bands, seed, crater=0.06, rings=16, segs=30, skew=(0.0, 0.0),
            lava=None, sun_dir=(0.15, 1.0)):
    random.seed(seed)
    bm = bmesh.new()
    top = bm.verts.new((cx + skew[0] * H, cy + skew[1] * H, H * (1 - crater * 0.7)))
    rows = []
    for i in range(1, rings + 1):
        t = i / rings                                         # 0 at summit, 1 at base
        r = R * (crater + (1 - crater) * t ** 1.25)
        row = []
        for j in range(segs):
            a = 2 * math.pi * j / segs + random.uniform(-0.06, 0.06)
            rr = r * (1 + random.uniform(-0.07, 0.07) * (0.3 + t))
            h = H * (1 - t) ** 1.7
            if i == 1:
                h = H * (1 - crater * 0.2)
            h += random.uniform(-0.025, 0.025) * H * t * (1 - t) * 4
            sk = (1 - t) ** 2
            row.append(bm.verts.new((cx + math.cos(a) * rr + skew[0] * H * sk,
                                     cy + math.sin(a) * rr + skew[1] * H * sk, h - 4.0 * t)))
        rows.append(row)
    for j in range(segs):
        bm.faces.new((top, rows[0][(j + 1) % segs], rows[0][j]))
    for i in range(rings - 1):
        for j in range(segs):
            bm.faces.new((rows[i][j], rows[i][(j + 1) % segs], rows[i + 1][(j + 1) % segs], rows[i + 1][j]))
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    mats = [mat_basic(f"{name} {k}", c, 0.9) for k, (c, _) in enumerate(bands)]
    mats.append(mat_basic(f"{name} Lit", LIT, 0.9))
    for m in mats:
        me.materials.append(m)
    if lava:
        me.materials.append(M_LAVA)
    sd = Vector((sun_dir[0], sun_dir[1], 0.0)).normalized()
    for p in me.polygons:
        z = p.center.z / H + random.uniform(-0.06, 0.06)
        k = next(i for i, (_, up) in enumerate(bands) if z < up)
        n = p.normal
        if Vector((n.x, n.y, 0)).dot(sd) > 0.55 and n.z < 0.8 and z > 0.25 and random.random() < 0.8:
            k = len(bands)
        if lava:
            ang = math.atan2(p.center.y - cy, p.center.x - cx)
            d = (ang - lava[0] + math.pi) % (2 * math.pi) - math.pi
            if abs(d) < lava[1] * (0.4 + z) and z > 0.35 and random.random() < 0.75:
                k = len(bands) + 1
        p.material_index = k
    return link(bpy.data.objects.new(name, me))


# ---------- the near shore: San Pedro volcano and its slopes, Indian Nose ridge ----------
SPX, SPY, SPH, SPR = 120.0, 400.0, 270.0, 260.0


def ground(x, y):
    # San Pedro volcano
    d = math.hypot(x - SPX, (y - SPY) * 1.05) / SPR
    hv = SPH * max(0.0, 1 - d) ** 1.7 if d < 1 else 0.0
    # Indian Nose ridge on the right, with the "nose" bump
    rr = smooth(140, 230, x) * (1 - smooth(560, 760, y)) * smooth(60, 160, y)
    hr = rr * (60 + 22 * math.sin(y * 0.018) + 9 * vnoise(x, y, 2.0))
    hr += 38 * math.exp(-((x - 245) ** 2 / 900 + (y - 250) ** 2 / 1500)) * rr
    hr *= 1 - smooth(430, 515, x)            # ease into the caldera rim instead of ending in a cliff
    # shore apron where the towns sit
    apron = 3.0 + 9.0 * smooth(110, 190, y) if (x > 20 and y > 100) else -3.0
    h = max(hv, hr, apron * smooth(15, 45, x) * smooth(95, 125, y))
    if h < 0.3:
        return -4.0                     # open lake: keep it under the water, no stray islands
    return h + 1.2 * vnoise(x, y, 5.0) - 1.0


bm = bmesh.new()
nx, ny = 140, 90
rows = []
for j in range(ny + 1):
    y = 95 + (720 - 95) * (j / ny) ** 1.15
    row = []
    for i in range(nx + 1):
        x = -190 + (520 + 190) * (i / nx)   # wide enough for the whole volcano, no cut edge
        row.append(bm.verts.new((x, y, ground(x, y))))
    rows.append(row)
for j in range(ny):
    for i in range(nx):
        bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
bmesh.ops.triangulate(bm, faces=bm.faces[:])
# drop the parts that sit under the lake, so no flat slab shows through the water
bmesh.ops.delete(bm, geom=[f for f in bm.faces if max(v.co.z for v in f.verts) < -0.5], context="FACES")
me = bpy.data.meshes.new("San Pedro Slopes")
bm.to_mesh(me); bm.free()
slope_mats = [mat_basic(f"Slope {k}", c, 0.92) for k, (c, _) in enumerate(NEAR_BANDS)]
slope_mats.append(mat_basic("Slope Lit", "#EBA27C", 0.9))
for m in slope_mats:
    me.materials.append(m)
random.seed(11)
sd = Vector((0.15, 1.0, 0)).normalized()
for p in me.polygons:
    z = p.center.z / SPH + random.uniform(-0.05, 0.05)
    k = next(i for i, (_, up) in enumerate(NEAR_BANDS) if z < up)
    n = p.normal
    if Vector((n.x, n.y, 0)).dot(sd) > 0.6 and n.z < 0.85 and z > 0.2 and random.random() < 0.7:
        k = len(NEAR_BANDS)
    p.material_index = k
link(bpy.data.objects.new("San Pedro Volcano", me))

# ---------- the far shore: Tolimán, Atitlán, and Fuego with Acatenango ----------
volcano("Toliman Volcano", -40, 760, 235, 200, MID_BANDS, 3, crater=0.09, skew=(0.05, 0.0))
volcano("Atitlan Volcano", -190, 920, 340, 235, MID_BANDS, 4, crater=0.05)
volcano("Acatenango Volcano", -1520, 2100, 430, 400, FAR_BANDS, 5, crater=0.05, skew=(-0.04, 0.0))
volcano("Fuego Volcano", -1150, 1980, 400, 340, FAR_BANDS, 6, crater=0.035,
        lava=(-math.pi / 2, 0.22))

# low ridges behind the lake, layered for depth like the poster
for k, (yy, amp, rcol) in enumerate(((2100, 180, "#BBA6CC"),)):
    bm = bmesh.new()
    pts = []
    for i in range(61):
        x = -2400 + 4800 * i / 60
        h = amp * (0.55 + 0.45 * math.sin(x * 0.004 + k * 1.3)) + 25 * vnoise(x, yy, k)
        pts.append((x, h))
    vs = [(bm.verts.new((x, yy - 400, 60)), bm.verts.new((x, yy + 300, h))) for x, h in pts]
    for i in range(len(vs) - 1):
        bm.faces.new((vs[i][0], vs[i + 1][0], vs[i + 1][1], vs[i][1]))
    obj_from_bm(f"Far Ridge {k}", bm, mat_basic(f"Far Ridge {k}", rcol, 0.95))

# ---------- Fuego's ash plume, leaning with the wind ----------
bms, bml, bmg = bmesh.new(), bmesh.new(), bmesh.new()
random.seed(8)
px, py, pz = -1150, 1980, 400
for i in range(22):
    t = i / 21
    cx = px + 340 * t ** 1.4 + random.uniform(-12, 12)
    cz = pz + 25 + 300 * t ** 0.8 + random.uniform(-10, 10)
    for k in range(2):
        r = 12 + 42 * t + random.uniform(-4, 8)
        add_ico(bml if (i < 3 and k == 0) else bms,
                (cx + random.uniform(-25, 25) * (0.4 + t), py + random.uniform(-20, 20), cz + random.uniform(-14, 14)),
                r, 1)
add_ico(bmg, (px, py, pz + 6), 14, 1)
obj_from_bm("Fuego Plume", bms, M_SMOKE)
obj_from_bm("Fuego Plume Glow", bml, M_SMOKE_LIT)
obj_from_bm("Fuego Crater Glow", bmg, M_LAVA_GLOW)

# ---------- towns: San Pedro, San Juan, Santiago Atitlán ----------
bmh = [bmesh.new() for _ in M_HOUSES]
bm_tin, bm_tile = bmesh.new(), bmesh.new()
bm_tree, bm_tree2, bm_trunk = bmesh.new(), bmesh.new(), bmesh.new()
counts = {}


def house(x, y, z, w, d, h, name):
    k = random.randrange(len(M_HOUSES))
    add_box(bmh[k], x, y, z - 1.0, w, d, h + 1.0)
    if random.random() < 0.6:
        tgt = bm_tin
        vs = [bm_tin.verts.new((x + sx * w * 0.56, y + sy * d * 0.58, z + h + (0.9 if sy > 0 else 0.1)))
              for sx in (-1, 1) for sy in (-1, 1)]
        bm_tin.faces.new((vs[0], vs[2], vs[3], vs[1]))
    else:
        roof(bm_tile, x, y, z + h, w * 0.56, d * 0.56, random.uniform(0.8, 1.4))
    counts[name] = counts.get(name, 0) + 1


def tree(x, y, s=1.0):
    z = ground(x, y) - 0.3
    add_box(bm_trunk, x, y, z, 0.35 * s, 0.35 * s, 1.6 * s)
    tgt = bm_tree if random.random() < 0.6 else bm_tree2
    for _ in range(random.randint(2, 3)):
        add_ico(tgt, (x + random.uniform(-1, 1) * s, y + random.uniform(-1, 1) * s,
                      z + 2.2 * s + random.uniform(0, 1) * s), random.uniform(1.3, 2.0) * s, 1)


def town(name, x0, x1, y0, y1, spacing, keep=lambda x, y: True):
    random.seed(hash(name) % 1000)
    y = y0
    while y < y1:
        x = x0 + random.uniform(0, spacing)
        while x < x1:
            xx, yy = x + random.uniform(-0.8, 0.8), y + random.uniform(-0.8, 0.8)
            if keep(xx, yy):
                z = ground(xx, yy)
                if z > 0.8:
                    if random.random() < 0.18:
                        tree(xx, yy, random.uniform(0.8, 1.2))
                    else:
                        house(xx, yy, z, random.uniform(2.6, 4.2), random.uniform(2.6, 3.8),
                              random.uniform(2.6, 5.0) * (1.25 if random.random() < 0.25 else 1.0), name)
            x += spacing * random.uniform(0.95, 1.25)
        y += spacing * random.uniform(0.9, 1.15)


# San Pedro La Laguna climbs the base of the volcano
town("San Pedro", 35, 125, 108, 175, 5.0, lambda x, y: (x - 78) ** 2 / 2300 + (y - 140) ** 2 / 1300 < 1)
# San Juan La Laguna, the painted town, just right of it
town("San Juan", 140, 190, 108, 150, 5.2, lambda x, y: (x - 165) ** 2 / 700 + (y - 128) ** 2 / 500 < 1)
# ---------- the caldera rim: hills all the way around the lake ----------
LCX, LCY, LRX, LRY = -50.0, 400.0, 760.0, 900.0


def rim_r(x, y):
    return math.hypot((x - LCX) / LRX, (y - LCY) / LRY)


def rim(x, y):
    r = rim_r(x, y)
    if r < 0.9:
        return -10.0
    H = 175 + 45 * vnoise(x * 0.6, y * 0.6, 7.0)
    t = smooth(0.92, 1.12, r)
    h = 5.0 * smooth(0.9, 0.925, r) + H * t ** 1.6
    h *= 1 - 0.35 * smooth(1.15, 1.6, r)          # rolling highlands beyond the rim
    return h + 3 * vnoise(x * 3, y * 3, 9.0) - 1.5


bm = bmesh.new()
rows_ = []
GX0, GX1, GY0, GY1, GN = -1500.0, 1300.0, -800.0, 1800.0, 96
for j in range(GN + 1):
    y = GY0 + (GY1 - GY0) * j / GN
    rows_.append([bm.verts.new((GX0 + (GX1 - GX0) * i / GN, y, rim(GX0 + (GX1 - GX0) * i / GN, y))) for i in range(GN + 1)])
for j in range(GN):
    for i in range(GN):
        bm.faces.new((rows_[j][i], rows_[j][i + 1], rows_[j + 1][i + 1], rows_[j + 1][i]))
bmesh.ops.triangulate(bm, faces=bm.faces[:])
bmesh.ops.delete(bm, geom=[f for f in bm.faces if max(v.co.z for v in f.verts) < -0.5], context="FACES")
me = bpy.data.meshes.new("Caldera Rim")
bm.to_mesh(me); bm.free()
rim_cols = [("#4F7A3E", 0), ("#6E8C43", 1), ("#8C8A55", 2), ("#8E86B4", 3), ("#A897C6", 4), ("#E6A3A8", 5)]
for c_, _ in rim_cols:
    me.materials.append(mat_basic(f"Rim {c_}", c_, 0.92))
random.seed(41)
for p in me.polygons:
    r = rim_r(p.center.x, p.center.y) + random.uniform(-0.04, 0.04)
    z = p.center.z + random.uniform(-12, 12)
    k = 3 if r > 1.25 else (4 if r > 1.45 else (0 if z < 50 else (1 if z < 110 else 2)))
    if r > 1.45: k = 4
    if p.normal.y < -0.35 and p.normal.z < 0.85 and random.random() < 0.6 and r < 1.3:
        k = 5                                       # pink light on slopes facing the low sun
    p.material_index = k
link(bpy.data.objects.new("Caldera Rim", me))


def rim_town(name, cx, cy, rad, n, palette, seed):
    random.seed(seed)
    placed = 0
    for _ in range(n * 4):
        if placed >= n: break
        a = random.uniform(0, 2 * math.pi); d = rad * math.sqrt(random.random())
        x, y = cx + math.cos(a) * d, cy + math.sin(a) * d * 0.7
        z = rim(x, y)
        if z < 1.0 or z > 70: continue
        k = random.choice(palette)
        w, dd, h = random.uniform(2.6, 4.2), random.uniform(2.6, 3.8), random.uniform(2.6, 5.0)
        add_box(bmh[k], x, y, z - 3.0, w, dd, h + 3.0)
        if random.random() < 0.55:
            vs = [bm_tin.verts.new((x + sx * w * 0.56, y + sy * dd * 0.58, z + h + (0.9 if sy > 0 else 0.1))) for sx in (-1, 1) for sy in (-1, 1)]
            bm_tin.faces.new((vs[0], vs[2], vs[3], vs[1]))
        else:
            roof(bm_tile, x, y, z + h, w * 0.56, dd * 0.56, random.uniform(0.8, 1.4))
        placed += 1
    counts[name] = placed


def rim_tree(x, y, s=1.0):
    z = rim(x, y) - 0.5
    if z < 0.5: return
    add_box(bm_trunk, x, y, z, 0.35 * s, 0.35 * s, 1.6 * s)
    for _ in range(2):
        add_ico(bm_tree if random.random() < 0.5 else bm_tree2, (x + random.uniform(-1, 1) * s, y + random.uniform(-1, 1) * s,
                z + 2.2 * s + random.uniform(0, 1) * s), random.uniform(1.4, 2.1) * s, 0)


# Panajachel: the biggest town and boat hub, on the north shore
rim_town("Panajachel", -560, -180, 70, 150, list(range(len(M_HOUSES))), 61)
# Santa Catarina Palopó: houses painted in blues and turquoise with Maya patterns
rim_town("Santa Catarina", -760, 170, 34, 70, [1, 1, 6, 6, 3, 5], 62)
# Reserva Natural Atitlán: forest, trails and hanging bridges just outside Panajachel
random.seed(63)
for _ in range(140):
    rim_tree(-420 + random.uniform(-45, 45), -330 + random.uniform(-30, 30), random.uniform(1.0, 1.6))
for _ in range(260):                                         # scattered trees on the rim slopes
    a = random.uniform(0, 2 * math.pi); r = random.uniform(0.94, 1.05)
    rim_tree(LCX + math.cos(a) * LRX * r, LCY + math.sin(a) * LRY * r, random.uniform(1.2, 2.0))

# coffee and avocado on the slopes above the towns
random.seed(4)
for _ in range(240):
    x = random.uniform(20, 220); y = random.uniform(150, 300)
    if ground(x, y) < 70:
        tree(x, y, random.uniform(0.9, 1.5))

# Santiago Atitlán sits on the far shore between Tolimán and San Pedro: flat painted blocks
bm_far = [bmesh.new() for _ in range(3)]
random.seed(9)
for i in range(70):
    x = random.uniform(-70, 10); y = random.uniform(560, 600)
    add_box(bm_far[i % 3], x, y, -1, random.uniform(3, 6), random.uniform(3, 5), random.uniform(3, 6))
for i, c in enumerate(("#F6F1E4", "#F29BB0", "#5CC8C0")):
    obj_from_bm(f"Santiago Houses {i}", bm_far[i], mat_basic(f"Santiago Wall {i}", c, 0.85))
# Santiago's flat shore under the town
bm = bmesh.new()
vs = [bm.verts.new(p) for p in ((-110, 540, 1.5), (40, 540, 1.5), (40, 640, 14), (-110, 640, 14))]
bm.faces.new(vs)
obj_from_bm("Santiago Shore", bm, mat_basic("Santiago Shore", "#6E8C55", 0.95))


# ---------- churches ----------
def church(name, x, y, s=1.0, rot=0.0):
    z = ground(x, y) if name in ("San Pedro Church",) else (1.5 if name == "Santiago Church" else rim(x, y))
    bw, bt, bd = bmesh.new(), bmesh.new(), bmesh.new()
    add_box(bw, 0, 0, -1, 9 * s, 18 * s, 10 * s)                     # nave
    add_box(bw, 0, -9.2 * s, -1, 12 * s, 1.6 * s, 14 * s)            # facade
    for sx in (-1, 1):                                               # twin bell towers
        add_box(bw, sx * 5.2 * s, -9.0 * s, 13 * s, 2.6 * s, 2.6 * s, 5 * s)
        add_cone(bt, sx * 5.2 * s, -9.0 * s, 18 * s, 1.9 * s, 0.2, 2.6 * s, 8, 0)
        add_box(bd, sx * 5.2 * s, -10.35 * s, 14.4 * s, 1.0 * s, 0.1, 1.8 * s)
    roof(bt, 0, 0.6 * s, 9 * s, 4.9 * s, 9.2 * s, 2.6 * s)
    add_box(bt, 0, -10.05 * s, 12.6 * s, 12.4 * s, 0.25, 0.6 * s)     # red cornice
    add_box(bd, 0, -10.05 * s, -1, 2.6 * s, 0.1, 6 * s)              # door
    add_box(bd, 0, -10.05 * s, 8.5 * s, 1.4 * s, 0.1, 1.4 * s)        # rose window
    for b_, m_, nm in ((bw, M_CHURCH, name), (bt, M_CHURCH_TRIM, name + " Trim"), (bd, M_DOOR, name + " Door")):
        o = obj_from_bm(nm, b_, m_)
        o.location = (x, y, z); o.rotation_euler.z = rot


church("San Pedro Church", 70, 128, 0.8, -0.25)
church("Panajachel Church", -575, -215, 0.9, 0.6)
church("Santa Catarina Church", -768, 182, 0.7, 1.1)
church("Santiago Church", -40, 610, 1.4, 0.15)

# San Juan's painted mural walls along the shore
random.seed(21)
bmm = [bmesh.new() for _ in M_MURAL]
for i in range(14):
    x = 142 + i * 3.4
    add_box(bmm[i % 4], x, 112 + random.uniform(-0.5, 0.5), ground(x, 112) - 1, 3.2, 0.5, 3.6)
for i, m in enumerate(M_MURAL):
    obj_from_bm(f"San Juan Murals {i}", bmm[i], m)

for i, m in enumerate(M_HOUSES):
    obj_from_bm(f"Town Walls {i}", bmh[i], m)
obj_from_bm("Tin Roofs", bm_tin, M_TIN)
obj_from_bm("Clay Roofs", bm_tile, M_TILE)

# ---------- docks and Cerro Tzankujil's jumping platform ----------
bm = bmesh.new()
for (dx, dy, L) in ((60, 104, 14), (158, 104, 10)):
    add_box(bm, dx, dy - L / 2, 0.3, 2.4, L, 0.5)
    for k in range(0, int(L), 3):
        add_box(bm, dx - 1.0, dy - k, -2, 0.3, 0.3, 2.6); add_box(bm, dx + 1.0, dy - k, -2, 0.3, 0.3, 2.6)
obj_from_bm("Docks", bm, M_DOCK)

bm = bmesh.new()                                          # the rocky point of the reserve
for k in range(9):
    add_ico(bm, (-30 + random.uniform(-9, 9), 150 + random.uniform(-7, 7), random.uniform(-2, 5)),
            random.uniform(5, 10), 1)
obj_from_bm("Tzankujil Rocks", bm, M_ROCK)
bm = bmesh.new()
add_box(bm, -30, 141, 9, 3.0, 5.0, 0.4)
for sx in (-1, 1):
    add_box(bm, -30 + sx * 1.3, 143, 0, 0.3, 0.3, 9.2)
obj_from_bm("Tzankujil Platform", bm, M_DOCK)
bm = bmesh.new()
for k in range(18):
    tree(-30 + random.uniform(-10, 10), 160 + random.uniform(-6, 6), 1.0)
obj_from_bm("Trees", bm_tree, M_TREE)
obj_from_bm("Coffee Trees", bm_tree2, M_TREE2)
obj_from_bm("Tree Trunks", bm_trunk, M_TRUNK)

bm = bmesh.new()                                          # Panajachel's public dock and the reserve's hanging bridge
add_box(bm, -515, -165, 0.3, 3.0, 22, 0.5)
for k in range(0, 22, 3):
    add_box(bm, -516.2, -155 + k * -1, -2, 0.3, 0.3, 2.6)
bz0 = rim(-440, -330) + 14
add_box(bm, -420, -330, bz0, 40, 1.0, 0.25)
for sx in (-20, 20):
    add_box(bm, -420 + sx, -330, bz0 - 14, 0.6, 0.6, 16)
obj_from_bm("Panajachel Dock", bm, M_DOCK)

# ---------- the lake ----------
bm = bmesh.new()
vs = [bm.verts.new(p) for p in ((-2600, -300, 0), (2600, -300, 0), (2600, 2600, 0), (-2600, 2600, 0))]
bm.faces.new(vs)
obj_from_bm("Lake Atitlan", bm, M_LAKE)
bm = bmesh.new()
random.seed(14)
for i in range(160):                       # sun path glints across the water toward the camera
    y = random.uniform(-40, 520)
    x = -20 + random.gauss(0, 6 + y * 0.06)
    add_box(bm, x, y, 0.02, random.uniform(1.5, 6) * (1 + y / 300), 0.25 * (1 + y / 200), 0.02)
obj_from_bm("Lake Glints", bm, M_GLINT)

# ---------- lanchas and a cayuco with a fisherman ----------
def lancha(name, x, y, rot, scale=1.0):
    bh, bs, bc = bmesh.new(), bmesh.new(), bmesh.new()
    add_box(bh, 0, 0, 0.0, 2.6, 9.0, 1.2)
    add_cone(bh, 0, 5.2, 0.0, 1.85, 0.2, 1.2, 4, math.pi / 4)
    add_box(bs, 0, 0, 1.2, 2.7, 9.2, 0.25)
    add_box(bc, 0, -1.0, 1.45, 2.3, 4.0, 1.5)
    for b_, m_, nm in ((bh, M_BOAT_BLUE, name), (bs, M_BOAT_RED, name + " Stripe"), (bc, M_BOAT_WHITE, name + " Canopy")):
        o = obj_from_bm(nm, b_, m_)
        o.location = (x, y, 0); o.rotation_euler.z = rot; o.scale = (scale,) * 3


lancha("Lancha", 22, 10, -0.5)
lancha("Lancha Panajachel", -505, -150, 1.2, 1.0)
lancha("Lancha Far", -60, 260, 0.9, 1.1)
bm = bmesh.new()
add_box(bm, 0, 0, -0.1, 1.1, 6.0, 0.6)
obj = obj_from_bm("Cayuco", bm, M_CANOE); obj.location = (-12, -18, 0); obj.rotation_euler.z = 0.3
bm = bmesh.new()
add_box(bm, 0, 0.6, 0.5, 0.6, 0.5, 1.3); add_ico(bm, (0, 0.6, 2.15), 0.38, 1)
add_box(bm, 0.2, 0.1, 1.4, 0.12, 2.8, 0.12)                       # paddle
obj = obj_from_bm("Fisherman", bm, M_PERSON); obj.location = (-12, -18, 0); obj.rotation_euler.z = 0.3

# ---------- foreground agaves on dark shore rocks ----------
bm_r, bm_a, bm_t = bmesh.new(), bmesh.new(), bmesh.new()


def agave(x, y, z, s, seed):
    random.seed(seed)
    for i in range(22):
        a = 2 * math.pi * i / 22 + random.uniform(-0.1, 0.1)
        tilt = random.uniform(0.35, 1.15)
        L = s * random.uniform(0.75, 1.15) * (1.0 if tilt < 0.9 else 0.85)
        dx, dy = math.cos(a), math.sin(a)
        base = Vector((x, y, z))
        tip = base + Vector((dx * math.cos(tilt), dy * math.cos(tilt), math.sin(tilt))) * L
        side = Vector((-dy, dx, 0)) * s * 0.09
        mid = base + (tip - base) * 0.35
        v = [bm_a.verts.new(base - side * 0.6), bm_a.verts.new(mid - side + Vector((0, 0, s * 0.03))),
             bm_a.verts.new(mid + side + Vector((0, 0, s * 0.03))), bm_a.verts.new(base + side * 0.6)]
        bm_a.faces.new(v)
        t = bm_t.verts.new(tip)
        v2 = [bm_t.verts.new(mid - side), bm_t.verts.new(mid + side)]
        bm_t.faces.new((v2[0], v2[1], t))


for (x, y, s, seed) in ((-19, -50, 8.0, 1), (24, -48, 6.5, 2), (-27, -40, 5.0, 3)):
    for k in range(4):
        add_ico(bm_r, (x + random.uniform(-4, 4), y + random.uniform(-3, 3), random.uniform(-3, -1)),
                random.uniform(3.5, 6), 1)
    agave(x, y, 1.2, s, seed)
obj_from_bm("Shore Rocks", bm_r, M_ROCK)
obj_from_bm("Agaves", bm_a, M_AGAVE)
obj_from_bm("Agave Tips", bm_t, M_AGAVE_TIP)

# ---------- pink sun, clouds, first stars ----------
bm = bmesh.new()
bmesh.ops.create_circle(bm, cap_ends=True, segments=40, radius=150,
                        matrix=Matrix.Translation((40, 2700, 640)) @ Matrix.Rotation(math.pi / 2, 4, 'X'))
obj_from_bm("Pink Sun", bm, M_SUN)

random.seed(31)
bmc, bmd = bmesh.new(), bmesh.new()
for i in range(10):
    cx = random.uniform(-1500, 1500); cy = random.uniform(2300, 2500); cz = random.uniform(260, 900)
    tgt = bmc if cz < 650 else bmd
    for k in range(random.randint(3, 6)):
        r = random.uniform(30, 60)
        bmesh.ops.create_icosphere(tgt, subdivisions=1, radius=r,
            matrix=Matrix.Translation((cx + random.uniform(-90, 90), cy, cz + random.uniform(-10, 14)))
                   @ Matrix.Diagonal((random.uniform(2.4, 3.6), 1.0, random.uniform(0.22, 0.35), 1)))
obj_from_bm("Dusk Clouds", bmc, M_CLOUD)
obj_from_bm("High Clouds", bmd, M_CLOUD_DARK)
bm = bmesh.new()
for i in range(140):
    a = random.uniform(-1.3, 1.3); el = random.uniform(0.42, 1.2)
    p = Vector((math.sin(a) * math.cos(el), math.cos(a) * math.cos(el), math.sin(el))) * 2800
    add_ico(bm, p, random.uniform(2.5, 5.5), 0)
obj_from_bm("Stars", bm, M_STAR)

print("Guatemala scene built:", counts)

# ---------- sky ----------
world = bpy.data.worlds.new("Atitlan Sky")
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
stops = (0.0, 0.08, 0.2, 0.36, 0.55, 0.8)
cr.elements[0].position = stops[0]; cr.elements[0].color = lin(SKY[0])
cr.elements[1].position = stops[-1]; cr.elements[1].color = lin(SKY[-1])
for p, c in zip(stops[1:-1], SKY[1:-1]):
    e = cr.elements.new(p); e.color = lin(c)
bg = wn.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = 1.0
wl.new(ramp.outputs["Color"], bg.inputs["Color"])
out = wn.new("ShaderNodeOutputWorld"); wl.new(bg.outputs[0], out.inputs[0])

# ---------- lavender haze over the lake ----------
m = bpy.data.materials.new("Atitlan Haze")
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
hmap.inputs["From Min"].default_value = 0.0; hmap.inputs["From Max"].default_value = 160.0
hmap.inputs["To Min"].default_value = 0.00035; hmap.inputs["To Max"].default_value = 0.0
hv = HN.new("ShaderNodeVolumePrincipled")
hv.inputs["Color"].default_value = lin("#E8B9C6")
hv.inputs["Anisotropy"].default_value = 0.4
HL(hmap.outputs[0], hv.inputs["Density"])
hout = HN.new("ShaderNodeOutputMaterial"); HL(hv.outputs[0], hout.inputs["Volume"])
haze = box("Atitlan Haze", -100, 900, -0.5, 2400, 2200, 200, m)
haze.display_type = "WIRE"; haze.hide_select = True


# ---------- lights: low sun behind the volcanoes, pink sky fill ----------
def sun(name, direction, color, strength, angle=2):
    ld = bpy.data.lights.new(name, "SUN"); ld.energy = strength; ld.color = lin(color)[:3]
    ld.angle = math.radians(angle)
    o = link(bpy.data.objects.new(name, ld))
    o.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
    return o


sun("Low Sun", (0.1, -1.0, -0.22), "#FFB48A", 3.2, 2)
sun("Sky Fill", (-0.3, 0.7, -0.65), "#B9A0D8", 1.3, 30)

# ---------- camera ----------
cd = bpy.data.cameras.new("Atitlan Camera")
cd.lens = 26; cd.clip_end = 6000; cd.shift_y = 0.05; cd.sensor_fit = "HORIZONTAL"
cam = link(bpy.data.objects.new("Atitlan Camera", cd))
target = link(bpy.data.objects.new("Atitlan Camera Target", None))
tcon = cam.constraints.new("TRACK_TO")
tcon.target = target; tcon.track_axis = "TRACK_NEGATIVE_Z"; tcon.up_axis = "UP_Y"
cam.location = (4.0, -82.0, 7.0); cam.keyframe_insert("location", frame=1)
cam.location = (8.0, -70.0, 8.0); cam.keyframe_insert("location", frame=240)
target.location = (-20.0, 300.0, 46.0); target.keyframe_insert("location", frame=1)
target.location = (-22.0, 300.0, 48.0); target.keyframe_insert("location", frame=240)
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
                  ("volumetric_end", 3000.0), ("volumetric_tile_size", "4"),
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

# ---------- compositor: soft bloom, lens fringing, vignette, grade ----------
try:
    tree = bpy.data.node_groups.new("Atitlan Cinematic Grade", "CompositorNodeTree")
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
    for k, v in (("Type", "Bloom"), ("Threshold", 1.0), ("Strength", 0.25), ("Size", 0.7), ("Quality", "High")):
        try:
            gl.inputs[k].default_value = v
        except Exception:
            pass
    ld = T.new("CompositorNodeLensdist"); ld.location = (-400, 0)
    TL(gl.outputs["Image"], ld.inputs["Image"])
    ld.inputs["Dispersion"].default_value = 0.01
    ld.inputs["Distortion"].default_value = -0.008
    cb = T.new("CompositorNodeColorBalance"); cb.location = (-180, 0)
    TL(ld.outputs["Image"], cb.inputs["Image"])
    for k, v in (("Type", "Lift/Gamma/Gain"), ("Lift", (0.98, 0.99, 1.04, 1)), ("Gain", (1.04, 1.01, 0.96, 1))):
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
    mx.inputs[0].default_value = 0.4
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
            sp.clip_end = 6000
            try:
                sp.shading.use_compositor = "CAMERA"
            except Exception:
                pass
print("Guatemala Dusk ready")
