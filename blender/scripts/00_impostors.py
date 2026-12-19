"""
Stage 0: tree impostors. The Poly Haven tree scans are 0.3 to 1.5 million triangles each, far too heavy
for a browser, so each one is rendered once from the front (orthographic, transparent background)
into a texture. Stage 1 places these as camera-facing cards along the cliff tops (the forest canopy).

Two passes per plant, both unlit so the browser does the lighting:
  <id>_<k>.png    leaf and bark colour with the canopy's own ambient occlusion baked in
  <id>_<k>_n.png  camera-space normals (a tangent-space normal map for the card)
Colours are padded outwards under the transparent pixels so filtering never pulls in dark fringes.

Run:  blender --background --python-exit-code 1 --python 00_impostors.py
Out:  blender/build/impostors/<id>_<k>.png, <id>_<k>_n.png and <id>_<k>.json (card size in metres)
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C          # noqa: E402

OUT = os.path.join(C.BUILD, "impostors")
os.makedirs(OUT, exist_ok=True)
import numpy as np    # noqa: E402

TREES = ["island_tree_02", "searsia_lucida", "fir_sapling", "shrub_01", "shrub_02"]
LONG_SIDE = {"island_tree_02": 2048}      # pixels on the card's long side
LONG_SIDE_DEFAULT = 1536

def root_of(o):
    while o.parent is not None:
        o = o.parent
    return o


def render_group(sc, tree, k, meshes):
    """Orthographic front render of one plant; returns its size in metres."""
    bpy.context.view_layer.update()
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    for o in meshes:
        for corner in o.bound_box:
            w = o.matrix_world @ Vector(corner)
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
    size = hi - lo
    w_m, h_m = size.x * 1.04, size.z * 1.03
    centre = (lo + hi) / 2
    cam = sc.camera
    cam.data.ortho_scale = max(w_m, h_m)
    cam.location = (centre.x, lo.y - 30, centre.z + (h_m - size.z) / 2 * 0)
    px_per_m = LONG_SIDE.get(tree, LONG_SIDE_DEFAULT) / max(w_m, h_m)
    sc.render.resolution_x = max(64, int(w_m * px_per_m) // 4 * 4)
    sc.render.resolution_y = max(64, int(h_m * px_per_m) // 4 * 4)
    name = f"{tree}_{k}"
    for suffix, normals in (("", False), ("_n", True)):
        set_pass(normals)
        path = os.path.join(OUT, name + suffix + ".png")
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        pad_colours(path, (0.5, 0.5, 1.0) if normals else None)
    meta = {"width": round(w_m, 3), "height": round(h_m, 3)}
    with open(os.path.join(OUT, name + ".json"), "w") as f:
        json.dump(meta, f)
    print(f"[impostor] {name}: {w_m:.2f} x {h_m:.2f} m -> {sc.render.resolution_x}x{sc.render.resolution_y}")


PASS_LINKS = []        # (material output socket, albedo shader socket, normal shader socket)


def bake_materials(meshes, ao_distance):
    """Give every material two unlit outputs: albedo x AO, and camera-space normals."""
    done = set()
    for o in meshes:
        for slot in o.material_slots:
            mat = slot.material
            if mat is None or mat in done or not mat.use_nodes:
                continue
            done.add(mat)
            nt = mat.node_tree
            out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
            bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)

            def src(name):
                if bsdf is None:
                    return None
                s = bsdf.inputs[name]
                return s.links[0].from_socket if s.is_linked else None

            base, alpha, nrm = src("Base Color"), src("Alpha"), src("Normal")
            ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
            ao.inputs["Distance"].default_value = ao_distance
            ao.samples = 16
            if base is not None:
                nt.links.new(base, ao.inputs["Color"])
            elif bsdf is not None:
                ao.inputs["Color"].default_value = bsdf.inputs["Base Color"].default_value
            if nrm is not None:
                nt.links.new(nrm, ao.inputs["Normal"])
            emit_a = nt.nodes.new("ShaderNodeEmission")
            nt.links.new(ao.outputs["Color"], emit_a.inputs["Color"])

            # The impostor camera looks along +Y with +Z up, so the card's tangent frame is
            # right = +X, up = +Z, out of the card = -Y.
            geo = nt.nodes.new("ShaderNodeNewGeometry")
            sep = nt.nodes.new("ShaderNodeSeparateXYZ")
            nt.links.new(nrm if nrm is not None else geo.outputs["Normal"], sep.inputs["Vector"])
            neg = nt.nodes.new("ShaderNodeMath")
            neg.operation = "MULTIPLY"
            neg.inputs[1].default_value = -1.0
            nt.links.new(sep.outputs["Y"], neg.inputs[0])
            comb = nt.nodes.new("ShaderNodeCombineXYZ")
            nt.links.new(sep.outputs["X"], comb.inputs["X"])
            nt.links.new(sep.outputs["Z"], comb.inputs["Y"])
            nt.links.new(neg.outputs["Value"], comb.inputs["Z"])
            enc = nt.nodes.new("ShaderNodeVectorMath")
            enc.operation = "MULTIPLY_ADD"
            enc.inputs[1].default_value = (0.5, 0.5, 0.5)
            enc.inputs[2].default_value = (0.5, 0.5, 0.5)
            nt.links.new(comb.outputs["Vector"], enc.inputs[0])
            emit_n = nt.nodes.new("ShaderNodeEmission")
            nt.links.new(enc.outputs["Vector"], emit_n.inputs["Color"])

            shaders = []
            for emit in (emit_a, emit_n):
                transp = nt.nodes.new("ShaderNodeBsdfTransparent")
                mix = nt.nodes.new("ShaderNodeMixShader")
                if alpha is not None:
                    nt.links.new(alpha, mix.inputs["Fac"])
                else:
                    mix.inputs["Fac"].default_value = 1.0
                nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
                nt.links.new(emit.outputs["Emission"], mix.inputs[2])
                shaders.append(mix.outputs["Shader"])
            PASS_LINKS.append((nt, out.inputs["Surface"], shaders[0], shaders[1]))


def set_pass(normals):
    sc = bpy.context.scene
    for nt, surface, albedo, normal in PASS_LINKS:
        nt.links.new(normal if normals else albedo, surface)
    # normals must be written as raw values; colours as display sRGB like any texture
    sc.view_settings.view_transform = "Raw" if normals else "Standard"
    sc.view_settings.look = "None"


def pad_colours(path, fill):
    """Spread edge colours outwards under transparent pixels (alpha stays as rendered)."""
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    rgb, a = px[..., :3].copy(), px[..., 3]
    known = a > 0.5
    for _ in range(48):
        if known.all():
            break
        acc = np.zeros_like(rgb)
        cnt = np.zeros(a.shape, np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            k = np.roll(known, (dy, dx), (0, 1))
            acc += np.roll(rgb, (dy, dx), (0, 1)) * k[..., None]
            cnt += k
        grow = (~known) & (cnt > 0)
        rgb[grow] = acc[grow] / cnt[grow][:, None]
        known = known | grow
    if fill is not None:
        rgb[~known] = fill
    edge = a < 0.999
    px[..., :3][edge] = rgb[edge]
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


for tree in TREES:
    sc = C.reset_scene()
    objs = C.import_gltf(C.model_gltf(tree))
    meshes = [o for o in objs if o.type == "MESH"]
    groups = {}
    for o in meshes:
        groups.setdefault(root_of(o).name, []).append(o)
    # one mesh holding several plants: split it into loose parts by connectivity is too slow on 1M tris,
    # so fall back to rendering it whole
    cam_data = bpy.data.cameras.new("ImpCam")
    cam_data.type = "ORTHO"
    cam_data.clip_end = 200
    cam = bpy.data.objects.new("ImpCam", cam_data)
    sc.collection.objects.link(cam)
    cam.rotation_euler = (math.radians(90), 0, 0)
    sc.camera = cam
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    for name in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            sc.render.engine = name
            break
        except TypeError:
            continue
    try:
        sc.eevee.taa_render_samples = 48
    except AttributeError:
        pass
    sc.render.filter_size = 1.0          # crisp leaves (default 1.5 px blurs them)
    sc.view_settings.view_transform = "Standard"     # albedo-like: the browser does the tone mapping
    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    sc.world = world
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.55, 0.6, 0.62, 1)
    bg.inputs["Strength"].default_value = 0.55
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy = 2.4
    sun.data.angle = math.radians(20)
    sun.rotation_euler = (math.radians(35), 0, math.radians(-20))    # mostly from the front and above
    sc.collection.objects.link(sun)

    PASS_LINKS.clear()
    bpy.context.view_layer.update()
    hz = max((o.matrix_world @ Vector(cr)).z for o in meshes for cr in o.bound_box) - \
        min((o.matrix_world @ Vector(cr)).z for o in meshes for cr in o.bound_box)
    bake_materials(meshes, ao_distance=max(0.15, 0.06 * hz))
    print(f"[impostor] {tree}: {len(groups)} plant(s)")
    for k, (root, group) in enumerate(sorted(groups.items())):
        for o in meshes:
            o.hide_render = o not in group
        render_group(sc, tree, k, group)
