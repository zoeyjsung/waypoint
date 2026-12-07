# Low poly Seoul at blue hour: Gwanghwamun, Gyeongbokgung, Bukchon, Namsan (companion to the other city scenes)
# Builds into its own scene, "Seoul Blue Hour", so other scenes in the file are untouched.
import bpy, bmesh, math, random
from mathutils import Matrix, Vector

random.seed(82)

# ---------- fresh scene ----------
old = bpy.data.scenes.get("Seoul Blue Hour")
if old:
    for o in list(old.collection.all_objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(old.collection.children_recursive):
        bpy.data.collections.remove(c)
    bpy.data.scenes.remove(old)
scene = bpy.data.scenes.new("Seoul Blue Hour")
try:
    bpy.context.window.scene = scene
except Exception:
    pass

col = bpy.data.collections.new("Seoul")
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

# ---------- palette: cobalt blue hour, pink walls, yellow tile ends (from the hanok and Seoul Light posters) ----------
SKY = ["#F7A7BE", "#E58CC0", "#A777D8", "#5C5ED8", "#3440BE", "#232A93"]
M_ROOF = mat_basic("Giwa Roof Tiles", "#2C35A3", 0.6)
M_ROOF_LIT = mat_basic("Giwa Roof Lit", "#4A55D0", 0.6)
M_TILE_END = mat_basic("Tile Ends", "#F6C96B", 0.5, "#F6C96B", 0.6)
M_BEAM = mat_basic("Dancheong Beams", "#3A46C4", 0.7)
M_POST = mat_basic("Red Posts", "#E2566E", 0.7)
M_WALL = mat_basic("Hanok Walls", "#F7D5E0", 0.85)
M_WALL2 = mat_basic("Hanok Walls Pink", "#F2A9C0", 0.85)
M_PAPER = mat_basic("Paper Doors", "#FFE2B8", 0.6, "#FFD9A0", 2.2)
M_STONE = mat_basic("Granite", "#E7B6C6", 0.9)
M_STONE_D = mat_basic("Granite Shade", "#B88AB4", 0.9)
M_PLAZA = mat_basic("Plaza Paving", "#E9A6BD", 0.85)
M_ROAD = mat_basic("Sejong-daero", "#5A4FA8", 0.9)
M_LINE = mat_basic("Road Lines", "#F6C96B", 0.6)
M_GLOW_C = mat_basic("Gate Glow Cyan", "#8FE3FF", 0.4, "#8FE3FF", 5.0)
M_GLOW_P = mat_basic("Gate Glow Pink", "#FF9FD0", 0.4, "#FF9FD0", 5.0)
M_BRONZE = mat_basic("Statue Bronze", "#5B4FA6", 0.5, metallic=0.3)
M_GOLD = mat_basic("Sejong Gold", "#F2C25E", 0.4, "#F2C25E", 0.4, metallic=0.5)
M_BLOSSOM = mat_basic("Magnolia Blossom", "#FFC3DA", 0.8, "#FFC3DA", 0.35)
M_BLOSSOM2 = mat_basic("Cherry Blossom", "#F48FB6", 0.8)
M_TRUNK = mat_basic("Trunks", "#3A2F6E", 0.9)
M_PINE = mat_basic("Pines", "#2E3F8F", 0.9)
M_HILL = [mat_basic(f"Hill {i}", c, 0.95) for i, c in enumerate(("#4A3FA6", "#5E4FBA", "#7A62C8", "#9876D0"))]
M_WATER = mat_basic("Cheonggyecheon", "#3B48B8", 0.05)
M_STEP = mat_basic("Stepping Stones", "#F0C2D2", 0.9)
M_BUTTERFLY = [mat_basic(f"Butterfly {i}", c, 0.4, c, 6.0) for i, c in enumerate(("#9FF0FF", "#FFB0E0", "#C6FF9F"))]
M_TOWERS = [mat_building(f"Tower {i}", c, 0.4, 4.0) for i, c in enumerate(("#6C7BE8", "#8C6CD8", "#E37DB0", "#5A9AE0"))]
M_LOWRISE = [mat_building(f"Low Rise {i}", c, 0.3, 3.0) for i, c in enumerate(("#F2A9C0", "#C98BD6", "#E8C1D8"))]
M_BRICK = mat_facade("Seoul Station Brick", "#D9607A", 0.9, 1.6, 0.3, "#3A2A6A")
M_DOME = mat_basic("Station Dome", "#3D9FB0", 0.5)
M_NTOWER = mat_basic("N Seoul Tower", "#F4EEF8", 0.5)
M_NTOWER_RED = mat_basic("N Tower Red", "#E2566E", 0.5, "#E2566E", 1.5)
M_NEON = [mat_basic(f"Myeongdong Sign {i}", c, 0.4, c, 5.0) for i, c in enumerate(("#FF7AC0", "#7AE8FF", "#FFE27A"))]
M_CLOUD = mat_basic("Pink Clouds", "#FFD3E4", 1.0, "#FFD3E4", 0.6)
M_STAR = mat_basic("Stars", "#FFFFFF", 1.0, "#FFF4E8", 4.0)


def smooth(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def vnoise(x, y, s):
    return math.sin(x * 0.071 + s) * math.cos(y * 0.053 - s * 1.7) + 0.5 * math.sin((x + y) * 0.19 + s * 3.1)


# ---------- ground: flat downtown rising to Bukchon on the right and the mountains behind ----------
def ground(x, y):
    h = 0.0
    h += 26 * smooth(110, 260, x) * smooth(120, 330, y)                # Bukchon hillside
    h += 170 * smooth(430, 700, y) * (0.7 + 0.3 * math.sin(x * 0.006))   # Bugaksan behind the palace
    h += 95 * math.exp(-((x + 300) ** 2 / 14000 + (y - 520) ** 2 / 14000))   # Namsan, far left
    return h + 1.2 * vnoise(x, y, 3.0)


bm = bmesh.new()
N = 110
rows = []
for j in range(N + 1):
    y = -20 + (1100 + 20) * (j / N) ** 1.5
    rows.append([bm.verts.new((-700 + 1400 * i / N, y, ground(-700 + 1400 * i / N, y))) for i in range(N + 1)])
for j in range(N):
    for i in range(N):
        bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
bmesh.ops.triangulate(bm, faces=bm.faces[:])
me = bpy.data.meshes.new("Seoul Ground")
bm.to_mesh(me); bm.free()
gm = [mat_basic("City Floor", "#6E5BB8", 0.95)] + M_HILL
for m in gm:
    me.materials.append(m)
random.seed(3)
for p in me.polygons:
    z = p.center.z + random.uniform(-6, 6)
    p.material_index = 0 if z < 8 else (1 if z < 50 else (2 if z < 100 else (3 if z < 140 else 4)))
link(bpy.data.objects.new("Seoul Ground", me))


# ---------- a hanok roof: curved eaves that lift at the corners, yellow tile ends along the edge ----------
bm_roof, bm_tiles, bm_ridge = bmesh.new(), bmesh.new(), bmesh.new()


def hanok_roof(cx, cy, z, w, d, h, lift=None, rot=0.0, over=1.2):
    lift = lift if lift is not None else h * 0.45
    R = Matrix.Translation((cx, cy, 0)) @ Matrix.Rotation(rot, 4, 'Z')
    W, D = w / 2 + over, d / 2 + over
    xs = (-W, -W / 2, 0, W / 2, W)
    zs = (lift, lift * 0.22, 0, lift * 0.22, lift)
    V = lambda x, y, zz: bm_roof.verts.new(R @ Vector((x, y, z + zz)))
    F = [V(x, -D, zz) for x, zz in zip(xs, zs)]
    B = [V(x, D, zz) for x, zz in zip(xs, zs)]
    rw = w * 0.34
    Rl, Rm, Rr = V(-rw, 0, h), V(0, 0, h * 0.97), V(rw, 0, h)
    tri = lambda a, b, c: bm_roof.faces.new((a, b, c))
    tri(F[0], F[1], Rl); tri(F[1], Rm, Rl); tri(F[1], F[2], Rm); tri(F[2], F[3], Rm); tri(F[3], Rr, Rm); tri(F[3], F[4], Rr)
    tri(B[1], B[0], Rl); tri(Rm, B[1], Rl); tri(B[2], B[1], Rm); tri(B[3], B[2], Rm); tri(Rr, B[3], Rm); tri(B[4], B[3], Rr)
    tri(F[0], Rl, B[0]); tri(F[4], B[4], Rr)
    bm_roof.faces.new(list(reversed(F)) + B)                 # underside, so eaves read from below too
    # yellow tile ends along both eaves
    n = max(4, int(w / 1.6))
    for side in (-1, 1):
        for k in range(n + 1):
            t = k / n
            x = -W + 2 * W * t
            u = abs(x) / W
            zz = lift * (0.22 * smooth(0, 0.5, u) * 2 if u < 0.5 else 0.22 + (1 - 0.22) * ((u - 0.5) / 0.5) ** 2)
            p = R @ Vector((x, side * (D + 0.05), z + zz - 0.15))
            add_ico(bm_tiles, p, 0.32 + w * 0.006, 0)
    # dark ridge cap
    a, b = R @ Vector((-rw, 0, z + h)), R @ Vector((rw, 0, z + h))
    mid = (a + b) / 2
    bmesh.ops.create_cube(bm_ridge, size=1.0, matrix=Matrix.Translation(mid) @ Matrix.Rotation(rot, 4, 'Z')
                          @ Matrix.Diagonal((2 * rw + 0.8, 0.7, 0.6, 1)))


def hanok(cx, cy, w, d, h, rot=0.0):
    z = ground(cx, cy)
    bw, bp, bd = bmesh.new(), bmesh.new(), bmesh.new()
    add_box(bw, 0, 0, -2.0, w + 0.8, d + 0.8, 2.6)               # stone plinth
    add_box(bp, 0, 0, 0.6, w, d, h)                               # walls
    for sx in (-1, 1):
        add_box(bd, sx * w * 0.22, -d / 2 - 0.05, 1.1, w * 0.3, 0.1, h * 0.6)   # lit paper doors
    for b_, m_, nm in ((bw, M_STONE, "Hanok Plinth"), (bp, random.choice((M_WALL, M_WALL2)), "Hanok"), (bd, M_PAPER, "Hanok Doors")):
        o = obj_from_bm(nm, b_, m_); o.location = (cx, cy, z); o.rotation_euler.z = rot
    hanok_roof(cx, cy, z + 0.6 + h, w, d, h * 0.75, rot=rot, over=1.0)


# ---------- Gwanghwamun: stone gate with three glowing arches, a two-storey pavilion on top ----------
GX, GY = 0.0, 200.0
bs, bsd, bglow_c, bglow_p, bpost, bbeam = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
BW, BD, BH = 44.0, 14.0, 11.0
for x0, x1 in ((-22, -13), (-7, -4), (4, 7), (13, 22)):       # piers between the three arches
    add_box(bs, GX + (x0 + x1) / 2, GY, 0, x1 - x0, BD, BH)
add_box(bs, GX, GY, 7.5, BW, BD, BH - 7.5)                    # band above the arches
add_box(bsd, GX, GY, BH, BW + 1, BD + 1, 0.8)                 # cornice
for ax, aw, m in ((-10, 6, bglow_c), (0, 8, bglow_p), (10, 6, bglow_c)):
    # an arch shape (rectangle with a round top), glowing, set back in the opening
    r = aw / 2
    pts = [(ax - r, 0.0), (ax + r, 0.0)] + [(ax + r * math.cos(t), 5.0 + r * math.sin(t)) for t in [math.pi * k / 10 for k in range(11)]]
    vs = [m.verts.new((GX + px, GY - BD / 2 + 0.6, pz)) for px, pz in pts]
    m.faces.new(vs)
    vs = [m.verts.new((GX + px, GY + BD / 2 - 0.6, pz)) for px, pz in reversed(pts)]
    m.faces.new(vs)
    add_box(bs, GX + ax, GY, 5.0 + r, aw, BD, 7.5 - 5.0 - r) if 7.5 - 5.0 - r > 0 else None
# pavilion: two floors of red posts and blue beams under two curved roofs
PZ = BH + 0.8
for floor, (pw, pd, ph, roof_w, roof_d) in enumerate(((30, 9, 5.5, 36, 14), (24, 7, 4.0, 30, 12))):
    for i in range(7):
        x = GX - pw / 2 + pw * i / 6
        for y in (GY - pd / 2, GY + pd / 2):
            add_box(bpost, x, y, PZ, 0.8, 0.8, ph)
    add_box(bbeam, GX, GY, PZ + ph - 1.0, pw + 1, pd + 1, 1.2)
    hanok_roof(GX, GY, PZ + ph, roof_w, roof_d, 5.5 if floor == 0 else 6.5, over=1.6)
    PZ += ph + 2.2
# palace walls running off to both sides
for sx in (-1, 1):
    add_box(bs, GX + sx * 120, GY + 2, 0, 196, 3.0, 5.5)
    hanok_roof(GX + sx * 120, GY + 2, 5.5, 196, 3.0, 1.2, lift=0.4, over=0.8)
obj_from_bm("Gwanghwamun Stone", bs, M_STONE)
obj_from_bm("Gwanghwamun Cornice", bsd, M_STONE_D)
obj_from_bm("Gwanghwamun Glow Cyan", bglow_c, M_GLOW_C)
obj_from_bm("Gwanghwamun Glow Pink", bglow_p, M_GLOW_P)
obj_from_bm("Gwanghwamun Posts", bpost, M_POST)
obj_from_bm("Gwanghwamun Beams", bbeam, M_BEAM)

# ---------- Gyeongbokgung: Geunjeongjeon throne hall and side halls behind the gate ----------
bpost, bbeam, bterr = bmesh.new(), bmesh.new(), bmesh.new()
HX, HY = 0.0, 330.0
add_box(bterr, HX, HY, 0, 50, 34, 2.2); add_box(bterr, HX, HY, 2.2, 42, 28, 2.2)
for floor, (pw, pd, ph, rw, rd, z0) in enumerate(((34, 18, 7, 42, 26, 4.4), (28, 14, 5, 36, 22, 16.4))):
    for i in range(8):
        x = HX - pw / 2 + pw * i / 7
        for y in (HY - pd / 2, HY + pd / 2):
            add_box(bpost, x, y, z0, 0.9, 0.9, ph)
    add_box(bbeam, HX, HY, z0 + ph - 1.2, pw + 1, pd + 1, 1.4)
    add_box(bbeam, HX, HY, z0, pw - 1, pd - 1, ph - 1.2) if floor == 0 else None
    hanok_roof(HX, HY, z0 + ph, rw, rd, 7.0, over=2.0)
for sx in (-1, 1):                                            # corridors and side halls
    for k in range(3):
        cx, cy = HX + sx * (40 + k * 22), HY - 20 + k * 30
        add_box(bpost, cx, cy, 0, 16, 9, 5)
        hanok_roof(cx, cy, 5, 16, 9, 3.6, over=1.0)
obj_from_bm("Geunjeongjeon Terrace", bterr, M_STONE)
obj_from_bm("Geunjeongjeon Posts", bpost, M_POST)
obj_from_bm("Geunjeongjeon Beams", bbeam, M_BEAM)

# ---------- Gwanghwamun Square: paving, Admiral Yi, King Sejong ----------
box("Gwanghwamun Square", 0, 95, -0.2, 34, 200, 0.6, M_PLAZA)
for sx in (-1, 1):
    box(f"Sejong-daero {sx}", sx * 28, 95, -0.25, 22, 200, 0.5, M_ROAD)
    bl = bmesh.new()
    for k in range(20):
        add_box(bl, sx * 28, -2 + k * 10, 0.26, 0.5, 4.5, 0.02)
    obj_from_bm(f"Lane Lines {sx}", bl, M_LINE)
bst, bgold = bmesh.new(), bmesh.new()
# Admiral Yi Sun-sin: tall pedestal, armored figure with a long sword
YX, YY = 0.0, 60.0
add_box(bst, YX, YY, 0.3, 7, 7, 3); add_box(bst, YX, YY, 3.3, 4.6, 4.6, 12)
bfig = bmesh.new()
add_cone(bfig, YX, YY, 15.3, 1.6, 1.0, 4.5, 8, 0)                 # armor skirt and body
add_box(bfig, YX, YY, 19.8, 2.4, 1.4, 1.6)                         # shoulders
add_ico(bfig, (YX, YY, 22.0), 0.75)                               # helmet
add_cone(bfig, YX, YY, 22.4, 0.35, 0.0, 1.2, 6, 0)                 # helmet spike
add_box(bfig, YX + 0.9, YY - 0.6, 15.0, 0.25, 0.25, 6.4)           # the sword, point down
# King Sejong: seated gold figure on a wide base
SX_, SY_ = 0.0, 125.0
add_box(bst, SX_, SY_, 0.3, 14, 9, 2.4)
add_box(bgold, SX_, SY_, 2.7, 5, 4, 2.4); add_cone(bgold, SX_, SY_, 5.1, 1.8, 1.2, 3.2, 8, 0); add_ico(bgold, (SX_, SY_, 9.2), 0.9)
obj_from_bm("Statue Pedestals", bst, M_STONE_D)
obj_from_bm("Admiral Yi Sun-sin", bfig, M_BRONZE)
obj_from_bm("King Sejong", bgold, M_GOLD)

# ---------- Cheonggyecheon: the stream across the foreground, sunk between stone banks ----------
box("Cheonggyecheon", 0, -28, -0.6, 1400, 26, 0.5, M_WATER)
for sy in (-1, 1):
    box(f"Stream Bank {sy}", 0, -28 + sy * 14.5, -1.0, 1400, 3, 1.4, M_STONE)
bm = bmesh.new()
for k in range(-6, 7):
    add_box(bm, k * 3.2, -28 + (k % 2) * 1.2, -0.2, 2.2, 1.6, 0.7)
obj_from_bm("Stepping Stones", bm, M_STEP)
box("Plaza Front", 0, 12, -0.2, 1400, 54, 0.4, M_PLAZA)

# ---------- Bukchon: hanoks stepping up the hill on the right ----------
random.seed(11)
cnt = 0
y = 150.0
while y < 380:
    x = 105.0 + random.uniform(0, 8)
    while x < 300:
        if random.random() < 0.85:
            w, d = random.uniform(9, 13), random.uniform(6, 8)
            hanok(x, y, w, d, random.uniform(3.0, 3.8), rot=random.choice((0.0, 0.0, math.pi / 2)) * 0 + random.uniform(-0.05, 0.05))
            cnt += 1
        x += random.uniform(15, 19)
    y += random.uniform(13, 16)

# ---------- downtown: glass towers on the left, low blocks in between ----------
random.seed(21)
bt = [bmesh.new() for _ in M_TOWERS]
bl = [bmesh.new() for _ in M_LOWRISE]
for gx in range(-12, 0):
    for gy in range(0, 12):
        x = -60 + gx * 18 + random.uniform(-3, 3)
        y = 40 + gy * 22 + random.uniform(-3, 3)
        if x > -48: continue
        if (x + 150) ** 2 + (y - 30) ** 2 < 26 ** 2: continue   # Sungnyemun
        if (x + 205) ** 2 + (y - 110) ** 2 < 32 ** 2: continue  # Seoul Station
        if -150 < x < -110 and 130 < y < 220: continue          # Myeongdong street
        z = ground(x, y) - 1
        if random.random() < 0.45 and y > 150:
            h = random.uniform(40, 110) * (1.25 if x < -150 else 1.0)
            add_box(bt[random.randrange(len(bt))], x, y, z, random.uniform(10, 15), random.uniform(10, 15), h)
        else:
            add_box(bl[random.randrange(len(bl))], x, y, z, random.uniform(10, 15), random.uniform(10, 16), random.uniform(8, 18) if y < 150 else random.uniform(10, 26))
# the east side of the square: office blocks between Sejong-daero and Bukchon
for gx in range(4):
    for gy in range(6):
        x = 52 + gx * 15 + random.uniform(-2, 2); y = 48 + gy * 18 + random.uniform(-2, 2)
        if random.random() < 0.15: continue
        tall = gy >= 3 and random.random() < 0.5
        add_box((bt if tall else bl)[random.randrange(3)], x, y, ground(x, y) - 1, random.uniform(10, 13), random.uniform(10, 14),
                random.uniform(30, 60) if tall else random.uniform(8, 20))
# a few towers behind the palace walls on the far right and across the city
for i in range(70):
    x = random.uniform(-650, 650); y = random.uniform(420, 560)
    if abs(x) < 120 or (x + 300) ** 2 + (y - 520) ** 2 < 140 ** 2: continue
    add_box(bl[i % 3], x, y, ground(x, y) - 2, random.uniform(10, 18), random.uniform(10, 18), random.uniform(12, 40))
for i, m in enumerate(M_TOWERS):
    obj_from_bm(f"Downtown Towers {i}", bt[i], m)
for i, m in enumerate(M_LOWRISE):
    obj_from_bm(f"Low Rise {i}", bl[i], m)

# ---------- Sungnyemun (Namdaemun): one arch, two roofs, on a traffic island ----------
NX, NY = -150.0, 30.0
bs, bp = bmesh.new(), bmesh.new()
for sx in (-1, 1):
    add_box(bs, NX + sx * 7.5, NY, 0, 9, 10, 8)
add_box(bs, NX, NY, 6.0, 24, 10, 2)
bg = bmesh.new()
pts = [(-3, 0), (3, 0)] + [(3 * math.cos(t), 4 + 3 * math.sin(t)) for t in [math.pi * k / 10 for k in range(11)]]
bg.faces.new([bg.verts.new((NX + px, NY - 4.6, pz)) for px, pz in pts])
z0 = 8.0
for floor, (pw, pd, ph, rw, rd) in enumerate(((18, 7, 4, 24, 12), (14, 5, 3, 20, 10))):
    for i in range(5):
        for y in (NY - pd / 2, NY + pd / 2):
            add_box(bp, NX - pw / 2 + pw * i / 4, y, z0, 0.7, 0.7, ph)
    hanok_roof(NX, NY, z0 + ph, rw, rd, 4.2, over=1.4)
    z0 += ph + 1.6
box("Sungnyemun Island", NX, NY, -0.3, 40, 26, 0.6, M_PLAZA)
obj_from_bm("Sungnyemun Stone", bs, M_STONE)
obj_from_bm("Sungnyemun Posts", bp, M_POST)
obj_from_bm("Sungnyemun Glow", bg, M_GLOW_P)

# ---------- Culture Station Seoul 284: the old brick station with its dome ----------
SX2, SY2 = -205.0, 110.0
bb, bdm = bmesh.new(), bmesh.new()
add_box(bb, SX2, SY2, 0, 46, 16, 12)
add_box(bb, SX2, SY2 - 1, 12, 16, 12, 6)
add_ico(bdm, (SX2, SY2 - 1, 20.5), 6.5, 2)
for sx in (-1, 1):
    add_box(bb, SX2 + sx * 20, SY2, 12, 6, 8, 3)
    add_cone(bdm, SX2 + sx * 20, SY2, 15, 2.6, 0.2, 3.5, 4)
add_box(bdm, SX2, SY2 - 1, 26.5, 0.5, 0.5, 3)
obj_from_bm("Culture Station Seoul 284", bb, M_BRICK)
obj_from_bm("Seoul Station Domes", bdm, M_DOME)

# ---------- Myeongdong: a narrow lit street of signs ----------
bsg = [bmesh.new() for _ in M_NEON]
blw = bmesh.new()
random.seed(31)
for side in (-1, 1):
    for k in range(9):
        x, y = -130 + side * 9, 140 + k * 9
        h = random.uniform(12, 24)
        add_box(blw, x, y, 0, 8, 8, h)
        for s in range(random.randint(2, 4)):
            add_box(bsg[random.randrange(3)], x - side * 4.3, y + random.uniform(-2, 2), random.uniform(3, h - 3), 0.3, random.uniform(1.5, 3), random.uniform(1.5, 4))
obj_from_bm("Myeongdong Shops", blw, M_LOWRISE[1])
for i, m in enumerate(M_NEON):
    obj_from_bm(f"Myeongdong Signs {i}", bsg[i], m)

# ---------- N Seoul Tower on Namsan ----------
TX, TY = -300.0, 520.0
TZ = ground(TX, TY) - 1
bn, br = bmesh.new(), bmesh.new()
add_cone(bn, TX, TY, TZ, 5, 3.2, 14, 8, 0)                     # base building
add_cone(bn, TX, TY, TZ + 14, 2.2, 1.6, 52, 8, 0)               # shaft
add_cone(bn, TX, TY, TZ + 64, 4.8, 5.2, 4, 12, 0)               # observatory pod
add_cone(bn, TX, TY, TZ + 68, 5.2, 4.2, 4, 12, 0)
for k in range(5):                                             # red and white antenna
    add_cone(br if k % 2 == 0 else bn, TX, TY, TZ + 72 + k * 5, 0.9 - k * 0.12, 0.8 - k * 0.12, 5, 6, 0)
obj_from_bm("N Seoul Tower", bn, M_NTOWER)
obj_from_bm("N Seoul Tower Antenna", br, M_NTOWER_RED)

# ---------- trees: magnolias up front, cherries in Bukchon, pines on the hills ----------
btr, bbl, bbl2, bpn = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()


def tree(x, y, s, blossom):
    z = ground(x, y) - 0.3
    add_box(btr, x, y, z, 0.5 * s, 0.5 * s, 2.4 * s)
    for _ in range(3):
        add_ico(blossom, (x + random.uniform(-1.3, 1.3) * s, y + random.uniform(-1.3, 1.3) * s, z + 3.2 * s + random.uniform(0, 1.2) * s),
                random.uniform(1.3, 2.0) * s, 1)


random.seed(41)
for x, y, s in ((-30, -2, 1.4), (34, 0, 1.3), (-44, 6, 1.1), (48, 8, 1.0)):
    tree(x, y, s, bbl)
for k in range(14):
    for sx in (-1, 1):
        tree(sx * 19, 10 + k * 13, 1.0, bbl2 if k % 2 else bbl)
for _ in range(120):
    x, y = random.uniform(100, 320), random.uniform(140, 400)
    tree(x, y, random.uniform(0.8, 1.2), bbl2)
for _ in range(500):
    x, y = random.uniform(-650, 650), random.uniform(560, 1000)
    z = ground(x, y)
    add_cone(bpn, x, y, z - 1, random.uniform(3, 5), 0.2, random.uniform(8, 14), 5, random.uniform(0, 1))
for _ in range(140):
    a = random.uniform(0, 2 * math.pi); r = random.uniform(10, 110)
    x, y = TX + math.cos(a) * r, TY + math.sin(a) * r
    add_cone(bpn, x, y, ground(x, y) - 1, random.uniform(3, 4.5), 0.2, random.uniform(7, 11), 5, 0)
obj_from_bm("Tree Trunks", btr, M_TRUNK)
obj_from_bm("Magnolias", bbl, M_BLOSSOM)
obj_from_bm("Cherry Trees", bbl2, M_BLOSSOM2)
obj_from_bm("Pines", bpn, M_PINE)

# ---------- glowing butterflies around the gate (from the Seoul Light poster) ----------
bf = [bmesh.new() for _ in M_BUTTERFLY]
random.seed(51)
for i in range(9):
    cx, cy, cz = random.uniform(-26, 26), random.uniform(150, 190), random.uniform(6, 30)
    s = random.uniform(1.2, 2.2)
    b = bf[i % 3]
    rot = Matrix.Rotation(random.uniform(-0.6, 0.6), 4, 'Z')
    for side in (-1, 1):
        for (a, bb_, c) in (((0, 0, 0), (side * 1.6, 0.3, 1.2), (side * 1.4, 0.1, -0.2)), ((0, 0, 0), (side * 1.1, 0.2, -0.2), (side * 0.8, 0.1, -1.1))):
            vs = [b.verts.new(Vector((cx, cy, cz)) + rot @ (Vector(p) * s)) for p in (a, bb_, c)]
            b.faces.new(vs)
for i, m in enumerate(M_BUTTERFLY):
    obj_from_bm(f"Light Butterflies {i}", bf[i], m)

# finish the shared roof meshes
obj_from_bm("Giwa Roofs", bm_roof, M_ROOF)
obj_from_bm("Roof Tile Ends", bm_tiles, M_TILE_END)
obj_from_bm("Roof Ridges", bm_ridge, M_BEAM)

# ---------- clouds and first stars ----------
random.seed(61)
bm = bmesh.new()
for i in range(12):
    cx = random.uniform(-1600, 1600); cy = random.uniform(1500, 1800); cz = random.uniform(300, 700)
    for k in range(random.randint(3, 6)):
        r = random.uniform(30, 60)
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r,
            matrix=Matrix.Translation((cx + random.uniform(-90, 90), cy, cz + random.uniform(-14, 18)))
                   @ Matrix.Diagonal((random.uniform(1.6, 2.6), 1.0, random.uniform(0.5, 0.8), 1)))
obj_from_bm("Pink Clouds", bm, M_CLOUD)
bm = bmesh.new()
for i in range(160):
    a = random.uniform(-1.4, 1.4); el = random.uniform(0.35, 1.2)
    add_ico(bm, Vector((math.sin(a) * math.cos(el), math.cos(a) * math.cos(el), math.sin(el))) * 2400, random.uniform(2.5, 5), 0)
obj_from_bm("Stars", bm, M_STAR)
print("Seoul scene built:", cnt, "hanoks")

# ---------- sky ----------
world = bpy.data.worlds.new("Seoul Sky")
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
stops = (0.0, 0.07, 0.17, 0.32, 0.55, 0.85)
cr.elements[0].position = stops[0]; cr.elements[0].color = lin(SKY[0])
cr.elements[1].position = stops[-1]; cr.elements[1].color = lin(SKY[-1])
for p, c in zip(stops[1:-1], SKY[1:-1]):
    e = cr.elements.new(p); e.color = lin(c)
bg = wn.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = 1.0
wl.new(ramp.outputs["Color"], bg.inputs["Color"])
out = wn.new("ShaderNodeOutputWorld"); wl.new(bg.outputs[0], out.inputs[0])


# ---------- lights ----------
def sun(name, direction, color, strength, angle=2):
    ld = bpy.data.lights.new(name, "SUN"); ld.energy = strength; ld.color = lin(color)[:3]
    ld.angle = math.radians(angle)
    o = link(bpy.data.objects.new(name, ld))
    o.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
    return o


sun("Last Light", (0.6, -0.5, -0.3), "#FFB3CF", 2.2, 3)
sun("Blue Fill", (-0.4, 0.6, -0.7), "#8C9BFF", 1.6, 30)

# ---------- camera ----------
cd = bpy.data.cameras.new("Seoul Camera")
cd.lens = 26; cd.clip_end = 6000; cd.sensor_fit = "HORIZONTAL"
cam = link(bpy.data.objects.new("Seoul Camera", cd))
target = link(bpy.data.objects.new("Seoul Camera Target", None))
tcon = cam.constraints.new("TRACK_TO")
tcon.target = target; tcon.track_axis = "TRACK_NEGATIVE_Z"; tcon.up_axis = "UP_Y"
cam.location = (40.0, -62.0, 44.0); cam.keyframe_insert("location", frame=1)
cam.location = (36.0, -56.0, 46.0); cam.keyframe_insert("location", frame=240)
target.location = (-24.0, 240.0, 6.0); target.keyframe_insert("location", frame=1)
target.location = (-22.0, 240.0, 8.0); target.keyframe_insert("location", frame=240)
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
