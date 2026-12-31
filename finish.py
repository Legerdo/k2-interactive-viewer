"""Finish the Sculta GLB in Blender: edge bevels, procedural materials, studio lighting, renders.

Usage: blender -b --factory-startup --python finish.py -- [--final] [--only hero,side]
Writes out/k2.blend and out/render_*.png. Geometry comes from Sculta; Blender only adds
a 0.35 mm edge bevel modifier, shading, materials, lights and cameras.
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
FINAL = "--final" in args
ONLY = args[args.index("--only") + 1].split(",") if "--only" in args else None

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(OUT, "k2.glb"))
scene = bpy.context.scene

# ---------------- geometry finishing ----------------
done = set()
for obj in [o for o in scene.objects if o.type == "MESH"]:
    mats = {m.name.split(".")[0] for m in obj.data.materials if m}
    detail = obj.name.startswith(("chk", "mark_"))
    if obj.data.name not in done:
        done.add(obj.data.name)
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-6)
        # merge the boolean triangulation back into flat faces, otherwise slivers shade badly
        bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(0.3), verts=bm.verts, edges=bm.edges,
                                 delimit={"MATERIAL"})
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.shade_smooth()
        obj.data.set_sharp_from_angle(angle=math.radians(30 if not detail else 20))
    if not detail and "void" not in mats:
        bev = obj.modifiers.new("edge_bevel", "BEVEL")
        bev.width = 0.0005 if "polymer" in mats else 0.00033
        bev.segments = 3
        bev.limit_method = "ANGLE"
        bev.angle_limit = math.radians(32)
        bev.use_clamp_overlap = True
        weighted = obj.modifiers.new("weighted_normals", "WEIGHTED_NORMAL")
        weighted.keep_sharp = True
        weighted.weight = 80


# ---------------- materials ----------------
def material(name, color, metallic, rough, wear=0.0, wear_color=(0.3, 0.29, 0.27), grain=0.0, grain_scale=2600.0, rough_var=0.05, tone_var=0.08):
    mat = bpy.data.materials.get(name)
    if mat is None:
        return
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    n = nt.nodes.new
    link = nt.links.new
    out = n("ShaderNodeOutputMaterial")
    bsdf = n("ShaderNodeBsdfPrincipled")
    link(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Metallic"].default_value = metallic
    coords = n("ShaderNodeNewGeometry").outputs["Position"]

    def noise(scale, detail=3.0):
        node = n("ShaderNodeTexNoise")
        node.inputs["Scale"].default_value = scale
        node.inputs["Detail"].default_value = detail
        link(coords, node.inputs["Vector"])
        return node.outputs["Fac"]

    def remap(value, lo, hi, to_lo, to_hi):
        node = n("ShaderNodeMapRange")
        node.clamp = True
        for i, v in zip((1, 2, 3, 4), (lo, hi, to_lo, to_hi)):
            node.inputs[i].default_value = v
        link(value, node.inputs[0])
        return node.outputs[0]

    def math_node(op, a, b):
        node = n("ShaderNodeMath")
        node.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                node.inputs[i].default_value = v
            else:
                link(v, node.inputs[i])
        return node.outputs[0]

    # broad smudges change roughness and tone a little
    smudge = noise(38.0, 6.0)
    roughness = remap(smudge, 0.35, 0.65, rough - rough_var, rough + rough_var)
    tone = remap(noise(14.0, 4.0), 0.3, 0.7, 1 - tone_var, 1 + tone_var)
    hsv = n("ShaderNodeHueSaturation")
    hsv.inputs["Color"].default_value = (*color, 1)
    link(tone, hsv.inputs["Value"])
    base = hsv.outputs["Color"]

    if wear:
        # edge mask: where a rounded normal differs from the flat face normal
        bevel = n("ShaderNodeBevel")
        bevel.samples = 8
        bevel.inputs["Radius"].default_value = 0.0011
        true_n = n("ShaderNodeNewGeometry").outputs["True Normal"]
        dot = n("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        link(bevel.outputs["Normal"], dot.inputs[0])
        link(true_n, dot.inputs[1])
        edge = remap(dot.outputs["Value"], 0.985, 0.90, 0.0, 1.0)
        patchy = remap(noise(140.0, 5.0), 0.46, 0.66, 0.0, 1.0)
        scratch = remap(noise(900.0, 2.0), 0.4, 0.6, 0.3, 1.0)
        factor = math_node("MULTIPLY", math_node("MULTIPLY", edge, patchy), math_node("MULTIPLY", scratch, wear))
        mix = n("ShaderNodeMix")
        mix.data_type = "RGBA"
        link(factor, mix.inputs["Factor"])
        link(base, mix.inputs["A"])
        mix.inputs["B"].default_value = (*wear_color, 1)
        base = mix.outputs["Result"]
        roughness = math_node("SUBTRACT", roughness, math_node("MULTIPLY", factor, 0.12))

    link(base, bsdf.inputs["Base Color"])
    link(roughness, bsdf.inputs["Roughness"])
    if grain:
        bump = n("ShaderNodeBump")
        bump.inputs["Distance"].default_value = 0.00012
        bump.inputs["Strength"].default_value = grain
        link(noise(grain_scale, 2.0), bump.inputs["Height"])
        link(bump.outputs["Normal"], bsdf.inputs["Normal"])


material("steel", (0.062, 0.057, 0.050), 0.85, 0.40, wear=0.7, grain=0.25)
material("receiver", (0.040, 0.038, 0.034), 0.7, 0.44, wear=0.75, grain=0.2)
material("receiver_edge", (0.052, 0.050, 0.045), 0.75, 0.40, wear=0.65, grain=0.2)
material("black_steel", (0.015, 0.015, 0.017), 0.75, 0.36, wear=0.55, grain=0.15)
material("polymer", (0.011, 0.011, 0.013), 0.0, 0.40, wear=0.3, wear_color=(0.07, 0.07, 0.075), grain=0.45, grain_scale=1700.0, rough_var=0.035, tone_var=0.04)
material("rubber", (0.008, 0.008, 0.009), 0.0, 0.62, grain=0.6, grain_scale=1200.0)
material("magazine", (0.024, 0.024, 0.027), 0.75, 0.38, wear=0.8, wear_color=(0.30, 0.30, 0.31), grain=0.15)
material("engraving", (0.22, 0.215, 0.20), 0.5, 0.5, rough_var=0.02)
material("void", (0.002, 0.002, 0.002), 0.0, 0.9, rough_var=0.0, tone_var=0.0)

# ---------------- studio ----------------
pts = [o.matrix_world @ Vector(c) for o in scene.objects if o.type == "MESH" for c in o.bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)])
hi = Vector([max(p[i] for p in pts) for i in range(3)])
center = (lo + hi) / 2

world = bpy.data.worlds.new("studio")
scene.world = world
world.use_nodes = True
nt = world.node_tree
nt.nodes.clear()
env = nt.nodes.new("ShaderNodeTexEnvironment")
env.image = bpy.data.images.load(os.path.join(bpy.utils.resource_path("LOCAL"), "datafiles", "studiolights", "world", "studio.exr"))
light_bg = nt.nodes.new("ShaderNodeBackground")
light_bg.inputs["Strength"].default_value = 0.55
nt.links.new(env.outputs["Color"], light_bg.inputs["Color"])
cam_bg = nt.nodes.new("ShaderNodeBackground")
path = nt.nodes.new("ShaderNodeLightPath")
mix = nt.nodes.new("ShaderNodeMixShader")
nt.links.new(path.outputs["Is Camera Ray"], mix.inputs["Fac"])
nt.links.new(light_bg.outputs["Background"], mix.inputs[1])
nt.links.new(cam_bg.outputs["Background"], mix.inputs[2])
world_out = nt.nodes.new("ShaderNodeOutputWorld")
nt.links.new(mix.outputs["Shader"], world_out.inputs["Surface"])


def area(name, loc, energy, size, color=(1, 1, 1), size_y=None):
    light = bpy.data.lights.new(name, "AREA")
    light.energy, light.color = energy, color
    light.shape = "RECTANGLE"
    light.size, light.size_y = size, size_y or size
    obj = bpy.data.objects.new(name, light)
    scene.collection.objects.link(obj)
    obj.location = center + Vector(loc)
    obj.rotation_euler = (-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return obj


rig = [
    area("key", (0.55, 0.85, 0.80), 11, 0.55, (1.0, 0.96, 0.90)),
    area("fill", (-0.95, 0.75, 0.05), 4, 0.9, (0.86, 0.90, 1.0)),
    area("rim_top", (-0.15, -0.55, 0.75), 14, 1.3, (0.95, 0.97, 1.0), 0.25),
    area("rim_back", (-0.85, -0.6, 0.15), 8, 0.35, (0.80, 0.87, 1.0)),
    area("strip", (0.15, 0.6, -0.35), 2.5, 1.4, size_y=0.12),
]
rig_offsets = [o.location - center for o in rig]


def light_side(sign):
    """Place the light rig for a camera on the +Y (sign=1) or -Y (sign=-1) side."""
    for obj, off in zip(rig, rig_offsets):
        loc = Vector((off.x, off.y * sign, off.z))
        obj.location = center + loc
        obj.rotation_euler = (-loc).to_track_quat("-Z", "Y").to_euler()

cam = bpy.data.cameras.new("cam")
cam_obj = bpy.data.objects.new("cam", cam)
scene.collection.objects.link(cam_obj)
scene.camera = cam_obj
cam.clip_start = 0.01
cam.sensor_width = 36


points = [o.matrix_world @ v.co for o in scene.objects if o.type == "MESH" for v in o.data.vertices]


def frame(direction, lens, aspect, fill, focus=None):
    """Look from `direction` and back off until the points fill `fill` of the frame.

    focus=(target, width_m) instead frames a close-up of that width around a point.
    """
    d = Vector(direction).normalized()
    quat = d.to_track_quat("Z", "Y")
    cam.lens = lens
    cam_obj.rotation_euler = quat.to_euler()
    half_w = cam.sensor_width / 2 / lens
    half_h = half_w / aspect
    if focus:
        target, width_m = focus
        cam_obj.location = Vector(target) + d * (width_m / 2 / half_w)
        return
    right, up = quat @ Vector((1, 0, 0)), quat @ Vector((0, 1, 0))
    local = [((p - center).dot(right), (p - center).dot(up), (p - center).dot(d)) for p in points]
    shift_x = shift_y = 0.0
    for _ in range(6):
        dist = max(max(abs(x - shift_x) / (half_w * fill), abs(y - shift_y) / (half_h * fill)) + z for x, y, z in local)
        sx = [(x - shift_x) / (dist - z) for x, y, z in local]
        sy = [(y - shift_y) / (dist - z) for x, y, z in local]
        shift_x += (max(sx) + min(sx)) / 2 * dist
        shift_y += (max(sy) + min(sy)) / 2 * dist
    cam_obj.location = center + right * shift_x + up * shift_y + d * dist


scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in ("OPTIX", "CUDA", "HIP"):
    try:
        prefs.compute_device_type = backend
    except TypeError:
        continue
    prefs.get_devices()
    gpus = [d for d in prefs.devices if d.type == backend]
    if gpus:
        for d in prefs.devices:
            d.use = d.type == backend
        scene.cycles.device = "GPU"
        print("DEVICE", backend, [d.name for d in gpus])
        break
scene.cycles.samples = 512 if FINAL else 96
scene.cycles.use_denoising = True
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.render.image_settings.file_format = "PNG"

# name: (view direction, lens, width px, height px, frame fill, close-up focus, backdrop colour)
SHOTS = {
    "hero": ((0.62, 0.74, 0.26), 85, 3840, 2160, 0.90, None, (0.030, 0.033, 0.038)),
    "side": ((0.0, 1.0, 0.0), 300, 3840, 1520, 0.93, None, (0.62, 0.63, 0.65)),
    "right": ((-0.45, -0.85, 0.30), 85, 3840, 2160, 0.90, None, (0.30, 0.31, 0.33)),
    "detail": ((0.20, 0.95, 0.24), 110, 3000, 2000, 1.0, ((-0.085, 0.0, -0.022), 0.33), (0.030, 0.033, 0.038)),
    "muzzle": ((0.55, 0.80, 0.28), 110, 3000, 2000, 1.0, ((0.395, 0.0, 0.004), 0.27), (0.30, 0.31, 0.33)),
    "folded": ((0.0, -1.0, 0.0), 300, 3840, 1520, 0.90, None, (0.62, 0.63, 0.65)),
}


def setup(name):
    direction, lens, w, h, fill, focus, backdrop = SHOTS[name]
    light_side(1 if direction[1] >= 0 else -1)
    frame(direction, lens, w / h, fill, focus)
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.resolution_percentage = 100 if FINAL else 50
    cam_bg.inputs["Color"].default_value = (*backdrop, 1)
    scene.render.filepath = os.path.join(OUT, f"render_{name}.png")


# rotate this empty about Z (0 to 180 degrees) to fold the stock to the right
pivot = bpy.data.objects.new("stock_fold_pivot", None)
pivot.empty_display_size = 0.05
pivot.location = ((1000 - 1362) * 980 / 1707 / 1000, -0.017, 0)
scene.collection.objects.link(pivot)
bpy.context.view_layer.update()
moving = [o for o in scene.objects
          if o.type == "MESH" and o.name.split(".")[0] in {"stock", "butt_plate", "stock_seam"}]
assert len(moving) == 3, [o.name for o in moving]
for obj in moving:
    world = obj.matrix_world.copy()
    obj.parent = pivot
    obj.matrix_parent_inverse = pivot.matrix_world.inverted()
    obj.matrix_world = world

setup("hero")
scene.render.resolution_percentage = 100
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "k2.blend"), compress=True)

for name in SHOTS:
    if ONLY and name not in ONLY:
        continue
    pivot.rotation_euler.z = math.pi if name == "folded" else 0.0
    bpy.context.view_layer.update()
    points[:] = [o.matrix_world @ v.co for o in scene.objects if o.type == "MESH" for v in o.data.vertices]
    setup(name)
    bpy.ops.render.render(write_still=True)
    print("WROTE", name)
