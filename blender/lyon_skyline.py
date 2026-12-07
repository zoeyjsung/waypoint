# Low poly Lyon at dusk: Vieux Lyon on the Saône, Fourvière above, Bellecour, Confluence and Part-Dieu (companion to the other city scenes)
# Builds into its own scene, "Lyon Dusk", so other scenes in the file are untouched.
import bpy, bmesh, math, random
from mathutils import Matrix, Vector

random.seed(33)

# ---------- fresh scene ----------
old = bpy.data.scenes.get("Lyon Dusk")
if old:
    for o in list(old.collection.all_objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(old.collection.children_recursive):
        bpy.data.collections.remove(c)
    bpy.data.scenes.remove(old)
scene = bpy.data.scenes.new("Lyon Dusk")
try:
    bpy.context.window.scene = scene
except Exception:
    pass

col = bpy.data.collections.new("Lyon")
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




# ---------- palette: peach dusk, mint rivers, pastel quay houses, a dark green Fourvière hill ----------
M_WATER = mat_basic("Saone Water", "#3CD3AE", 0.1)
M_GROUND = mat_basic("Presquile Ground", "#C9A99A", 0.95)
M_EAST = mat_basic("Rive Gauche Ground", "#BFA0A0", 0.95)
M_QUAY = mat_basic("Stone Quays", "#E6CFB4", 0.9)
M_GRAVEL = mat_basic("Bellecour Gravel", "#D98472", 0.95)
M_HILL = [mat_basic("Fourviere Woods", "#2C5340", 0.95), mat_basic("Fourviere Slope", "#48704E", 0.95),
          mat_basic("Fourviere Town", "#B79A92", 0.95)]
HOUSE_COLS = ("#E8957A", "#F2D9B0", "#E3B26A", "#E7A0A0", "#C96E4E", "#F0D58C", "#F2B79A", "#D98C6A")
M_HOUSES = [mat_building(f"Quay House {i}", c, 0.42, 3.2) for i, c in enumerate(HOUSE_COLS)]
M_PRESQ = [mat_building(f"Presquile Block {i}", c, 0.3, 2.6) for i, c in enumerate(("#EFDCC2", "#E8CDB0", "#F3E4CF", "#E2C1A6"))]
for m in M_HOUSES + M_PRESQ:                       # windows at a real-world size: about 1.7 x 2.3 m
    brk = next(n for n in m.node_tree.nodes if n.type == "TEX_BRICK")
    brk.inputs["Brick Width"].default_value = 2.8; brk.inputs["Row Height"].default_value = 3.4
    brk.inputs["Mortar Size"].default_value = 1.1
M_SLATE = mat_basic("Slate Roofs", "#3E4260", 0.6)
M_TILES = mat_basic("Tile Roofs", "#B8644A", 0.8)
M_CHIM = mat_basic("Chimneys", "#9A6A5A", 0.9)
M_STONE = mat_basic("Pale Stone", "#EDE3D2", 0.7)
M_BASIL = mat_basic("Basilica Stone", "#F4EFE6", 0.6, "#FFF2DE", 0.35)
M_ROSE = mat_basic("Rose Window", "#F2B880", 0.5, "#FFB870", 2.5)
M_GOLD = mat_basic("Gilded Virgin", "#E8B84A", 0.3, "#FFC860", 2.5, metallic=0.8)
M_TOWER = mat_basic("Tour Metallique", "#6A6A7E", 0.5, metallic=0.6)
M_REDLIGHT = mat_basic("Mast Light", "#FF5A4A", 0.5, "#FF5A4A", 6.0)
M_BRONZE = mat_basic("Louis XIV Bronze", "#4A3A30", 0.45, metallic=0.7)
M_PLINTH = mat_basic("Statue Plinth", "#E9DDC8", 0.7)
M_TREE = [mat_basic("Plane Trees", "#4E6E4A", 0.9), mat_basic("Hill Trees", "#26402F", 0.9), mat_basic("Hill Trees Light", "#456545", 0.9)]
M_BARK = mat_basic("Tree Trunks", "#4A3A34", 0.9)
M_MUSEE = mat_basic("Confluences Steel", "#B5C0D0", 0.28, metallic=0.75)
M_MUSEE_GL = mat_basic("Confluences Glass", "#8FB4C8", 0.1, "#BFE0F0", 0.4, metallic=0.3)
M_ORANGE = mat_basic("Orange Cube", "#F08A2A", 0.5)
M_GREEN = mat_basic("Green Cube", "#8CC63F", 0.5)
M_CRAYON = mat_facade("Crayon Tower", "#D9A08A", 3.0, 2.0, 0.5, "#4A3A48")
M_CRAYON_TOP = mat_basic("Crayon Red Top", "#C8423A", 0.5)
M_INCITY = mat_facade("Incity Glass", "#CFE0EA", 5.0, 1.6, 0.5, "#4A6A88")
M_GLASS = [mat_facade(f"Part-Dieu Glass {i}", c, 4.0, 1.5, 0.5, p) for i, (c, p) in
           enumerate((("#9FB8D0", "#3A4E6A"), ("#C9B8D8", "#4A3E5E"), ("#E2C8B8", "#5A4448")))]
M_HALLES = mat_basic("Halles Paul Bocuse", "#C8705A", 0.8)
M_PARK = mat_basic("Tete d'Or Lawns", "#5E8A5A", 0.95)
M_LAKE = mat_basic("Tete d'Or Lake", "#5FAFA0", 0.2)
M_BRIDGE = mat_basic("Bridges", "#E0D2BE", 0.8)
M_FOOT = mat_basic("Footbridge Steel", "#5A6070", 0.5, metallic=0.5)
M_HULL = mat_basic("Barge Hulls", "#2E2E4A", 0.7)
M_CABIN = mat_basic("Barge Cabins", "#F2E6D2", 0.6, "#FFD9A0", 0.6)
M_BOARD = mat_basic("Paddleboards", "#F6E2C8", 0.6)
M_PADDLER = mat_basic("Paddlers", "#2A2A40", 0.8)
M_ALPS = mat_basic("Alps Ridge", "#A898C0", 0.95)
M_SNOW = mat_basic("Alps Snow Ridge", "#F6EEF2", 0.9, "#F8E6EA", 0.25)
M_MOON = mat_basic("Crescent Moon", "#FFF1C8", 1.0, "#FFF1C8", 3.0)
M_CLOUD = mat_basic("Peach Clouds", "#F6C7A8", 1.0, "#F8CDB0", 0.5)
M_LAMP = mat_basic("Quay Lamps", "#FFE0A8", 0.5, "#FFD490", 4.0)

RW, RE = -60.0, 60.0            # Saône banks
PW, PE = 60.0, 620.0            # Presqu'île between the two rivers
HW, HE = 620.0, 760.0           # Rhône
TIP = -1300.0                   # the Confluence


# ---------- water and land slabs ----------
box("Saone Water", 0, 0, -0.6, 9000, 9000, 0.5, M_WATER)
bm = bmesh.new()
add_box(bm, (PW + PE) / 2, (TIP + 2600) / 2, -1.0, PE - PW, 2600 - TIP, 1.2)
bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=(PE - PW) / 2, radius2=(PE - PW) / 2, depth=1.2,
                      matrix=Matrix.Translation(((PW + PE) / 2, TIP, -0.4)))          # rounded tip at the Confluence
obj_from_bm("Presquile", bm, M_GROUND)
box("Rive Gauche", HE + 2500, 600, -1.0, 5000, 7000, 1.2, M_EAST)
box("East Quay", PW + 9, 300, 0.2, 18, 3800, 0.4, M_QUAY)
box("Rhone Quay", PE - 9, 300, 0.2, 18, 3800, 0.4, M_QUAY)


# ---------- Fourvière hill: a heightfield west of the Saône ----------
TH = Vector((-250.0, -160.0))                      # the Roman theatre sits on a terrace cut into the slope


def ground(x, y):
    u = RW - x                                     # distance from the river
    if u < 0: return -2.0
    t = max(0.0, min(1.0, (u - 70) / 300))
    s = t * t * (3 - 2 * t)
    h = 132 * s + 0.2
    h += 10 * math.sin(y / 260.0 + 0.7) * s + 6 * math.sin(x / 140.0 + y / 310.0) * s
    if y > 1100: h *= max(0.55, 1 - (y - 1100) / 1400)    # Saint-Paul and the slope down to Vaise
    dt = (Vector((x, y)) - TH).length
    if dt < 90:                                    # level the theatre terrace
        k = max(0.0, min(1.0, (dt - 55) / 35))
        h = h * k + 62 * (1 - k)
    return h


bmg = [bmesh.new() for _ in M_HILL]
STEP = 20
xs = [RW - 1 + i * -STEP for i in range(0, 80)]
ys = [-1500 + j * STEP for j in range(0, 171)]
for i in range(len(xs) - 1):
    for j in range(len(ys) - 1):
        quad = [(xs[i], ys[j]), (xs[i + 1], ys[j]), (xs[i + 1], ys[j + 1]), (xs[i], ys[j + 1])]
        pts = [Vector((x, y, ground(x, y))) for x, y in quad]
        n = (pts[1] - pts[0]).cross(pts[3] - pts[0]).normalized()
        u = RW - (xs[i] + xs[i + 1]) / 2
        if u < 75: k = 2                           # flat old-town strip by the water
        elif abs(n.z) < 0.85 or random.random() < 0.55: k = 0
        else: k = 1
        b = bmg[k]
        vs = [b.verts.new(p) for p in pts]
        f = b.faces.new(vs)
        if f.normal.z < 0: f.normal_flip()
for k, m in enumerate(M_HILL):
    obj_from_bm(f"Fourviere Hill {k}", bmg[k], m)


# ---------- Vieux Lyon: the quay houses along the west bank ----------
bh = [bmesh.new() for _ in M_HOUSES]
brf, bch = bmesh.new(), bmesh.new()


def house(bms, x, y, w, d, h, z=None, mats=None, rot=0.0):
    if z is None: z = ground(x, y) - 1.0
    k = random.randrange(len(bms))
    bmesh.ops.create_cube(bms[k], size=1.0, matrix=Matrix.Translation((x, y, z + h / 2)) @ Matrix.Rotation(rot, 4, 'Z')
                          @ Matrix.Diagonal((d, w, h, 1)))
    roof(brf, x, y, z + h, d / 2 + 0.6, w / 2 + 0.6, random.uniform(4, 7), ridge=0.55)
    if random.random() < 0.8:
        for _ in range(random.randint(1, 2)):
            add_box(bch, x + random.uniform(-d / 4, d / 4), y + random.uniform(-w / 3, w / 3), z + h, 1.4, 2.2, 5.5)


random.seed(5)
SKIP = [(-215, -105), (175, 205)]                  # gaps for the cathedral square and the Palais de Justice
y = -900.0
while y < 1200:
    w = random.uniform(9, 15)
    if not any(a < y < b for a, b in SKIP):
        h = random.uniform(17, 27) + (4 if random.random() < 0.25 else 0)
        house(bh, RW - 14, y + w / 2, w - 0.6, 24, h, z=0.0)
        if random.random() < 0.9:                  # a second, taller row behind
            house(bh, RW - 40, y + w / 2 + random.uniform(-3, 3), w, 24, h + random.uniform(-2, 8), z=0.0)
    y += w
for _ in range(240):                               # houses climbing the slope (Saint-Georges, Saint-Just)
    x = random.uniform(RW - 300, RW - 75); y = random.uniform(-1100, 1300)
    if (Vector((x, y)) - TH).length < 100 or (x < -300 and -60 < y < 380): continue
    house(bh, x, y, random.uniform(9, 14), random.uniform(10, 16), random.uniform(9, 16), rot=random.uniform(-0.15, 0.15))
for k, m in enumerate(M_HOUSES):
    obj_from_bm(f"Quay Houses {k}", bh[k], m)

# Cathédrale Saint-Jean: the nave runs back from the river, two square towers on the facade
bs = bmesh.new()
add_box(bs, RW - 75, -160, 0, 70, 30, 32)
for yy in (-178, -142):
    add_box(bs, RW - 38, yy, 0, 12, 12, 44)
add_box(bs, RW - 40, -160, 0, 8, 24, 36)
add_cone(bs, RW - 75, -160, 32, 17, 2, 8, 4)
add_box(bs, RW - 113, -160, 0, 10, 22, 26)
# Palais de Justice: 24 columns facing the Saône
add_box(bs, RW - 40, 190, 0, 44, 110, 22)
add_box(bs, RW - 16, 190, 19, 6, 110, 4)
for k in range(24):
    bmesh.ops.create_cone(bs, cap_ends=True, segments=8, radius1=1.4, radius2=1.4, depth=19,
                          matrix=Matrix.Translation((RW - 15, 136 + k * 4.7, 9.5)))
obj_from_bm("Saint-Jean and Palais de Justice", bs, M_STONE)
bw = bmesh.new()                                     # Saint-Jean's rose window and lit lancets
bmesh.ops.create_cone(bw, cap_ends=True, segments=12, radius1=5, radius2=5, depth=0.6,
                      matrix=Matrix.Translation((RW - 33.8, -160, 26)) @ Matrix.Rotation(math.pi / 2, 4, 'Y'))
for yy in (-152, -168):
    add_box(bw, RW - 33.8, yy, 8, 0.6, 3, 11)
for xx in range(-100, -50, 9):
    for yy in (-175.4, -144.6):
        add_box(bw, RW + xx + 30, yy, 12, 3, 0.6, 12)
obj_from_bm("Cathedral Windows", bw, M_ROSE)
bm = bmesh.new()
add_box(bm, RW - 40, 190, 22, 40, 106, 3)
obj_from_bm("Palais Roof", bm, M_SLATE)


# ---------- Notre-Dame de Fourvière: four octagonal towers, an apse, the gilded Virgin next door ----------
BX, BY = -400.0, 150.0
BZ = ground(BX, BY) - 1.0
bb = bmesh.new()
add_box(bb, BX, BY, BZ, 74, 32, 30)
for sx in (-1, 1):
    for sy in (-1, 1):
        bmesh.ops.create_cone(bb, cap_ends=True, segments=8, radius1=6, radius2=6, depth=44,
                              matrix=Matrix.Translation((BX + sx * 34, BY + sy * 16, BZ + 22)))
        bmesh.ops.create_cone(bb, cap_ends=True, segments=8, radius1=7.2, radius2=7.2, depth=3,
                              matrix=Matrix.Translation((BX + sx * 34, BY + sy * 16, BZ + 44)))     # crenellated tops
        for a in range(8):
            ang = a * math.pi / 4
            add_box(bb, BX + sx * 34 + 6.2 * math.cos(ang), BY + sy * 16 + 6.2 * math.sin(ang), BZ + 45.5, 1.6, 1.6, 2.2)
bmesh.ops.create_cone(bb, cap_ends=True, segments=12, radius1=14, radius2=14, depth=26,
                      matrix=Matrix.Translation((BX - 40, BY, BZ + 13)))                                    # apse
add_cone(bb, BX - 40, BY, BZ + 26, 15, 1, 8, 12)
add_box(bb, BX + 40, BY, BZ, 8, 22, 26)                                                              # porch
roof(bb, BX, BY, BZ + 30, 34, 15, 9, ridge=0.9)
# the old chapel's bell tower carrying the golden statue
add_box(bb, BX + 22, BY - 34, BZ, 12, 12, 34)
add_cone(bb, BX + 22, BY - 34, BZ + 34, 6, 3, 6, 8)
obj_from_bm("Fourviere Basilica", bb, M_BASIL)
bg = bmesh.new()
add_cone(bg, BX + 22, BY - 34, BZ + 40, 1.2, 0.5, 3.6, 8)
add_ico(bg, (BX + 22, BY - 34, BZ + 44.2), 0.8, 1)
obj_from_bm("Gilded Virgin", bg, M_GOLD)

# the Tour métallique, Lyon's little Eiffel tower, north along the ridge
TX, TY = -440.0, 560.0
TZ = ground(TX, TY) - 1.0
bt = bmesh.new()
for sx in (-1, 1):                                  # four legs leaning in
    for sy in (-1, 1):
        a = Vector((TX + sx * 9, TY + sy * 9, TZ)); b = Vector((TX + sx * 2, TY + sy * 2, TZ + 70))
        d = b - a
        bmesh.ops.create_cube(bt, size=1.0, matrix=Matrix.Translation((a + b) / 2) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
                              @ Matrix.Diagonal((1.8, 1.8, d.length, 1)))
for zz, r in ((20, 7.2), (42, 4.8), (62, 2.8)):
    add_box(bt, TX, TY, TZ + zz, r * 2, r * 2, 2)
add_cone(bt, TX, TY, TZ + 70, 2.6, 0.6, 16, 4)
add_box(bt, TX, TY, TZ + 86, 0.5, 0.5, 8)
obj_from_bm("Tour Metallique", bt, M_TOWER)
bm = bmesh.new(); add_ico(bm, (TX, TY, TZ + 94.5), 1.2, 1)
obj_from_bm("Mast Light", bm, M_REDLIGHT)

# the Roman theatre, a half bowl of stone tiers on its terrace
bth = bmesh.new()
for i in range(7):
    r0 = 14 + i * 6
    for s in range(18):
        a0 = math.pi * s / 18 - math.pi / 2; a1 = math.pi * (s + 1) / 18 - math.pi / 2
        z0, z1 = 61.5 + i * 2.4, 61.5 + (i + 1) * 2.4
        pts = []
        for r in (r0, r0 + 6):
            for a in (a0, a1):
                for z in (61.0, z1):
                    pts.append(bth.verts.new((TH.x - math.cos(a) * r, TH.y + math.sin(a) * r, z)))
        bmesh.ops.convex_hull(bth, input=pts)
add_box(bth, TH.x + 6, TH.y, 61.0, 6, 50, 5)
obj_from_bm("Roman Theatre", bth, mat_basic("Theatre Stone", "#C9A48A", 0.9))


# ---------- the Presqu'île: Haussmann blocks with slate mansards, Bellecour, Terreaux ----------
BEL = Vector((300.0, -260.0))                    # Place Bellecour
BW, BD = 280.0, 190.0
bp = [bmesh.new() for _ in M_PRESQ]
bms = bmesh.new()


def block(cx, cy, w, d, h):
    k = random.randrange(len(bp))
    add_box(bp[k], cx, cy, 0, w, d, h)
    roof(bms, cx, cy, h, w / 2, d / 2, 6, ridge=0.75)                  # mansard
    for _ in range(int(w * d / 400) + 1):
        add_box(bch, cx + random.uniform(-w / 2.6, w / 2.6), cy + random.uniform(-d / 2.6, d / 2.6), h, 1.4, 2.6, 8)


random.seed(12)
for gy in range(-1180, 2400, 70):
    for gx in range(int(PW) + 26, int(PE) - 20, 66):
        cx, cy = gx + 26, gy + 28
        if abs(cx - BEL.x) < BW / 2 + 30 and abs(cy - BEL.y) < BD / 2 + 30: continue
        if abs(cx - 330) < 70 and abs(cy - 1010) < 60: continue        # Terreaux
        if cx < BEL.x - BW / 2 and BEL.y - 200 < cy < BEL.y + 300: continue   # open view from Bellecour to the Saône
        if cy < -1000 and abs(cx - 340) < 110: continue                 # Confluence plaza
        w, d = random.uniform(44, 54), random.uniform(48, 58)
        h = random.uniform(19, 27) if cy < 1500 else random.uniform(14, 22)
        block(cx, cy, w, d, h)
# Palais Saint-Pierre, home of the Musée des Beaux-Arts, on Place des Terreaux
for (cx, cy, w, d) in ((330, 1045, 92, 14), (330, 975, 92, 14), (290, 1010, 14, 70), (370, 1010, 14, 70)):
    add_box(bp[0], cx, cy, 0, w, d, 21)
    roof(bms, cx, cy, 21, w / 2, d / 2, 5, ridge=0.85)
for k, m in enumerate(M_PRESQ):
    obj_from_bm(f"Presquile Blocks {k}", bp[k], m)
obj_from_bm("Mansards", bms, M_SLATE)
obj_from_bm("Chimneys", bch, M_CHIM)
obj_from_bm("Quay Roofs", brf, M_TILES)

box("Place Bellecour", BEL.x, BEL.y, 0.0, BW, BD, 0.35, M_GRAVEL)
box("Quay Gardens", (PW + 18 + BEL.x - BW / 2) / 2, BEL.y + 50, 0.0, BEL.x - BW / 2 - PW - 22, 480, 0.3, M_PARK)
box("Terreaux", 330, 990, 0.0, 70, 40, 0.3, M_QUAY)

# Louis XIV on horseback, facing the Saône
bz = bmesh.new()
SX, SY = BEL.x - 20, BEL.y + 10
add_box(bz, SX, SY, 0.3, 16, 8, 9)
add_box(bz, SX, SY, 0.3, 19, 10, 1.4)
obj_from_bm("Statue Plinth", bz, M_PLINTH)
bz = bmesh.new()
Z0 = 9.3
add_box(bz, SX, SY, Z0 + 4.2, 8.5, 3.2, 3.4)                                  # horse body
for lx in (-3, 3):
    for ly in (-1, 1):
        add_box(bz, SX + lx, SY + ly * 1.0, Z0, 0.9, 0.9, 4.4)
neck = Matrix.Translation((SX - 4.6, SY, Z0 + 8.2)) @ Matrix.Rotation(0.6, 4, 'Y')
bmesh.ops.create_cube(bz, size=1.0, matrix=neck @ Matrix.Diagonal((2.0, 1.8, 5.0, 1)))
add_box(bz, SX - 6.4, SY, Z0 + 9.2, 3.2, 1.4, 1.6)                           # head, facing west
add_box(bz, SX + 4.6, SY, Z0 + 3.4, 1.0, 0.8, 4.0)                           # tail
add_box(bz, SX + 0.2, SY, Z0 + 7.6, 2.0, 2.6, 4.2)                           # rider
add_ico(bz, (SX + 0.2, SY, Z0 + 12.6), 1.0, 1)
for ly in (-1.6, 1.6):
    add_box(bz, SX - 0.6, SY + ly, Z0 + 5.6, 2.6, 0.7, 1.2)
obj_from_bm("Louis XIV", bz, M_BRONZE)


# ---------- trees: plane trees on the quays and in Bellecour, woods on the hill ----------
bt = [bmesh.new() for _ in M_TREE]
btk = bmesh.new()


def tree(k, x, y, r, z=None):
    if z is None: z = ground(x, y) if x < RW else 0.3
    add_box(btk, x, y, z, r * 0.25, r * 0.25, r * 1.1)
    add_ico(bt[k], (x, y, z + r * 1.6), r, 1)


random.seed(3)
for yy in range(-1150, 2300, 26):
    tree(0, PW + 10, yy + random.uniform(-4, 4), random.uniform(5, 6.5))
    tree(0, PE - 10, yy + random.uniform(-4, 4), random.uniform(5, 6.5))
for i in range(5):
    for j in range(4):
        tree(0, BEL.x + 70 + i * 14, BEL.y - 80 + j * 14, 6)
for xx in range(int(PW) + 30, int(BEL.x - BW / 2) - 10, 22):        # the gardens between Bellecour and the quay
    for yy in range(int(BEL.y - 180), int(BEL.y + 290), 24):
        if random.random() < 0.7:
            tree(0, xx + random.uniform(-4, 4), yy + random.uniform(-4, 4), random.uniform(5, 7))
n = 0
while n < 700:
    x = random.uniform(RW - 700, RW - 70); y = random.uniform(-1450, 1800)
    if (Vector((x, y)) - Vector((BX, BY))).length < 60 or (Vector((x, y)) - TH).length < 70: continue
    tree(random.choice((1, 1, 2)), x, y, random.uniform(5, 9))
    n += 1
for k, m in enumerate(M_TREE):
    obj_from_bm(f"Trees {k}", bt[k], m)
obj_from_bm("Tree Trunks", btk, M_BARK)

blp = bmesh.new()                                   # quay lamps along the east bank
for yy in range(-1100, 1600, 52):
    add_box(blp, PW + 3, yy, 0.6, 0.3, 0.3, 5)
    add_ico(blp, (PW + 3, yy, 6), 0.8, 1)
obj_from_bm("Quay Lamps", blp, M_LAMP)


# ---------- bridges over the Saône and the Rhône ----------
bbr, bft = bmesh.new(), bmesh.new()
for yy, kind in ((-300, "Bonaparte"), (40, "foot"), (380, "foot"), (700, "La Feuillee"), (-880, "Kitchener")):
    if kind == "foot":
        add_box(bft, 0, yy, 7, RE - RW + 30, 4, 1.0)
        for xx in (-25, 25):
            add_box(bft, xx, yy, -0.5, 1.2, 1.2, 7.5)
    else:
        add_box(bbr, 0, yy, 7, RE - RW + 30, 18, 2.2)
        for xx in (-30, 0, 30):
            add_box(bbr, xx, yy, -0.5, 5, 16, 7.5)
for yy in (-500, 150, 900):                                    # Rhône bridges
    add_box(bbr, (HW + HE) / 2, yy, 7, HE - HW + 30, 22, 2.2)
    for xx in (HW + 35, HW + 70, HW + 105):
        add_box(bbr, xx, yy, -0.5, 6, 20, 7.5)
obj_from_bm("Bridges", bbr, M_BRIDGE)
obj_from_bm("Footbridges", bft, M_FOOT)


# ---------- the Confluence: the museum's steel cloud and glass crystal, the orange and green cubes ----------
MX, MY = 340.0, TIP - 70
bmc = bmesh.new()
random.seed(44)
pts = []
for _ in range(60):
    a = random.uniform(0, 2 * math.pi); e = random.uniform(-1, 1)
    r = math.sqrt(1 - e * e)
    pts.append(bmc.verts.new((MX + 60 * r * math.cos(a), MY - 15 + 34 * r * math.sin(a), 30 + 13 * e)))
bmesh.ops.convex_hull(bmc, input=pts)
for (dx, dy) in ((-30, -25), (25, -30), (0, 0), (35, 5), (-35, 10)):
    add_box(bmc, MX + dx, MY - 15 + dy, 0.2, 4, 4, 22)
obj_from_bm("Confluences Cloud", bmc, M_MUSEE)
bcr = bmesh.new()
cp = [(MX - 30, MY + 10, 0.2), (MX + 30, MY + 10, 0.2), (MX + 10, MY + 50, 0.2), (MX - 20, MY + 42, 0.2),
      (MX - 26, MY + 8, 32), (MX + 22, MY + 8, 40), (MX + 2, MY + 34, 26), (MX - 6, MY + 18, 46)]
bmesh.ops.convex_hull(bcr, input=[bcr.verts.new(p) for p in cp])
obj_from_bm("Confluences Crystal", bcr, M_MUSEE_GL)
box("Orange Cube", 520, -980, 0.2, 34, 34, 34, M_ORANGE, 0.3)
box("Green Cube", 470, -1060, 0.2, 26, 26, 26, M_GREEN, 0.3)


# ---------- Rive Gauche and Part-Dieu: the Crayon with its red tip, Incity, Halles Paul Bocuse ----------
be = [bmesh.new() for _ in M_PRESQ]
bms2 = bmesh.new()
random.seed(19)
for gy in range(-1600, 2600, 80):
    for gx in range(int(HE) + 30, 3400, 80):
        if 1000 < gx < 1750 and -50 < gy < 400: continue             # Part-Dieu
        if 1300 < gx < 2400 and 1250 < gy < 2400: continue           # Tête d'Or
        if 1150 < gx < 1450 and -330 < gy < -50: continue            # Halles
        if random.random() < 0.08: continue
        k = random.randrange(len(be)); w, d = random.uniform(50, 66), random.uniform(50, 66)
        h = random.uniform(18, 30)
        add_box(be[k], gx + 40, gy + 40, 0, w, d, h)
        roof(bms2, gx + 40, gy + 40, h, w / 2, d / 2, 5, ridge=0.8)
for k, m in enumerate(M_PRESQ):
    obj_from_bm(f"Rive Gauche Blocks {k}", be[k], m)
obj_from_bm("Rive Gauche Roofs", bms2, M_SLATE)

CX, CY = 1450.0, 200.0
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=20, radius2=20, depth=142,
                      matrix=Matrix.Translation((CX, CY, 71)))
obj_from_bm("Crayon Tower", bm, M_CRAYON)
bm = bmesh.new()
add_cone(bm, CX, CY, 142, 16, 0.5, 24, 4)
obj_from_bm("Crayon Red Top", bm, M_CRAYON_TOP)
bm = bmesh.new()
IX, IY = 1520.0, 80.0
add_box(bm, IX, IY, 0, 36, 30, 172)
bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((IX, IY, 186)) @ Matrix.Diagonal((22, 20, 28, 1)))
add_box(bm, IX, IY, 200, 2, 2, 14)
obj_from_bm("Incity Tower", bm, M_INCITY)
bgl = [bmesh.new() for _ in M_GLASS]
for (x, y, w, d, h) in ((1380, 60, 32, 32, 115), (1600, 230, 30, 40, 150), (1300, 260, 46, 30, 88),
                        (1660, 120, 34, 34, 100), (1200, 120, 60, 40, 60), (1560, 340, 40, 30, 70)):
    k = random.randrange(len(bgl))
    add_box(bgl[k], x, y, 0, w, d, h)
for k, m in enumerate(M_GLASS):
    obj_from_bm(f"Part-Dieu Towers {k}", bgl[k], m)
bm = bmesh.new()
add_box(bm, 1300, -190, 0, 220, 70, 13)
roof(bm, 1300, -190, 13, 110, 35, 5, ridge=0.95)
obj_from_bm("Halles Paul Bocuse", bm, M_HALLES)

# Parc de la Tête d'Or and its lake
box("Tete d'Or Park", 1850, 1820, 0.0, 1100, 1150, 0.35, M_PARK)
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=1, radius2=1, depth=0.4,
                      matrix=Matrix.Translation((1750, 1900, 0.4)) @ Matrix.Diagonal((260, 150, 1, 1)))
obj_from_bm("Tete d'Or Lake", bm, M_LAKE)
bpk = bmesh.new()
random.seed(8)
for _ in range(260):
    x, y = random.uniform(1320, 2380), random.uniform(1260, 2380)
    if ((x - 1750) / 280) ** 2 + ((y - 1900) / 170) ** 2 < 1: continue
    r = random.uniform(7, 11)
    add_ico(bpk, (x, y, r * 1.5), r, 1)
obj_from_bm("Park Trees", bpk, M_TREE[2])


# ---------- on the water: a barge, a bateau-mouche and paddleboarders ----------
bhu, bca, bbo, bpa = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
for (x, y, L) in ((18, -620, 46), (-22, 520, 34), (690, -200, 52)):
    add_box(bhu, x, y, -0.4, 8, L, 2.4)
    add_box(bca, x, y + L * 0.1, 2.0, 6, L * 0.55, 3.2)
for (x, y) in ((-10, -470), (8, -455), (24, -1000), (-30, -150), (500, -1480), (560, -1500)):
    add_box(bbo, x, y, -0.2, 1.0, 4.2, 0.4)
    add_box(bpa, x, y, 0.2, 0.7, 0.7, 2.6)
    add_ico(bpa, (x, y, 3.1), 0.45, 1)
    add_box(bpa, x + 0.8, y + 0.4, 1.0, 0.15, 0.15, 3.6)
obj_from_bm("Barge Hulls", bhu, M_HULL)
obj_from_bm("Barge Cabins", bca, M_CABIN)
obj_from_bm("Paddleboards", bbo, M_BOARD)
obj_from_bm("Paddlers", bpa, M_PADDLER)


# ---------- far away: the Alps to the east, a crescent moon and peach clouds to the west ----------
ba, bsn = bmesh.new(), bmesh.new()
random.seed(77)
for i in range(26):
    y = -3200 + i * 260 + random.uniform(-80, 80)
    x = 4500 + random.uniform(-300, 300)
    h = random.uniform(260, 420) + (260 if 6 <= i <= 8 else 0)     # Mont Blanc's massif rises above the rest
    r = random.uniform(380, 560)
    add_cone(ba, x, y, -20, r, 0, h, 5, random.uniform(0, 1))
    add_cone(bsn, x - 4, y, h * 0.62, r * 0.38 + 2, 0, h * 0.38 + 6, 5, random.uniform(0, 1))
obj_from_bm("Alps Ridge", ba, M_ALPS)
obj_from_bm("Alps Snow Ridge", bsn, M_SNOW)

CAM = Vector((560.0, -600.0, 105.0))
MOON = Vector((-3100.0, 1700.0, 760.0))
fwd = (CAM - MOON).normalized(); rt = Vector((0, 0, 1)).cross(fwd).normalized(); up = fwd.cross(rt)
bmn = bmesh.new()
R = 95.0
outer = [(math.cos(a) * R, math.sin(a) * R) for a in [math.pi / 2 + math.pi * s / 16 for s in range(17)]]
inner = [(0.4 * R + math.cos(a) * R * 0.92, math.sin(a) * R * 0.92) for a in [1.5 * math.pi - math.pi * s / 16 for s in range(1, 16)]]
bmn.faces.new([bmn.verts.new(MOON + rt * px + up * py) for px, py in outer + inner])
obj_from_bm("Crescent Moon", bmn, M_MOON)

bcl = bmesh.new()
random.seed(31)
for (cx, cy, cz, n) in ((-3400, 400, 520, 7), (-2600, 2400, 620, 6), (-3800, -1200, 460, 8), (-1800, 3200, 700, 5)):
    for k in range(n):
        r = random.uniform(70, 140)
        bmesh.ops.create_icosphere(bcl, subdivisions=1, radius=1.0, matrix=Matrix.Translation(
            (cx + random.uniform(-300, 300), cy + random.uniform(-220, 220), cz + random.uniform(-30, 30))) @ Matrix.Diagonal((r * 1.6, r * 1.6, r * 0.4, 1)))
obj_from_bm("Peach Clouds", bcl, M_CLOUD)
print("Lyon scene built")

# ---------- sky ----------
world = bpy.data.worlds.new("Lyon Sky")
scene.world = world
try:
    world.use_nodes = True
except Exception:
    pass
wn = world.node_tree.nodes; wl = world.node_tree.links
for nd in list(wn):
    wn.remove(nd)
bgn = wn.new("ShaderNodeBackground"); bgn.inputs["Color"].default_value = lin("#E9A58E"); bgn.inputs["Strength"].default_value = 1.0
out = wn.new("ShaderNodeOutputWorld"); wl.new(bgn.outputs[0], out.inputs[0])


def sun(name, direction, color, strength, angle=2):
    ld = bpy.data.lights.new(name, "SUN"); ld.energy = strength; ld.color = lin(color)[:3]
    ld.angle = math.radians(angle)
    o = link(bpy.data.objects.new(name, ld))
    o.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
    return o


sun("Dusk Glow", (0.8, -0.3, -0.35), "#FFB38A", 2.0, 4)
sun("Lavender Fill", (-0.6, 0.6, -0.6), "#A3A0E8", 1.0, 30)

# ---------- camera ----------
cd = bpy.data.cameras.new("Lyon Camera")
cd.lens = 26; cd.clip_end = 14000; cd.sensor_fit = "HORIZONTAL"
cam = link(bpy.data.objects.new("Lyon Camera", cd))
target = link(bpy.data.objects.new("Lyon Camera Target", None))
tcon = cam.constraints.new("TRACK_TO")
tcon.target = target; tcon.track_axis = "TRACK_NEGATIVE_Z"; tcon.up_axis = "UP_Y"
cam.location = CAM; cam.keyframe_insert("location", frame=1)
cam.location = CAM + Vector((-4, 4, 1)); cam.keyframe_insert("location", frame=240)
target.location = (-320.0, 220.0, 55.0); target.keyframe_insert("location", frame=1)
target.location = (-318.0, 222.0, 56.0); target.keyframe_insert("location", frame=240)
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
            sp.clip_end = 14000
            try:
                sp.shading.use_compositor = "CAMERA"
            except Exception:
                pass
print("Lyon Dusk ready")
