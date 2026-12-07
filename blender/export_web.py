# export_web.py: build a scene script and export it as a GLB for the website.
# usage: python3 export_web.py <scene_script.py> "<scene name or empty>" <out.glb>
# The procedural window shaders can't go into glTF, so each window material gets a plain
# wall color plus a "win" extra that viewer.js turns back into windows on the GPU.
import bpy, sys, json

script, scene_name, out = sys.argv[-3:]
exec(compile(open(script).read(), script, "exec"), {"__name__": "__main__"})

def hexs(c):
    def g(x):
        x = max(0.0, min(1.0, x))
        return x * 12.92 if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055
    return "#%02x%02x%02x" % tuple(round(g(v) * 255) for v in c[:3])

for m in bpy.data.materials:
    if not m.node_tree:
        continue
    N = m.node_tree.nodes
    b = N.get("Principled BSDF")
    br = next((n for n in N if n.type == "TEX_BRICK"), None)
    if not b or not br:
        continue
    win = {"cellW": br.inputs["Brick Width"].default_value, "cellH": br.inputs["Row Height"].default_value,
           "mortar": br.inputs["Mortar Size"].default_value}
    mix = next((n for n in N if n.type == "MIX"), None)
    if mix:                                   # daylight facade: wall + dark panes
        wall, pane = mix.inputs[7].default_value, mix.inputs[6].default_value
        win.update(mode="day", pane=hexs(pane))
        for l in list(m.node_tree.links):
            if l.to_node == b and l.to_socket.name in ("Base Color", "Roughness"):
                m.node_tree.links.remove(l)
        b.inputs["Base Color"].default_value = wall
        b.inputs["Roughness"].default_value = 0.85
    else:                                     # night building: randomly lit windows
        thr = next(n for n in N if n.type == "MATH" and n.operation == "MULTIPLY_ADD")
        strength = 0.0
        for l in list(m.node_tree.links):
            if l.to_node == b and l.to_socket.name == "Emission Strength":
                strength = l.from_node.inputs[1].default_value
                m.node_tree.links.remove(l)
        win.update(mode="night", density=round(1 - 0.175 - thr.inputs[2].default_value, 4), strength=strength,
                   lit=hexs(b.inputs["Emission Color"].default_value))
        b.inputs["Emission Strength"].default_value = 0.0
    m["win"] = json.dumps(win)

sc = bpy.data.scenes.get(scene_name) if scene_name else None
sc = sc or bpy.context.scene
for other in list(bpy.data.scenes):
    if other != sc:
        bpy.data.scenes.remove(other)
# haze volumes, cameras and lights don't belong in the web scene
keep = {o for o in sc.objects if o.type == "MESH" and "Haze" not in o.name}
for o in list(sc.objects):
    o.select_set(o in keep)
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=True, export_extras=True,
                          export_apply=True, export_cameras=False, export_lights=False, export_yup=True)
print("EXPORTED", out, len(keep), "objects")
