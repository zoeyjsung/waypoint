# Low poly Honolulu on a bright afternoon: Waikiki, Diamond Head, the Koolau and a hibiscus up front (companion to the other city scenes)
# Builds into its own scene, "Honolulu Afternoon", so other scenes in the file are untouched.
import bpy, bmesh, math, random
from mathutils import Matrix, Vector

random.seed(808)

# ---------- fresh scene ----------
old = bpy.data.scenes.get("Honolulu Afternoon")
if old:
    for o in list(old.collection.all_objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(old.collection.children_recursive):
        bpy.data.collections.remove(c)
    bpy.data.scenes.remove(old)
scene = bpy.data.scenes.new("Honolulu Afternoon")
try:
    bpy.context.window.scene = scene
except Exception:
    pass

col = bpy.data.collections.new("Honolulu")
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



# ---------- palette: bright Waikiki afternoon (from the hibiscus photo, the Koolau cliffs and the Honolulu poster) ----------
M_DEEP = mat_basic("Waikiki Water", "#1F6CB8", 0.08)
M_REEF = mat_basic("Reef Shallows", "#3FD3C8", 0.2)
M_REEF2 = mat_basic("Reef Shallows Pale", "#8DE8D8", 0.3)
M_FOAM = mat_basic("Surf Foam", "#F7FBFA", 0.6, "#FFFFFF", 0.3)
M_SAND = mat_basic("Waikiki Sand", "#F3E2B6", 0.95)
M_GREENS = [mat_basic(f"Koolau Green {i}", c, 0.95) for i, c in enumerate(("#2E6B34", "#3F8A3C", "#5FA847", "#1F4F2C", "#86B85A"))]
M_TUFF = [mat_basic(f"Diamond Head {i}", c, 0.95) for i, c in enumerate(("#8A9150", "#A9A56A", "#6C7444", "#C2B27C", "#566238"))]
M_LAWN = mat_basic("Park Lawn", "#6DB34D", 0.95)
M_CITY = mat_basic("City Ground", "#CFC7AE", 0.95)
M_ROAD = mat_basic("Kalakaua Avenue", "#6C6A70", 0.9)
FAC = [("#F6F1E6", "#86A9C2"), ("#EDE6D6", "#7C9EB8"), ("#F3E9D2", "#93B3C8"), ("#E4EEF0", "#7FA6C2"), ("#F5E3D3", "#8AAAC0"), ("#DCE7E4", "#7FA0B8")]
M_TOWERS = [mat_facade(f"Waikiki Tower {i}", w, 1.6, 1.1, 0.62, p) for i, (w, p) in enumerate(FAC)]
M_ROOFTOP = mat_basic("Rooftops", "#C9C3B6", 0.9)
M_PINK = mat_facade("Royal Hawaiian Pink", "#F49AB8", 1.2, 1.6, 0.5, "#7A3A55")
M_PINK_ROOF = mat_basic("Royal Hawaiian Roof", "#E8789E", 0.7)
M_MOANA = mat_facade("Moana Surfrider White", "#FBFAF5", 1.0, 1.5, 0.45, "#5D7A8C")
M_PALACE = mat_facade("Iolani Palace", "#E9E1CF", 0.9, 1.6, 0.45, "#5A4A3E")
M_PALACE_TRIM = mat_basic("Palace Trim", "#B8A57E", 0.7)
M_TRUNK = mat_basic("Palm Trunks", "#8A7356", 0.9)
M_FROND = mat_basic("Palm Fronds", "#2F7A3A", 0.8)
M_FROND2 = mat_basic("Palm Fronds Sun", "#4E9A3F", 0.8)
M_LEAF = mat_basic("Hibiscus Leaves", "#2E7A35", 0.6)
M_PETAL = mat_basic("Hibiscus Petals", "#F2778F", 0.6)
M_PETAL2 = mat_basic("Hibiscus Petals Light", "#F7A0B0", 0.6)
M_STAMEN = mat_basic("Hibiscus Stamen", "#E8453A", 0.5)
M_POLLEN = mat_basic("Hibiscus Pollen", "#F6C84A", 0.5)
M_BRONZE = mat_basic("Duke Statue", "#5E4A36", 0.4, metallic=0.6)
M_LEI = mat_basic("Leis", "#F4D36A", 0.6)
M_BOARD = [mat_basic(f"Surfboards {i}", c, 0.4) for i, c in enumerate(("#F6F2E8", "#F2B04A", "#4FB6D8", "#E8657A"))]
M_SKIN = mat_basic("Surfers", "#3A2A24", 0.7)
M_SAIL = mat_basic("Sails", "#FBFAF4", 0.6)
M_HULL = mat_basic("Hulls", "#F2F0EA", 0.5)
M_CANOE = mat_basic("Outrigger Canoe", "#B83A2E", 0.6)
M_UMBRELLA = [mat_basic(f"Umbrellas {i}", c, 0.7) for i, c in enumerate(("#2F9FB0", "#F2C14E", "#E8657A", "#FBFAF4"))]
M_THATCH = mat_basic("Thatch", "#C8A86A", 0.95)
M_CLOUD = mat_basic("Trade Wind Clouds", "#FFFFFF", 1.0, "#FFFFFF", 0.25)
M_CLOUD_SH = mat_basic("Cloud Shade", "#DDE6F2", 1.0, "#DDE6F2", 0.15)
M_BANYAN = mat_basic("Banyan Canopy", "#3E7A3A", 0.9)
M_ROCK = mat_basic("Lava Rock", "#4A4340", 0.9)


def smooth(a, b, x):
    if a == b: return 1.0 if x >= a else 0.0
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def vnoise(x, y, s):
    return math.sin(x * 0.071 + s) * math.cos(y * 0.053 - s * 1.7) + 0.5 * math.sin((x + y) * 0.19 + s * 3.1)


# ---------- the shore: land on the left, the Pacific on the right, Diamond Head at the end of the beach ----------
def shore(y):
    return 30 + 22 * math.sin(y * 0.0065 + 0.6) + 60 * smooth(480, 760, y) - 40 * smooth(900, 1400, y)


DH = (240.0, 860.0)        # Diamond Head
HB = (260.0, 1380.0)       # Hanauma Bay
LOOK = (70.0, -110.0)      # the lookout under the camera, out on Magic Island


def diamond_head(x, y):
    dx, dy = x - DH[0], y - DH[1]
    r = math.hypot(dx * 1.0, dy * 1.25)
    a = math.atan2(dy, dx)
    rim = 160 * (0.86 + 0.18 * math.cos(a + 0.6)) * (1 + 0.05 * math.sin(a * 5))   # Leahi peak on the south-west
    R = 135
    if r < R:
        return 55 + (rim - 55) * smooth(R * 0.55, R, r)            # crater floor up to the rim
    gul = 0.85 + 0.15 * math.sin(a * 34)                            # the gullies down the outer slopes
    return rim * math.exp(-((r - R) / 140) ** 1.6) * gul


def koolau(x, y):     # fluted green ridge behind the city
    A, B = Vector((-1500, -200)), Vector((-300, 1700))
    u = (B - A).normalized(); p = Vector((x, y)) - A
    t = p.dot(u) / (B - A).length
    d = p.x * u.y - p.y * u.x
    if t < -0.15 or t > 1.15: return -99
    H = 640 * (0.6 + 0.4 * math.sin(math.pi * max(0, min(1, t)))) * (1 + 0.1 * math.sin(t * 23))
    w = 380 if d > 0 else 600
    flute = 1 - 0.22 * abs(math.sin(t * 160)) ** 0.6 * smooth(0, 300, d)   # the deep vertical flutes
    return H * math.exp(-(d / w) ** 2) * flute * smooth(-0.15, 0.05, t) * smooth(1.15, 0.95, t)


def land(x, y):
    sd = shore(y) - x            # >0 on land
    if y > 1450: sd = -1
    h = 1.2 * smooth(-4, 10, sd) + 6 * smooth(40, 400, sd)
    h += 70 * math.exp(-((x - HB[0] + 160) ** 2 + (y - HB[1]) ** 2) / 30000)        # Koko Head behind Hanauma
    knoll = 36 * math.exp(-((x - LOOK[0]) ** 2 + (y - LOOK[1]) ** 2) / 5000) - 1.5   # the lookout point
    if sd > -3: return max(h, knoll)
    return knoll if knoll > 0.3 else -99


def ground(x, y):
    h = max(land(x, y), diamond_head(x, y) if math.hypot(x - DH[0], y - DH[1]) < 380 else -99, koolau(x, y))
    return h if h > 0.3 else -6.0


bm = bmesh.new()
NX, NY = 150, 150
rows = []
for j in range(NY + 1):
    y = -260 + 2400 * (j / NY) ** 1.4
    rows.append([bm.verts.new((-1700 + 2300 * i / NX, y, ground(-1700 + 2300 * i / NX, y))) for i in range(NX + 1)])
for j in range(NY):
    for i in range(NX):
        q = (rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i])
        if max(v.co.z for v in q) < -1: continue
        bm.faces.new(q)
bmesh.ops.triangulate(bm, faces=bm.faces[:])
me = bpy.data.meshes.new("Oahu Land")
bm.to_mesh(me); bm.free()
mats = M_GREENS + M_TUFF + [M_LAWN, M_CITY, M_SAND]
for m in mats:
    me.materials.append(m)
random.seed(5)
for p in me.polygons:
    c, n = p.center, p.normal
    sd = shore(c.y) - c.x
    if math.hypot(c.x - DH[0], c.y - DH[1]) < 330 and c.z > 8:
        k = 2 if n.z < 0.6 else (3 if (n.x + n.y) < -0.3 else (0 if random.random() < 0.6 else 1))
        p.material_index = 5 + [0, 1, 2, 3][k] if k < 4 else 9
        continue
    if c.z > 40:
        lit = -0.6 * n.x - 0.3 * n.y + random.uniform(-0.15, 0.15)
        p.material_index = 4 if lit > 0.35 else (2 if lit > 0.1 else (1 if lit > -0.15 else (0 if lit > -0.4 else 3)))
    elif sd < 14:
        p.material_index = 12                                       # beach
    elif c.z > 14:
        p.material_index = 2 if random.random() < 0.6 else 1         # the lookout knoll
    else:
        p.material_index = 11                                       # town
link(bpy.data.objects.new("Oahu Land", me))

# water: turquoise reef along the shore, deep blue beyond
box("Waikiki Water", 900, 600, -0.6, 3400, 4200, 0.5, M_DEEP)
bm = bmesh.new()
bp = bmesh.new()
STEP = 20
for y0 in range(-260, 1460, STEP):
    for y, w, b_ in ((y0, 70, bm), (y0, 26, bp)):
        x0, x1 = shore(y), shore(y + STEP)
        vs = [b_.verts.new(v) for v in ((x0 - 4, y, -0.35 if b_ is bm else -0.3), (x0 + w + 12 * math.sin(y * 0.03), y, -0.35 if b_ is bm else -0.3),
                                        (x1 + w + 12 * math.sin((y + STEP) * 0.03), y + STEP, -0.35 if b_ is bm else -0.3), (x1 - 4, y + STEP, -0.35 if b_ is bm else -0.3))]
        b_.faces.new(vs)
obj_from_bm("Reef Shallows", bm, M_REEF)
obj_from_bm("Reef Shallows Pale", bp, M_REEF2)

# ---------- palms ----------
btk, bfr, bfr2 = bmesh.new(), bmesh.new(), bmesh.new()


def palm(x, y, h=None, lean=None):
    z = ground(x, y) - 0.3
    h = h or random.uniform(11, 17)
    lean = lean if lean is not None else random.uniform(-0.5, 0.5)
    lx, ly = math.cos(lean) * 0.18 * h, math.sin(lean) * 0.18 * h
    segs = 6
    prev = Vector((x, y, z))
    for k in range(1, segs + 1):
        t = k / segs
        cur = Vector((x + lx * t * t, y + ly * t * t, z + h * t))
        mid = (prev + cur) / 2
        d = cur - prev
        bmesh.ops.create_cone(btk, cap_ends=False, segments=5, radius1=0.42 - 0.12 * t, radius2=0.38 - 0.12 * t, depth=d.length,
                              matrix=Matrix.Translation(mid) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4())
        prev = cur
    top = prev
    for f in range(9):
        a = 2 * math.pi * f / 9 + random.uniform(-0.2, 0.2)
        L = random.uniform(5.5, 7.5)
        dirv = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-dirv.y, dirv.x, 0))
        pts = [top + dirv * (L * s) + Vector((0, 0, 1.6 * math.sin(math.pi * s * 0.8) - 2.6 * s * s)) for s in (0, 0.35, 0.7, 1.0)]
        b_ = bfr if f % 2 else bfr2
        for i in range(3):
            w0, w1 = 1.0 - i * 0.28, 1.0 - (i + 1) * 0.28
            vs = [b_.verts.new(p) for p in (pts[i] - side * w0, pts[i] + side * w0, pts[i + 1] + side * max(w1, 0.1), pts[i + 1] - side * max(w1, 0.1))]
            b_.faces.new(vs)


# ---------- Waikiki towers along the beach ----------
bt = [bmesh.new() for _ in M_TOWERS]
brt = bmesh.new()
RH = (None, 230.0)      # Royal Hawaiian (y), x set from the shore
MS = (None, 280.0)      # Moana Surfrider
DUKE = 320.0
random.seed(15)
for gy in range(0, 34):
    for row in range(5):
        y = gy * 16 + random.uniform(-3, 3)
        x = shore(y) - 30 - row * 26 + random.uniform(-4, 4)
        if 200 < y < 300 and row < 2: continue                  # the two historic hotels sit low here
        if y > 470 or y < 30: continue                          # Kapiolani Park, and keep the view from the lookout open
        if random.random() < 0.15: continue
        tall = random.random() < 0.55
        w, d = random.uniform(12, 18), random.uniform(10, 16)
        h = random.uniform(32, 85) if tall else random.uniform(12, 28)
        h *= 1.0 - 0.25 * row / 4 + (0.25 if 320 < y < 460 else 0)
        z = ground(x, y) - 1
        add_box(bt[random.randrange(len(bt))], x, y, z, w, d, h)
        add_box(brt, x, y, z + h, w * 0.6, d * 0.5, 2.5)
for gy in range(-10, 30):                                        # the low city further inland
    for gx in range(6, 22):
        y = gy * 22 + random.uniform(-4, 4); x = shore(y) - gx * 22 + random.uniform(-5, 5)
        if y > 470 or y < 0 or random.random() < 0.3: continue
        if math.hypot(x - LOOK[0], y - LOOK[1]) < 70 or math.hypot(x + 230, y - 60) < 40: continue
        z = ground(x, y)
        if z > 12: continue
        add_box(bt[random.randrange(len(bt))], x, y, z - 1, random.uniform(10, 16), random.uniform(10, 16), random.uniform(8, 30))
for i, m in enumerate(M_TOWERS):
    obj_from_bm(f"Waikiki Towers {i}", bt[i], m)
obj_from_bm("Rooftops", brt, M_ROOFTOP)

# Royal Hawaiian: the pink palace, six storeys with a central tower
rx = shore(RH[1]) - 30
bpk, bpr = bmesh.new(), bmesh.new()
add_box(bpk, rx, RH[1], 0, 22, 44, 16)
for s in (-1, 1):
    add_box(bpk, rx + 4, RH[1] + s * 26, 0, 14, 12, 12)
add_box(bpk, rx, RH[1], 16, 9, 9, 10)
add_cone(bpr, rx, RH[1], 26, 6.4, 0.6, 5, 4)
for s in (-1, 0, 1):
    add_cone(bpr, rx + 9, RH[1] + s * 16, 16, 2.4, 0.4, 3, 4)
obj_from_bm("Royal Hawaiian", bpk, M_PINK)
obj_from_bm("Royal Hawaiian Roofs", bpr, M_PINK_ROOF)
# Moana Surfrider: white colonial front
mx = shore(MS[1]) - 28
bmo = bmesh.new()
add_box(bmo, mx, MS[1], 0, 18, 36, 14)
add_box(bmo, mx + 9.5, MS[1], 0, 1.2, 30, 9)
for k in range(7):
    add_box(bmo, mx + 10.2, MS[1] - 15 + k * 5, 0, 0.6, 0.6, 9)
obj_from_bm("Moana Surfrider", bmo, M_MOANA)
box("Moana Roof", mx, MS[1], 14, 19, 37, 1.2, M_ROOFTOP)

# Kalakaua Avenue between the towers and the inland city
br = bmesh.new()
for y0 in range(-200, 470, 10):
    x0, x1 = shore(y0) - 160, shore(y0 + 10) - 160
    vs = [br.verts.new(v) for v in ((x0 - 4, y0, 1.35), (x0 + 4, y0, 1.35), (x1 + 4, y0 + 10, 1.35), (x1 - 4, y0 + 10, 1.35))]
    br.faces.new(vs)
obj_from_bm("Kalakaua Avenue", br, M_ROAD)

# ---------- the beach: palms, umbrellas, Duke ----------
random.seed(25)
for k in range(70):
    y = random.uniform(-200, 500)
    if 200 < y < 300 and random.random() < 0.5: continue
    palm(shore(y) - random.uniform(6, 16), y)
for k in range(40):
    y = random.uniform(-150, 460); x = shore(y) - random.uniform(2, 9)
    bu = bmesh.new()
    add_box(bu, x, y, 0.8, 0.12, 0.12, 3.2)
    add_cone(bu, x, y, 3.6, 2.4, 0.1, 1.0, 8, 0)
    o = obj_from_bm("Umbrella", bu, M_UMBRELLA[k % 4])
for k in range(10):                                              # thatched huts
    y = random.uniform(-150, 460); x = shore(y) - 12
    bth = bmesh.new()
    add_cone(bth, x, y, 3.0, 3.2, 0.2, 2.6, 6, 0)
    obj_from_bm("Thatch Hut", bth, M_THATCH)
    bpo = bmesh.new(); add_box(bpo, x, y, 0.8, 0.25, 0.25, 2.4); obj_from_bm("Hut Post", bpo, M_TRUNK)
dx = shore(DUKE) - 8
bdk = bmesh.new()
add_box(bdk, dx, DUKE, 0.5, 3, 3, 1.6)
add_cone(bdk, dx, DUKE, 2.1, 0.7, 0.55, 3.0, 8, 0); add_ico(bdk, (dx, DUKE, 5.6), 0.42)
for s in (-1, 1):
    add_box(bdk, dx, DUKE + s * 0.9, 3.6, 0.3, 1.4, 0.3)
obj_from_bm("Duke Kahanamoku Statue", bdk, M_BRONZE)
bsb = bmesh.new(); add_box(bsb, dx - 1.8, DUKE, 1.6, 0.35, 1.6, 6.2); obj_from_bm("Duke Surfboard", bsb, M_BOARD[0])
bl = bmesh.new()
for k in range(5):
    add_ico(bl, (dx + 0.3, DUKE + random.uniform(-0.6, 0.6), 4.6 + k * 0.15), 0.35, 0)
obj_from_bm("Duke Leis", bl, M_LEI)

# ---------- Kapiolani Park: lawn, banyans and palms between Waikiki and Diamond Head ----------
bk = bmesh.new()
for y0 in range(470, 600, 10):
    x0, x1 = shore(y0) - 4, shore(y0 + 10) - 4
    vs = [bk.verts.new(v) for v in ((x0 - 140, y0, 1.45), (x0, y0, 1.45), (x1, y0 + 10, 1.45), (x1 - 140, y0 + 10, 1.45))]
    bk.faces.new(vs)
obj_from_bm("Kapiolani Park", bk, M_LAWN)
bban = bmesh.new()
for k in range(26):
    y = random.uniform(480, 590); x = shore(y) - random.uniform(20, 130)
    if random.random() < 0.5:
        palm(x, y)
    else:
        s = random.uniform(1, 1.6)
        add_box(bban, x, y, 1.0, 0.8 * s, 0.8 * s, 4 * s)
        for q in range(4):
            bmesh.ops.create_icosphere(bban, subdivisions=1, radius=4 * s,
                matrix=Matrix.Translation((x + random.uniform(-4, 4) * s, y + random.uniform(-4, 4) * s, 6 * s)) @ Matrix.Diagonal((1.4, 1.4, 0.55, 1)))
obj_from_bm("Banyans", bban, M_BANYAN)

# ---------- Iolani Palace, inland on the left ----------
IP = (-230.0, 60.0)
ipz = ground(*IP) - 0.5
bip, bit = bmesh.new(), bmesh.new()
add_box(bip, IP[0], IP[1], ipz, 30, 22, 14)
for sx in (-1, 1):
    for sy in (-1, 1):
        add_box(bip, IP[0] + sx * 15, IP[1] + sy * 11, ipz, 6, 6, 20)
        add_cone(bit, IP[0] + sx * 15, IP[1] + sy * 11, ipz + 20, 3.6, 2.4, 2.4, 4)
add_box(bip, IP[0] + 16, IP[1], ipz, 6, 8, 19); add_cone(bit, IP[0] + 16, IP[1], ipz + 19, 4.4, 3, 2.4, 4)
add_box(bit, IP[0], IP[1], ipz + 14, 31, 23, 1.0)
obj_from_bm("Iolani Palace", bip, M_PALACE)
obj_from_bm("Iolani Palace Trim", bit, M_PALACE_TRIM)
box("Palace Lawn", IP[0], IP[1], ipz - 0.2, 80, 70, 0.6, M_LAWN)
for k in range(8):
    a = 2 * math.pi * k / 8
    palm(IP[0] + 36 * math.cos(a), IP[1] + 30 * math.sin(a))

# ---------- Ala Moana Beach Park: palms and a lagoon right below the lookout ----------
AM = (-10.0, -60.0)
for k in range(18):
    y = random.uniform(-200, -10)
    palm(shore(y) - random.uniform(6, 30), y)

# ---------- Hanauma Bay: a horseshoe of reef inside an old crater ----------
bh = bmesh.new()
cx, cy = HB
for k in range(24):
    a0, a1 = math.pi * 0.25 + 1.5 * math.pi * k / 24, math.pi * 0.25 + 1.5 * math.pi * (k + 1) / 24
    for r0, r1, hh in ((34, 60, 26),):
        vs = [bh.verts.new(v) for v in ((cx + r0 * math.cos(a0), cy + r0 * math.sin(a0), 0.5), (cx + r1 * math.cos(a0), cy + r1 * math.sin(a0), hh),
                                        (cx + r1 * math.cos(a1), cy + r1 * math.sin(a1), hh), (cx + r0 * math.cos(a1), cy + r0 * math.sin(a1), 0.5))]
        bh.faces.new(vs)
obj_from_bm("Hanauma Crater", bh, M_TUFF[1])
bm = bmesh.new()
bmesh.ops.create_circle(bm, cap_ends=True, segments=20, radius=34, matrix=Matrix.Translation((cx, cy, -0.25)))
obj_from_bm("Hanauma Reef", bm, M_REEF)

# ---------- in the water: surfers at Canoes, an outrigger, a catamaran, waves ----------
bf = bmesh.new()
random.seed(35)
for k in range(9):                                               # rolling wave lines
    y0 = random.uniform(-100, 520); L = random.uniform(30, 70)
    x = shore(y0) + random.uniform(45, 95)
    for s in range(8):
        y = y0 + L * s / 8
        bmesh.ops.create_cube(bf, size=1.0, matrix=Matrix.Translation((x + 3 * math.sin(s), y + L / 16, 0.1)) @ Matrix.Diagonal((1.6, L / 8, 0.5, 1)))
obj_from_bm("Surf Foam", bf, M_FOAM)
bs, bsk = [bmesh.new() for _ in M_BOARD], bmesh.new()
for k in range(12):
    y = random.uniform(150, 420); x = shore(y) + random.uniform(40, 95)
    rot = Matrix.Rotation(random.uniform(-0.6, 0.6), 4, 'Z')
    bmesh.ops.create_cube(bs[k % 4], size=1.0, matrix=Matrix.Translation((x, y, 0.15)) @ rot @ Matrix.Diagonal((0.7, 2.8, 0.15, 1)))
    standing = k % 3 == 0
    add_cone(bsk, x, y, 0.2, 0.32, 0.25, 1.7 if standing else 0.7, 6, 0)
    add_ico(bsk, (x, y, 2.15 if standing else 1.0), 0.25, 0)
for i, m in enumerate(M_BOARD):
    obj_from_bm(f"Surfboards {i}", bs[i], m)
obj_from_bm("Surfers", bsk, M_SKIN)
bc, bcp = bmesh.new(), bmesh.new()                               # outrigger canoe with paddlers
ox, oy = shore(360) + 70, 360
add_box(bc, ox, oy, 0, 1.4, 14, 0.9)
add_box(bc, ox + 3, oy, 0, 0.5, 9, 0.4)
for s in (-2, 2):
    add_box(bc, ox + 1.5, oy + s, 0.7, 3.2, 0.25, 0.2)
for k in range(6):
    add_cone(bcp, ox, oy - 5 + k * 2, 0.8, 0.3, 0.22, 1.1, 6, 0); add_ico(bcp, (ox, oy - 5 + k * 2, 2.1), 0.22, 0)
obj_from_bm("Outrigger Canoe", bc, M_CANOE)
obj_from_bm("Paddlers", bcp, M_SKIN)
bcat, bsl = bmesh.new(), bmesh.new()                             # catamaran
cx, cy = shore(300) + 160, 300
for s in (-1.8, 1.8):
    add_box(bcat, cx + s, cy, 0, 1.1, 12, 1.0)
add_box(bcat, cx, cy, 1.0, 4.6, 7, 0.3); add_box(bcat, cx, cy + 1, 1.3, 0.25, 0.25, 15)
vs = [bsl.verts.new(v) for v in ((cx, cy + 1.2, 2.5), (cx, cy + 1.2, 16), (cx, cy - 5.5, 2.5))]; bsl.faces.new(vs)
vs = [bsl.verts.new(v) for v in ((cx, cy + 1.6, 2.5), (cx, cy + 1.6, 14), (cx, cy + 6.5, 2.5))]; bsl.faces.new(vs)
obj_from_bm("Catamaran", bcat, M_HULL)
obj_from_bm("Catamaran Sails", bsl, M_SAIL)

# ---------- the lookout: a hibiscus bush right in front of the camera ----------
bl, bp1, bp2, bst, bpo = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
HX, HY = LOOK[0] - 4, LOOK[1] + 30
hz = ground(HX, HY)
random.seed(45)
for k in range(16):                                              # the bush itself
    bmesh.ops.create_icosphere(bl, subdivisions=1, radius=random.uniform(2.4, 3.6),
        matrix=Matrix.Translation((HX + random.uniform(-11, 11), HY + random.uniform(-3, 5), hz + random.uniform(0.5, 4))))
for k in range(110):                                             # leaves
    p = Vector((HX + random.uniform(-12, 12), HY + random.uniform(-5, 6), hz + random.uniform(1, 7)))
    a = random.uniform(0, 2 * math.pi); tilt = random.uniform(-0.5, 0.5)
    d = Vector((math.cos(a), math.sin(a), tilt)).normalized(); side = Vector((-d.y, d.x, 0)).normalized()
    L = random.uniform(1.4, 2.2)
    vs = [bl.verts.new(v) for v in (p, p + d * L * 0.5 + side * L * 0.32, p + d * L, p + d * L * 0.5 - side * L * 0.32)]
    bl.faces.new(vs)


def flower(c, normal, R, b_):
    n = Vector(normal).normalized()
    t1 = n.cross(Vector((0, 0, 1)) if abs(n.z) < 0.9 else Vector((1, 0, 0))).normalized(); t2 = n.cross(t1)
    for k in range(5):
        a = 2 * math.pi * k / 5
        d = t1 * math.cos(a) + t2 * math.sin(a)
        s = t1 * math.cos(a + math.pi / 2) + t2 * math.sin(a + math.pi / 2)
        tip = c + d * R + n * R * 0.25
        vs = [b_.verts.new(v) for v in (c + n * 0.1, c + d * R * 0.5 + s * R * 0.42 + n * R * 0.05, tip + s * R * 0.2, tip - s * R * 0.2,
                                         c + d * R * 0.5 - s * R * 0.42 + n * R * 0.05)]
        b_.faces.new(vs)
    e = c + n * R * 0.9
    bmesh.ops.create_cone(bst, cap_ends=True, segments=5, radius1=0.08 * R, radius2=0.05 * R, depth=R * 0.9,
                          matrix=Matrix.Translation((c + e) / 2) @ n.to_track_quat('Z', 'Y').to_matrix().to_4x4())
    add_ico(bpo, e, 0.12 * R, 0)


for k, (dx_, dy_, dz_, R, nrm) in enumerate(((-6, -4, 5.5, 3.2, (0.3, -1, 0.5)), (5, -2, 6.5, 2.4, (-0.2, -1, 0.7)),
                                             (11, 2, 4.0, 2.0, (-0.5, -1, 0.3)), (-12, 3, 6.0, 1.8, (0.6, -1, 0.6)), (1, 5, 7.5, 1.6, (0, -1, 1.0)))):
    flower(Vector((HX + dx_, HY + dy_, hz + dz_)), nrm, R, bp1 if k % 2 == 0 else bp2)
obj_from_bm("Hibiscus Leaves", bl, M_LEAF)
obj_from_bm("Hibiscus Flowers", bp1, M_PETAL)
obj_from_bm("Hibiscus Flowers Light", bp2, M_PETAL2)
obj_from_bm("Hibiscus Stamens", bst, M_STAMEN)
obj_from_bm("Hibiscus Pollen", bpo, M_POLLEN)

for i, (b_, m_) in enumerate(((btk, M_TRUNK), (bfr, M_FROND), (bfr2, M_FROND2))):
    obj_from_bm(["Palm Trunks", "Palm Fronds", "Palm Fronds Sun"][i], b_, m_)

# ---------- trade wind clouds sitting on the Koolau ----------
random.seed(55)
bcl, bcs = bmesh.new(), bmesh.new()
for i in range(26):
    t = random.uniform(0, 1)
    P = Vector((-1500, -200)) + (Vector((-300, 1700)) - Vector((-1500, -200))) * t
    cx, cy, cz = P.x + random.uniform(-150, 250), P.y + random.uniform(-150, 150), random.uniform(560, 820)
    if random.random() < 0.35:
        cx, cy, cz = random.uniform(-200, 1600), random.uniform(1500, 2600), random.uniform(380, 700)
    for k in range(random.randint(4, 7)):
        r = random.uniform(30, 60)
        M = Matrix.Translation((cx + random.uniform(-70, 70), cy + random.uniform(-40, 40), cz + random.uniform(-10, 25))) @ Matrix.Diagonal((1.5, 1.3, 0.75, 1))
        bmesh.ops.create_icosphere(bcl if k % 3 else bcs, subdivisions=1, radius=r, matrix=M)
obj_from_bm("Trade Wind Clouds", bcl, M_CLOUD)
obj_from_bm("Cloud Shade", bcs, M_CLOUD_SH)
print("Honolulu scene built")

# ---------- sky ----------
world = bpy.data.worlds.new("Honolulu Sky")
scene.world = world
try:
    world.use_nodes = True
except Exception:
    pass
wn = world.node_tree.nodes; wl = world.node_tree.links
for nd in list(wn):
    wn.remove(nd)
bg = wn.new("ShaderNodeBackground"); bg.inputs["Color"].default_value = lin("#5FB0EA"); bg.inputs["Strength"].default_value = 1.0
out = wn.new("ShaderNodeOutputWorld"); wl.new(bg.outputs[0], out.inputs[0])


def sun(name, direction, color, strength, angle=2):
    ld = bpy.data.lights.new(name, "SUN"); ld.energy = strength; ld.color = lin(color)[:3]
    ld.angle = math.radians(angle)
    o = link(bpy.data.objects.new(name, ld))
    o.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
    return o


sun("Afternoon Sun", (0.5, 0.4, -0.75), "#FFF1D6", 4.0, 2)
sun("Sky Fill", (-0.4, -0.6, -0.7), "#A8D0F2", 0.8, 30)

# ---------- camera ----------
cd = bpy.data.cameras.new("Honolulu Camera")
cd.lens = 26; cd.clip_end = 8000; cd.sensor_fit = "HORIZONTAL"
cam = link(bpy.data.objects.new("Honolulu Camera", cd))
target = link(bpy.data.objects.new("Honolulu Camera Target", None))
tcon = cam.constraints.new("TRACK_TO")
tcon.target = target; tcon.track_axis = "TRACK_NEGATIVE_Z"; tcon.up_axis = "UP_Y"
cam.location = (LOOK[0] + 4, LOOK[1] - 8, 45.0); cam.keyframe_insert("location", frame=1)
cam.location = (LOOK[0] + 2, LOOK[1] - 4, 47.0); cam.keyframe_insert("location", frame=240)
target.location = (40.0, 640.0, 30.0); target.keyframe_insert("location", frame=1)
target.location = (42.0, 640.0, 32.0); target.keyframe_insert("location", frame=240)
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
