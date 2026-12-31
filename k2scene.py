"""Shared Blender scene code for the K2 stills and animations: import, finishing, materials, studio."""
import math
import os

import bmesh
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
S = 980 / 1707 / 1000  # metres per pixel of the traced reference photo


def fx(u):
    return (1000 - u) * S


def fz(v):
    return (227 - v) * S


def base(obj):
    """Part name without Blender's .001 suffix (group nodes can take the plain name)."""
    return obj.name.split(".")[0]


# ---------------- import and finishing ----------------
def import_glb(path):
    """Import a Sculta GLB; unparent the meshes (keeping world transforms) and drop group empties."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(path))
    new = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    meshes = [o for o in new if o.type == "MESH"]
    for o in meshes:
        world = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = world
    for o in new:
        if o.type != "MESH":
            bpy.data.objects.remove(o)
    return meshes


def finish_meshes(objects):
    """Flat faces back from boolean triangles, sharp edges, small bevel, weighted normals."""
    done = set()
    for obj in objects:
        mats = {m.name.split(".")[0] for m in obj.data.materials if m}
        detail = obj.name.startswith(("chk", "mark_"))
        fine = any(n in obj.name for n in ("spring", "casing", "round"))
        if obj.data.name not in done:
            done.add(obj.data.name)
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-6)
            if not fine:
                bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(0.3), verts=bm.verts, edges=bm.edges,
                                         delimit={"MATERIAL"})
            bm.to_mesh(obj.data)
            bm.free()
            obj.data.shade_smooth()
            obj.data.set_sharp_from_angle(angle=math.radians(20 if detail else 35 if fine else 30))
        if not detail and not fine and "void" not in mats and not obj.modifiers:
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
# name: (colour, metallic, roughness, options)
MATERIALS = {
    "steel": ((0.062, 0.057, 0.050), 0.85, 0.40, dict(wear=0.7, grain=0.25)),
    "receiver": ((0.040, 0.038, 0.034), 0.7, 0.44, dict(wear=0.75, grain=0.2)),
    "receiver_edge": ((0.052, 0.050, 0.045), 0.75, 0.40, dict(wear=0.65, grain=0.2)),
    "black_steel": ((0.015, 0.015, 0.017), 0.75, 0.36, dict(wear=0.55, grain=0.15)),
    "bolt_steel": ((0.11, 0.11, 0.115), 0.9, 0.30, dict(wear=0.5, grain=0.1)),
    "chrome": ((0.45, 0.46, 0.47), 0.98, 0.24, dict(grain=0.08, rough_var=0.08)),
    "spring_steel": ((0.22, 0.22, 0.23), 0.95, 0.34, dict(tone_var=0.05)),
    "aluminium": ((0.20, 0.21, 0.22), 0.9, 0.55, dict(grain=0.35)),
    "polymer": ((0.011, 0.011, 0.013), 0.0, 0.40, dict(wear=0.3, wear_color=(0.07, 0.07, 0.075), grain=0.45,
                                                      grain_scale=1700.0, rough_var=0.035, tone_var=0.04)),
    "rubber": ((0.008, 0.008, 0.009), 0.0, 0.62, dict(grain=0.6, grain_scale=1200.0)),
    "magazine": ((0.030, 0.030, 0.034), 0.75, 0.38, dict(wear=0.8, wear_color=(0.30, 0.30, 0.31), grain=0.15)),
    "follower": ((0.045, 0.060, 0.030), 0.0, 0.50, dict(grain=0.3)),
    "engraving": ((0.22, 0.215, 0.20), 0.5, 0.5, dict(rough_var=0.02)),
    "void": ((0.002, 0.002, 0.002), 0.0, 0.9, dict(rough_var=0.0, tone_var=0.0)),
    "brass": ((0.72, 0.50, 0.19), 1.0, 0.27, dict(rough_var=0.08, tone_var=0.1, grain=0.04)),
    "primer": ((0.48, 0.39, 0.22), 1.0, 0.36, dict()),
    "copper": ((0.66, 0.24, 0.12), 1.0, 0.30, dict(tone_var=0.08)),
    "tip_green": ((0.010, 0.10, 0.040), 0.25, 0.45, dict()),
}


def make_materials(wear=True):
    for name, (color, metallic, rough, options) in MATERIALS.items():
        for mat in bpy.data.materials:
            if mat.name.split(".")[0] == name:
                opts = dict(options)
                if not wear:  # the Bevel shader node behind the edge wear is costly in animations
                    opts.pop("wear", None)
                    opts.pop("wear_color", None)
                _procedural(mat, color, metallic, rough, **opts)


def _procedural(mat, color, metallic, rough, wear=0.0, wear_color=(0.3, 0.29, 0.27), grain=0.0,
                grain_scale=2600.0, rough_var=0.05, tone_var=0.08):
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    n = nt.nodes.new
    link = nt.links.new
    out = n("ShaderNodeOutputMaterial")
    bsdf = n("ShaderNodeBsdfPrincipled")
    link(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Metallic"].default_value = metallic
    # object coordinates, so the grain stays on the part while it moves
    coords = n("ShaderNodeTexCoord").outputs["Object"]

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

    smudge = noise(38.0, 6.0)
    roughness = remap(smudge, 0.35, 0.65, rough - rough_var, rough + rough_var)
    tone = remap(noise(14.0, 4.0), 0.3, 0.7, 1 - tone_var, 1 + tone_var)
    hsv = n("ShaderNodeHueSaturation")
    hsv.inputs["Color"].default_value = (*color, 1)
    link(tone, hsv.inputs["Value"])
    color_out = hsv.outputs["Color"]

    if wear:
        bevel = n("ShaderNodeBevel")
        bevel.samples = 4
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
        link(color_out, mix.inputs["A"])
        mix.inputs["B"].default_value = (*wear_color, 1)
        color_out = mix.outputs["Result"]
        roughness = math_node("SUBTRACT", roughness, math_node("MULTIPLY", factor, 0.12))

    link(color_out, bsdf.inputs["Base Color"])
    link(roughness, bsdf.inputs["Roughness"])
    if grain:
        bump = n("ShaderNodeBump")
        bump.inputs["Distance"].default_value = 0.00012
        bump.inputs["Strength"].default_value = grain
        link(noise(grain_scale, 2.0), bump.inputs["Height"])
        link(bump.outputs["Normal"], bsdf.inputs["Normal"])


# ---------------- studio ----------------
def studio_world(scene, strength=0.55):
    """Studio HDRI for light and reflections, a flat colour behind the subject. Returns that colour node."""
    world = bpy.data.worlds.new("studio")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(os.path.join(bpy.utils.resource_path("LOCAL"), "datafiles", "studiolights",
                                                  "world", "studio.exr"))
    light_bg = nt.nodes.new("ShaderNodeBackground")
    light_bg.inputs["Strength"].default_value = strength
    nt.links.new(env.outputs["Color"], light_bg.inputs["Color"])
    cam_bg = nt.nodes.new("ShaderNodeBackground")
    path = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(path.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(light_bg.outputs["Background"], mix.inputs[1])
    nt.links.new(cam_bg.outputs["Background"], mix.inputs[2])
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return cam_bg.inputs["Color"]


def area_light(scene, name, center, offset, energy, size, color=(1, 1, 1), size_y=None):
    light = bpy.data.lights.new(name, "AREA")
    light.energy, light.color = energy, color
    light.shape = "RECTANGLE"
    light.size, light.size_y = size, size_y or size
    obj = bpy.data.objects.new(name, light)
    scene.collection.objects.link(obj)
    obj.location = Vector(center) + Vector(offset)
    obj.rotation_euler = (-Vector(offset)).to_track_quat("-Z", "Y").to_euler()
    return obj


def cycles(scene, samples):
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
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
