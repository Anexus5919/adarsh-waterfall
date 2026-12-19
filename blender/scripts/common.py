"""Helpers shared by every build script (headless Blender 5.3)."""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
BLENDER_DIR = os.path.normpath(os.path.join(HERE, ".."))
ASSETS = os.path.join(BLENDER_DIR, "assets")
BUILD = os.path.join(BLENDER_DIR, "build")
WEB_MODELS = os.path.normpath(os.path.join(BLENDER_DIR, "..", "public", "models"))
for d in (BUILD, WEB_MODELS):
    os.makedirs(d, exist_ok=True)


def reset_scene():
    """Empty the file without read_factory_settings (that call can wipe extension packages)."""
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.curves,
                 bpy.data.armatures, bpy.data.actions, bpy.data.cameras, bpy.data.lights,
                 bpy.data.node_groups, bpy.data.fonts, bpy.data.textures):
        for item in list(coll):
            coll.remove(item)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    return bpy.context.scene


def collection(name, parent=None, exclude=False):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if c.name not in (parent or bpy.context.scene.collection).children:
        (parent or bpy.context.scene.collection).children.link(c)
    if exclude:
        bpy.context.view_layer.layer_collection.children[c.name].exclude = True
    return c


def move_to(obj, coll):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    coll.objects.link(obj)


def model_gltf(asset_id):
    """Path of a Poly Haven model, preferring the 2k texture set when it has been downloaded."""
    hi = os.path.join(ASSETS, "models", asset_id + "_2k", asset_id + ".gltf")
    return hi if os.path.exists(hi) else os.path.join(ASSETS, "models", asset_id, asset_id + ".gltf")


def tex_file(tex_dir, tex_id, kind):
    """`kind` is diff, nor_gl or arm; the 2k file wins when present."""
    for res in ("2k", "1k"):
        f = os.path.join(tex_dir, tex_id, f"{tex_id}_{kind}_{res}.jpg")
        if os.path.exists(f):
            return f
    raise FileNotFoundError(f"{tex_id}_{kind}")


def import_gltf(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def flatten(obj):
    """Bake the world transform into the mesh and clear parent and transform."""
    bpy.context.view_layer.update()  # matrix_world is stale right after setting location/scale
    mw = obj.matrix_world.copy()
    obj.parent = None
    obj.data.transform(mw)
    obj.matrix_world = Matrix.Identity(4)


def bottom_center_origin(obj):
    """Move mesh so its bounding-box bottom centre sits on the origin."""
    vs = obj.data.vertices
    xs = [v.co.x for v in vs]; ys = [v.co.y for v in vs]; zs = [v.co.z for v in vs]
    off = Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(zs)))
    obj.data.transform(Matrix.Translation(-off))
    return off


def bake_modifiers(obj):
    """Replace obj's mesh by its evaluated mesh (applies all modifiers without operators)."""
    dg = bpy.context.evaluated_depsgraph_get()
    new = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
    old = obj.data
    obj.modifiers.clear()
    obj.data = new
    if old.users == 0:
        bpy.data.meshes.remove(old)
    return obj


def decimate(obj, ratio):
    if ratio >= 1.0:
        return obj
    m = obj.modifiers.new("Decimate", "DECIMATE")
    m.ratio = ratio
    m.use_collapse_triangulate = True
    return bake_modifiers(obj)


def smooth(obj, angle_deg=40.0):
    me = obj.data
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    if hasattr(me, "set_sharp_from_angle"):
        me.set_sharp_from_angle(angle=math.radians(angle_deg))


def tri_count(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


def mesh_object(name, verts, faces, coll=None, uv_layers=None):
    """Build a mesh object; uv_layers: {name: [ (u,v) per loop ]}."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    for uv_name, loop_uvs in (uv_layers or {}).items():
        layer = me.uv_layers.new(name=uv_name)
        for i, uv in enumerate(loop_uvs):
            layer.data[i].uv = uv
    obj = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(obj)
    return obj


def grid_uvs(me, per_vertex_uv):
    """Turn a per-vertex UV function result (list indexed by vertex) into per-loop data."""
    return [per_vertex_uv[li.vertex_index] for li in me.loops]


def simple_material(name, color, roughness=0.5, metallic=0.0, alpha=1.0, emission=None):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Alpha"].default_value = alpha
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*emission[0], 1)
        bsdf.inputs["Emission Strength"].default_value = emission[1]
    mat.diffuse_color = (*color, alpha)
    return mat


def to_three(v):
    """Blender (x, y, z) -> Three.js (x, z, -y)."""
    return [round(v[0], 4), round(v[2], 4), round(-v[1], 4)]


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)


def export_glb(path, objects, **overrides):
    """Export only `objects`; every kwarg is checked against the exporter's real options."""
    bpy.context.view_layer.update()      # the object list can be stale if no operator has run yet
    for o in bpy.context.view_layer.objects:
        if o is not None:
            o.select_set(False)
    for o in objects:
        o.hide_set(False)
        o.hide_viewport = False
        o.select_set(True)
    kw = dict(filepath=path, export_format="GLB", use_selection=True, export_apply=True,
              export_yup=True, export_texcoords=True, export_normals=True,
              export_cameras=False, export_lights=False, export_extras=True)
    kw.update(overrides)
    valid = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
    dropped = [k for k in kw if k not in valid]
    if dropped:
        print("[export] dropped unknown options:", dropped)
    res = bpy.ops.export_scene.gltf(**{k: v for k, v in kw.items() if k in valid})
    assert res == {"FINISHED"}, res
    print(f"[export] {os.path.basename(path)}: {os.path.getsize(path)/1e6:.2f} MB, {len(objects)} objects")


def setup_preview(layout, res=(1600, 900), hdri=True, engine="EEVEE", samples=32):
    sc = bpy.context.scene
    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_data.sensor_fit = "VERTICAL"
    cam_data.angle = math.radians(layout.CAM_VFOV_DEG)
    cam_data.clip_end = 400
    cam = bpy.data.objects.new("PreviewCam", cam_data)
    sc.collection.objects.link(cam)
    cam.location = layout.CAM_POS
    cam.rotation_euler = (layout.CAM_TARGET - layout.CAM_POS).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = res
    if engine == "EEVEE":
        for name in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
            try:
                sc.render.engine = name
                break
            except TypeError:
                continue
        try:
            sc.eevee.taa_render_samples = samples
        except AttributeError:
            pass
    else:
        sc.render.engine = "CYCLES"
        sc.cycles.samples = samples
        sc.cycles.use_denoising = True
    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    sc.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
    if hdri:
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(os.path.join(ASSETS, "hdri", "forest_slope_2k.hdr") if os.path.exists(os.path.join(ASSETS, "hdri", "forest_slope_2k.hdr")) else os.path.join(ASSETS, "hdri", "forest_slope_1k.hdr"))
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = 0.6
    sun = bpy.data.objects.new("PreviewSun", bpy.data.lights.new("PreviewSun", "SUN"))
    sun.data.energy = 3.0
    sun.data.angle = math.radians(8)
    sun.rotation_euler = (math.radians(50), math.radians(-35), math.radians(-30))
    sc.collection.objects.link(sun)
    sc.view_settings.view_transform = "AgX"
    return cam


def render_still(path):
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("[render]", path)


def dark_backdrop(color=(0.012, 0.013, 0.015)):
    """Camera sees a near-black background (like the website) while the HDRI still lights the scene."""
    nt = bpy.context.scene.world.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_WORLD")
    bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
    dark = nt.nodes.new("ShaderNodeBackground")
    dark.inputs["Color"].default_value = (*color, 1)
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bg.outputs["Background"], mix.inputs[1])
    nt.links.new(dark.outputs["Background"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])