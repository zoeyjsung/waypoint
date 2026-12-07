# Low poly Reykjavik on an aurora night: Hallgrimskirkja, Harpa, the bay and Esja (companion to the other city scenes)
# Builds into its own scene, "Reykjavik Aurora", so other scenes in the file are untouched.
import bpy, bmesh, math, random
from mathutils import Matrix, Vector

random.seed(354)

# ---------- fresh scene ----------
old = bpy.data.scenes.get("Reykjavik Aurora")
if old:
    for o in list(old.collection.all_objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(old.collection.children_recursive):
        bpy.data.collections.remove(c)
    bpy.data.scenes.remove(old)
scene = bpy.data.scenes.new("Reykjavik Aurora")
try:
    bpy.context.window.scene = scene
except Exception:
    pass

col = bpy.data.collections.new("Reykjavik")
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



# ---------- palette: aurora night over snow (from the Iceland posters and the ski poster's lavender shadows) ----------
SKY = ["#6C7FC8", "#3B4C93", "#23306A", "#151D46", "#0C1230"]
M_SNOW = [mat_basic(f"Snow {i}", c, 0.9) for i, c in enumerate(("#F2F3FC", "#C9CBF2", "#9496DE", "#6A6CC6"))]
M_ROCK = mat_basic("Esja Rock", "#1C2133", 0.95)
M_FOREST = mat_basic("Birch Scrub", "#1F2B2C", 0.95)
M_CITY_SNOW = [mat_basic(f"City Snow {i}", c, 0.9) for i, c in enumerate(("#E4E6F6", "#C3C5EC"))]
M_BAY = mat_basic("Faxafloi Bay", "#1B2650", 0.05)
M_ICE = mat_basic("Tjornin Ice", "#BFE6EA", 0.3, "#9FE9E0", 0.25)
M_CHURCH = mat_basic("Hallgrimskirkja Concrete", "#E7E6F4", 0.8, "#D9DEFF", 0.35)
M_CHURCH_ROOF = mat_basic("Hallgrimskirkja Roof", "#B8BCE0", 0.6)
M_CLOCK = mat_basic("Church Clocks", "#FFE7A8", 0.4, "#FFE7A8", 3.0)
M_BRONZE = mat_basic("Leif Statue", "#2E3450", 0.5, metallic=0.4)
M_GLASS = mat_basic("Harpa Glass", "#1A2346", 0.15, metallic=0.4)
M_HARPA = [mat_basic(f"Harpa Panes {i}", c, 0.3, c, s) for i, (c, s) in enumerate((("#7FF5E6", 3.0), ("#8A7CFF", 2.6), ("#E07CFF", 2.2), ("#5AB8FF", 2.6)))]
M_STEEL = mat_basic("Sun Voyager Steel", "#D8E0F4", 0.25, "#B9C6FF", 0.6, metallic=0.9)
M_GRANITE = mat_basic("Granite", "#596080", 0.8)
M_DOME = mat_basic("Perlan Dome", "#7FD8E8", 0.15, "#8CF0E8", 1.4, metallic=0.5)
M_TANK = mat_basic("Perlan Tanks", "#8A8FB4", 0.6)
M_LIGHTHOUSE = mat_basic("Grotta Lighthouse", "#F4F4FA", 0.7, "#E8ECFF", 0.3)
M_LAMP = mat_basic("Lighthouse Lamp", "#FFE9A8", 0.3, "#FFE9A8", 6.0)
M_RED = mat_basic("Lighthouse Red", "#D9485A", 0.6)
M_LAGOON = mat_basic("Sky Lagoon Water", "#4FE3D6", 0.1, "#4FE3D6", 2.2)
M_TURF = mat_basic("Turf Walls", "#2C3A32", 0.95)
M_STEAM = mat_basic("Lagoon Steam Aurora", "#000000", 1.0, "#CFE9FF", 0.5)
M_PINE = mat_basic("Pines", "#1E2B2A", 0.95)
M_BOAT = [mat_basic(f"Boat {i}", c, 0.6) for i, c in enumerate(("#D9485A", "#F2F2F8", "#2F5FC8"))]
M_STAR = mat_basic("Stars", "#FFFFFF", 1.0, "#F4F8FF", 4.0)
M_MOON = mat_basic("Moon", "#FFF1C8", 1.0, "#FFF1C8", 3.0)
WALLS = ["#D9485A", "#2F6FD0", "#F2C94C", "#3FA37A", "#F4F1EA", "#8E5BD0", "#E8834A", "#5FC8D8"]
M_HOUSES = [mat_building(f"Tin House {i}", c, 0.3, 4.0) for i, c in enumerate(WALLS)]
M_ROOFS = [mat_basic(f"Tin Roof {i}", c, 0.5, metallic=0.3) for i, c in enumerate(("#B83A48", "#2A2E3E", "#2E7D5A", "#2F5FC8"))]
RAINBOW = ["#E8475B", "#F28A3C", "#F6D54A", "#4CC47A", "#3F8FE0", "#8A5BD0"]
M_RAINBOW = [mat_basic(f"Rainbow Street {i}", c, 0.7, c, 0.5) for i, c in enumerate(RAINBOW)]
AUR = [("#58FF8C", 0.38), ("#2EE8A0", 0.27), ("#22D6B0", 0.21), ("#2F8FE0", 0.15), ("#8A4FE0", 0.13)]
M_AURORA = [[mat_basic(f"Aurora {r}{k}", "#000000", 1.0, c, s * (1.0 if k == 0 else 0.35)) for k in range(2)] for r, (c, s) in enumerate(AUR)]
M_AURORA_PINK = mat_basic("Aurora Fringe", "#000000", 1.0, "#FF4FB8", 0.28)


def smooth(a, b, x):
    if a == b: return 1.0 if x >= a else 0.0
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def vnoise(x, y, s):
    return math.sin(x * 0.071 + s) * math.cos(y * 0.053 - s * 1.7) + 0.5 * math.sin((x + y) * 0.19 + s * 3.1)


# ---------- the land: city on the right, bay on the left, Esja across the water, ranges at the back ----------
def shore_x(y):
    return -60 + 0.15 * y


CH = (90.0, 200.0)       # Hallgrimskirkja
PE = (240.0, 120.0)      # Perlan
GR = (-175.0, 40.0)      # Grotta lighthouse
EA, EB = Vector((-1500, 520)), Vector((-120, 1500))   # Esja ridge line
FA, FB = Vector((300, 1500)), Vector((1300, 1000))    # the ranges behind the city


def ridge(x, y, A, B, H, w_near, w_far, seed):
    AB = B - A; L = AB.length; u = AB / L
    p = Vector((x, y)) - A
    t = p.dot(u) / L
    if t < -0.1 or t > 1.1: return -99
    d = p.x * u.y - p.y * u.x                       # >0 on the near (city) side
    w = w_near if d > 0 else w_far
    tc = max(0.0, min(1.0, t))
    hh = H * (0.5 + 0.5 * math.sin(math.pi * tc)) * (1 + 0.22 * math.sin(tc * 17 + seed) + 0.12 * math.sin(tc * 41 + seed * 2))
    edge = smooth(-0.1, 0.05, t) * smooth(1.1, 0.95, t)
    return hh * math.exp(-(d / w) ** 2) * edge * (1 + 0.06 * vnoise(x, y, seed)) - 4


def city(x, y):
    sd = x - shore_x(y)
    if sd < -2: return -99
    h = 2.5 * smooth(-2, 8, sd) + 16 * smooth(30, 240, sd) * smooth(1100, 500, y)
    h += 15 * math.exp(-((x - CH[0]) ** 2 + (y - CH[1]) ** 2) / 7000)
    h += 24 * math.exp(-((x - PE[0]) ** 2 + (y - PE[1]) ** 2) / 4500)
    return h + 0.6 * vnoise(x, y, 1.0)


def spit(x, y):     # the low point out to Grotta
    a, b = Vector((-30, 30)), Vector(GR)
    p = Vector((x, y)); t = max(0, min(1, (p - a).dot(b - a) / (b - a).length_squared))
    d = (p - (a + (b - a) * t)).length
    return 3.2 * math.exp(-(d / 16) ** 2) - 0.6


def ground(x, y):
    h = max(city(x, y), spit(x, y), ridge(x, y, EA, EB, 290, 240, 380, 1.0), ridge(x, y, FA, FB, 150, 260, 300, 4.0))
    return h if h > 0.4 else -6.0


bm = bmesh.new()
NX, NY = 150, 140
rows = []
for j in range(NY + 1):
    y = -220 + 2100 * (j / NY) ** 1.45
    rows.append([bm.verts.new((-1700 + 3000 * i / NX, y, ground(-1700 + 3000 * i / NX, y))) for i in range(NX + 1)])
for j in range(NY):
    for i in range(NX):
        q = (rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i])
        if max(v.co.z for v in q) < -1: continue                     # under the bay
        bm.faces.new(q)
bmesh.ops.triangulate(bm, faces=bm.faces[:])
me = bpy.data.meshes.new("Reykjavik Land")
bm.to_mesh(me); bm.free()
mats = M_SNOW + [M_ROCK, M_FOREST] + M_CITY_SNOW
for m in mats:
    me.materials.append(m)
random.seed(7)
for p in me.polygons:
    c, n = p.center, p.normal
    if c.z < 30 and city(c.x, c.y) > 0:                              # town and shore snow
        p.material_index = 6 if n.x > 0.12 else 7
        continue
    if n.z < 0.42 or (vnoise(c.x * 1.3, c.y * 1.3, 5) > 0.9 and n.z < 0.7):
        p.material_index = 4                                         # dark rock bands, like the poster
    elif c.z < 70 and vnoise(c.x * 2, c.y * 2, 9) > 0.35:
        p.material_index = 5                                         # scrub at the foot of Esja
    else:
        lit = 0.6 * n.x - 0.4 * n.y + random.uniform(-0.12, 0.12)    # moonlight from behind the camera
        p.material_index = 0 if lit > -0.15 else (1 if lit > -0.42 else (2 if lit > -0.65 else 3))
link(bpy.data.objects.new("Reykjavik Land", me))
box("Faxafloi Bay", -200, 900, -0.6, 4200, 2600, 0.5, M_BAY)


# ---------- tin-clad houses with snowy gable roofs ----------
bh = [bmesh.new() for _ in M_HOUSES]
br_ = [bmesh.new() for _ in M_ROOFS]
bsn = bmesh.new()


def gable(bm_, cx, cy, z, w, d, rise, rot, over=0.6, lift=0.0):
    R = Matrix.Translation((cx, cy, 0)) @ Matrix.Rotation(rot, 4, 'Z')
    W, D = w / 2 + over, d / 2 + over
    v = [bm_.verts.new(R @ Vector(p)) for p in ((-W, -D, z + lift), (W, -D, z + lift), (W, D, z + lift), (-W, D, z + lift),
                                                (-W, 0, z + rise + lift), (W, 0, z + rise + lift))]
    for f in ((0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5), (3, 2, 1, 0)):
        bm_.faces.new([v[i] for i in f])


def house(x, y, w, d, h, rot):
    z = ground(x, y) - 1.0
    k = random.randrange(len(M_HOUSES))
    bmesh.ops.create_cube(bh[k], size=1.0, matrix=Matrix.Translation((x, y, z + (h + 1) / 2)) @ Matrix.Rotation(rot, 4, 'Z')
                          @ Matrix.Diagonal((w, d, h + 1, 1)))
    rise = d * 0.42
    gable(br_[random.randrange(len(M_ROOFS))], x, y, z + h + 1, w, d, rise, rot)
    gable(bsn, x, y, z + h + 1, w * 0.97, d * 0.9, rise, rot, over=0.45, lift=0.28)    # the snow cap


RS = Vector(CH); RN = Vector((0.47, -0.88)).normalized()        # Rainbow Street runs from the church door down to the water
RA, RB = RS + RN * 26, RS + RN * 125


def near_seg(p, a, b):
    t = max(0, min(1, (p - a).dot(b - a) / (b - a).length_squared))
    return (p - (a + (b - a) * t)).length


TJ = (20.0, 100.0)
HP = (-40.0, 280.0)      # Harpa
SV = (-30.0, 140.0)      # Sun Voyager
SL = (32.0, 600.0)       # Sky Lagoon
random.seed(17)
n_h = 0
for gy in range(-14, 60):
    for gx in range(-10, 40):
        x = gx * 12.5 + random.uniform(-2.5, 2.5)
        y = gy * 12.5 + random.uniform(-2.5, 2.5)
        p = Vector((x, y))
        sd = x - shore_x(y)
        if sd < 14 or city(x, y) < 1: continue
        r = math.hypot((x - 110) * 1.1, (y - 220) * 0.8) * (1 + 0.3 * vnoise(x * 0.6, y * 0.6, 2.0))
        if random.random() < smooth(170, 430, r): continue          # the town thins out into snowfields
        if (p - Vector(CH)).length < 48 or near_seg(p, RA, RB) < 8: continue
        if ((x - TJ[0]) / 34) ** 2 + ((y - TJ[1]) / 24) ** 2 < 1: continue
        if (p - Vector(PE)).length < 60 or (p - Vector(HP)).length < 60 or (p - Vector(SV)).length < 18: continue
        if (p - Vector(SL)).length < 40: continue
        if random.random() < 0.12: continue
        rot = -0.45 + random.choice((0, 0, math.pi / 2)) + random.uniform(-0.06, 0.06)
        house(x, y, random.uniform(6.5, 9.5), random.uniform(5.5, 7.5), random.uniform(4.5, 8.5), rot)
        n_h += 1
for i, m in enumerate(M_HOUSES):
    obj_from_bm(f"Tin Houses {i}", bh[i], m)
for i, m in enumerate(M_ROOFS):
    obj_from_bm(f"Tin Roofs {i}", br_[i], m)
obj_from_bm("Roof Snow", bsn, M_SNOW[0])

# ---------- Rainbow Street (Skolavordustigur) ----------
bsr = [bmesh.new() for _ in RAINBOW]
side = Vector((-RN.y, RN.x))
segs = 24
for s in range(segs):
    a, b = RA + (RB - RA) * (s / segs), RA + (RB - RA) * ((s + 1) / segs)
    for k in range(6):
        off = (k - 2.5) * 1.15
        pa, pb = a + side * off, b + side * off
        za, zb = ground(pa.x, pa.y) + 0.12, ground(pb.x, pb.y) + 0.12
        hw = side * 0.575
        vs = [bsr[k].verts.new((q.x, q.y, zz)) for q, zz in ((pa - hw, za), (pa + hw, za), (pb + hw, zb), (pb - hw, zb))]
        bsr[k].faces.new(vs)
for k, m in enumerate(M_RAINBOW):
    obj_from_bm(f"Rainbow Street {k}", bsr[k], m)

# ---------- Hallgrimskirkja: stepped basalt-column facade, 74.5 m tower, long nave behind ----------
bc, br2, bcl = bmesh.new(), bmesh.new(), bmesh.new()
cz = ground(*CH) - 1.0
TH = 74.5


def column(bm_, x, y, z0, w, d, h):
    add_box(bm_, x, y, z0, w, d, h)


column(bc, 0, 0, 0, 9.5, 9, 56)                                         # tower shaft
for k in range(4):                                                   # tower ribs
    column(bc, (k - 1.5) * 2.4, -4.7, 0, 1.4, 1.0, 56 - abs(k - 1.5) * 1.5)
column(bc, 0, 0, 56, 7.5, 7.5, 6)                                       # belfry
add_cone(bc, 0, 0, 62, 5.2, 0.4, TH - 62 - 1.5, 4, math.pi / 4)      # spire
add_box(bc, 0, 0, TH - 1.6, 0.35, 0.35, 2.2)                         # cross
for side_ in (-1, 1):                                                # the wings step down like basalt columns
    for k in range(9):
        x = side_ * (5.6 + k * 2.3)
        h = 50 * (1 - (k + 1) / 10.5) ** 1.35 + 3
        column(bc, x, -1.0 + k * 0.25, 0, 2.3, 5 + k * 0.3, h)
        add_cone(bc, x, -1.0 + k * 0.25, h, 1.15, 0.6, 1.6, 4, math.pi / 4)
column(bc, 0, 26, 0, 17, 40, 17)                                        # nave
gable(br2, 0, 26, 17, 40, 17, 6.0, math.pi / 2, over=0.4)
add_cone(bc, 0, 48, 0, 9, 9, 15, 10, 0)                              # apse
for s in (-1, 1):
    add_box(bcl, s * 4.85, 0, 48.6, 0.25, 2.8, 2.8)
add_box(bcl, 0, -4.6, 48.6, 2.8, 0.25, 2.8)
bst = bmesh.new()                                                    # Leif Eriksson in front
add_box(bst, 0, -30, 0, 4, 4, 6); add_cone(bst, 0, -30, 6, 0.9, 0.6, 3.2, 6, 0); add_ico(bst, (0, -30, 9.7), 0.5)
CROT = math.atan2(RN.x, -RN.y)
for b_, m_, nm in ((bc, M_CHURCH, "Hallgrimskirkja"), (br2, M_CHURCH_ROOF, "Hallgrimskirkja Roof"), (bcl, M_CLOCK, "Hallgrimskirkja Clocks"),
                   (bst, M_BRONZE, "Leif Eriksson Statue")):
    o = obj_from_bm(nm, b_, m_); o.location = (CH[0], CH[1], cz); o.rotation_euler.z = CROT

# ---------- Harpa: a faceted glass hall on the harbour, its panes glowing at night ----------
hz = 1.5
box("Harpa Quay", HP[0] + 6, HP[1], -1.0, 80, 66, hz + 1.0, M_GRANITE, rot=-0.15)
pts = [(-34, -24, 0), (34, -24, 0), (34, 24, 0), (-34, 24, 0), (-30, -20, 26), (30, -20, 36), (30, 20, 42), (-30, 20, 30), (8, -22, 40)]
bgl = bmesh.new()
vs = [bgl.verts.new(p) for p in pts]
bmesh.ops.convex_hull(bgl, input=vs)
bp = [bmesh.new() for _ in M_HARPA]
random.seed(27)
bgl.faces.ensure_lookup_table()
for f in list(bgl.faces):
    n = f.normal
    if abs(n.z) > 0.92: continue
    cs = [v.co.copy() for v in f.verts]
    c0 = sum(cs, Vector()) / len(cs)
    tx = Vector((-n.y, n.x, 0)).normalized(); ty = n.cross(tx).normalized()
    us = [(v - c0).dot(tx) for v in cs]; ws = [(v - c0).dot(ty) for v in cs]
    for u in range(int(min(us)), int(max(us)), 3):
        for w in range(int(min(ws)), int(max(ws)), 3):
            pt = c0 + tx * (u + 1.5) + ty * (w + 1.5)
            inside = all((f.verts[(i + 1) % len(cs)].co - f.verts[i].co).cross(pt - f.verts[i].co).dot(n) > 0.6 for i in range(len(cs)))
            if not inside or random.random() > 0.42: continue
            b_ = bp[random.randrange(len(bp))]
            q = [b_.verts.new(pt + n * 0.15 + tx * a + ty * b) for a, b in ((-1.2, -1.2), (1.2, -1.2), (1.2, 1.2), (-1.2, 1.2))]
            b_.faces.new(q)
for b_, m_, nm in [(bgl, M_GLASS, "Harpa")] + [(bp[i], M_HARPA[i], f"Harpa Panes {i}") for i in range(len(bp))]:
    o = obj_from_bm(nm, b_, m_); o.location = (HP[0], HP[1], hz); o.rotation_euler.z = -0.15

# ---------- Sun Voyager (Solfar): a steel boat skeleton on the shore ----------
sz = ground(*SV) - 0.6
box("Sun Voyager Plinth", SV[0], SV[1], sz, 14, 7, 1.2, M_GRANITE, rot=0.5)
bsv = bmesh.new()
L = 9.0
for k in range(13):                                                  # keel
    t0, t1 = k / 13, (k + 1) / 13
    x0, x1 = -L + 2 * L * t0, -L + 2 * L * t1
    z0, z1 = 1.6 + 2.6 * (2 * t0 - 1) ** 4, 1.6 + 2.6 * (2 * t1 - 1) ** 4
    add_box(bsv, (x0 + x1) / 2, 0, (z0 + z1) / 2 - 0.15, x1 - x0 + 0.1, 0.35, 0.35)
for k in range(7):                                                   # ribs and spikes
    t = (k + 1) / 8; x = -L + 2 * L * t; zk = 1.6 + 2.6 * (2 * t - 1) ** 4
    for s in (-1, 1):
        add_box(bsv, x, s * 1.4, zk, 0.22, 0.22, 2.6 + 1.4 * abs(2 * t - 1))
        add_box(bsv, x, s * 0.7, zk + 0.1, 0.2, 1.4, 0.2)
add_box(bsv, -L - 0.6, 0, 2.6, 0.25, 0.25, 4.5); add_box(bsv, L + 0.6, 0, 2.6, 0.25, 0.25, 4.5)
o = obj_from_bm("Sun Voyager", bsv, M_STEEL); o.location = (SV[0], SV[1], sz + 1.2); o.rotation_euler.z = 0.5

# ---------- Tjornin, frozen ----------
bm = bmesh.new()
tz = ground(*TJ) + 0.25
ring = [bm.verts.new((TJ[0] + 32 * math.cos(a) * (1 + 0.1 * math.sin(3 * a)), TJ[1] + 22 * math.sin(a), tz)) for a in [2 * math.pi * k / 28 for k in range(28)]]
bm.faces.new(ring)
obj_from_bm("Tjornin", bm, M_ICE)
bsw = bmesh.new()
for k in range(5):
    x, y = TJ[0] + random.uniform(-18, 18), TJ[1] + random.uniform(-10, 10)
    add_ico(bsw, (x, y, tz + 0.5), 0.55, 1); add_box(bsw, x + 0.5, y, tz + 0.5, 0.2, 0.2, 1.2)
obj_from_bm("Swans", bsw, M_SNOW[0])

# ---------- Perlan on Oskjuhlid: six hot-water tanks under a glass dome ----------
pz = ground(*PE) - 1
btk, bdm = bmesh.new(), bmesh.new()
for k in range(6):
    a = 2 * math.pi * k / 6
    add_cone(btk, PE[0] + 15 * math.cos(a), PE[1] + 15 * math.sin(a), pz, 8, 8, 16, 16, 0)
add_cone(btk, PE[0], PE[1], pz, 13, 13, 16, 16, 0)
bmesh.ops.create_uvsphere(bdm, u_segments=20, v_segments=10, radius=19, matrix=Matrix.Translation((PE[0], PE[1], pz + 16)))
bmesh.ops.delete(bdm, geom=[v for v in bdm.verts if v.co.z < pz + 15.9], context='VERTS')
obj_from_bm("Perlan Tanks", btk, M_TANK)
obj_from_bm("Perlan Dome", bdm, M_DOME)

# ---------- Grotta lighthouse at the end of the point ----------
gz = max(ground(*GR), 1.5) - 0.5
blh, blm, bld = bmesh.new(), bmesh.new(), bmesh.new()
add_cone(blh, GR[0], GR[1], gz, 2.6, 2.0, 20, 12, 0)
add_box(blh, GR[0] + 6, GR[1] - 2, gz, 7, 5, 4); gable(bld, GR[0] + 6, GR[1] - 2, gz + 4, 7, 5, 2.2, 0, over=0.4)
add_cone(blm, GR[0], GR[1], gz + 20, 1.6, 1.6, 2.4, 10, 0)
add_cone(bld, GR[0], GR[1], gz + 22.4, 2.0, 0.3, 2.2, 10, 0)
obj_from_bm("Grotta Lighthouse", blh, M_LIGHTHOUSE)
obj_from_bm("Grotta Lamp", blm, M_LAMP)
obj_from_bm("Grotta Roofs", bld, M_RED)

# ---------- Sky Lagoon: an infinity pool on the shore, steam rising ----------
lz = max(ground(*SL), 2.0)
bt, bw = bmesh.new(), bmesh.new()
add_box(bt, SL[0] + 26, SL[1], lz - 1, 24, 18, 6); gable(bt, SL[0] + 26, SL[1], lz + 5, 24, 18, 1.5, 0, over=0.3)
for s in (-1, 1):
    add_box(bt, SL[0] + 2, SL[1] + s * 17, lz - 1, 36, 3, 4)
box("Sky Lagoon Pool", SL[0], SL[1], lz - 0.6, 40, 32, 0.8, M_LAGOON)
obj_from_bm("Sky Lagoon Turf", bt, M_TURF)
bst = bmesh.new()
for k in range(14):
    bmesh.ops.create_icosphere(bst, subdivisions=1, radius=random.uniform(4, 8),
        matrix=Matrix.Translation((SL[0] + random.uniform(-16, 16), SL[1] + random.uniform(-12, 12), lz + random.uniform(3, 14)))
               @ Matrix.Diagonal((1.6, 1.6, 0.8, 1)))
obj_from_bm("Sky Lagoon Steam", bst, M_STEAM)

# ---------- Old Harbour boats ----------
for k, (x, y, r) in enumerate(((-70, 350, 0.3), (-84, 372, 0.4), (-60, 392, 0.2))):
    bb = bmesh.new()
    add_box(bb, 0, 0, 0, 16, 5, 2.2); add_box(bb, -2, 0, 2.2, 6, 3.6, 3)
    o = obj_from_bm(f"Whale Boat {k}", bb, M_BOAT[k % 3]); o.location = (x, y, -0.3); o.rotation_euler.z = r
box("Old Harbour Pier", -55, 370, -1.0, 8, 60, 2.6, M_GRANITE, rot=0.1)

# ---------- pines on Oskjuhlid and the hills ----------
bpn = bmesh.new()
random.seed(37)
for _ in range(240):
    a = random.uniform(0, 2 * math.pi); r = random.uniform(26, 85)
    x, y = PE[0] + math.cos(a) * r, PE[1] + math.sin(a) * r
    z = ground(x, y)
    if z < 2: continue
    add_cone(bpn, x, y, z - 0.5, random.uniform(1.8, 2.8), 0.15, random.uniform(6, 10), 5, random.uniform(0, 1))
for _ in range(500):
    t = random.uniform(0.05, 0.95); P = EA + (EB - EA) * t
    perp = Vector(((EB - EA).y, -(EB - EA).x)).normalized()
    Q = P + perp * random.uniform(120, 300)
    z = ground(Q.x, Q.y)
    if 1 < z < 60:
        add_cone(bpn, Q.x, Q.y, z - 1, random.uniform(3, 5), 0.2, random.uniform(9, 15), 5, 0)
obj_from_bm("Pines", bpn, M_PINE)

# ---------- the aurora: curtains of light over Esja and the bay ----------
random.seed(47)


AURB = [[bmesh.new() for _ in range(2)] for _ in AUR]
AURF = bmesh.new()


def curtain(cx, cy, length, amp, freq, ph, z0, height, lean, segs=90, fringe=False):
    bms, bf = AURB, AURF
    rows_ = len(AUR)
    def P(s, r):
        x = cx + s
        y = cy + amp * math.sin(s * freq + ph) + amp * 0.35 * math.sin(s * freq * 2.7 + ph * 1.3)
        zf = r / rows_
        return Vector((x + lean * 0.3 * zf, y + lean * zf, z0 + height * (zf ** 0.85) + 40 * math.sin(s * 0.004 + ph)))
    streak = [random.random() for _ in range(segs)]
    for i in range(segs):
        s0, s1 = -length / 2 + length * i / segs, -length / 2 + length * (i + 1) / segs
        fade = smooth(0, 0.12, i / segs) * smooth(1, 0.88, i / segs)
        if fade < 0.2 and random.random() > fade * 4: continue
        for r in range(rows_):
            k = 0 if streak[i] > 0.45 else 1
            b_ = bms[r][k]
            q = [b_.verts.new(p) for p in (P(s0, r), P(s1, r), P(s1, r + 1), P(s0, r + 1))]
            b_.faces.new(q)
        if fringe and streak[i] > 0.4:
            q = [bf.verts.new(p) for p in (P(s0, 0) - Vector((0, 0, 26)), P(s1, 0) - Vector((0, 0, 26)), P(s1, 0), P(s0, 0))]
            bf.faces.new(q)


curtain(-500, 1700, 2600, 220, 0.0032, 0.4, 330, 760, 260, fringe=True)
curtain(400, 2200, 2800, 260, 0.0026, 2.2, 420, 820, 300)
curtain(-200, 1150, 1800, 150, 0.0045, 4.1, 520, 520, 200)
for r in range(len(AUR)):
    for k in range(2):
        obj_from_bm(f"Aurora Curtain {r}{k}", AURB[r][k], M_AURORA[r][k])
obj_from_bm("Aurora Fringe", AURF, M_AURORA_PINK)

# ---------- stars and a small moon ----------
bm = bmesh.new()
for i in range(420):
    a = random.uniform(-1.6, 1.6); el = random.uniform(0.12, 1.3)
    add_ico(bm, Vector((math.sin(a) * math.cos(el), math.cos(a) * math.cos(el), math.sin(el))) * 3600, random.uniform(2.5, 6), 0)
obj_from_bm("Stars", bm, M_STAR)
bm = bmesh.new()
add_ico(bm, Vector((-0.62, 0.62, 0.48)).normalized() * 3400, 46, 2)
obj_from_bm("Moon", bm, M_MOON)
print("Reykjavik scene built:", n_h, "houses")

# ---------- sky ----------
world = bpy.data.worlds.new("Reykjavik Sky")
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
stops = (0.0, 0.08, 0.22, 0.45, 0.85)
cr.elements[0].position = stops[0]; cr.elements[0].color = lin(SKY[0])
cr.elements[1].position = stops[-1]; cr.elements[1].color = lin(SKY[-1])
for p, c in zip(stops[1:-1], SKY[1:-1]):
    e = cr.elements.new(p); e.color = lin(c)
bg = wn.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = 1.0
wl.new(ramp.outputs["Color"], bg.inputs["Color"])
out = wn.new("ShaderNodeOutputWorld"); wl.new(bg.outputs[0], out.inputs[0])


def sun(name, direction, color, strength, angle=2):
    ld = bpy.data.lights.new(name, "SUN"); ld.energy = strength; ld.color = lin(color)[:3]
    ld.angle = math.radians(angle)
    o = link(bpy.data.objects.new(name, ld))
    o.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
    return o


sun("Moonlight", (0.6, -0.4, -0.6), "#AFC0FF", 1.4, 3)
sun("Aurora Glow", (0.1, -1.0, -0.25), "#7CFFC8", 0.8, 30)

# ---------- camera ----------
cd = bpy.data.cameras.new("Reykjavik Camera")
cd.lens = 26; cd.clip_end = 8000; cd.sensor_fit = "HORIZONTAL"
cam = link(bpy.data.objects.new("Reykjavik Camera", cd))
target = link(bpy.data.objects.new("Reykjavik Camera Target", None))
tcon = cam.constraints.new("TRACK_TO")
tcon.target = target; tcon.track_axis = "TRACK_NEGATIVE_Z"; tcon.up_axis = "UP_Y"
cam.location = (230.0, -60.0, 82.0); cam.keyframe_insert("location", frame=1)
cam.location = (224.0, -54.0, 84.0); cam.keyframe_insert("location", frame=240)
target.location = (-150.0, 450.0, 70.0); target.keyframe_insert("location", frame=1)
target.location = (-148.0, 450.0, 72.0); target.keyframe_insert("location", frame=240)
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
