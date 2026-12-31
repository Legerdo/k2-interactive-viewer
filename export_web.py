"""Export the finished model for the web viewer: flat faces merged, edges bevelled, Z-up, one mesh per part.

Usage: blender -b --factory-startup --python export_web.py
"""
import os
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k2scene as ks  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
meshes = ks.import_glb(os.path.join(ks.OUT, "k2.glb"))
ammo = ks.import_glb(os.path.join(ks.OUT, "rounds.glb"))


def join(objs, name):
    for o in objs:
        o.data = o.data.copy()
        o.data.transform(o.matrix_world)
        o.matrix_world = Matrix.Identity(4)
    with bpy.context.temp_override(active_object=objs[0], selected_editable_objects=objs):
        bpy.ops.object.join()
    objs[0].name = name
    return objs[0]


ammo_by = {ks.base(o): o for o in ammo}
round_obj = join([ammo_by[n] for n in ("round_case", "round_primer", "round_bullet", "round_tip")], "round")
casing = join([ammo_by["casing"], ammo_by["casing_primer"]], "casing")
casing.data.transform(Matrix.Translation((-0.02235, -0.08, 0)))  # origin at mid-length
checker = join([o for o in meshes if o.name.startswith("chk")], "grip_checker")
parts = [o for o in bpy.context.scene.objects if o.type == "MESH"]
for o in parts:
    o.name = ks.base(o)
ks.finish_meshes(parts)
for o in parts:
    for m in o.modifiers:
        if m.type == "BEVEL":
            m.segments = 2
for mat in bpy.data.materials:
    spec = ks.MATERIALS.get(mat.name.split(".")[0])
    if not spec:
        continue
    color, metallic, rough, _ = spec
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = rough

target = os.path.join(ks.OUT, "k2_web.glb")
bpy.ops.export_scene.gltf(filepath=target, export_format="GLB", export_apply=True, export_yup=False,
                          export_texcoords=False, export_normals=True, export_tangents=False,
                          export_vertex_color="NONE", export_animations=False, export_cameras=False,
                          export_lights=False)
deps = bpy.context.evaluated_depsgraph_get()
tris = 0
for o in parts:
    me = o.evaluated_get(deps).to_mesh()
    me.calc_loop_triangles()
    tris += len(me.loop_triangles)
print("EXPORT", target, "objects", len(parts), "triangles", tris, "bytes", os.path.getsize(target))
