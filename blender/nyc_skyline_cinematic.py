# Low poly New York skyline at dusk - cinematic version
import bpy, bmesh, math, random
from mathutils import Matrix, Vector

random.seed(7)
scene = bpy.context.scene

# ---------- clear scene ----------
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
for c in list(bpy.data.collections):
    if c.name.startswith("NYC"):
        bpy.data.collections.remove(c)
for coll in (bpy.data.meshes, bpy.data.curves, bpy.data.materials,
             bpy.data.cameras, bpy.data.lights):
    for b in list(coll):
        if b.users == 0:
            coll.remove(b)

col = bpy.data.collections.new("NYC Skyline")
scene.collection.children.link(col)

def link(o):
    col.objects.link(o)
    return o

def lin(h):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1.0,)

# ---------- palette ----------
SKY_TOP, SKY_MID, SKY_MAUVE, SKY_HORIZON = "#1B2A63", "#3F56A6", "#9A78A8", "#F4A167"
WALL_A, WALL_B, WALL_C = "#1A2448", "#22305C", "#151D3C"
WINDOW = "#FFD88A"
BRIDGE, BRIDGE_DARK = "#7A4E37", "#2B2236"
WATER, GLOW = "#16204A", "#F6AE62"

# ---------- materials ----------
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

M_WALLS = [mat_building("Building Navy", WALL_A, 0.32, 3.5),
           mat_building("Building Blue", WALL_B, 0.25, 3.5),
           mat_building("Building Deep", WALL_C, 0.4, 3.5)]
M_OWT = mat_building("One WTC", "#1C2A55", 0.6, 4.5)
M_CROWN = mat_basic("Chrysler Crown", "#C9C3B8", 0.3, WINDOW, 1.5, 0.6)
M_ROOF = mat_basic("Roof Dark", "#10162E", 0.9)
M_BRIDGE = mat_basic("Bridge Stone", BRIDGE, 0.9)
M_DECK = mat_basic("Bridge Deck", BRIDGE_DARK, 0.9)
M_CABLE = mat_basic("Bridge Cable", "#3A2C38", 0.6)
M_LIGHT = mat_basic("Warm Lights", WINDOW, 0.5, WINDOW, 12.0)
M_WATER = mat_basic("Water", WATER, 0.18, metallic=0.2)
M_GLOW = mat_basic("Water Glow", GLOW, 0.5, GLOW, 2.2)
M_LAND = mat_basic("Land", "#0F1530", 0.95)
M_SHORE = mat_basic("Shore Edge", "#B8703F", 0.8, "#B8703F", 0.6)
M_TREE = mat_basic("Trees", "#141C3A", 0.95)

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

# ---------- landmarks ----------
def one_wtc(x, y):
    bm = bmesh.new()
    add_box(bm, 0, 0, 0, 4.6, 4.6, 3.0)                   # podium
    s, h, r = 2.1, 33.0, 2.1
    verts = [bm.verts.new(v) for v in (
        (-s, -s, 3), (s, -s, 3), (s, s, 3), (-s, s, 3),
        (r, 0, 3 + h), (0, r, 3 + h), (-r, 0, 3 + h), (0, -r, 3 + h))]
    bmesh.ops.convex_hull(bm, input=verts)
    o = obj_from_bm("One World Trade", bm, M_OWT)
    o.location = (x, y, 0)
    bm = bmesh.new()
    add_box(bm, 0, 0, 36, 1.6, 1.6, 0.8)
    add_cone(bm, 0, 0, 36.8, 0.22, 0.04, 10.0, 6)
    o2 = obj_from_bm("One World Trade Spire", bm, M_ROOF)
    o2.location = (x, y, 0)

def empire_state(x, y):
    bm = bmesh.new()
    add_box(bm, 0, 0, 0, 6.5, 4.6, 5.5)
    add_box(bm, 0, 0, 5.5, 4.8, 3.4, 15.0)
    add_box(bm, 0, 0, 20.5, 3.4, 2.5, 4.0)
    add_box(bm, 0, 0, 24.5, 2.0, 1.6, 2.5)
    o = obj_from_bm("Empire State", bm, M_WALLS[1]); o.location = (x, y, 0)
    bm = bmesh.new()
    add_cone(bm, 0, 0, 27.0, 0.75, 0.35, 2.4, 8, 0)
    add_cone(bm, 0, 0, 29.4, 0.35, 0.03, 5.5, 6, 0)
    o2 = obj_from_bm("Empire State Spire", bm, M_ROOF); o2.location = (x, y, 0)

def chrysler(x, y):
    bm = bmesh.new()
    add_box(bm, 0, 0, 0, 4.0, 4.0, 19.0)
    add_box(bm, 0, 0, 19.0, 3.0, 3.0, 2.5)
    o = obj_from_bm("Chrysler", bm, M_WALLS[2]); o.location = (x, y, 0)
    bm = bmesh.new()
    for i, (r1, r2, h) in enumerate(((1.6, 1.25, 1.4), (1.25, 0.9, 1.4), (0.9, 0.55, 1.4))):
        add_cone(bm, 0, 0, 21.5 + i * 1.4, r1, r2, h, 8, math.pi / 8)
    add_cone(bm, 0, 0, 25.7, 0.55, 0.03, 5.0, 8, math.pi / 8)
    o2 = obj_from_bm("Chrysler Crown", bm, M_CROWN); o2.location = (x, y, 0)

one_wtc(-4.0, 22.0)
empire_state(9.0, 34.0)
chrysler(17.0, 40.0)

# ---------- filler buildings ----------
ROOFS = []
def generic(name, x, y, w, d, h):
    mat = random.choice(M_WALLS)
    rot = random.choice((0.0, 0.0, 0.0, random.uniform(-0.25, 0.25)))
    bm = bmesh.new()
    add_box(bm, 0, 0, 0, w, d, h)
    style = random.random()
    top = h
    if style < 0.35 and h > 9:                         # setbacks
        for k in range(random.randint(1, 2)):
            f = 0.72 - 0.15 * k
            hh = h * random.uniform(0.12, 0.22)
            add_box(bm, 0, 0, top, w * f, d * f, hh); top += hh
    o = obj_from_bm(name, bm, mat)
    o.location = (x, y, 0); o.rotation_euler.z = rot
    if style <= 0.6 and 5 < h < 18:
        ROOFS.append((x, y, top, min(w, d)))
    if style > 0.8 and h > 8:                          # pyramid roof
        bm = bmesh.new(); add_cone(bm, 0, 0, top, min(w, d) * 0.6, 0.0, min(w, d) * 0.6)
        r = obj_from_bm(name + " Roof", bm, M_ROOF); r.location = (x, y, 0); r.rotation_euler.z = rot
    elif style > 0.6:                                  # rooftop box + antenna
        bm = bmesh.new(); add_box(bm, 0, 0, top, w * 0.35, d * 0.35, 0.8)
        if random.random() < 0.5:
            add_box(bm, 0, 0, top + 0.8, 0.12, 0.12, random.uniform(1.5, 3.5))
        r = obj_from_bm(name + " Roof", bm, M_ROOF); r.location = (x, y, 0); r.rotation_euler.z = rot

keep_clear = [(-4.0, 22.0, 4.0), (9.0, 34.0, 4.5), (17.0, 40.0, 3.5), (13.0, 46.0, 5.0)]   # last: Grand Central
def clear_of_landmarks(x, y):
    return all(math.hypot(x - lx, y - ly) > r for lx, ly, r in keep_clear)

rows = [  # y range, height range, gap
    ((10.0, 15.0), (3.5, 9.0)),
    ((15.0, 24.0), (6.0, 16.0)),
    ((24.0, 34.0), (9.0, 22.0)),
    ((34.0, 48.0), (10.0, 26.0)),
    ((48.0, 72.0), (8.0, 24.0)),            # midtown north, out to Central Park
]
n = 0
for (y0, y1), (h0, h1) in rows:
    x = -110.0 if y0 < 48 else -60.0
    while x < (110.0 if y0 < 48 else 60.0):
        w = random.uniform(2.4, 5.5); d = random.uniform(2.4, 5.0)
        y = random.uniform(y0, y1)
        if clear_of_landmarks(x, y):
            h = random.uniform(h0, h1)
            if abs(x + 4.0) < 7 and y < 22:        # keep One WTC readable
                h = min(h, 13.0)
            if abs(x) > 45:                         # lower toward the edges of the island
                h *= random.uniform(0.45, 0.75)
            generic(f"Building {n:03d}", x, y, w, d, h); n += 1
        x += w * random.uniform(0.75, 1.15)

# ---------- ground, shore, trees, street lights ----------
box("Land", 0, 166, -1.0, 560, 320, 1.4, M_LAND)
box("Shore Edge", 0, 6.0, 0.2, 200, 0.35, 0.3, M_SHORE)
bm = bmesh.new()
for i in range(70):
    x = random.uniform(-45, 45); y = random.uniform(7.0, 10.0)
    if -1 < x - (-32) < 0: continue
    r = random.uniform(0.9, 1.7)
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r,
        matrix=Matrix.Translation((x, y, 0.4 + r * 0.7)) @ Matrix.Diagonal((1, 1, 0.85, 1)))
obj_from_bm("Trees", bm, M_TREE)
bm = bmesh.new()
for i in range(36):
    x = -45 + i * 2.6 + random.uniform(-0.3, 0.3)
    add_ico(bm, (x, 6.6, 1.3), 0.13)
obj_from_bm("Street Lights", bm, M_LIGHT)

# ---------- water ----------
bm = bmesh.new()
bmesh.ops.create_grid(bm, x_segments=90, y_segments=50, size=1.0)
for v in bm.verts:
    v.co.x *= 280; v.co.y = v.co.y * 140 - 134
    v.co.z = random.uniform(-0.07, 0.07)
obj_from_bm("Water", bm, M_WATER)
bm = bmesh.new()
for i in range(110):
    y = 5.4 - abs(random.gauss(0, 12))
    if y < -40: continue
    x = random.uniform(-40, 40)
    l = random.uniform(0.4, 2.6) * (1 + (y + 40) / 60)
    add_box(bm, x, y, 0.06, l, 0.12 + random.uniform(0, 0.1), 0.02)
obj_from_bm("Water Reflections", bm, M_GLOW)

# ---------- Brooklyn Bridge ----------
P1 = Vector((-40.0, 7.0, 0.0))
T1 = Vector((13.0, -22.0, 0.0))                      # near (Brooklyn) tower
DIR = (P1 - T1).normalized(); ANG = math.atan2(DIR.y, DIR.x)
P0 = T1 - DIR * 42.0                                  # deck lands on the Brooklyn bank
D = P1 - P0; LB = D.length
PERP = Vector((-DIR.y, DIR.x, 0.0))
DECK_Z = 7.0
TOP = DECK_Z + 13.0
S1, S2 = 42.0, 42.0 + 31.0
SIDE = 2.5

def at(s, v=0.0, z=0.0):
    p = P0 + DIR * s + PERP * v
    return Vector((p.x, p.y, z))

mid = at(LB / 2)
box("Bridge Deck", mid.x, mid.y, DECK_Z - 0.8, LB, 7.2, 0.8, M_DECK, ANG)
box("Bridge Rail L", mid.x + PERP.x * 3.5, mid.y + PERP.y * 3.5, DECK_Z, LB, 0.15, 0.5, M_DECK, ANG)
box("Bridge Rail R", mid.x - PERP.x * 3.5, mid.y - PERP.y * 3.5, DECK_Z, LB, 0.15, 0.5, M_DECK, ANG)

def bridge_tower(name, s):
    bm = bmesh.new()
    add_box(bm, 0, 0, -1.0, 4.0, 8.4, 4.0)               # pier
    for v in (-SIDE, SIDE):
        add_box(bm, 0, v, 3.0, 2.6, 2.2, TOP - 3.0)           # legs
    add_box(bm, 0, 0, TOP - 2.0, 2.6, 7.4, 2.2)               # top beam
    add_box(bm, 0, 0, TOP + 0.2, 2.9, 7.7, 0.35)              # cornice
    # pointed (gothic) arch: two corner wedges under the top beam
    inner = SIDE - 1.1
    for sgn in (-1, 1):
        tri = [(sgn * inner, TOP - 5.0), (sgn * inner, TOP - 2.0), (0.0, TOP - 2.0)]
        vs = [bm.verts.new((u, v, z)) for u in (-1.2, 1.2) for v, z in tri]
        bmesh.ops.convex_hull(bm, input=vs)
    o = obj_from_bm(name, bm, M_BRIDGE)
    p = at(s); o.location = (p.x, p.y, 0); o.rotation_euler.z = ANG

bridge_tower("Bridge Tower Near", S1)
bridge_tower("Bridge Tower Far", S2)

def cable_z(s):
    top = TOP
    if s <= S1:
        u = s / S1; return DECK_Z + 0.6 + (top - DECK_Z - 0.6) * u * u
    if s >= S2:
        u = (LB - s) / (LB - S2); return DECK_Z + 0.6 + (top - DECK_Z - 0.6) * u * u
    m = (S1 + S2) / 2; hw = (S2 - S1) / 2
    return DECK_Z + 1.4 + (top - DECK_Z - 1.4) * ((s - m) / hw) ** 2

def curve_obj(name, splines, depth, mat):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"
    cu.bevel_depth = depth; cu.bevel_resolution = 0
    for pts in splines:
        sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
        for i, p in enumerate(pts):
            sp.points[i].co = (p.x, p.y, p.z, 1.0)
    cu.materials.append(mat)
    return link(bpy.data.objects.new(name, cu))

steps = [i * 0.8 for i in range(int(LB / 0.8) + 1)]
main = [[at(s, v, cable_z(s)) for s in steps] for v in (-SIDE, SIDE)]
curve_obj("Main Cables", main, 0.09, M_CABLE)

hangers = []
s = 1.0
while s < LB - 1.0:
    if abs(s - S1) > 1.6 and abs(s - S2) > 1.6:
        for v in (-SIDE, SIDE):
            hangers.append([at(s, v, DECK_Z), at(s, v, cable_z(s))])
    s += 1.1
curve_obj("Suspender Cables", hangers, 0.025, M_CABLE)

bm = bmesh.new()
s = 0.5
while s < LB:
    for v in (-3.5, 3.5):
        add_ico(bm, at(s, v, DECK_Z + 0.65), 0.16)
    s += 1.7
s = 1.0
while s < LB:
    if abs(s - S1) > 1.5 and abs(s - S2) > 1.5:
        for v in (-SIDE, SIDE):
            add_ico(bm, at(s, v, cable_z(s) + 0.1), 0.13)
    s += 2.3
obj_from_bm("Bridge Lights", bm, M_LIGHT)

# ---------- world sky gradient ----------
world = scene.world or bpy.data.worlds.new("World")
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
ramp = wn.new("ShaderNodeValToRGB")
wl.new(sx.outputs[2], ramp.inputs[0])
cr = ramp.color_ramp
cr.elements[0].position = 0.06; cr.elements[0].color = lin(SKY_HORIZON)
cr.elements[1].position = 0.75; cr.elements[1].color = lin(SKY_TOP)
e = cr.elements.new(0.2); e.color = lin(SKY_MAUVE)
e = cr.elements.new(0.4); e.color = lin(SKY_MID)
bg = wn.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = 1.0
wl.new(ramp.outputs["Color"], bg.inputs["Color"])
out = wn.new("ShaderNodeOutputWorld"); wl.new(bg.outputs[0], out.inputs[0])

# ==================== CINEMATIC LAYER ====================

# ---------- classic NYC rooftop water towers ----------
M_WOOD = mat_basic("Water Tower Wood", "#3A2A2E", 0.9)
bm = bmesh.new()
random.shuffle(ROOFS)
for (x, y, top, size) in ROOFS[:22]:
    r = random.uniform(0.45, 0.65)
    ox, oy = x + random.uniform(-0.25, 0.25) * size, y + random.uniform(-0.25, 0.25) * size
    for lx, ly in ((-r * 0.6, -r * 0.6), (r * 0.6, -r * 0.6), (r * 0.6, r * 0.6), (-r * 0.6, r * 0.6)):
        add_box(bm, ox + lx, oy + ly, top, 0.08, 0.08, 0.9)
    add_cone(bm, ox, oy, top + 0.9, r, r, 1.3, 8, 0)
    add_cone(bm, ox, oy, top + 2.2, r * 1.08, 0.0, 0.55, 8, 0)
obj_from_bm("Water Towers", bm, M_WOOD)

# ---------- hazy distant skyline layers ----------
M_FAR = mat_building("Far Buildings", "#26336A", 0.18, 2.0)
for i in range(170):
    x = random.uniform(-220, 220); y = random.uniform(118, 260)
    if abs(x) < 30 and y < 120: continue
    w = random.uniform(3, 7); h = random.uniform(8, 30)
    box(f"Far Building {i:02d}", x, y, 0, w, w * random.uniform(0.7, 1.2), h, M_FAR)

# ---------- low poly clouds lit by the sunset ----------
m, b = new_mat("Sunset Clouds")
b.inputs["Base Color"].default_value = lin("#B98AA0")
b.inputs["Roughness"].default_value = 1.0
b.inputs["Emission Color"].default_value = lin("#F7A57A")
b.inputs["Emission Strength"].default_value = 0.9
M_CLOUD = m
bm = bmesh.new()
for i in range(18):
    cx = random.uniform(-320, 320); cy = random.uniform(380, 520); cz = random.uniform(40, 110)
    for k in range(random.randint(2, 4)):
        r = random.uniform(8, 16)
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r,
            matrix=Matrix.Translation((cx + random.uniform(-30, 30), cy + random.uniform(-10, 10), cz + random.uniform(-3, 4)))
                   @ Matrix.Diagonal((random.uniform(2.2, 3.4), 1.0, random.uniform(0.12, 0.2), 1)))
obj_from_bm("Clouds", bm, M_CLOUD)

# ---------- moon and first stars ----------
M_MOON = mat_basic("Moon", "#FFF3D6", 0.5, "#FFF3D6", 6.0)
bm = bmesh.new()
add_ico(bm, (-150.0, 420.0, 190.0), 7.0, 2)
obj_from_bm("Moon", bm, M_MOON)
M_STAR = mat_basic("Stars", "#FFFFFF", 0.5, "#DCE4FF", 3.0)
bm = bmesh.new()
for i in range(70):
    az = random.uniform(-1.3, 1.3); el = random.uniform(0.42, 1.2)
    d = 600.0
    add_ico(bm, (math.sin(az) * math.cos(el) * d, math.cos(az) * math.cos(el) * d, math.sin(el) * d),
            random.uniform(0.6, 1.4), 1)
obj_from_bm("Stars", bm, M_STAR)

# ---------- a ferry crossing the river ----------
M_HULL = mat_basic("Ferry Hull", "#D8D2C8", 0.7)
M_FERRY_DARK = mat_basic("Ferry Dark", "#1A1F38", 0.8)
bm = bmesh.new()
verts = [bm.verts.new(v) for v in (
    (-4.5, -1.3, 0.0), (4.0, -1.3, 0.0), (5.6, 0, 0.0), (4.0, 1.3, 0.0), (-4.5, 1.3, 0.0),
    (-4.7, -1.4, 1.1), (4.2, -1.4, 1.1), (6.1, 0, 1.1), (4.2, 1.4, 1.1), (-4.7, 1.4, 1.1))]
bmesh.ops.convex_hull(bm, input=verts)
hull = obj_from_bm("Ferry Hull", bm, M_HULL)
bm = bmesh.new()
add_box(bm, -0.5, 0, 1.1, 7.0, 2.2, 1.1)
add_box(bm, 0.2, 0, 2.2, 3.6, 1.8, 0.9)
add_box(bm, 0.2, 0, 3.1, 0.35, 0.35, 1.0)
cabin = obj_from_bm("Ferry Cabin", bm, M_FERRY_DARK)
bm = bmesh.new()
for i in range(9):
    for side in (-1.12, 1.12):
        add_box(bm, -3.6 + i * 0.75, side, 1.45, 0.45, 0.05, 0.35)
for i in range(4):
    for side in (-0.92, 0.92):
        add_box(bm, -1.1 + i * 0.75, side, 2.45, 0.45, 0.05, 0.3)
add_ico(bm, (0.2, 0, 4.2), 0.18)
fwin = obj_from_bm("Ferry Windows", bm, M_LIGHT)
ferry = link(bpy.data.objects.new("Ferry", None))
for o in (hull, cabin, fwin):
    o.parent = ferry
ferry.location = (-14.0, -20.0, 0.0)
ferry.rotation_euler.z = math.radians(8)
ferry.keyframe_insert("location", frame=1)
ferry.location = (-4.0, -18.6, 0.0)
ferry.keyframe_insert("location", frame=240)
bm = bmesh.new()
for i in range(14):
    add_box(bm, -6.5 - i * 1.1, random.uniform(-0.8, 0.8), 0.04, random.uniform(0.5, 1.4), 0.12, 0.02)
wake = obj_from_bm("Ferry Wake Glow", bm, M_GLOW)
wake.parent = ferry

# ---------- sharper water, real reflections ----------
wb = M_WATER.node_tree.nodes.get("Principled BSDF")
wb.inputs["Roughness"].default_value = 0.08
wb.inputs["Metallic"].default_value = 0.0
try:
    wb.inputs["Specular IOR Level"].default_value = 0.8
except Exception:
    pass

# ---------- atmosphere: low river haze lit by the sunset ----------
m = bpy.data.materials.new("River Haze")
try:
    m.use_nodes = True
except Exception:
    pass
HN = m.node_tree.nodes; HL = m.node_tree.links.new
for nd in list(HN):
    HN.remove(nd)
hgeo = HN.new("ShaderNodeNewGeometry")
hsep = HN.new("ShaderNodeSeparateXYZ"); HL(hgeo.outputs["Position"], hsep.inputs[0])
hmap = HN.new("ShaderNodeMapRange")
HL(hsep.outputs[2], hmap.inputs["Value"])
hmap.inputs["From Min"].default_value = 0.0; hmap.inputs["From Max"].default_value = 30.0
hmap.inputs["To Min"].default_value = 0.0045; hmap.inputs["To Max"].default_value = 0.0
hv = HN.new("ShaderNodeVolumePrincipled")
hv.inputs["Color"].default_value = lin("#B3B4DA")
hv.inputs["Anisotropy"].default_value = 0.6
HL(hmap.outputs[0], hv.inputs["Density"])
hout = HN.new("ShaderNodeOutputMaterial"); HL(hv.outputs[0], hout.inputs["Volume"])
haze = box("River Haze", 0, 0, -0.5, 260, 240, 46, m)
haze.display_type = "WIRE"
haze.hide_select = True
bg.inputs["Strength"].default_value = 1.1

# ---------- Brooklyn bank in the foreground ----------
bk = box("Brooklyn Bank", 0, 0, -1.0, 110, 80, 1.6, M_LAND, 0)
bk.location = (P0.x + 30, P0.y - 18, -1.0); bk.rotation_euler.z = ANG + math.pi / 2
bm = bmesh.new()
for i in range(40):
    p = P0 + Vector((random.uniform(-14, 30), random.uniform(-20, 6), 0))
    if p.y > P0.y + 4: continue
    r = random.uniform(1.0, 2.0)
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r,
        matrix=Matrix.Translation((p.x, p.y, 0.6 + r * 0.7)) @ Matrix.Diagonal((1, 1, 0.85, 1)))
obj_from_bm("Brooklyn Trees", bm, M_TREE)

# ---------- Grand Central Terminal, next to the Chrysler Building ----------
M_GC = mat_basic("Grand Central Stone", "#B9A98C", 0.85)
M_GC_WIN = mat_basic("Grand Central Windows", WINDOW, 0.4, WINDOW, 6.0)
GX, GY = 13.0, 46.0
bs, bw = bmesh.new(), bmesh.new()
add_box(bs, GX, GY, 0, 9.0, 5.0, 4.2)                     # main hall
add_box(bs, GX, GY - 2.6, 4.2, 9.4, 0.5, 0.5)              # cornice
add_box(bs, GX, GY - 2.6, 4.7, 2.6, 0.4, 1.0)              # clock and statue group
add_ico(bs, (GX, GY - 2.85, 5.1), 0.35)
for k in (-2.6, 0.0, 2.6):                                 # the three tall arched windows
    add_box(bw, GX + k, GY - 2.55, 1.0, 1.6, 0.1, 2.6)
obj_from_bm("Grand Central Terminal", bs, M_GC)
obj_from_bm("Grand Central Windows", bw, M_GC_WIN)

# ---------- Central Park, at the north end of the extended island ----------
M_PARK = mat_basic("Central Park Lawn", "#16243A", 0.95)
M_POND = mat_basic("Central Park Pond", "#2B3E78", 0.15)
box("Central Park", 0, 95, 0, 40, 44, 0.45, M_PARK)
box("The Reservoir", 4, 104, 0.3, 14, 9, 0.2, M_POND)
bm = bmesh.new()
for i in range(160):
    x = random.uniform(-19, 19); y = random.uniform(74, 116)
    if abs(x - 4) < 8 and abs(y - 104) < 5.5: continue
    r = random.uniform(0.9, 1.6)
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r,
        matrix=Matrix.Translation((x, y, 0.5 + r * 0.7)) @ Matrix.Diagonal((1, 1, 0.85, 1)))
obj_from_bm("Central Park Trees", bm, M_TREE)
k = 0
for side in (-1, 1):                                      # apartment walls on both sides of the park
    y = 74.0
    while y < 117:
        w = random.uniform(3, 5)
        generic(f"Park Side {k:03d}", side * random.uniform(23, 26), y, random.uniform(3, 5), w, random.uniform(10, 24)); k += 1
        y += w * 1.05
y = -24.0                                                 # and along the far end
while y < 24:
    w = random.uniform(3, 5)
    generic(f"Park End {k:03d}", y, 120, w, random.uniform(3, 5), random.uniform(10, 22)); k += 1
    y += w * 1.05

# ---------- Statue of Liberty on Liberty Island ----------
M_COPPER = mat_basic("Liberty Copper", "#79B39E", 0.6, "#79B39E", 0.25)
M_FORT = mat_basic("Fort Wood Granite", "#8C7E86", 0.85)
M_TORCH = mat_basic("Liberty Torch", WINDOW, 0.3, WINDOW, 14.0)
LX, LY = -40.0, -4.0
bf, bc, bt = bmesh.new(), bmesh.new(), bmesh.new()
add_cone(bf, LX, LY, -0.5, 7.5, 7.0, 1.4, 8, math.pi / 8)          # island and star fort
add_cone(bf, LX, LY, 0.9, 4.2, 4.0, 1.2, 8, 0)
add_box(bf, LX, LY, 2.1, 2.6, 2.6, 3.2)                            # pedestal
add_box(bf, LX, LY, 5.3, 2.0, 2.0, 0.5)
add_cone(bc, LX, LY, 5.8, 0.95, 0.55, 3.4, 7, 0)                   # robe
add_ico(bc, (LX, LY, 9.6), 0.45)                                   # head
for k in range(7):                                                 # crown rays
    a = -math.pi / 2 + (k - 3) * 0.32
    add_cone(bc, LX + math.cos(a) * 0.42, LY + math.sin(a) * 0.42, 9.8, 0.1, 0.0, 0.55, 3, 0)
add_box(bc, LX + 0.9, LY, 8.6, 0.3, 0.3, 2.3)                       # raised arm
add_cone(bc, LX + 0.98, LY, 10.9, 0.18, 0.32, 0.45, 6, 0)           # torch cup
add_box(bc, LX - 0.55, LY - 0.2, 7.4, 0.25, 0.6, 0.9)               # tablet
add_ico(bt, (LX + 0.98, LY, 11.55), 0.26)                           # flame
obj_from_bm("Liberty Island", bf, M_FORT)
obj_from_bm("Statue of Liberty", bc, M_COPPER)
obj_from_bm("Liberty Torch", bt, M_TORCH)

# ---------- lights ----------
def sun(name, direction, color, strength, angle=5):
    ld = bpy.data.lights.new(name, "SUN"); ld.energy = strength; ld.color = lin(color)[:3]
    ld.angle = math.radians(angle)
    o = link(bpy.data.objects.new(name, ld))
    o.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
    return o

sun("Sunset Key", (0.25, -1.0, -0.06), "#FF8F4F", 5.0, 3)
sun("Sky Fill", (0.35, 1.0, -0.55), "#6F84E0", 0.6, 20)
# warm city glow bouncing off the haze above Manhattan
ad = bpy.data.lights.new("City Glow", "AREA"); ad.energy = 40000; ad.size = 80
ad.color = lin("#FFB56B")[:3]
glow = link(bpy.data.objects.new("City Glow", ad))
glow.location = (0.0, 30.0, 2.0); glow.rotation_euler = (math.radians(180), 0, 0)

# ---------- camera: anamorphic widescreen with a slow push-in ----------
cd = bpy.data.cameras.new("Camera")
cd.lens = 26
cd.clip_end = 3000
cd.shift_y = 0.08
cd.sensor_fit = "HORIZONTAL"
cam = link(bpy.data.objects.new("Camera", cd))
target = link(bpy.data.objects.new("Camera Target", None))
target.location = (2.0, 20.0, 11.0)
tc_con = cam.constraints.new("TRACK_TO")
tc_con.target = target; tc_con.track_axis = "TRACK_NEGATIVE_Z"; tc_con.up_axis = "UP_Y"
cam.location = (1.0, -74.0, 3.0)
cam.keyframe_insert("location", frame=1)
cam.location = (4.0, -64.0, 3.8)
cam.keyframe_insert("location", frame=240)
target.keyframe_insert("location", frame=1)
target.location = (1.0, 20.0, 11.6)
target.keyframe_insert("location", frame=240)
for ob in (cam, target, ferry):
    ad_ = ob.animation_data
    if ad_ and ad_.action:
        try:
            for fc in ad_.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"; kp.easing = "EASE_IN_OUT"
        except Exception:
            pass
scene.camera = cam
scene.frame_start, scene.frame_end = 1, 240
scene.frame_set(1)
scene.render.resolution_x = 1920
scene.render.resolution_y = 804
scene.render.fps = 24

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
                  ("volumetric_samples", 96), ("use_volumetric_shadows", True),
                  ("use_bloom", True)):
    try:
        setattr(ee, attr, val)
    except Exception:
        pass
try:
    ee.ray_tracing_options.resolution_scale = "1"
except Exception:
    pass
try:
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
except Exception:
    pass

# ---------- compositor: bloom, lens fringing, vignette, grade ----------
try:
    tree = bpy.data.node_groups.new("Cinematic Grade", "CompositorNodeTree")
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    scene.compositing_node_group = tree
    T = tree.nodes; TL = tree.links.new
    rl = T.new("CompositorNodeRLayers"); rl.location = (-900, 0)
    gl = T.new("CompositorNodeGlare"); gl.location = (-650, 0)
    TL(rl.outputs["Image"], gl.inputs["Image"])
    try:
        gl.inputs["Type"].default_value = "Bloom"
    except Exception:
        pass
    for k, v in (("Threshold", 0.8), ("Strength", 0.55), ("Size", 0.7), ("Quality", "High")):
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
    try:
        cb.inputs["Type"].default_value = "Lift/Gamma/Gain"
    except Exception:
        pass
    for k, v in (("Lift", (0.97, 0.99, 1.06, 1)), ("Gain", (1.05, 1.0, 0.95, 1))):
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
    mx.inputs[0].default_value = 0.55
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
            sp.clip_end = 2000
            try:
                sp.shading.use_compositor = "CAMERA"
            except Exception:
                pass
print("NYC skyline (cinematic) built:", n, "filler buildings")
