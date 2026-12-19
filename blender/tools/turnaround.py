# Renders front (-Y side), back (+Y side) and top views of each model with Workbench + textures.
import bpy, os, math
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "assets", "models")
OUT = os.path.join(HERE, "..", "build", "turnaround")
os.makedirs(OUT, exist_ok=True)

VIEWS = {"front": (Vector((0, -1, 0.25)), "Z"), "back": (Vector((0, 1, 0.25)), "Z"), "top": (Vector((0, -0.01, 1)), "Y")}

for mid in sorted(os.listdir(ROOT)):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, mid, mid + ".gltf"))
    pts = [o.matrix_world @ Vector(c) for o in bpy.data.objects if o.type == "MESH" for c in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    center, size = (mn + mx) / 2, (mx - mn).length
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "TEXTURE"
    sc.render.resolution_x, sc.render.resolution_y = 420, 300
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = size * 1.05
    cam.data.clip_end = size * 10
    sc.camera = cam
    for name, (d, up) in VIEWS.items():
        cam.location = center + d.normalized() * size * 2
        cam.rotation_euler = (-d).to_track_quat("-Z", up).to_euler()
        sc.render.filepath = os.path.join(OUT, f"{mid}__{name}.png")
        bpy.ops.render.render(write_still=True)
    print("done", mid)
