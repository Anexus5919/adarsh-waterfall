"""
Stage 4: the landscape around the falls. A lake the waterfall drains into (the water surface itself is
rendered in the browser with planar reflections), its far shore rising into forested hills, high
forest behind the cliffs, two ranges of distant mountains, and about a thousand tree cards
(impostors from 00_impostors.py) on the shores and hills.

Run:  blender --background --python-exit-code 1 --python 04_landscape.py [-- --no-render]
Out:  public/models/landscape.glb, blender/build/landscape.blend, blender/build/preview_landscape.png
"""
import json
import math
import os
import random
import sys

import bpy
from mathutils import Vector, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C          # noqa: E402
import layout as L          # noqa: E402
import terrain as T         # noqa: E402

random.seed(41)
NO_RENDER = "--no-render" in sys.argv
sc = C.reset_scene()
LAND = C.collection("Landscape")
TEX = os.path.join(C.ASSETS, "textures")
LAKE_Z = L.LAKE_Z


def smoothstep(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def fbm(x, y, seed=0.0, octaves=4):
    return noise.fractal(Vector((x, y, seed)), 0.55, 2.0, octaves)


# ------------------------------------------------------------------ height field
back_len, back_sample = T._polyline_frame(L.BACK_FOOT)


def behind_back_cliff(x, y):
    """Signed distance behind the back cliff's foot line (positive = behind it, away from the lake)."""
    q = Vector((x, y, 0))
    best, best_d = None, 1e9
    acc = 0.0
    for a, b in zip(L.BACK_FOOT, L.BACK_FOOT[1:]):
        ab = b - a
        t = max(0.0, min(1.0, (q - a).dot(ab) / ab.length_squared))
        p = a + ab * t
        d = (q - p).length
        if d < best_d:
            tan = ab.normalized()
            n = Vector((-tan.y, tan.x, 0))          # the face normal (towards the lake)
            best_d, best = d, -(q - p).dot(n)
        acc += ab.length
    return best


def shore_y(x):
    return 36.0 + 9.0 * noise.noise(Vector((x * 0.025, 1.7, 0.3))) + 4.0 * noise.noise(Vector((x * 0.08, 5.3, 0.9)))


def height(x, y):
    t = y - shore_y(x)
    if t < 0:
        h = LAKE_Z - 2.2 + 1.9 * smoothstep(-14, 0, t)
    else:
        hills = 11.0 * (fbm(x * 0.011, y * 0.011, 2.0) * 0.5 + 0.5) + 3.5 * fbm(x * 0.035, y * 0.035, 5.0, 3)
        h = LAKE_Z + 0.2 + 1.4 * smoothstep(0, 7, t) + 0.04 * t + hills * smoothstep(3, 45, t)
    if x > -10:
        b = behind_back_cliff(x, y)
        # A plateau only in a band right behind the back cliff, inside its span: past about 25 m it
        # runs down into the hills. Every edge of it then sits behind the cliff from the camera, so
        # no bare terrain wall shows past the cliff's left end.
        m = smoothstep(1.5, 5.0, b) * smoothstep(4.5, 9.0, x) * (1.0 - smoothstep(22.0, 40.0, b))
        if m > 0:
            high = 14.5 + 0.05 * b + 2.0 * (fbm(x * 0.02, y * 0.02, 8.0) * 0.5 + 0.5)
            h = h + (max(h, high) - h) * m
    return h


def colour(x, y, h, slope):
    """Vertex tint, multiplied with the grass/rock texture in the shader."""
    if h < LAKE_Z - 0.15:
        return (0.35, 0.36, 0.3)
    t = y - shore_y(x)
    forest = smoothstep(-0.15, 0.35, fbm(x * 0.03, y * 0.03, 11.0))
    meadow = (0.72, 0.9, 0.5)
    wood = (0.36, 0.52, 0.27)
    c = [meadow[i] + (wood[i] - meadow[i]) * forest for i in range(3)]
    if 0 <= t < 3.5 and h < LAKE_Z + 1.5:         # muddy, pebbly shore
        k = 1 - smoothstep(1.0, 3.5, t)
        c = [c[i] + ((0.85, 0.78, 0.66)[i] - c[i]) * k for i in range(3)]
    rock = smoothstep(0.55, 0.9, slope)
    c = [c[i] + ((0.92, 0.9, 0.86)[i] - c[i]) * rock for i in range(3)]
    return tuple(c)


def grid_mesh(name, xs, ys, hfun, mat, uv_scale=10.0):
    verts, cols, uvs = [], [], []
    nx, ny = len(xs), len(ys)
    H = [[hfun(x, y) for x in xs] for y in ys]
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            h = H[j][i]
            dx = (H[j][min(i + 1, nx - 1)] - H[j][max(i - 1, 0)]) / max(1e-6, xs[min(i + 1, nx - 1)] - xs[max(i - 1, 0)])
            dy = (H[min(j + 1, ny - 1)][i] - H[max(j - 1, 0)][i]) / max(1e-6, ys[min(j + 1, ny - 1)] - ys[max(j - 1, 0)])
            slope = math.sqrt(dx * dx + dy * dy)
            verts.append(Vector((x, y, h)))
            cols.append(colour(x, y, h, slope))
            uvs.append((x / uv_scale, y / uv_scale))
    faces = [(j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i)
             for j in range(ny - 1) for i in range(nx - 1)]
    obj = C.mesh_object(name, verts, faces, LAND)
    me = obj.data
    layer = me.uv_layers.new(name="UVMap")
    for li in me.loops:
        layer.data[li.index].uv = uvs[li.vertex_index]
    ca = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="POINT")
    for i, c in enumerate(cols):
        ca.data[i].color = (*c, 1.0)
    me.color_attributes.active_color = ca
    me.materials.append(mat)
    C.smooth(obj, 80)
    return obj, H


def tinted_material(name, tex_id):
    """Texture x vertex colour (the glTF exporter keeps COLOR_0; three multiplies it in)."""
    mat = T.textured_material(name, TEX, tex_id)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    attr = nt.nodes.new("ShaderNodeVertexColor")
    attr.layer_name = "Col"
    diff = next(n for n in nt.nodes if n.type == "TEX_IMAGE" and "diff" in n.image.name)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    nt.links.new(diff.outputs["Color"], mix.inputs["A"])
    nt.links.new(attr.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    return mat


GROUND_MAT = tinted_material("Ground", "aerial_grass_rock")

# valley: finer near the lake and cliffs, coarser far away
xs = [x * 2.5 for x in range(-48, 49)]
ys = [y * 2.5 for y in range(-14, 41)] + [100 + y * 5.0 for y in range(1, 21)]
ground, _ = grid_mesh("Land_Valley", xs, ys, height, GROUND_MAT, uv_scale=9.0)
print(f"[land] valley tris {C.tri_count(ground)}")


# ------------------------------------------------------------------ distant mountains (two ranges)
def ridge(y0, base, amp, seed):
    def h(x, y):
        d = y - y0
        r = 1.0 - abs(noise.noise(Vector((x * 0.006, seed, 0.0))))
        r2 = 1.0 - abs(noise.noise(Vector((x * 0.017, seed + 3.1, 0.0))))
        peak = base + amp * (0.65 * r * r + 0.35 * r2 * r2)
        prof = max(0.0, 1.0 - (d / 70.0) ** 2) if d > 0 else max(0.0, 1.0 - (d / 55.0) ** 2)
        return -5.0 + (peak + 5.0) * prof ** 0.7 + 4.0 * fbm(x * 0.03, y * 0.03, seed + 7.0, 3)
    return h


MOUNT_MAT = tinted_material("Mountain", "aerial_grass_rock")
mx = [x * 8.0 for x in range(-60, 61)]
my_a = [255 + y * 6.0 for y in range(-10, 13)]
my_b = [430 + y * 8.0 for y in range(-10, 13)]
ma, _ = grid_mesh("Land_RangeNear", mx, my_a, ridge(255, 10, 18, 1.3), MOUNT_MAT, uv_scale=40.0)
mb, _ = grid_mesh("Land_RangeFar", [x * 1.5 for x in mx], my_b, ridge(430, 20, 32, 4.7), MOUNT_MAT, uv_scale=60.0)
print(f"[land] ranges tris {C.tri_count(ma) + C.tri_count(mb)}")

# ------------------------------------------------------------------ forest: tree cards facing the camera
IMP = os.path.join(C.BUILD, "impostors")
meta = {}
for fn in sorted(os.listdir(IMP)):
    if fn.endswith(".json"):
        with open(os.path.join(IMP, fn)) as fh:
            meta[fn[:-5]] = json.load(fh)
KINDS = [("island_tree_02", 5, (5.5, 8.5)), ("searsia_lucida", 4, (3.5, 6.0)), ("fir_sapling", 6, (6.0, 10.0)),
         ("shrub_02", 2, (1.6, 2.6))]
choices = [(k, rng) for pre, wt, rng in KINDS for k in meta if k.startswith(pre) and meta[k]["height"] > 0.7
           for _ in range(wt)]
cards = {}


def add_card(variant, base, h, flip):
    w = meta[variant]["width"] * h / meta[variant]["height"]
    to_cam = Vector((L.CAM_POS.x - base.x, L.CAM_POS.y - base.y, 0)).normalized()
    side = Vector((-to_cam.y, to_cam.x, 0))
    vs, fs, uv = cards.setdefault(variant, ([], [], []))
    i0 = len(vs)
    for (a, b) in ((-0.5, 0), (0.5, 0), (0.5, 1), (-0.5, 1)):
        vs.append(base + side * (a * w) + Vector((0, 0, b * h)))
        uv.append(((0.5 - a) if flip else (a + 0.5), b))
    fs.append((i0, i0 + 1, i0 + 2, i0 + 3))


n = 0
step = 3.2
y = 20.0
while y < 190:
    x = -112.0
    while x < 112:
        px, py = x + random.uniform(-1.4, 1.4), y + random.uniform(-1.4, 1.4)
        h = height(px, py)
        t = py - shore_y(px)
        behind = px > -9 and behind_back_cliff(px, py) > 2.0
        if h > LAKE_Z + 0.35 and (t > 1.2 or behind):
            dens = smoothstep(-0.25, 0.25, fbm(px * 0.03, py * 0.03, 11.0))      # the same mask as the dark woods
            if t < 12 and not behind:
                dens = max(dens, 0.65)                                           # a tree line along the shore
            if random.random() < dens * (0.75 if py < 90 else 0.45):
                variant, (h0, h1) = random.choice(choices)
                add_card(variant, Vector((px, py, h - 0.4)), random.uniform(h0, h1) * (1.0 + 0.004 * max(0, py - 60)),
                         random.random() < 0.5)
                n += 1
        x += step * (1.0 if py < 90 else 1.6)
    y += step * (1.0 if y < 90 else 1.6)


FAR_LONG_SIDE = 640      # these trees are 40 m or more away: about 250 px on screen at most


def far_copy(path, non_color=False):
    """The impostor scaled down for distant use (keeps the download and GPU memory small)."""
    img = bpy.data.images.load(path, check_existing=False)
    if non_color:
        img.colorspace_settings.name = "Non-Color"     # before scaling: changing it reloads the file
    w, h = img.size
    k = FAR_LONG_SIDE / max(w, h)
    if k < 1:
        img.scale(max(4, int(w * k)), max(4, int(h * k)))
    img.name = "far_" + os.path.splitext(os.path.basename(path))[0]
    return img


def card_material(variant):
    mat = bpy.data.materials.new("LCard_" + variant)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = far_copy(os.path.join(IMP, variant + ".png"))
    tex.extension = "CLIP"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    npath = os.path.join(IMP, variant + "_n.png")
    if os.path.exists(npath):                     # baked canopy normals: the browser lights the card in 3D
        ntex = nt.nodes.new("ShaderNodeTexImage")
        ntex.image = far_copy(npath, non_color=True)
        ntex.extension = "CLIP"
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(ntex.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.9
    return mat


for variant, (vs, fs, uv) in cards.items():
    o = C.mesh_object("tree_land_" + variant, vs, fs, LAND)
    layer = o.data.uv_layers.new(name="UVMap")
    for li in o.data.loops:
        layer.data[li.index].uv = uv[li.vertex_index]
    o.data.materials.append(card_material(variant))
print(f"[land] {n} tree cards in {len(cards)} meshes")

# ------------------------------------------------------------------ export + preview
C.export_glb(os.path.join(C.WEB_MODELS, "landscape.glb"), list(LAND.objects),
             export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
             export_image_format="WEBP", export_image_quality=90, export_vertex_color="ACTIVE",
             export_all_vertex_colors=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(C.BUILD, "landscape.blend"))
if not NO_RENDER:
    C.setup_preview(L)
    water = C.mesh_object("LakePreview", [Vector((-400, -60, LAKE_Z)), Vector((400, -60, LAKE_Z)),
                                          Vector((400, 300, LAKE_Z)), Vector((-400, 300, LAKE_Z))], [(0, 1, 2, 3)])
    water.data.materials.append(C.simple_material("LakeBlue", (0.08, 0.16, 0.18), roughness=0.05))
    C.render_still(os.path.join(C.BUILD, "preview_landscape.png"))
