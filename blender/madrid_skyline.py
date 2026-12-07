# Low poly Madrid skyline, golden afternoon - cinematic (companion to the NYC and Tokyo scenes)
# Builds into its own scene, "Madrid Day", so other scenes in the file are untouched.
import bpy, bmesh, math, random
from mathutils import Matrix, Vector

random.seed(23)

# ---------- fresh scene ----------
old = bpy.data.scenes.get("Madrid Day")
if old:
    for o in list(old.collection.all_objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(old.collection.children_recursive):
        bpy.data.collections.remove(c)
    bpy.data.scenes.remove(old)
scene = bpy.data.scenes.new("Madrid Day")
try:
    bpy.context.window.scene = scene
except Exception:
    pass

col = bpy.data.collections.new("Madrid Skyline")
scene.collection.children.link(col)

def link(o):
    col.objects.link(o)
    return o

def lin(h):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1.0,)

# ---------- palette (from the Madrid reference) ----------
SKY_TOP, SKY_MID, SKY_HORIZON = "#2D78CC", "#6FAEE6", "#C4E2F5"
WINDOW = "#FFE2B0"
CREAM, CREAM_SHADE = "#EFE3C8", "#D9C9A6"
TERRACOTTA, TERRACOTTA_DARK = "#D0643A", "#B4512F"
PANE = "#3F5874"
WATER = "#2C7ACB"
GREEN, GREEN_DARK = "#3E6B3E", "#2A4D33"
WALLS = ["#F2E9D8", "#EFD9A9", "#E6C25E", "#E5A08E", "#D9B48A", "#E9E2D2", "#C9D2D6", "#E8B87A"]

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

# ---------- materials ----------
M_HOUSES = [mat_facade(f"Madrid House {i}", c) for i, c in enumerate(WALLS)]
M_TILE = mat_basic("Terracotta Roof", TERRACOTTA, 0.85)
M_TILE_DARK = mat_basic("Terracotta Roof Dark", TERRACOTTA_DARK, 0.85)
M_PALACE = mat_facade("Royal Palace Stone", CREAM, 1.6, 2.6, 0.75, "#5C6E80")
M_STONE = mat_basic("Granite Trim", "#E4D8BE", 0.8)
M_STONE_SHADE = mat_basic("Stone Shade", CREAM_SHADE, 0.85)
M_ZINC = mat_basic("Slate Zinc", "#56677F", 0.45, metallic=0.3)
M_GOLD = mat_basic("Gold Leaf", "#E3B34D", 0.25, metallic=1.0)
M_FLAG_RED = mat_basic("Flag Red", "#C1272D", 0.7)
M_FLAG_YEL = mat_basic("Flag Yellow", "#F4C430", 0.7)
M_IRON = mat_basic("Black Iron", "#22262C", 0.5)
M_LAMP = mat_basic("Lamp Glass", WINDOW, 0.3, WINDOW, 2.0)
M_TREE = mat_basic("Tree Green", GREEN, 0.95)
M_TREE_DARK = mat_basic("Cypress", GREEN_DARK, 0.95)
M_TRUNK = mat_basic("Trunk", "#5A4632", 0.95)
M_GROUND = mat_basic("Hillside", "#B9A47C", 0.95)
M_WATER = mat_basic("Manzanares", WATER, 0.06)
M_GLINT = mat_basic("Sun Glints", "#FFFFFF", 0.3, "#FFF6E0", 0.7)
M_TOWERS = mat_facade("Business Towers", "#AFC3D6", 0.9, 1.0, 0.2, "#7F9DBB")
M_WHITE = mat_basic("Sail White", "#F7F5EF", 0.6)

# ---------- terrain: the bluff rising from the river ----------
def smooth(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)

def hz(x, y):
    return 1.5 + 27.0 * smooth(8.0, 62.0, y) + 3.0 * math.sin(x * 0.05) * smooth(8.0, 40.0, y)

bm = bmesh.new()
nx, ny = 150, 70
rows = []
for j in range(ny + 1):
    y = 5.5 + (520.0 - 5.5) * (j / ny) ** 1.5      # reaches past the Cuatro Torres so nothing floats
    row = []
    for i in range(nx + 1):
        x = -300 + 600 * i / nx
        row.append(bm.verts.new((x, y, hz(x, y) - 0.6)))
    rows.append(row)
for j in range(ny):
    for i in range(nx):
        bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
obj_from_bm("Hillside", bm, M_GROUND)

# ---------- royal palace (Palacio Real) ----------
PAL_X, PAL_Y = -20.0, 70.0
PZ = hz(PAL_X, PAL_Y) - 0.6
def palace():
    bw = bmesh.new(); bt = bmesh.new(); bz = bmesh.new(); bg = bmesh.new()
    add_box(bt, 0, 0, -4.0, 52, 18, 5.5)                       # rusticated podium
    add_box(bw, 0, 0, 1.5, 48, 15, 13.0)                       # main block
    for sx in (-1, 1):
        add_box(bw, sx * 21.0, -1.0, 1.5, 6.0, 15.0, 13.8)     # corner pavilions
    add_box(bw, 0, -1.2, 1.5, 12.0, 15.0, 14.4)                # central portico
    for i in range(-11, 12):                                   # pilasters
        add_box(bt, i * 2.1, -7.62 if abs(i) < 3 else -7.52, 4.0, 0.45, 0.3, 9.5)
    add_box(bt, 0, 0, 14.4, 49.0, 16.0, 0.8)                   # cornice
    add_box(bt, 0, -1.2, 15.2, 13.0, 15.5, 0.7)
    for i in range(-23, 24, 2):                                # balustrade statues
        add_box(bt, i * 1.05, -7.6, 15.2, 0.35, 0.35, 1.3)
        add_ico(bt, (i * 1.05, -7.6, 16.7), 0.28)
    add_box(bz, 0, 0, 15.2, 44.0, 12.0, 0.6)                   # flat zinc roof
    add_box(bt, 0, -1.2, 15.9, 2.6, 2.0, 1.6)                  # clock
    add_ico(bg, (0, -2.3, 16.7), 0.55)
    for o in ((bw, "Royal Palace", M_PALACE), (bt, "Royal Palace Trim", M_STONE),
              (bz, "Royal Palace Roof", M_ZINC), (bg, "Royal Palace Clock", M_GOLD)):
        obj_from_bm(o[1], o[0], o[2]).location = (PAL_X, PAL_Y, PZ)
    # Spanish flag
    bm = bmesh.new(); add_box(bm, 0, 0, 17.5, 0.12, 0.12, 6.5)
    obj_from_bm("Flag Pole", bm, M_IRON).location = (PAL_X, PAL_Y, PZ)
    br_ = bmesh.new(); by_ = bmesh.new()
    add_box(br_, 1.6, 0, 22.8, 3.0, 0.06, 0.5); add_box(br_, 1.6, 0, 21.8, 3.0, 0.06, 0.5)
    add_box(by_, 1.6, 0, 22.3, 3.0, 0.06, 0.5)
    for b_, m_, nm in ((br_, M_FLAG_RED, "Flag Red"), (by_, M_FLAG_YEL, "Flag Yellow")):
        o = obj_from_bm(nm, b_, m_); o.location = (PAL_X, PAL_Y, PZ)

palace()

# ---------- Almudena Cathedral ----------
ALM_X, ALM_Y = 22.0, 78.0
AZ = hz(ALM_X, ALM_Y) - 0.6
def almudena():
    bw = bmesh.new(); bt = bmesh.new(); bz = bmesh.new()
    add_box(bw, 0, 6, 0, 16, 34, 13)                           # nave
    add_box(bw, 0, -9.5, 0, 20, 5, 15)                         # facade block
    add_box(bt, 0, -12.1, 2, 7, 0.4, 9)                        # portico
    for px in (-3, -1, 1, 3):
        add_box(bt, px, -12.4, 0, 0.6, 0.6, 9)
    roof(bt, 0, -12.2, 11.0, 4.0, 0.6, 2.0, 0, 0.05)           # pediment
    roof(bz, 0, 6, 13.0, 8.2, 17.2, 3.2)
    for sx in (-1, 1):                                         # front towers
        tx = sx * 8.0
        add_box(bw, tx, -9.5, 15, 4.2, 4.2, 6.5)
        add_cone(bt, tx, -9.5, 21.5, 2.3, 2.3, 0.6, 4)
        add_cone(bz, tx, -9.5, 22.1, 1.7, 1.7, 1.6, 8, 0)
        add_cone(bz, tx, -9.5, 23.7, 1.8, 0.4, 2.6, 8, 0)
        add_cone(bt, tx, -9.5, 26.3, 0.35, 0.05, 1.8, 6, 0)
    # crossing dome: drum, dome, lantern
    add_cone(bw, 0, 9, 13, 6.6, 6.6, 7.0, 16, 0)
    add_cone(bt, 0, 9, 20, 7.0, 7.0, 0.7, 16, 0)
    prev_r, prev_z = 6.4, 20.7
    for k in range(1, 6):
        a = (math.pi / 2) * k / 5
        r = 6.4 * math.cos(a); z = 20.7 + 6.8 * math.sin(a)
        add_cone(bz, 0, 9, prev_z, prev_r, max(r, 1.2), z - prev_z, 16, 0)
        prev_r, prev_z = max(r, 1.2), z
    add_cone(bt, 0, 9, prev_z, 1.2, 1.2, 2.0, 8, 0)
    add_cone(bz, 0, 9, prev_z + 2.0, 1.4, 0.2, 1.6, 8, 0)
    add_box(bt, 0, 9, prev_z + 3.6, 0.18, 0.18, 1.6)
    add_box(bt, 0, 9, prev_z + 4.6, 0.9, 0.18, 0.18)
    m_alm = mat_facade("Almudena Stone", "#EEE6D6", 1.3, 3.0, 0.5, "#5A6C80")
    obj_from_bm("Almudena Cathedral", bw, m_alm).location = (ALM_X, ALM_Y, AZ)
    obj_from_bm("Almudena Trim", bt, M_STONE).location = (ALM_X, ALM_Y, AZ)
    obj_from_bm("Almudena Domes", bz, M_ZINC).location = (ALM_X, ALM_Y, AZ)

almudena()

# ---------- Metropolis building (Gran Via) ----------
def metropolis(x, y):
    z0 = hz(x, y) - 0.6
    bw = bmesh.new(); bz = bmesh.new(); bg = bmesh.new()
    add_cone(bw, 0, 0, 0, 4.2, 4.2, 15.0, 12, 0)
    add_box(bw, 0, 4.0, 0, 9.0, 8.0, 14.0)
    add_cone(bw, 0, 0, 15.0, 3.4, 3.4, 3.0, 12, 0)
    add_cone(bz, 0, 0, 18.0, 3.6, 2.4, 1.8, 12, 0)
    add_cone(bz, 0, 0, 19.8, 2.4, 0.9, 2.0, 12, 0)
    add_cone(bg, 0, 0, 18.0, 3.65, 3.65, 0.25, 12, 0)
    add_cone(bg, 0, 0, 21.8, 0.5, 0.5, 0.6, 8, 0)
    add_cone(bg, 0, 0, 22.4, 0.35, 0.2, 1.6, 6, 0)                 # winged victory
    add_box(bg, 0, 0, 23.3, 2.2, 0.15, 0.5)
    add_ico(bg, (0, 0, 24.3), 0.3)
    obj_from_bm("Metropolis", bw, mat_facade("Metropolis Stone", "#F3EBDC", 0.9, 1.3, 0.3)).location = (x, y, z0)
    obj_from_bm("Metropolis Dome", bz, M_IRON).location = (x, y, z0)
    obj_from_bm("Metropolis Gold", bg, M_GOLD).location = (x, y, z0)

metropolis(66.0, 58.0)

# ---------- Cuatro Torres on the horizon ----------
for i, (x, h, w) in enumerate(((128, 62, 7), (142, 66, 6.5), (156, 58, 7.5), (170, 64, 6))):
    box(f"Cuatro Torres {i + 1}", x, 330 + i * 6, hz(x, 330) - 0.6, w, w, h, M_TOWERS)

# ---------- the old town climbing the hill ----------
keep_clear = [(PAL_X, PAL_Y, 0, 30, 14), (ALM_X, ALM_Y, 0, 13, 24), (66.0, 58.0, 0, 7, 8), (-78.0, 60.0, 0, 8, 15),
              (70.0, 110.0, 0, 16, 13)]   # last: Plaza Mayor
def free(x, y):
    for cx, cy, _, hw, hd in keep_clear:
        if abs(x - cx) < hw and abs(y - cy) < hd:
            return False
    return True

bms = [bmesh.new() for _ in M_HOUSES]
bmr = bmesh.new(); bmr2 = bmesh.new()
bmt = bmesh.new(); bmc = bmesh.new(); bmk = bmesh.new()
def tree(x, y, s=1.0):
    z = hz(x, y) - 0.4
    add_box(bmk, x, y, z, 0.3 * s, 0.3 * s, 1.4 * s)
    for k in range(random.randint(2, 4)):
        r = random.uniform(1.0, 1.6) * s
        bmesh.ops.create_icosphere(bmt, subdivisions=1, radius=r,
            matrix=Matrix.Translation((x + random.uniform(-0.9, 0.9) * s, y + random.uniform(-0.6, 0.6) * s,
                                       z + 1.6 * s + random.uniform(0, 0.9) * s)))
def cypress(x, y, s=1.0):
    z = hz(x, y) - 0.4
    add_cone(bmc, x, y, z, 0.8 * s, 0.05, 6.5 * s, 6, 0)

nb = 0
y = 10.0
while y < 270.0:
    x = -280.0
    depth = random.uniform(3.6, 5.2)
    while x < 280.0:
        w = random.uniform(3.2, 6.5)
        yy = y + random.uniform(-0.8, 0.8)
        garden = (-48 < x < 6 and 28 < yy < 62)                 # Campo del Moro below the palace
        retiro = (170 < x < 250 and 120 < yy < 200)               # Retiro Park, east of the center
        if retiro and free(x, yy):
            if random.random() < 0.3 and not (190 < x < 232 and 146 < yy < 166):
                tree(x + random.uniform(-1.5, 1.5), yy, random.uniform(1.0, 1.5))
            x += w * random.uniform(0.98, 1.08); continue
        outer = abs(x) > 150 or yy > 150                          # the newer, wider part of town: a bit looser
        if outer and random.random() < 0.55:
            x += w * random.uniform(0.98, 1.08); continue
        if free(x, yy):
            if garden or random.random() < (0.02 if outer else 0.07):
                for _ in range(2):
                    tree(x + random.uniform(-1.5, 1.5), yy + random.uniform(-1.5, 1.5), random.uniform(1.0, 1.4))
                if random.random() < 0.4:
                    cypress(x + random.uniform(-2, 2), yy, random.uniform(0.9, 1.3))
            else:
                zf = hz(x, yy - depth / 2); zb = hz(x, yy + depth / 2)
                h = random.uniform(4.5, 9.0) if yy < 70 else random.uniform(5.0, 11.0)
                z0 = zf - 0.6
                k = random.randrange(len(M_HOUSES))
                add_box(bms[k], x, yy, z0, w * 0.96, depth, h + (zb - zf) + 0.6)
                top = z0 + h + (zb - zf) + 0.6
                tgt = bmr if random.random() < 0.75 else bmr2
                roof(tgt, x, yy, top, w * 0.52, depth * 0.55, random.uniform(1.0, 1.8))
                nb += 1
        x += w * random.uniform(0.98, 1.08)
    y += depth * random.uniform(0.95, 1.1)

for (cx, cy) in ((-36, 60), (-2, 60), (6, 66), (34, 66), (-46, 74)):
    for k in range(3):
        cypress(cx + k * 1.8, cy + random.uniform(-1, 1), 1.3)
for i, m in enumerate(M_HOUSES):
    obj_from_bm(f"Old Town Walls {i}", bms[i], m)
obj_from_bm("Old Town Roofs", bmr, M_TILE)
obj_from_bm("Old Town Roofs Shade", bmr2, M_TILE_DARK)
obj_from_bm("Trees", bmt, M_TREE)
obj_from_bm("Cypresses", bmc, M_TREE_DARK)
obj_from_bm("Tree Trunks", bmk, M_TRUNK)

# ---------- Plaza Mayor: a closed square of red arcaded houses ----------
PMX, PMY = 70.0, 110.0
PZ = hz(PMX, PMY) - 0.5
M_PM = mat_facade("Plaza Mayor Walls", "#B4553E", 0.8, 1.7, 0.32, "#3B2B2A")
M_PM_ARCH = mat_basic("Plaza Mayor Arcade", "#4A2C26", 0.9)
M_SLATE = mat_basic("Slate Spires", "#46506A", 0.7)
bp, ba, bsl = bmesh.new(), bmesh.new(), bmesh.new()
for (cx, cy, w, d) in ((PMX, PMY - 11, 30, 4), (PMX, PMY + 11, 30, 4), (PMX - 13, PMY, 4, 18), (PMX + 13, PMY, 4, 18)):
    add_box(bp, cx, cy, PZ, w, d, 10.5)
for (cx, cy, w, d) in ((PMX, PMY - 8.9, 22, 0.2), (PMX, PMY + 8.9, 22, 0.2), (PMX - 10.9, PMY, 0.2, 14), (PMX + 10.9, PMY, 0.2, 14)):
    add_box(ba, cx, cy, PZ, w, d, 2.6)                      # dark arcade band on the inside
for sx in (-1, 1):                                          # the two slate towers of the Casa de la Panadería
    add_box(bsl, PMX + sx * 7, PMY + 11, PZ + 10.5, 2.4, 2.4, 2.0)
    add_cone(bsl, PMX + sx * 7, PMY + 11, PZ + 12.5, 1.7, 0.05, 4.2, 4, math.pi / 4)
add_box(bsl, PMX, PMY, PZ, 1.6, 2.6, 2.2)                   # Philip III on his horse, very roughly
add_box(bsl, PMX, PMY, PZ + 2.2, 0.9, 2.2, 1.2)
box("Plaza Mayor Paving", PMX, PMY, PZ, 22, 18, 0.6, M_STONE)
obj_from_bm("Plaza Mayor", bp, M_PM)
obj_from_bm("Plaza Mayor Arcade", ba, M_PM_ARCH)
obj_from_bm("Plaza Mayor Spires", bsl, M_SLATE)

# ---------- Retiro Park: the big pond and the Alfonso XII monument ----------
RZ = hz(211, 156)
M_POND = mat_basic("Retiro Pond", "#3F86C9", 0.06)
M_MON = mat_basic("Retiro Monument", "#E4D9C3", 0.8)
box("Retiro Pond", 211, 156, RZ - 0.3, 40, 18, 0.5, M_POND)
bmn = bmesh.new()
for k in range(-5, 6):                                      # colonnade on the far side of the pond
    add_box(bmn, 211 + k * 2.2, 168, RZ, 0.8, 0.8, 5.5)
add_box(bmn, 211, 168, RZ + 5.5, 26, 1.6, 0.9)
add_box(bmn, 211, 166, RZ, 3.0, 3.0, 9.0)                  # column with the king on top
add_box(bmn, 211, 166, RZ + 9.0, 1.4, 2.0, 2.0)
for i in range(6):                                          # rowing boats
    add_box(bmn, 198 + i * 5.3, 150 + (i % 2) * 5, RZ + 0.2, 0.9, 2.2, 0.35)
obj_from_bm("Retiro Monument", bmn, M_MON)

# ---------- Templo de Debod (Parque del Oeste) ----------
M_SANDSTONE = mat_basic("Debod Sandstone", "#E2C08C", 0.85)
M_SAND_SHADE = mat_basic("Debod Shade", "#C9A36E", 0.85)
M_POOL = mat_basic("Debod Pool", "#3F86C9", 0.05)
DBX, DBY = -78.0, 66.0
DZ = hz(DBX, DBY) - 0.4
bs, bd, bp = bmesh.new(), bmesh.new(), bmesh.new()
add_box(bs, 0, 0, 0, 9.0, 13.0, 0.8)                                # platform
add_box(bs, 0, 2.5, 0.8, 6.0, 8.0, 5.2)                             # sanctuary
add_box(bd, 0, 2.5, 6.0, 6.6, 8.6, 0.7)                             # cavetto cornice
add_box(bd, 0, -1.6, 0.8, 1.6, 0.2, 3.0)                            # doorway shadow
for gy in (-9.0, -15.0):                                            # two stone gates (pylons)
    for sx in (-1, 1):
        add_box(bs, sx * 1.6, gy, -0.4, 1.1, 1.2, 5.4)
    add_box(bd, 0, gy, 5.0, 4.6, 1.5, 0.8)
add_box(bp, 0, -12.0, 0.05, 6.5, 16.0, 0.1)                          # the reflecting pool
for b_, m_, nm in ((bs, M_SANDSTONE, "Templo de Debod"), (bd, M_SAND_SHADE, "Templo de Debod Trim"),
                   (bp, M_POOL, "Debod Pool")):
    o = obj_from_bm(nm, b_, m_); o.location = (DBX, DBY, DZ)

# ---------- riverbank promenade with Madrid street lamps ----------
box("River Wall", 0, 5.0, -1.0, 600, 1.4, 2.6, M_STONE_SHADE)
box("Promenade", 0, 7.0, 1.3, 600, 3.0, 0.3, M_STONE)
bmi = bmesh.new(); bml = bmesh.new()
for i in range(70):
    x = -276 + i * 8.0
    add_box(bmi, x, 6.3, 1.6, 0.16, 0.16, 3.6)
    add_box(bmi, x, 6.3, 1.6, 0.45, 0.45, 0.5)
    add_cone(bmi, x, 6.3, 5.2, 0.15, 0.42, 0.3, 4)
    add_cone(bml, x, 6.3, 5.5, 0.42, 0.32, 0.75, 4)
    add_cone(bmi, x, 6.3, 6.25, 0.5, 0.05, 0.45, 4)
obj_from_bm("Street Lamps", bmi, M_IRON)
obj_from_bm("Street Lamp Glass", bml, M_LAMP)

# ---------- Puente de Segovia (stone arch bridge) ----------
def segovia(x):
    bs = bmesh.new()
    deck_z = 5.0
    add_box(bs, x, -22.0, deck_z - 1.2, 8.0, 54.0, 1.2)           # deck
    for sx in (-1, 1):
        add_box(bs, x + sx * 3.8, -22.0, deck_z, 0.4, 54.0, 0.9)   # parapets
    piers = [5.0 - k * 7.0 for k in range(8)]
    for py in piers:
        add_box(bs, x, py, -1.0, 8.4, 2.2, deck_z - 0.2)
        add_cone(bs, x, py - 1.1, -1.0, 1.2, 1.2, deck_z - 0.6, 3, -math.pi / 2)  # cutwater
    for a, b in zip(piers[:-1], piers[1:]):
        mid = (a + b) / 2; half = (a - b) / 2 - 1.1
        for sgn in (-1, 1):                                       # arch haunches
            tri = [(mid + sgn * half, deck_z - 3.2), (mid + sgn * half, deck_z - 1.2), (mid + sgn * half * 0.25, deck_z - 1.2)]
            vs = [bs.verts.new((x + dx, yy, zz)) for dx in (-4.0, 4.0) for yy, zz in tri]
            bmesh.ops.convex_hull(bs, input=vs)
    obj_from_bm("Puente de Segovia", bs, mat_basic("Bridge Granite", "#D8CBB0", 0.9))

segovia(-82.0)

# ---------- river ----------
bm = bmesh.new()
bmesh.ops.create_grid(bm, x_segments=90, y_segments=50, size=1.0)
for v in bm.verts:
    v.co.x *= 300; v.co.y = v.co.y * 150 - 145
    v.co.z = random.uniform(-0.07, 0.07)
obj_from_bm("Manzanares River", bm, M_WATER)
bm = bmesh.new()
for i in range(140):
    y = random.uniform(-60, 4.0); x = random.uniform(-70, 70)
    add_box(bm, x, y, 0.07, random.uniform(0.3, 1.8) * (1 + (y + 60) / 50), 0.1, 0.02)
obj_from_bm("Sun Glints", bm, M_GLINT)

# ---------- sailboat ----------
bm = bmesh.new()
vs = [bm.verts.new(v) for v in ((-2.6, -0.7, 0), (2.0, -0.7, 0), (3.0, 0, 0.2), (2.0, 0.7, 0), (-2.6, 0.7, 0),
                                 (-2.7, -0.8, 0.7), (2.2, -0.8, 0.7), (3.4, 0, 0.9), (2.2, 0.8, 0.7), (-2.7, 0.8, 0.7))]
bmesh.ops.convex_hull(bm, input=vs)
hull = obj_from_bm("Sailboat Hull", bm, M_WHITE)
bm = bmesh.new()
add_box(bm, 0.4, 0, 0.7, 0.12, 0.12, 8.0)
mast = obj_from_bm("Sailboat Mast", bm, M_IRON)
bm = bmesh.new()
sv = [bm.verts.new(v) for v in ((0.5, 0, 1.2), (0.5, 0, 8.4), (3.0, 0, 1.3))]
bm.faces.new(sv)
sv2 = [bm.verts.new(v) for v in ((0.3, 0.02, 1.4), (0.3, 0.02, 7.6), (-2.4, 0.02, 1.5))]
bm.faces.new(sv2)
sail = obj_from_bm("Sailboat Sails", bm, M_WHITE)
bm = bmesh.new(); add_box(bm, 0.75, 0, 8.0, 0.6, 0.03, 0.35)
flag = obj_from_bm("Sailboat Pennant", bm, M_FLAG_RED)
boat = link(bpy.data.objects.new("Sailboat", None))
for o in (hull, mast, sail, flag):
    o.parent = boat
boat.rotation_euler.z = math.radians(12)
boat.location = (-8.0, -16.0, 0.0); boat.keyframe_insert("location", frame=1)
boat.location = (2.0, -15.0, 0.0); boat.keyframe_insert("location", frame=240)
boat.rotation_euler.x = math.radians(-1.5); boat.keyframe_insert("rotation_euler", frame=1)
boat.rotation_euler.x = math.radians(1.5); boat.keyframe_insert("rotation_euler", frame=120)
boat.rotation_euler.x = math.radians(-1.5); boat.keyframe_insert("rotation_euler", frame=240)

# ---------- sky ----------
world = bpy.data.worlds.new("Madrid Sky")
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
cr.elements[0].position = 0.0; cr.elements[0].color = lin(SKY_HORIZON)
cr.elements[1].position = 0.6; cr.elements[1].color = lin(SKY_TOP)
e = cr.elements.new(0.18); e.color = lin(SKY_MID)
bg = wn.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = 1.0
wl.new(ramp.outputs["Color"], bg.inputs["Color"])
out = wn.new("ShaderNodeOutputWorld"); wl.new(bg.outputs[0], out.inputs[0])

# ---------- a few fair-weather clouds ----------
m, b = new_mat("Madrid Clouds")
b.inputs["Base Color"].default_value = lin("#FFFFFF")
b.inputs["Roughness"].default_value = 1.0
b.inputs["Emission Color"].default_value = lin("#F2F6FF")
b.inputs["Emission Strength"].default_value = 0.35
bm = bmesh.new()
for i in range(9):
    cx = random.uniform(-500, 500); cy = random.uniform(700, 900); cz = random.uniform(110, 260)
    for k in range(random.randint(3, 5)):
        r = random.uniform(14, 26)
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r,
            matrix=Matrix.Translation((cx + random.uniform(-35, 35), cy + random.uniform(-10, 10), cz + random.uniform(-4, 10)))
                   @ Matrix.Diagonal((random.uniform(1.6, 2.4), 1.0, random.uniform(0.35, 0.55), 1)))
obj_from_bm("Madrid Clouds", bm, m)

# ---------- light haze for depth ----------
m = bpy.data.materials.new("Madrid Haze")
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
hmap.inputs["From Min"].default_value = 0.0; hmap.inputs["From Max"].default_value = 60.0
hmap.inputs["To Min"].default_value = 0.0007; hmap.inputs["To Max"].default_value = 0.0
hv = HN.new("ShaderNodeVolumePrincipled")
hv.inputs["Color"].default_value = lin("#D3E6F7")
hv.inputs["Anisotropy"].default_value = 0.3
HL(hmap.outputs[0], hv.inputs["Density"])
hout = HN.new("ShaderNodeOutputMaterial"); HL(hv.outputs[0], hout.inputs["Volume"])
haze = box("Madrid Haze", 0, 60, -0.5, 340, 360, 70, m)
haze.display_type = "WIRE"; haze.hide_select = True

# ---------- lights: warm afternoon sun from over the viewer's shoulder ----------
def sun(name, direction, color, strength, angle=2):
    ld = bpy.data.lights.new(name, "SUN"); ld.energy = strength; ld.color = lin(color)[:3]
    ld.angle = math.radians(angle)
    o = link(bpy.data.objects.new(name, ld))
    o.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
    return o

sun("Afternoon Sun", (0.55, 1.0, -0.5), "#FFEBCF", 3.4, 1.5)
sun("Sky Bounce", (-0.4, -0.8, -0.6), "#9CC4F0", 0.5, 30)

# ---------- camera ----------
cd = bpy.data.cameras.new("Madrid Camera")
cd.lens = 26; cd.clip_end = 3000; cd.shift_y = 0.05; cd.sensor_fit = "HORIZONTAL"
cam = link(bpy.data.objects.new("Madrid Camera", cd))
target = link(bpy.data.objects.new("Madrid Camera Target", None))
tcon = cam.constraints.new("TRACK_TO")
tcon.target = target; tcon.track_axis = "TRACK_NEGATIVE_Z"; tcon.up_axis = "UP_Y"
cam.location = (-3.0, -78.0, 3.0); cam.keyframe_insert("location", frame=1)
cam.location = (1.0, -68.0, 4.0); cam.keyframe_insert("location", frame=240)
target.location = (2.0, 40.0, 15.0); target.keyframe_insert("location", frame=1)
target.location = (1.0, 40.0, 15.6); target.keyframe_insert("location", frame=240)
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

# ---------- compositor: soft bloom, lens fringing, vignette, grade ----------
try:
    tree = bpy.data.node_groups.new("Madrid Cinematic Grade", "CompositorNodeTree")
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
            sp.clip_end = 3000
            try:
                sp.shading.use_compositor = "CAMERA"
            except Exception:
                pass
print("Madrid skyline built:", nb, "houses")
