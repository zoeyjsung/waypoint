# Low poly Shanghai at sunset: the Bund, the Huangpu and Lujiazui, with Yu Garden up front (companion to the other city scenes)
# Builds into its own scene, "Shanghai Sunset", so other scenes in the file are untouched.
import bpy, bmesh, math, random
from mathutils import Matrix, Vector

random.seed(21)

# ---------- fresh scene ----------
old = bpy.data.scenes.get("Shanghai Sunset")
if old:
    for o in list(old.collection.all_objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(old.collection.children_recursive):
        bpy.data.collections.remove(c)
    bpy.data.scenes.remove(old)
scene = bpy.data.scenes.new("Shanghai Sunset")
try:
    bpy.context.window.scene = scene
except Exception:
    pass

col = bpy.data.collections.new("Shanghai")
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



# ---------- palette: the poster's orange sunset, coral and plum towers, teal water; a pink misty Yu Garden up front ----------
M_WATER = mat_basic("Huangpu Water", "#2A8C9C", 0.08)
M_POND = mat_basic("Lotus Pond", "#C97890", 0.9)
M_MIST = mat_basic("Pond Mist", "#000000", 1.0, "#FFD6DE", 0.07)
M_GROUND = mat_basic("Puxi Ground", "#C99A86", 0.95)
M_PUDONG = mat_basic("Pudong Ground", "#B98C86", 0.95)
M_PROM = mat_basic("Bund Promenade", "#E7C9AE", 0.9)
M_GRASS = mat_basic("Riverside Lawns", "#6E8E6A", 0.95)
TOWER_COLS = [("#D9735A", "#7A3B3A"), ("#5B3A6E", "#2E1F3E"), ("#7A5A9E", "#3B2A55"), ("#3E7C95", "#1F3E4E"), ("#E39A86", "#8A4B45"), ("#2F2F5A", "#181830")]
M_TOWERS = [mat_facade(f"Pudong Tower {i}", w, 4.0, 1.4, 0.55, p) for i, (w, p) in enumerate(TOWER_COLS)]
M_BUND = [mat_facade(f"Bund Stone {i}", c, 1.3, 2.6, 0.5, "#5A4A48") for i, c in enumerate(("#EAD9BC", "#E3CDAF", "#F0E2C8", "#D8C2A2"))]
M_BUND_ROOF = mat_basic("Peace Hotel Roof", "#3E7A6A", 0.6)
M_CLOCK = mat_basic("Customs House Clock", "#F4E7C8", 0.5, "#FFE7B0", 0.6)
M_OPT = mat_basic("Pearl Spheres", "#C9506E", 0.35, metallic=0.3)
M_OPT2 = mat_basic("Pearl Spheres Plum", "#7A3E6E", 0.35, metallic=0.3)
M_OPT_COL = mat_basic("Pearl Columns", "#E08A6A", 0.6)
M_STOWER = mat_facade("Shanghai Tower Glass", "#6FA3B8", 6.0, 1.2, 0.5, "#2E5466")
M_SWFC = mat_facade("Bottle Opener Glass", "#7C6AA6", 5.0, 1.3, 0.55, "#3A2E55")
M_JINMAO = mat_facade("Jin Mao Bands", "#B9A27A", 2.0, 1.6, 0.5, "#4A3E2E")
M_GLOBE = mat_basic("Convention Globes", "#6F6A9E", 0.4, metallic=0.4)
M_STEEL = mat_basic("Bridge Steel", "#5E6B7A", 0.5, metallic=0.6)
M_RED = mat_basic("Teahouse Red", "#C8423A", 0.6)
M_TILE = mat_basic("Teahouse Roof", "#2E2E5A", 0.5)
M_TILE_EDGE = mat_basic("Roof Edge", "#F2D7A0", 0.5)
M_PAPER = mat_basic("Teahouse Lanterns", "#FFE0B8", 0.5, "#FFD08A", 1.6)
M_PINE = mat_basic("Pine Pads", "#22324A", 0.9)
M_PINE_LIT = mat_basic("Pine Pads Lit", "#7A3A3A", 0.9)
M_BARK = mat_basic("Pine Bark", "#2A2230", 0.9)
M_ROCK = mat_basic("Garden Rocks", "#8A7E8E", 0.9)
M_HULL = mat_basic("Ship Hulls", "#2A2448", 0.7)
M_CABIN = mat_basic("Cruise Cabins", "#F2E6D2", 0.6, "#FFD9A0", 0.4)
M_SAIL = mat_basic("Sails", "#FBF6EC", 0.6)
M_CLOUD = mat_basic("Cream Clouds", "#F4E9D8", 1.0, "#F6EBDB", 0.35)
M_CLOUD_SH = mat_basic("Cloud Shade", "#C9C2CC", 1.0, "#CFC6CE", 0.2)
M_SUN = mat_basic("Pale Sun", "#F3D98E", 1.0, "#F6DE96", 1.4)
M_TRAIL = mat_basic("Contrail", "#FFF6EA", 1.0, "#FFF6EA", 0.8)
M_PLANE = mat_basic("Plane", "#F4F2F0", 0.5)
M_TREE = mat_basic("Plane Trees", "#5E7E5A", 0.9)
M_NEON = [mat_basic(f"Nanjing Road Signs {i}", c, 0.4, c, 3.0) for i, c in enumerate(("#FF6A8A", "#FFC85A", "#6AE0FF"))]

WB, EB = -180.0, 220.0          # west (Bund) and east (Pudong) river banks
NB = 1200.0                     # the river turns east here, north of Lujiazui


def on_land(x, y):
    if y > NB + 300: return True                     # Hongkou, across the bend
    if x < WB: return True                           # Puxi
    if x > EB and y < NB: return True                # Lujiazui
    return False


# ---------- ground slabs ----------
box("Puxi", WB - 900, 400, -1.0, 1800, 3400, 1.2, M_GROUND)
box("Lujiazui", EB + 1000, NB / 2 - 400, -1.0, 2000, NB + 800, 1.2, M_PUDONG)
box("Hongkou", 300, NB + 300 + 1000, -1.0, 3200, 2000, 1.2, M_GROUND)
box("Huangpu Water", 0, 600, -0.6, 4000, 5000, 0.5, M_WATER)
box("Bund Promenade", WB - 18, 450, 0.2, 36, 1500, 0.6, M_PROM)
box("Pudong Riverside", EB + 30, 500, 0.2, 60, 1300, 0.6, M_GRASS)

# ---------- the Bund: stone banks and hotels along the west bank ----------
bb = [bmesh.new() for _ in M_BUND]
broof, bcl = bmesh.new(), bmesh.new()
random.seed(9)
y = 20.0
k = 0
while y < 1150:
    w = random.uniform(34, 60); h = random.uniform(24, 40); d = random.uniform(40, 60)
    x = WB - 40 - d / 2
    add_box(bb[k % 4], x, y + w / 2, 0, d, w - 3, h)
    add_box(bb[k % 4], x + d / 2 - 1, y + w / 2, 0, 3, w - 6, 6)             # colonnade base
    if k == 4:                                                               # Customs House with its clock tower
        add_box(bb[k % 4], x + 6, y + w / 2, h, 14, 14, 22)
        add_cone(broof, x + 6, y + w / 2, h + 22, 8, 0.5, 8, 4)
        for s in (-1, 1):
            add_box(bcl, x + 13.2, y + w / 2, h + 12, 0.4, 7, 7)
    if k == 7:                                                               # Peace Hotel's green pyramid
        add_box(bb[k % 4], x + 10, y + w / 2, h, 16, 16, 18)
        add_cone(broof, x + 10, y + w / 2, h + 18, 12, 0.5, 16, 4)
    y += w + 4
    k += 1
for i, m in enumerate(M_BUND):
    obj_from_bm(f"Bund Buildings {i}", bb[i], m)
obj_from_bm("Bund Roofs", broof, M_BUND_ROOF)
obj_from_bm("Customs House Clock", bcl, M_CLOCK)
btr = bmesh.new()                                                            # plane trees on the promenade
for k in range(50):
    yy = 20 + k * 22
    bmesh.ops.create_icosphere(btr, subdivisions=1, radius=4.2, matrix=Matrix.Translation((WB - 28, yy, 7)) @ Matrix.Diagonal((1, 1, 0.8, 1)))
obj_from_bm("Promenade Trees", btr, M_TREE)

# ---------- Nanjing Road heading west from the Bund ----------
bs = [bmesh.new() for _ in M_NEON]
bnj = bmesh.new()
for side in (-1, 1):
    for k in range(18):
        x = WB - 110 - k * 26; yy = 640 + side * 16
        add_box(bnj, x, yy + side * 10, 0, 22, 16, random.uniform(16, 40))
        for q in range(3):
            add_box(bs[random.randrange(3)], x + random.uniform(-8, 8), yy + side * 1.5, random.uniform(4, 14), 1.2, 0.4, random.uniform(3, 7))
for i, m in enumerate(M_NEON):
    obj_from_bm(f"Nanjing Road Signs {i}", bs[i], m)
obj_from_bm("Nanjing Road Shops", bnj, M_BUND[1])

# ---------- Waibaidu Bridge over Suzhou Creek, north end of the Bund ----------
box("Suzhou Creek", WB - 400, 1185, -0.5, 800, 40, 0.8, M_WATER)
bw = bmesh.new()
for s in (-1, 1):
    for k in range(9):
        x0 = WB - 60 + k * 6
        add_box(bw, x0, 1185 + s * 9, 1, 0.6, 0.6, 6 + 4 * math.sin(math.pi * k / 8))
    add_box(bw, WB - 36, 1185 + s * 9, 6 + 2, 50, 0.6, 0.6)
add_box(bw, WB - 36, 1185, 1.0, 52, 18, 1.0)
obj_from_bm("Waibaidu Bridge", bw, M_STEEL)

# ---------- Oriental Pearl Tower ----------
OX, OY = EB + 70, 560.0
bo, bo2, bc = bmesh.new(), bmesh.new(), bmesh.new()
for k in range(3):                                                           # three columns and three slanted legs
    a = 2 * math.pi * k / 3
    cx, cy = OX + 9 * math.cos(a), OY + 9 * math.sin(a)
    add_cone(bc, cx, cy, 0, 4.5, 4.0, 300, 10, 0)
    fx, fy = OX + 60 * math.cos(a + math.pi / 3), OY + 60 * math.sin(a + math.pi / 3)
    p0, p1 = Vector((fx, fy, 0)), Vector((OX + 6 * math.cos(a + math.pi / 3), OY + 6 * math.sin(a + math.pi / 3), 100))
    bmesh.ops.create_cone(bc, cap_ends=True, segments=8, radius1=3.6, radius2=3.0, depth=(p1 - p0).length,
                          matrix=Matrix.Translation((p0 + p1) / 2) @ (p1 - p0).to_track_quat('Z', 'Y').to_matrix().to_4x4())
bmesh.ops.create_uvsphere(bo, u_segments=20, v_segments=12, radius=25, matrix=Matrix.Translation((OX, OY, 93)))
for z in (140, 170, 200, 230):                                               # small spheres up the shaft
    bmesh.ops.create_uvsphere(bo2, u_segments=12, v_segments=8, radius=6, matrix=Matrix.Translation((OX, OY, z)))
bmesh.ops.create_uvsphere(bo, u_segments=20, v_segments=12, radius=22, matrix=Matrix.Translation((OX, OY, 263)))
add_cone(bc, OX, OY, 285, 5, 4, 60, 10, 0)
bmesh.ops.create_uvsphere(bo2, u_segments=14, v_segments=8, radius=7.5, matrix=Matrix.Translation((OX, OY, 351)))
add_cone(bc, OX, OY, 358, 2.6, 0.3, 110, 8, 0)
obj_from_bm("Oriental Pearl Spheres", bo, M_OPT)
obj_from_bm("Oriental Pearl Small Spheres", bo2, M_OPT2)
obj_from_bm("Oriental Pearl Columns", bc, M_OPT_COL)

# Shanghai International Convention Center: two globes beside the tower
bg = bmesh.new()
for gx, gy, r in ((OX + 70, OY - 90, 26), (OX + 140, OY - 70, 20)):
    bmesh.ops.create_uvsphere(bg, u_segments=18, v_segments=10, radius=r, matrix=Matrix.Translation((gx, gy, r * 0.9)))
obj_from_bm("Convention Globes", bg, M_GLOBE)
box("Convention Center", OX + 100, OY - 110, 0, 140, 40, 22, M_BUND[2])

# Lujiazui Skywalk: the round pedestrian bridge
bsk = bmesh.new()
bmesh.ops.create_cone(bsk, cap_ends=False, segments=40, radius1=48, radius2=48, depth=2.2, matrix=Matrix.Translation((OX + 120, OY + 120, 8)))
bmesh.ops.create_cone(bsk, cap_ends=False, segments=40, radius1=42, radius2=42, depth=2.2, matrix=Matrix.Translation((OX + 120, OY + 120, 8)))
for k in range(12):
    a = 2 * math.pi * k / 12
    add_box(bsk, OX + 120 + 45 * math.cos(a), OY + 120 + 45 * math.sin(a), 0, 1.2, 1.2, 7)
obj_from_bm("Lujiazui Skywalk", bsk, M_STEEL)

# ---------- Shanghai Tower: a twisting, tapering rounded triangle ----------
SX, SY, SH = EB + 380, 900.0, 632.0
bt = bmesh.new()
rings = []
NR = 26
for j in range(NR + 1):
    t = j / NR; z = SH * 0.94 * t
    r = 44 * (1 - 0.48 * t)
    tw = 2.1 * t
    ring = []
    for i in range(30):
        a = 2 * math.pi * i / 30
        rr = r * (1 + 0.13 * math.cos(3 * a))                                # three soft corners
        ring.append(bt.verts.new((SX + rr * math.cos(a + tw), SY + rr * math.sin(a + tw), z)))
    rings.append(ring)
for j in range(NR):
    for i in range(30):
        bt.faces.new((rings[j][i], rings[j][(i + 1) % 30], rings[j + 1][(i + 1) % 30], rings[j + 1][i]))
bt.faces.new(rings[-1])
top = rings[-1][0].co.z
add_cone(bt, SX, SY, top, 20, 14, SH - top, 10, 0)
obj_from_bm("Shanghai Tower", bt, M_STOWER)

# ---------- SWFC, the bottle opener ----------
WX, WY = EB + 520, 840.0
bw2 = bmesh.new()
add_cone(bw2, WX, WY, 0, 41, 30, 430, 4, math.pi / 4)
for s in (-1, 1):
    add_box(bw2, WX + s * 18, WY, 430, 8, 22, 50)
add_box(bw2, WX, WY, 480, 44, 22, 12)
obj_from_bm("Shanghai World Financial Center", bw2, M_SWFC)

# ---------- Jin Mao: a stepped, pagoda-like tower ----------
JX, JY = EB + 300, 760.0
bj = bmesh.new()
z = 0.0; r = 30.0
for k in range(13):
    h = 58 - k * 3.2
    add_cone(bj, JX, JY, z, r, r * 0.94, h, 8, math.pi / 8)
    z += h; r *= 0.9
add_cone(bj, JX, JY, z, r, 0.4, 40, 8, math.pi / 8)
obj_from_bm("Jin Mao Tower", bj, M_JINMAO)

# ---------- the rest of Lujiazui and the far skyline ----------
btw = [bmesh.new() for _ in M_TOWERS]
random.seed(19)
icons = [(OX, OY, 80), (SX, SY, 70), (WX, WY, 60), (JX, JY, 50), (OX + 100, OY - 90, 90), (OX + 120, OY + 120, 55)]
for k in range(140):
    x = random.uniform(EB + 50, EB + 1300); yy = random.uniform(150, NB - 40)
    if any(math.hypot(x - a, yy - b) < r for a, b, r in icons): continue
    near = math.hypot(x - SX, yy - SY)
    h = random.uniform(60, 260) * (1.2 if near < 400 else 0.8)
    w = random.uniform(24, 46); d = random.uniform(24, 46)
    m = random.randrange(len(btw))
    add_box(btw[m], x, yy, 0, w, d, h)
    if random.random() < 0.3:                                                # setbacks and crowns
        add_box(btw[m], x, yy, h, w * 0.6, d * 0.6, random.uniform(10, 40))
for k in range(90):                                                          # Hongkou and far Puxi
    x = random.uniform(-1600, 1800); yy = random.uniform(NB + 360, NB + 1600)
    add_box(btw[random.randrange(len(btw))], x, yy, 0, random.uniform(30, 60), random.uniform(30, 60), random.uniform(40, 200))
for k in range(70):                                                          # Puxi behind the Bund
    x = random.uniform(-1500, WB - 160); yy = random.uniform(-200, 1600)
    if abs(yy - 640) < 40: continue
    add_box(btw[random.randrange(len(btw))], x, yy, 0, random.uniform(30, 50), random.uniform(30, 50), random.uniform(30, 160))
for i, m in enumerate(M_TOWERS):
    obj_from_bm(f"Pudong Towers {i}", btw[i], m)

# ---------- boats on the Huangpu ----------
bh, bcab, bsl = bmesh.new(), bmesh.new(), bmesh.new()
for (x, yy, L, cabin) in ((40, 260, 60, True), (-60, 520, 34, True), (110, 760, 80, False), (-20, 980, 40, True)):
    add_box(bh, x, yy, -0.4, 10 if L < 50 else 14, L, 3.4)
    if cabin:
        add_box(bcab, x, yy, 3.0, 8, L * 0.6, 4); add_box(bcab, x, yy, 7.0, 6, L * 0.4, 3)
    else:
        add_box(bh, x, yy - L * 0.3, 3, 10, 10, 8); add_box(bh, x, yy - L * 0.3, 11, 2, 2, 6)
for (x, yy) in ((-120, 160), (150, 420)):
    add_box(bh, x, yy, -0.4, 3, 10, 1.2)
    vs = [bsl.verts.new(v) for v in ((x, yy - 3, 1), (x, yy - 3, 15), (x, yy + 4, 1))]; bsl.faces.new(vs)
obj_from_bm("Boats", bh, M_HULL)
obj_from_bm("Cruise Cabins", bcab, M_CABIN)
obj_from_bm("Sails", bsl, M_SAIL)

# ---------- Yu Garden up front: a misty pink pond, the Huxinting teahouse, a zigzag bridge and a pine ----------
PX, PY = -262.0, -140.0
bm = bmesh.new()
ring = [bm.verts.new((PX + 44 * math.cos(a) * (1 + 0.12 * math.sin(3 * a)), PY + 30 * math.sin(a), 0.75)) for a in [2 * math.pi * k / 30 for k in range(30)]]
bm.faces.new(ring)
obj_from_bm("Lotus Pond", bm, M_POND)
brk = bmesh.new()
for k in range(20):
    a = 2 * math.pi * k / 20
    bmesh.ops.create_icosphere(brk, subdivisions=1, radius=random.uniform(2, 4),
        matrix=Matrix.Translation((PX + 46 * math.cos(a), PY + 32 * math.sin(a), 0.8)) @ Matrix.Diagonal((1.3, 1.0, 0.6, 1)))
obj_from_bm("Garden Rocks", brk, M_ROCK)

bred, btile, bedge, blan = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()


def upswept_roof(cx, cy, z, w, d, h, lift):
    """Hip roof whose four corners flick up, like the teahouse and the posters."""
    W, D = w / 2, d / 2
    V = lambda x, y, zz: btile.verts.new((cx + x, cy + y, z + zz))
    c = [V(-W, -D, lift), V(W, -D, lift), V(W, D, lift), V(-W, D, lift)]
    m = [V(0, -D, 0), V(W, 0, 0), V(0, D, 0), V(-W, 0, 0)]
    r0, r1 = V(-W * 0.35, 0, h), V(W * 0.35, 0, h)
    for f in ((c[0], m[0], r0), (m[0], c[1], r1), (m[0], r1, r0), (c[1], m[1], r1), (m[1], c[2], r1),
              (c[2], m[2], r1), (m[2], c[3], r0), (m[2], r0, r1), (c[3], m[3], r0), (m[3], c[0], r0)):
        btile.faces.new(f)
    for v in c:
        add_ico(bedge, v.co, 0.55, 0)


TX, TY = PX + 8, PY + 6
for sx in (-1, 1):
    for sy in (-1, 1):
        add_box(bred, TX + sx * 8, TY + sy * 6, 0.8, 1.0, 1.0, 7.5)
        add_box(bred, TX + sx * 6, TY + sy * 4.5, 9.8, 0.8, 0.8, 5.0)
add_box(bred, TX, TY, 0.8, 17, 13, 1.0)
add_box(bred, TX, TY, 8.3, 18, 14, 0.8)
add_box(blan, TX, TY, 1.8, 14, 10, 6.0)                                      # lit paper screens
upswept_roof(TX, TY, 9.1, 23, 18, 4.2, 2.4)
add_box(blan, TX, TY, 10.6, 11, 8, 4.2)
upswept_roof(TX, TY, 14.8, 17, 13, 4.6, 2.0)
add_cone(bred, TX, TY, 19.2, 0.9, 0.2, 2.4, 6, 0)
for k in range(5):                                                           # the zigzag bridge out to the teahouse
    a0 = Vector((TX - 12 - k * 8, TY - 8 - k * 6 if k % 2 == 0 else TY - 14 - k * 6))
    a1 = Vector((TX - 12 - (k + 1) * 8, TY - 14 - k * 6 if k % 2 == 0 else TY - 8 - (k + 1) * 6))
    mid = (a0 + a1) / 2; d = a1 - a0
    rot = math.atan2(d.y, d.x)
    bmesh.ops.create_cube(bred, size=1.0, matrix=Matrix.Translation((mid.x, mid.y, 1.6)) @ Matrix.Rotation(rot, 4, 'Z') @ Matrix.Diagonal((d.length + 2, 3.4, 0.5, 1)))
    for s in (-1, 1):
        bmesh.ops.create_cube(bred, size=1.0, matrix=Matrix.Translation((mid.x, mid.y, 2.6)) @ Matrix.Rotation(rot, 4, 'Z') @ Matrix.Translation((0, s * 1.6, 0)) @ Matrix.Diagonal((d.length + 2, 0.2, 0.2, 1)))
        for q in range(4):
            p = a0 + d * (q / 3) + Vector((-d.y, d.x)).normalized() * s * 1.6
            add_box(bred, p.x, p.y, 1.8, 0.3, 0.3, 1.2)
obj_from_bm("Huxinting Teahouse", bred, M_RED)
obj_from_bm("Teahouse Roofs", btile, M_TILE)
obj_from_bm("Teahouse Roof Edges", bedge, M_TILE_EDGE)
obj_from_bm("Teahouse Lanterns", blan, M_PAPER)

# the pine leaning over the pond (from the In&Fun poster)
bbk, bpd, bpl = bmesh.new(), bmesh.new(), bmesh.new()
base = Vector((PX + 34, PY + 14, 0.8))
pts = [base + Vector(v) for v in ((0, 0, 0), (-2, 1, 8), (-6, 0, 15), (-12, -2, 20), (-20, -4, 23))]
for i in range(len(pts) - 1):
    a, b = pts[i], pts[i + 1]
    bmesh.ops.create_cone(bbk, cap_ends=True, segments=6, radius1=1.6 - i * 0.3, radius2=1.3 - i * 0.3, depth=(b - a).length,
                          matrix=Matrix.Translation((a + b) / 2) @ (b - a).to_track_quat('Z', 'Y').to_matrix().to_4x4())
for p, r in ((pts[2] + Vector((3, 0, 1)), 5), (pts[3] + Vector((0, 1, 2)), 6), (pts[4] + Vector((-2, 0, 1)), 7), (pts[4] + Vector((-9, -1, -2)), 5),
             (pts[1] + Vector((4, 2, 1)), 4)):
    for b_, dz in ((bpd, 0.4), (bpl, -0.6)):
        bmesh.ops.create_icosphere(b_, subdivisions=1, radius=r, matrix=Matrix.Translation(p + Vector((0, 0, dz))) @ Matrix.Diagonal((1.3, 1.1, 0.32, 1)))
obj_from_bm("Pine Trunk", bbk, M_BARK)
obj_from_bm("Pine Pads", bpd, M_PINE)
obj_from_bm("Pine Pads Lit", bpl, M_PINE_LIT)

# mist lying on the pond
bms = bmesh.new()
for k in range(3):
    z = 1.4 + k * 1.4
    ring = [bms.verts.new((PX + 50 * math.cos(a), PY + 36 * math.sin(a), z)) for a in [2 * math.pi * q / 24 for q in range(24)]]
    bms.faces.new(ring)
bms.free()      # the mist read as a white sheet in the browser, so the pond goes without it
box("Yu Garden Wall", PX - 10, PY - 40, 0.8, 110, 2.0, 5, M_BUND[3])

# ---------- sky things: cloud banks, the pale sun, a plane and its contrail ----------
random.seed(29)
bcl, bcs = bmesh.new(), bmesh.new()
for i in range(16):
    cx, cy, cz = random.uniform(-900, 2200), random.uniform(2200, 3200), random.uniform(280, 700)
    for k in range(random.randint(5, 8)):
        r = random.uniform(70, 140)
        M = Matrix.Translation((cx + random.uniform(-180, 180), cy + random.uniform(-60, 60), cz + random.uniform(-30, 60))) @ Matrix.Diagonal((1.5, 1.0, 0.9, 1))
        bmesh.ops.create_icosphere(bcl if k % 3 else bcs, subdivisions=2, radius=r, matrix=M)
obj_from_bm("Cream Clouds", bcl, M_CLOUD)
obj_from_bm("Cloud Shade", bcs, M_CLOUD_SH)
bm = bmesh.new()
bmesh.ops.create_circle(bm, cap_ends=True, segments=40, radius=170, matrix=Matrix.Translation((-1800, 3600, 1500)) @ Matrix.Rotation(math.pi / 2, 4, 'X'))
obj_from_bm("Pale Sun", bm, M_SUN)
bp = bmesh.new()
PL = Vector((-600, 2400, 1100))
add_box(bp, PL.x, PL.y, PL.z, 30, 4, 4); add_box(bp, PL.x + 4, PL.y, PL.z, 6, 34, 1)
add_box(bp, PL.x - 13, PL.y, PL.z + 3, 4, 10, 1)
obj_from_bm("Plane", bp, M_PLANE)
btl = bmesh.new()
add_box(btl, PL.x + 1100, PL.y + 80, PL.z - 60, 2200, 2.5, 2.5)
obj_from_bm("Contrail", btl, M_TRAIL)
print("Shanghai scene built")

# ---------- sky ----------
world = bpy.data.worlds.new("Shanghai Sky")
scene.world = world
try:
    world.use_nodes = True
except Exception:
    pass
wn = world.node_tree.nodes; wl = world.node_tree.links
for nd in list(wn):
    wn.remove(nd)
bgn = wn.new("ShaderNodeBackground"); bgn.inputs["Color"].default_value = lin("#E8925E"); bgn.inputs["Strength"].default_value = 1.0
out = wn.new("ShaderNodeOutputWorld"); wl.new(bgn.outputs[0], out.inputs[0])


def sun(name, direction, color, strength, angle=2):
    ld = bpy.data.lights.new(name, "SUN"); ld.energy = strength; ld.color = lin(color)[:3]
    ld.angle = math.radians(angle)
    o = link(bpy.data.objects.new(name, ld))
    o.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
    return o


sun("Sunset", (0.7, 0.6, -0.4), "#FFC08A", 3.4, 2)
sun("Sky Fill", (-0.4, -0.6, -0.7), "#9AA8D8", 0.8, 30)

# ---------- camera ----------
cd = bpy.data.cameras.new("Shanghai Camera")
cd.lens = 26; cd.clip_end = 9000; cd.sensor_fit = "HORIZONTAL"
cam = link(bpy.data.objects.new("Shanghai Camera", cd))
target = link(bpy.data.objects.new("Shanghai Camera Target", None))
tcon = cam.constraints.new("TRACK_TO")
tcon.target = target; tcon.track_axis = "TRACK_NEGATIVE_Z"; tcon.up_axis = "UP_Y"
cam.location = (-290.0, -300.0, 30.0); cam.keyframe_insert("location", frame=1)
cam.location = (-286.0, -292.0, 32.0); cam.keyframe_insert("location", frame=240)
target.location = (160.0, 700.0, 110.0); target.keyframe_insert("location", frame=1)
target.location = (162.0, 700.0, 112.0); target.keyframe_insert("location", frame=240)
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
