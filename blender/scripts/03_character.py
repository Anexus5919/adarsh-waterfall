"""
Stage 3: the character, a realistic young man built from MakeHuman's CC0 assets with MPFB 2.
  body      MPFB base mesh shaped by MakeHuman macro targets (male, about 25, athletic build,
            mixed South Asian features); CC0 young male skin retinted to a warm medium brown
  face      high-poly brown eyes, eyebrow008, eyelashes01, short01 hair (textured crop) retinted near-black
  hands     relaxed: MakeHuman's finger bones are curled and baked into the mesh before folding
  clothing  male_casualsuit06 (t-shirt recoloured deep red with the print removed, jeans) and
            shoes05 sneakers, fitted by MPFB; the skin under the clothes is deleted
  rig       MPFB's game_engine rig gives the joint positions and skin weights; both are folded into
            our 19-bone "Rig" (fingers into hand, ball into foot, the two lower spine bones into spine)
One armature, one skinned mesh, five Actions: Enter, Slide, Crouch, Launch, Tuck. Root motion is
NOT baked: the website moves the character along the physics path and only plays in-place poses.

Needs: MPFB extension  (blender --online-mode --command extension install mpfb --sync --enable)
       blender/assets/mpfb/system_assets  (MakeHuman system assets, CC0, see assets/CREDITS-character.md)
Run:  blender --background --python-exit-code 1 --python 03_character.py
In:   blender/build/scene_typography.blend
Out:  public/models/character.glb, blender/build/adarsh_waterfall.blend (master file),
      blender/build/character_textures/*, blender/build/poses/*.png (pose previews and review renders)
"""
import importlib
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Quaternion, Vector, kdtree
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import layout as L  # noqa: E402

MH = os.path.join(C.ASSETS, "mpfb", "system_assets")
TEX = os.path.join(C.BUILD, "character_textures")
os.makedirs(TEX, exist_ok=True)

for attempt in range(12):  # stage 2 may be rewriting the file right now
    try:
        bpy.ops.wm.open_mainfile(filepath=os.path.join(C.BUILD, "scene_typography.blend"))
        break
    except RuntimeError as err:
        print("[char] could not open scene_typography.blend, retrying:", err)
        time.sleep(20)
else:
    raise SystemExit("scene_typography.blend could not be opened")
sc = bpy.context.scene
sc.render.fps = 30
sc.render.fps_base = 1.0
CHAR = C.collection("Character")
for o in list(CHAR.objects):
    bpy.data.objects.remove(o, do_unlink=True)
bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children[CHAR.name]

try:
    MPFB = importlib.import_module("bl_ext.blender_org.mpfb")
except ImportError as err:
    raise SystemExit("MPFB is not installed: blender --online-mode --command extension install mpfb "
                     "--sync --enable") from err
HS = importlib.import_module(MPFB.__name__ + ".services.humanservice").HumanService

# ---------------------------------------------------------------- the human (MPFB)
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
HAIR_ID = ARGS[ARGS.index("--hair") + 1] if "--hair" in ARGS else "short01"
PALM_SIGN = -1.0 if "--flip-curl" in ARGS else 1.0
SCALE = 0.90  # MPFB metres are scale 0.1; 0.9 of that puts the pelvis at ~0.87 m and the head top at ~1.62 m
MACRO = {"gender": 1.0, "age": 0.5, "muscle": 0.62, "weight": 0.45, "proportions": 0.7, "height": 0.55,
         "cupsize": 0.5, "firmness": 0.5,
         "race": {"caucasian": 0.55, "african": 0.25, "asian": 0.20}}
for o in bpy.context.view_layer.objects:
    o.select_set(False)
human = HS.create_human(mask_helpers=True, detailed_helpers=True, extra_vertex_groups=True,
                        feet_on_ground=True, scale=0.1 * SCALE, macro_detail_dict=MACRO)
mrig = HS.add_builtin_rig(human, "game_engine", import_weights=True)
ASSETS = {  # role: (mhclo file under system_assets, MPFB asset type)
    "eyes": ("eyes/high-poly/high-poly.mhclo", "Eyes"),
    "brows": ("eyebrows/eyebrow008/eyebrow008.mhclo", "Eyebrows"),
    "lashes": ("eyelashes/eyelashes01/eyelashes01.mhclo", "Eyelashes"),
    "hair": (f"hair/{HAIR_ID}/{HAIR_ID}.mhclo", "Hair"),
    "suit": ("clothes/male_casualsuit06/male_casualsuit06.mhclo", "Clothes"),
    "shoes": ("clothes/shoes05/shoes05.mhclo", "Clothes"),
}
parts = {"body": human}
for role, (rel, kind) in ASSETS.items():
    parts[role] = HS.add_mhclo_asset(os.path.join(MH, rel), human, asset_type=kind, subdiv_levels=0,
                                     material_type="MAKESKIN")
bpy.context.view_layer.update()
MB = {b.name: (mrig.matrix_world @ b.head_local, mrig.matrix_world @ b.tail_local) for b in mrig.data.bones}

# relaxed hands: curl MakeHuman's finger bones towards the palm and bake that into the body mesh
# (our rig folds the fingers into the hand bone, so straight rest fingers would stay straight forever)
CURL = {"thumb": (4, 10, 8), "index": (14, 24, 12), "middle": (18, 30, 14), "ring": (22, 36, 16),
        "pinky": (26, 40, 18)}          # degrees at the knuckle, middle and end joints


def curl_fingers():
    bones = mrig.data.bones
    for s in ("l", "r"):
        w = bones[f"hand_{s}"].head_local
        a, b = bones[f"index_01_{s}"].head_local, bones[f"pinky_01_{s}"].head_local
        n = ((a + b) / 2 - w).normalized().cross((a - b).normalized()).normalized()
        if (bones[f"thumb_03_{s}"].tail_local - w).dot(n) < 0:      # the thumb sits on the palm side
            n = -n
        n *= PALM_SIGN
        for f, angs in CURL.items():
            for i, ang in enumerate(angs, 1):
                bone = bones.get(f"{f}_0{i}_{s}")
                if bone is None:
                    continue
                d = (bone.tail_local - bone.head_local).normalized()
                axis = bone.matrix_local.to_3x3().inverted() @ d.cross(n).normalized()
                pb = mrig.pose.bones[bone.name]
                pb.rotation_mode = "QUATERNION"
                pb.rotation_quaternion = Quaternion(axis, math.radians(ang))


curl_fingers()

# bake every part in rest pose: macro shape keys, helper mask and the "delete under clothes" masks
# (the body keeps its armature so the curled fingers bake in; every other bone is at rest)
for role, o in parts.items():
    for m in o.modifiers:
        if m.type == "ARMATURE" and role != "body":
            m.show_viewport = m.show_render = False
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
for role, o in parts.items():
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    old = o.data
    o.modifiers.clear()
    o.data = me
    if old.users == 0:
        bpy.data.meshes.remove(old)
    C.flatten(o)
    for key in list(o.keys()):
        del o[key]
    print(f"[char] part {role:6s} verts {len(me.vertices):6d} tris {C.tri_count(o):6d}")



def tuck_skin(body, covers, gap=0.005, reach=0.03):
    """Push skin that pokes through (or grazes) the clothes to sit just inside them."""
    co, polys = [], []
    for o in covers:
        off = len(co)
        co += [v.co.copy() for v in o.data.vertices]
        polys += [tuple(i + off for i in p.vertices) for p in o.data.polygons]
    bvh = BVHTree.FromPolygons(co, polys)
    moved = 0
    for v in body.data.vertices:
        n = v.normal.copy()
        behind = bvh.ray_cast(v.co, -n, reach)
        ahead = bvh.ray_cast(v.co, n, reach)
        if behind[0] is not None:  # cloth is under this skin point: the skin pokes out
            v.co = v.co - n * (behind[3] + gap)
            moved += 1
        elif ahead[0] is not None and ahead[3] < gap:
            v.co = v.co - n * (gap - ahead[3])
            moved += 1
    body.data.update()
    return moved


print("[char] skin verts tucked under clothes:", tuck_skin(parts["body"], [parts["suit"], parts["shoes"]]))


# ---------------------------------------------------------------- textures (numpy on the CC0 maps)
def to_lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def px_load(path, size):
    img = bpy.data.images.load(path, check_existing=False)
    if tuple(img.size) != (size, size):
        img.scale(size, size)
    a = np.empty(size * size * 4, np.float32)
    img.pixels.foreach_get(a)
    bpy.data.images.remove(img)
    return a.reshape(size, size, 4)  # row 0 is the bottom of the image (uv v = 0)


def px_save(a, name, fmt="JPEG", colorspace="sRGB", quality=90):
    h, w = a.shape[:2]
    img = bpy.data.images.new(name + "_tmp", w, h, alpha=(fmt == "PNG"))
    if fmt == "JPEG":
        a = a.copy()
        a[..., 3] = 1.0
    img.pixels.foreach_set(np.ascontiguousarray(a, np.float32).ravel())
    path = os.path.join(TEX, name + (".jpg" if fmt == "JPEG" else ".png"))
    img.file_format = fmt
    img.save(filepath=path, quality=quality)
    bpy.data.images.remove(img)
    out = bpy.data.images.load(path, check_existing=False)
    out.name = name
    out.colorspace_settings.name = colorspace
    print(f"[char] texture {name}: {w}x{h} {os.path.getsize(path) / 1e3:.0f} kB")
    return out


def box_blur(x, r):
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (r + 1, r)
        c = np.cumsum(np.pad(x, pad, mode="edge"), axis=axis)
        n = c.shape[axis]
        x = (np.take(c, range(2 * r + 1, n), axis) - np.take(c, range(0, n - 2 * r - 1), axis)) / (2 * r + 1)
    return x


def luma(rgb):
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def tint_strands(a, srgb, power=1.15):
    """Recolour hair-like maps: keep the strand light/dark detail, replace the hue."""
    lum = luma(a[..., :3])
    mask = a[..., 3] > 0.5
    ref = lum[mask].mean() if mask.any() else lum.mean()
    detail = np.clip(lum / max(ref, 1e-4), 0.0, 3.0) ** power
    out = a.copy()
    out[..., :3] = to_srgb(to_lin(np.array(srgb))[None, None, :] * detail[..., None])
    return out


def uv_mask(obj, group, size):
    """Rasterise a vertex group into UV space (row 0 = v 0), weights interpolated across each triangle."""
    gi = obj.vertex_groups[group].index
    w = np.zeros(len(obj.data.vertices), np.float32)
    for v in obj.data.vertices:
        for g in v.groups:
            if g.group == gi:
                w[v.index] = g.weight
    me = obj.data
    me.calc_loop_triangles()
    uv = me.uv_layers.active.data
    mask = np.zeros((size, size), np.float32)
    for tri in me.loop_triangles:
        ws = np.array([w[me.loops[li].vertex_index] for li in tri.loops])
        if ws.max() <= 0.0:
            continue
        p = np.array([uv[li].uv[:] for li in tri.loops]) * size
        x0, y0 = np.clip(np.floor(p.min(0)).astype(int), 0, size - 1)
        x1, y1 = np.clip(np.ceil(p.max(0)).astype(int), 0, size - 1)
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        (ax, ay), (bx, by), (cx, cy) = p
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-9:
            continue
        l0 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
        l1 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
        l2 = 1 - l0 - l1
        inside = (l0 >= -0.02) & (l1 >= -0.02) & (l2 >= -0.02)
        val = np.where(inside, l0 * ws[0] + l1 * ws[1] + l2 * ws[2], 0.0)
        region = mask[y0:y1 + 1, x0:x1 + 1]
        np.maximum(region, val, out=region)
    return mask


SKIN_SRGB = (0.5, 0.335, 0.245)  # warm medium brown (mean of the whole skin map)
HAIR_SRGB = (0.12, 0.088, 0.07)  # very dark brown
SHIRT_LIN = np.array((0.17, 0.009, 0.012))  # deep red cotton albedo (sRGB ~0.45, 0.09, 0.11)

# skin: per-channel gain in linear light so the map's mean lands on SKIN_SRGB (pores, lips, veins kept)
skin = px_load(os.path.join(MH, "skins", "young_caucasian_male", "young_lightskinned_male_diffuse.png"), 2048)
lin = to_lin(skin[..., :3])
gain = to_lin(np.array(SKIN_SRGB)) / lin.reshape(-1, 3).mean(0)
lin = lin * gain
# scalp under the hair cards: dark like the hair roots, so the hairline and gaps between cards read as hair
scalp = np.clip(box_blur(uv_mask(parts["body"], "scalp", 2048), 10) * 1.1, 0.0, 0.92)[..., None]
roots = to_lin(np.array(HAIR_SRGB))[None, None, :] * (luma(lin) / luma(lin.reshape(-1, 3).mean(0)))[..., None]
skin[..., :3] = to_srgb(lin * (1 - scalp) + roots * scalp)
img_skin = px_save(skin, "char_skin", quality=88)

# shirt + jeans share one map; the shirt is the upper island (uv v > 0.577)
suit_dir = os.path.join(MH, "clothes", "male_casualsuit06")
suit = px_load(os.path.join(suit_dir, "male_casualsuit06_diffuse.png"), 1024)
ao = px_load(os.path.join(suit_dir, "male_casualsuit06_ao.png"), 1024)[..., 0]
rgb = suit[..., :3]
lum = luma(rgb)
sat = (rgb.max(-1) - rgb.min(-1)) / (rgb.max(-1) + 1e-4)
shirt_rows = np.zeros(lum.shape, bool)
shirt_rows[int(0.577 * lum.shape[0]):] = True
blur_l = box_blur(lum, 10)
logo = shirt_rows & ((sat > 0.06) | (lum < blur_l - 0.08))
logo = box_blur(logo.astype(np.float32), 6) > 0.02
keep = (~logo).astype(np.float32)
fill = box_blur(lum * keep, 28) / np.maximum(box_blur(keep, 28), 1e-3)
clean = np.where(logo, fill, lum)
ref = np.median(clean[shirt_rows])
detail = np.clip(clean / ref, 0.6, 1.6) ** 1.25
shirt_lin = SHIRT_LIN[None, None, :] * detail[..., None]
suit_lin = np.where(shirt_rows[..., None], shirt_lin, to_lin(rgb))
suit_lin *= (np.clip(ao, 0.0, 1.0) ** 0.8)[..., None]
suit[..., :3] = to_srgb(suit_lin)
img_suit = px_save(suit, "char_suit")
nrm = px_load(os.path.join(suit_dir, "male_casualsuit06_normal.png"), 1024)
img_suit_n = px_save(nrm, "char_suit_normal", colorspace="Non-Color", quality=92)

shoes = px_load(os.path.join(MH, "clothes", "shoes05", "shoes05_diffuse.png"), 1024)
img_shoes = px_save(shoes, "char_shoes")

hair = px_load(os.path.join(MH, "hair", HAIR_ID, f"{HAIR_ID}_diffuse.png"), 1024)
hair = tint_strands(hair, HAIR_SRGB, 1.5)
img_hair = px_save(hair, "char_hair", fmt="PNG")
brows = px_load(os.path.join(MH, "eyebrows", "eyebrow008", "eyebrow008.png"), 512)
img_brows = px_save(tint_strands(brows, (0.06, 0.045, 0.036), 1.0), "char_brows", fmt="PNG")
lashes = px_load(os.path.join(MH, "eyelashes", "eyelashes01", "eyelashes01.png"), 512)
img_lashes = px_save(tint_strands(lashes, (0.02, 0.016, 0.014), 1.0), "char_lashes", fmt="PNG")

# eyes: pull the reddish iris towards a deep brown, sclera untouched
eye = px_load(os.path.join(MH, "eyes", "materials", "brown_eye.png"), 512)
erg = to_lin(eye[..., :3])
esat = (eye[..., :3].max(-1) - eye[..., :3].min(-1)) / (eye[..., :3].max(-1) + 1e-4)
iris = np.clip((esat - 0.25) / 0.25, 0.0, 1.0)[..., None]
brown = luma(erg)[..., None] * np.array((1.35, 0.85, 0.55))[None, None, :] * 0.75
eye[..., :3] = to_srgb(erg * (1 - iris) + brown * iris)
img_eye = px_save(eye, "char_eyes", fmt="PNG")  # alpha 0 = cornea shell (masked out)


# ---------------------------------------------------------------- materials (plain Principled + image maps)
def material(name, img, rough, normal_img=None, alpha=None, cutoff=0.5, spec=0.5):
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name])
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.location = (-500, 200)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = spec
    if normal_img is not None:
        nt_tex = nt.nodes.new("ShaderNodeTexImage")
        nt_tex.image = normal_img
        nt_tex.location = (-700, -250)
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-300, -250)
        nt.links.new(nt_tex.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    if alpha == "MASK":  # glTF exporter reads 1 - (a < cutoff) as alphaMode MASK
        lt = nt.nodes.new("ShaderNodeMath")
        lt.operation = "LESS_THAN"
        lt.inputs[1].default_value = cutoff
        inv = nt.nodes.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        nt.links.new(tex.outputs["Alpha"], lt.inputs[0])
        nt.links.new(lt.outputs[0], inv.inputs[1])
        nt.links.new(inv.outputs[0], bsdf.inputs["Alpha"])
    elif alpha == "BLEND":
        nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        mat.surface_render_method = "BLENDED"
    return mat


M = {
    "Skin": material("Skin", img_skin, 0.52, spec=0.45),
    "Shirt": material("Shirt", img_suit, 0.86, img_suit_n, spec=0.3),
    "Pants": material("Pants", img_suit, 0.8, img_suit_n, spec=0.3),
    "Shoes": material("Shoes", img_shoes, 0.6, spec=0.4),
    "Hair": material("Hair", img_hair, 0.74, alpha="MASK", cutoff=0.35, spec=0.3),
    "Brows": material("Brows", img_brows, 0.7, alpha="BLEND"),
    "Lashes": material("Lashes", img_lashes, 0.7, alpha="BLEND"),
    "Eyes": material("Eyes", img_eye, 0.08, alpha="MASK", cutoff=0.5, spec=0.6),
}
ROLE_MAT = {"body": ["Skin"], "eyes": ["Eyes"], "brows": ["Brows"], "lashes": ["Lashes"], "hair": ["Hair"],
            "suit": ["Shirt", "Pants"], "shoes": ["Shoes"]}
for role, o in parts.items():
    o.data.materials.clear()
    for n in ROLE_MAT[role]:
        o.data.materials.append(M[n])
    if role == "suit":
        uv = o.data.uv_layers.active.data
        for p in o.data.polygons:
            v = sum(uv[li].uv.y for li in p.loop_indices) / p.loop_total
            p.material_index = 0 if v > 0.577 else 1
    o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))

# ---------------------------------------------------------------- our 19-bone rig at MakeHuman's joints
def H(n):
    return MB[n][0]


def T(n):
    return MB[n][1]


BONES = [  # name, head, tail, parent
    ("hips", H("pelvis"), H("spine_01"), None),
    ("spine", H("spine_01"), H("spine_03"), "hips"),
    ("chest", H("spine_03"), H("neck_01"), "spine"),
    ("neck", H("neck_01"), H("head"), "chest"),
    ("head", H("head"), T("head"), "neck"),
]
for s, m in (("L", "l"), ("R", "r")):
    BONES += [(f"shoulder.{s}", H(f"clavicle_{m}"), H(f"upperarm_{m}"), "chest"),
              (f"upper_arm.{s}", H(f"upperarm_{m}"), H(f"lowerarm_{m}"), f"shoulder.{s}"),
              (f"forearm.{s}", H(f"lowerarm_{m}"), H(f"hand_{m}"), f"upper_arm.{s}"),
              (f"hand.{s}", H(f"hand_{m}"), H(f"middle_01_{m}").lerp(T(f"middle_03_{m}"), 0.35), f"forearm.{s}"),
              (f"thigh.{s}", H(f"thigh_{m}"), H(f"calf_{m}"), "hips"),
              (f"shin.{s}", H(f"calf_{m}"), H(f"foot_{m}"), f"thigh.{s}"),
              (f"foot.{s}", H(f"foot_{m}"), T(f"ball_{m}"), f"shin.{s}")]
FOLD = {"hips": ["Root", "pelvis"], "spine": ["spine_01", "spine_02"], "chest": ["spine_03"],
        "neck": ["neck_01"], "head": ["head"]}
for s, m in (("L", "l"), ("R", "r")):
    FOLD[f"shoulder.{s}"] = [f"clavicle_{m}"]
    FOLD[f"upper_arm.{s}"] = [f"upperarm_{m}"]
    FOLD[f"forearm.{s}"] = [f"lowerarm_{m}"]
    FOLD[f"hand.{s}"] = [f"hand_{m}"] + [f"{f}_0{i}_{m}" for f in ("thumb", "index", "middle", "ring", "pinky")
                                         for i in (1, 2, 3)]
    FOLD[f"thigh.{s}"] = [f"thigh_{m}"]
    FOLD[f"shin.{s}"] = [f"calf_{m}"]
    FOLD[f"foot.{s}"] = [f"foot_{m}", f"ball_{m}"]
SRC = {src: dst for dst, srcs in FOLD.items() for src in srcs}

arm_data = bpy.data.armatures.new("Rig")
rig = bpy.data.objects.new("Rig", arm_data)
CHAR.objects.link(rig)
for o in bpy.context.view_layer.objects:
    o.select_set(False)
bpy.context.view_layer.objects.active = rig
with bpy.context.temp_override(active_object=rig, object=rig, selected_objects=[rig]):
    bpy.ops.object.mode_set(mode="EDIT")
    for name, h, t, p in BONES:
        b = arm_data.edit_bones.new(name)
        b.head, b.tail = h, t
        b.roll = 0.0
        if p:
            b.parent = arm_data.edit_bones[p]
            b.use_connect = (arm_data.edit_bones[p].tail - b.head).length < 1e-4
    bpy.ops.object.mode_set(mode="OBJECT")
print("[char] hips rest", tuple(round(x, 3) for x in BONES[0][1]),
      "head top", round(max((o.matrix_world @ Vector(c)).z for o in parts.values() for c in o.bound_box), 3))


def fold_weights(o):
    """Sum MakeHuman bone weights into our bone groups; drop helper/joint groups."""
    names = {g.index: SRC.get(g.name) for g in o.vertex_groups}
    acc = []
    for v in o.data.vertices:
        d = {}
        for g in v.groups:
            dst = names.get(g.group)
            if dst and g.weight > 0.0:
                d[dst] = d.get(dst, 0.0) + g.weight
        acc.append(d)
    o.vertex_groups.clear()
    groups = {n: o.vertex_groups.new(name=n) for n, *_ in BONES}
    for i, d in enumerate(acc):
        for n, w in d.items():
            groups[n].add([i], w, "REPLACE")
    return sum(1 for d in acc if not d)


for role, o in parts.items():
    print(f"[char] {role}: unweighted after fold {fold_weights(o)}")


def clean_weights(obj):
    """Per vertex: keep the 4 largest weights (>= 0.01, or the single largest), normalised to 1."""
    groups = list(obj.vertex_groups)
    for v in obj.data.vertices:
        ws = sorted(((g.weight, g.group) for g in v.groups if g.weight > 0.0), reverse=True)
        keep = [x for x in ws[:4] if x[0] >= 0.01] or ws[:1]
        tot = sum(w for w, _ in keep)
        current = {g.group for g in v.groups}
        for gi in current - {gi for _, gi in keep}:
            groups[gi].remove([v.index])
        for w, gi in keep:
            groups[gi].add([v.index], w / tot, "REPLACE")


# ---------------------------------------------------------------- join into one skinned mesh
body = parts["body"]
others = [o for r, o in parts.items() if r != "body"]
for o in bpy.context.view_layer.objects:
    o.select_set(False)
with bpy.context.temp_override(active_object=body, object=body, selected_objects=[body] + others,
                               selected_editable_objects=[body] + others):
    bpy.ops.object.join()
body.name = body.data.name = "CharacterMesh"
for key in list(body.data.keys()):
    del body.data[key]
C.move_to(body, CHAR)
for o in list(bpy.data.objects):  # MPFB's rig and anything else it made goes; only our two objects stay
    if o.name.startswith("Human") or (o.name in CHAR.objects and o not in (body, rig)):
        bpy.data.objects.remove(o, do_unlink=True)
am = body.modifiers.new("Armature", "ARMATURE")
am.object = rig
body.parent = rig
clean_weights(body)
# any vertex left without weights copies its nearest weighted neighbour
weighted = [v.index for v in body.data.vertices if v.groups]
kd = kdtree.KDTree(len(weighted))
for i in weighted:
    kd.insert(body.data.vertices[i].co, i)
kd.balance()
gname = {g.index: g.name for g in body.vertex_groups}
for v in body.data.vertices:
    if not v.groups:
        _, j, _ = kd.find(v.co)
        for g in body.data.vertices[j].groups:
            body.vertex_groups[gname[g.group]].add([v.index], g.weight, "REPLACE")
clean_weights(body)
unw = sum(1 for v in body.data.vertices if not any(g.weight > 0.0 for g in v.groups))
over = sum(1 for v in body.data.vertices if len(v.groups) > 4)
print(f"[char] final tris {C.tri_count(body)}, verts {len(body.data.vertices)}, unweighted {unw}, >4 infl {over}, "
      f"materials {[m.name for m in body.data.materials]}")
assert unw == 0 and over == 0, "bad weights in CharacterMesh"

# ---------------------------------------------------------------- poses -> actions
for pb in rig.pose.bones:
    pb.rotation_mode = "QUATERNION"

ORDERED = [b[0] for b in BONES]


def pose_dirs(dirs):
    """Pose every bone so it points along dirs[name] (armature space). Missing bones keep rest."""
    for pb in rig.pose.bones:
        pb.rotation_quaternion = Quaternion()
    bpy.context.view_layer.update()
    for name in ORDERED:
        pb = rig.pose.bones[name]
        if name not in dirs:
            continue
        bone = pb.bone
        rest = bone.matrix_local.to_3x3()
        rest_dir = (bone.tail_local - bone.head_local).normalized()
        want = Vector(dirs[name]).normalized()
        rot = rest_dir.rotation_difference(want).to_matrix()
        mtx = (rot @ rest).to_4x4()
        mtx.translation = pb.head
        pb.matrix = mtx
        bpy.context.view_layer.update()


def sym(d):
    """Expand {'thigh*': (x,y,z)} into .L and .R (mirrored on X)."""
    out = {}
    for k, v in d.items():
        if k.endswith("*"):
            base = k[:-1]
            out[f"{base}.L"] = v
            out[f"{base}.R"] = (-v[0], v[1], v[2])
        else:
            out[k] = v
    return out


POSES = {
    "Enter": sym({"hips": (0, 0.05, 1), "spine": (0, 0.02, 1), "chest": (0, -0.05, 1), "neck": (0, -0.15, 1),
                  "head": (0, -0.2, 1), "shoulder*": (1, 0, 0.1), "upper_arm*": (0.75, 0.1, 0.65),
                  "forearm*": (0.35, -0.1, 0.93), "hand*": (0.2, -0.1, 0.97), "thigh*": (0.12, -0.35, -0.93),
                  "shin*": (0.05, 0.3, -0.95), "foot*": (0, -0.9, -0.4)}),
    "Slide": sym({"hips": (0, 0.55, 0.84), "spine": (0, 0.55, 0.84), "chest": (0, 0.45, 0.89),
                  "neck": (0, 0.15, 0.99), "head": (0, -0.1, 1.0), "shoulder*": (1, 0.05, 0.0),
                  "upper_arm*": (0.75, 0.3, -0.58), "forearm*": (0.55, 0.05, -0.83), "hand*": (0.45, 0.0, -0.9),
                  "thigh*": (0.12, -0.97, -0.2), "shin*": (0.05, -0.92, -0.38), "foot*": (0, -0.35, 0.94)}),
    "Crouch": sym({"hips": (0, 0.2, 0.98), "spine": (0, -0.1, 0.99), "chest": (0, -0.35, 0.94),
                   "neck": (0, -0.45, 0.89), "head": (0, -0.3, 0.95), "shoulder*": (1, -0.1, 0.0),
                   "upper_arm*": (0.3, -0.8, -0.5), "forearm*": (0.05, -0.95, 0.3), "hand*": (0, -0.9, 0.4),
                   "thigh*": (0.16, -0.93, 0.33), "shin*": (0.04, -0.25, -0.97), "foot*": (0, -0.95, -0.25)}),
    "Launch": sym({"hips": (0, 0.0, 1), "spine": (0, -0.05, 1), "chest": (0, -0.08, 1), "neck": (0, -0.12, 1),
                   "head": (0, -0.18, 1), "shoulder*": (1, 0, 0.25), "upper_arm*": (0.3, -0.2, 0.93),
                   "forearm*": (0.12, -0.15, 0.98), "hand*": (0.06, -0.1, 0.99), "thigh*": (0.1, 0.12, -0.99),
                   "shin*": (0.06, 0.25, -0.97), "foot*": (0, 0.35, -0.94)}),
    "Tuck": sym({"hips": (0, 0.45, 0.89), "spine": (0, 0.05, 1), "chest": (0, -0.45, 0.89),
                 "neck": (0, -0.8, 0.6), "head": (0, -0.85, -0.25), "shoulder*": (0.9, -0.4, 0.0),
                 "upper_arm*": (0.25, -0.8, -0.55), "forearm*": (-0.75, -0.35, -0.55), "hand*": (-0.9, 0.1, -0.4),
                 "thigh*": (0.14, -0.72, 0.68), "shin*": (0.02, 0.5, -0.87), "foot*": (0, -0.55, -0.83)}),
}


ENTER_FRAMES = 43          # 1.4 s loop at 30 fps


def leg_dirs(side, hip_flex, abduct, knee_flex, plantar):
    """Thigh, shin and foot directions (armature space: front -Y, up +Z, the left side +X).
    Angles in degrees: hip_flex swings the thigh forward from hanging straight down, knee_flex bends
    the shin back from the thigh line, plantar points the foot down from its right-angle rest."""
    a, b, k, p = (math.radians(v) for v in (hip_flex, abduct, knee_flex, plantar))
    thigh = Vector((side * math.sin(b), -math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b)))
    th = a - k                                   # shin angle forward of straight down (negative = back)
    shin = Vector((side * math.sin(b) * 0.5, -math.sin(th), -math.cos(th)))
    f0 = Vector((0.0, -math.cos(th), math.sin(th)))   # foot at rest: perpendicular to the shin, forward
    foot = f0 * math.cos(p) + shin.normalized() * math.sin(p)
    return thigh.normalized(), shin.normalized(), foot.normalized()


def enter_pose(phase):
    """Free-fall drop: hips and knees flexed (left leg more tucked), feet relaxed, legs a little apart,
    back slightly arched, arms out and up with soft elbows, head looking down at the landing.
    `phase` drives a slow pedalling of the legs and a counter-balancing sway of the arms."""
    s, c2 = math.sin(phase), math.cos(phase)
    d = {}
    # (side, tag, hip flex, knee flex, abduction, plantar flex, pedal sign): left leg tucked, right trailing
    for side, tag, hip, knee, abd, pl, sgn in ((1, "L", 52, 92, 14, 30, 1), (-1, "R", 24, 52, 12, 22, -1)):
        thigh, shin, foot = leg_dirs(side, hip + 10 * sgn * s, abd + 2 * c2, knee + 14 * sgn * s, pl + 4 * c2)
        d[f"thigh.{tag}"], d[f"shin.{tag}"], d[f"foot.{tag}"] = thigh, shin, foot
        d[f"shoulder.{tag}"] = (side * 1.0, 0.03, 0.1 + 0.04 * sgn * s)
        # arms out to the side near shoulder height, elbows soft, forearms angled up and a little forward
        d[f"upper_arm.{tag}"] = (side * 0.95, 0.06 - 0.1 * sgn * c2, 0.15 + 0.1 * sgn * s)
        d[f"forearm.{tag}"] = (side * 0.7, -0.32 - 0.06 * sgn * c2, 0.58)
        d[f"hand.{tag}"] = (side * 0.66, -0.36, 0.62)
    d["hips"] = (0.02 * s, 0.12, 1.0)
    d["spine"] = (0.03 * s, 0.2, 0.98)
    d["chest"] = (-0.04 * s, 0.28, 0.96)             # slight arch, leaning back
    d["neck"] = (0.0, 0.0, 1.0)
    d["head"] = (0.03 * s, -0.52, 0.85)              # looking down at the water below
    return d


def key_pose(frame):
    for pb in rig.pose.bones:
        pb.keyframe_insert("rotation_quaternion", frame=frame)
        pb.keyframe_insert("location", frame=frame)


rig.animation_data_create()
for name, dirs in POSES.items():
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data.action = act
    if name == "Slide":  # balancing loop: arms counter-swing, torso sways
        for f, k in ((1, 0), (16, 1), (32, -1), (48, 0)):
            d = dict(dirs)
            d["upper_arm.L"] = (0.75, 0.3, -0.58 + 0.22 * k)
            d["upper_arm.R"] = (-0.75, 0.3, -0.58 - 0.22 * k)
            d["chest"] = (0.12 * k, 0.45, 0.89)
            d["head"] = (-0.08 * k, -0.1, 1.0)
            pose_dirs(d)
            key_pose(f)
    elif name == "Enter":  # natural free fall: bent, asymmetric legs pedal slowly; arms balance
        n_keys = 7
        for i in range(n_keys):
            f = 1 + round(i * (ENTER_FRAMES - 1) / (n_keys - 1))
            phase = 0.0 if i in (0, n_keys - 1) else 2 * math.pi * i / (n_keys - 1)   # first key == last key
            pose_dirs(enter_pose(phase))
            key_pose(f)
    else:
        pose_dirs(dirs)
        key_pose(1)
        key_pose(30)
    print(f"[char] action {name}")
rig.animation_data.action = None
for pb in rig.pose.bones:
    pb.rotation_quaternion = Quaternion()
    pb.location = (0, 0, 0)

# ---------------------------------------------------------------- export
for o in (rig, body):  # MPFB's bookkeeping properties would otherwise ride along as glTF extras
    for k in list(o.keys()):
        del o[k]
    for k in list(o.data.keys()):
        del o.data[k]
print("[char] custom props left:", list(body.keys()), list(rig.keys()))
C.export_glb(os.path.join(C.WEB_MODELS, "character.glb"), [rig, body],
             export_animation_mode="ACTIONS", export_animations=True, export_skins=True,
             export_influence_nb=4, export_def_bones=False, export_rest_position_armature=True,
             export_optimize_animation_size=False, export_force_sampling=True, export_frame_step=1,
             export_anim_single_armature=True, export_morph=False)

# ---------------------------------------------------------------- previews: poses + close-up review renders
prev_dir = os.path.join(C.BUILD, "poses")
os.makedirs(prev_dir, exist_ok=True)
for coll in bpy.data.collections:
    if coll.name != "Character":
        lc = bpy.context.view_layer.layer_collection.children.get(coll.name)
        if lc:
            lc.exclude = True
scene_world, scene_cam = sc.world, sc.camera
saved_render = (sc.render.engine, sc.render.resolution_x, sc.render.resolution_y, sc.eevee.taa_render_samples)
studio = bpy.data.worlds.new("CharStudio")
studio.use_nodes = True
bg = next(n for n in studio.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs[0].default_value = (0.30, 0.32, 0.35, 1.0)
bg.inputs[1].default_value = 0.55
sc.world = studio
sc.render.engine = "BLENDER_EEVEE"
sc.eevee.taa_render_samples = 48
lights = []
for nm, loc, energy, size in (("Key", (-1.3, -2.2, 2.3), 260, 1.6), ("Fill", (2.0, -1.6, 1.2), 90, 2.5),
                              ("Rim", (0.6, 2.2, 2.2), 180, 1.2)):
    lt = bpy.data.objects.new("Char" + nm, bpy.data.lights.new("Char" + nm, "AREA"))
    lt.data.energy = energy
    lt.data.size = size
    lt.location = loc
    lt.rotation_euler = (Vector((0, 0, 1.0)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    CHAR.objects.link(lt)
    lights.append(lt)
cam = bpy.data.objects.new("PoseCam", bpy.data.cameras.new("PoseCam"))
CHAR.objects.link(cam)
sc.camera = cam


def shoot(path, loc, target, lens, res):
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    sc.render.resolution_x, sc.render.resolution_y = res
    C.render_still(path)


def rest_pose():
    rig.animation_data.action = None
    for pb in rig.pose.bones:
        pb.rotation_quaternion = Quaternion()
        pb.location = (0, 0, 0)
    sc.frame_set(1)
    bpy.context.view_layer.update()


hz = H("pelvis").z
for name in ["Rest"] + list(POSES):
    rest_pose()
    if name != "Rest":
        rig.animation_data.action = bpy.data.actions.get(name)
        sc.frame_set(1)
    shoot(os.path.join(prev_dir, f"{name}.png"), (2.4, -3.3, 1.5), (0, 0, hz), 45, (420, 500))
rest_pose()
rig.animation_data.action = bpy.data.actions.get("Enter")
for fr in (1, 11, 22, 32):                       # the drop's loop, front three-quarter and side views
    sc.frame_set(fr)
    shoot(os.path.join(prev_dir, f"Enter_f{fr:02d}.png"), (2.4, -3.3, 1.5), (0, 0, hz), 45, (420, 500))
    shoot(os.path.join(prev_dir, f"Enter_side_f{fr:02d}.png"), (3.9, 0.0, 1.2), (0, 0, hz), 45, (420, 500))
rest_pose()
face = (H("head") + T("head")) * 0.5 + Vector((0, -0.03, -0.03))
hand = H("hand_l").lerp(T("middle_03_l"), 0.5)
REVIEW = [
    ("review_body_front", (0, -4.4, 0.95), (0, 0, 0.82), 50, (600, 960)),
    ("review_body_34", (2.5, -3.4, 1.1), (0, 0, 0.82), 50, (600, 960)),
    ("review_body_back", (-1.2, 4.2, 1.1), (0, 0, 0.82), 50, (600, 960)),
    ("review_head_front", face + Vector((0, -0.75, 0.02)), face, 85, (640, 720)),
    ("review_head_34", face + Vector((0.48, -0.58, 0.05)), face, 85, (640, 720)),
    ("review_head_side", face + Vector((0.76, 0.0, 0.02)), face, 85, (640, 720)),
    ("review_hand_L", hand + Vector((0.32, -0.38, 0.1)), hand, 85, (640, 560)),
    ("review_hand_L_back", hand + Vector((0.45, 0.2, 0.2)), hand, 85, (640, 560)),
    ("review_shoes", (0.6, -0.8, 0.32), (0.0, -0.05, 0.07), 60, (720, 480)),
    ("review_torso_34", (0.95, -1.1, 1.2), (0, 0, 1.05), 70, (640, 720)),
]
for name, loc, tgt, lens, res in REVIEW:
    shoot(os.path.join(prev_dir, f"{name}.png"), loc, tgt, lens, res)
for o in lights + [cam]:
    bpy.data.objects.remove(o, do_unlink=True)
sc.world = scene_world
bpy.data.worlds.remove(studio)
sc.render.engine, sc.render.resolution_x, sc.render.resolution_y, sc.eevee.taa_render_samples = saved_render
sc.camera = scene_cam
for coll in bpy.data.collections:
    lc = bpy.context.view_layer.layer_collection.children.get(coll.name)
    if lc and coll.name != "Library":
        lc.exclude = False
rig.location = L.PATH_TOUCHDOWN  # park the character on the top river in the master file
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(C.BUILD, "adarsh_waterfall.blend"))
