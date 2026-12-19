# Prints size, polycount, parts and materials of every downloaded model (headless).
import bpy, os, sys
from mathutils import Vector

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "models")
for mid in sorted(os.listdir(ROOT)):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, mid, mid + ".gltf"))
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    print(f"== {mid}: {len(meshes)} mesh objects")
    for o in meshes:
        bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
        mn = Vector((min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb)))
        mx = Vector((max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb)))
        tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
        mats = [m.name + ("(blend:" + str(getattr(m, "blend_method", "?")) + ")") for m in o.data.materials if m]
        print(f"   {o.name:28s} tris={tris:7d} size=({mx.x-mn.x:.2f},{mx.y-mn.y:.2f},{mx.z-mn.z:.2f}) "
              f"min=({mn.x:.2f},{mn.y:.2f},{mn.z:.2f}) mats={mats}")
    for m in bpy.data.materials:
        if not m.node_tree:
            continue
        imgs = [n.image.name for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        alpha_linked = bool(bsdf and bsdf.inputs["Alpha"].is_linked)
        print(f"   material {m.name}: images={imgs} alpha_linked={alpha_linked}")
