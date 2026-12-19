"""
Stage 1: rocks, vegetation, water geometry, character path and scene anchors.

Composition after the reference: a rock mass that rises to a tall tower on the right, falls that
face front-left and land in a basin, and a stream that steps down towards the front-left and stops
around the middle of the frame. The left half stays empty for the name.

Run:  blender --background --python-exit-code 1 --python 01_environment.py [-- --no-render]
Out:  public/models/environment.glb, public/models/water.glb, public/models/scene.json,
      blender/build/environment.blend, blender/build/preview_environment.png
"""
import math
import os
import random
import sys

import bpy
from mathutils import Euler, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C          # noqa: E402
import layout as L          # noqa: E402

random.seed(7)
NO_RENDER = "--no-render" in sys.argv
sc = C.reset_scene()
LIB = C.collection("Library", exclude=False)
ROCKS = C.collection("Rocks")
PLANTS = C.collection("Plants")
WATER = C.collection("Water")

# ------------------------------------------------------------------ library
# (asset id, decimate ratio, rename map or prefix)
ASSETS = [
    ("namaqualand_cliff_01", 0.30, "cliff01"),
    ("rock_face_01", 0.65, "rface01"),
    ("rock_face_02", 0.55, "rface02"),
    ("namaqualand_boulder_02", 0.25, "boulder02"),
    ("rock_moss_set_01", 0.55, "mossA"),
    ("rock_moss_set_02", 0.60, "mossB"),
    ("fern_02", 1.0, "fern"),
    ("shrub_04", 0.45, "shrub"),
    ("shrub_sorrel_01", 1.0, "sorrel"),
]
lib = {}
for asset_id, ratio, prefix in ASSETS:
    objs = [o for o in C.import_gltf(C.model_gltf(asset_id))]
    meshes = [o for o in objs if o.type == "MESH"]
    for o in objs:
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    if prefix == "sorrel":  # tiny pieces: join into one clump
        base = meshes[0]
        for o in meshes:
            C.flatten(o)
        with bpy.context.temp_override(active_object=base, object=base, selected_objects=meshes,
                                       selected_editable_objects=meshes):
            bpy.ops.object.join()
        meshes = [base]
    for idx, o in enumerate(sorted(meshes, key=lambda m: m.name)):
        C.flatten(o)
        C.decimate(o, ratio)
        C.bottom_center_origin(o)
        name = prefix if len(meshes) == 1 else f"{prefix}{idx + 1}"
        o.name = o.data.name = name
        C.move_to(o, LIB)
        o.hide_render = True
        o.hide_viewport = True
        lib[name] = o
        print(f"[lib] {name:10s} tris={C.tri_count(o):6d} dims={tuple(round(d, 2) for d in o.dimensions)}")


def place(name, loc, rot=(0, 0, 0), scale=1.0, coll=ROCKS, sink=0.0):
    src = lib[name]
    o = bpy.data.objects.new(f"{name}_inst", src.data)  # linked duplicate: mesh shared, exported once
    coll.objects.link(o)
    o.location = Vector(loc) - Vector((0, 0, sink))
    o.rotation_euler = Euler([math.radians(a) for a in rot])
    o.scale = (scale, scale, scale) if isinstance(scale, (int, float)) else scale
    return o


# ------------------------------------------------------------------ the cliff (procedural strata wall)
import terrain as T          # noqa: E402

FOOT = [Vector(p) for p in [(20.5, -9.5, 0), (15.0, -5.6, 0), (12.8, -2.9, 0), (L.LIP_R.x, L.LIP_R.y, 0), (L.LIP_L.x, L.LIP_L.y, 0),
                            (4.0, 2.7, 0), (2.4, 4.4, 0), (1.9, 7.5, 0), (1.2, 10.5, 0)]]
_seg = [(FOOT[i + 1] - FOOT[i]).length for i in range(len(FOOT) - 1)]
S_LIP_R = _seg[0] + _seg[1] + _seg[2]
S_LIP_L = S_LIP_R + _seg[3]


def _ease(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def cliff_top(s):
    """Tall tower at the front right, the slanted lip, a left shoulder, then lower towards the back."""
    if s < S_LIP_R:
        h = 17.6 - 0.8 * _ease(S_LIP_R - 9.0, S_LIP_R - 3.25, s) - (16.8 - L.LIP_R.z) * _ease(S_LIP_R - 3.25, S_LIP_R - 0.7, s)
    elif s < S_LIP_L:
        h = L.LIP_R.z + (L.LIP_L.z - L.LIP_R.z) * (s - S_LIP_R) / (S_LIP_L - S_LIP_R)
    else:
        h = L.LIP_L.z + 0.9 * _ease(S_LIP_L, S_LIP_L + 2.3, s) - 2.5 * _ease(S_LIP_L + 2.3, S_LIP_L + 11, s)
    return h


CLIFF_MAT = T.textured_material("Cliff", os.path.join(C.ASSETS, "textures"), "cliff_side", tint=(0.86, 0.86, 0.9))
cliff, cliff_len, cliff_sample = T.cliff_wall(
    "Cliff_Main", FOOT, -2.0, cliff_top, ROCKS, CLIFF_MAT, seed=11, cell=0.18, plateau=9.0, amp=0.6,
    shelves=[(S_LIP_R - 0.6, S_LIP_L + 0.6, L.BASIN_Z - 0.06, 4.3, 2.6)],
    recesses=[(S_LIP_R + 0.25, S_LIP_L - 0.25, L.BASIN_Z + 1.0, 11.2, 1.05)],
    flat=[(S_LIP_R - 0.15, S_LIP_L + 0.15)], uv_tile=6.0)
print(f"[cliff] length {cliff_len:.1f} m, tris {C.tri_count(cliff)}")


def project_s(pts, q):
    """Arc length of the point on polyline pts closest to q (2-D)."""
    best, best_s, acc = 1e9, 0.0, 0.0
    q2 = Vector((q[0], q[1], 0))
    for a, b in zip(pts, pts[1:]):
        ab = b - a
        t = max(0.0, min(1.0, (q2 - a).dot(ab) / ab.length_squared))
        d = (q2 - (a + ab * t)).length
        if d < best:
            best, best_s = d, acc + t * ab.length
        acc += ab.length
    return best_s


BACK_LEN = sum((L.BACK_FOOT[i + 1] - L.BACK_FOOT[i]).length for i in range(len(L.BACK_FOOT) - 1))
S_NOTCH = project_s(L.BACK_FOOT, L.HIGH_NOTCH_XY)
S_BACK_X3 = project_s(L.BACK_FOOT, (6.5, 9.7))


def back_top(s):
    """High wall on the right with a notch for the upper fall, descending to the left into the distance."""
    if s < S_NOTCH:
        side = 18.0 - 0.6 * _ease(S_NOTCH - 6.0, S_NOTCH - 1.3, s)
    else:
        side = 17.0 - 2.4 * _ease(S_NOTCH + 1.3, S_BACK_X3, s) - 4.6 * _ease(S_BACK_X3, BACK_LEN, s)
    notch = _ease(S_NOTCH - 1.35, S_NOTCH - 0.6, s) * (1 - _ease(S_NOTCH + 0.6, S_NOTCH + 1.35, s))
    return side + (L.HIGH_LIP_Z - side) * notch


BACK_MAT = T.textured_material("CliffBack", os.path.join(C.ASSETS, "textures"), "cliff_side", tint=(0.62, 0.63, 0.66))
back, _, back_sample = T.cliff_wall(
    "Cliff_Back", L.BACK_FOOT, -3.0, back_top, ROCKS, BACK_MAT, seed=23, cell=0.28, plateau=6.0, amp=0.7,
    recesses=[(S_NOTCH - 0.9, S_NOTCH + 0.9, 11.5, L.HIGH_LIP_Z - 0.4, 0.55)],
    flat=[(S_NOTCH - 0.6, S_NOTCH + 0.6)], uv_tile=6.0)
print(f"[cliff] back wall tris {C.tri_count(back)}, notch at s={S_NOTCH:.2f}")
NOTCH_P, NOTCH_T = back_sample(S_NOTCH)
NOTCH_N = Vector((-NOTCH_T.y, NOTCH_T.x, 0)).normalized()      # the way the upper fall leaves the notch
HIGH_LIP = Vector((NOTCH_P.x, NOTCH_P.y, L.HIGH_LIP_Z))

# ------------------------------------------------------------------ boulders: basin rim, stream banks, foot of the cliff
ROCK_LAYOUT = [
    # foot of the tower and the left shoulder (breaks the long wall base)
    ("boulder02", (13.6, -5.6, -1.2), (0, 0, 15), 2.3),
    ("mossA1", (15.3, -4.2, 0.4), (0, 0, 80), 1.9),
    ("mossA4", (3.2, 1.6, 1.0), (0, 0, 10), 1.8),
    # front rim of the basin (the cliff's shelf carries the water)
    ("mossB1", (9.7, -3.75, 2.3), (0, 0, 30), 1.5),
    ("mossB7", (9.4, -7.2, -0.6), (0, 0, -60), 1.15),         # in the lake at the cascade's foot (the rim stays open)
    ("mossA6", (11.2, -3.0, 2.6), (0, 0, 80), 1.35),
    # stream banks stepping down to the front-left
    ("mossB2", (5.4, -4.55, 1.75), (0, 0, 50), 1.4),
    ("mossB6", (3.7, -2.5, 2.1), (0, 0, 10), 1.3),
    ("mossA4", (2.7, -5.55, 1.15), (0, 0, -30), 1.25),
    ("mossB3", (1.9, -3.2, 1.55), (0, 0, 70), 1.2),
    ("mossB4", (0.4, -4.45, 1.45), (0, 0, 160), 1.2),          # the kicker
    ("mossA5", (-0.5, -4.1, 0.1), (0, 0, 120), 1.1),
    ("mossB7", (-1.3, -6.5, -0.7), (0, 0, -60), 1.2),
    ("mossA2", (0.7, -6.9, -0.5), (0, 0, 200), 1.0),
    ("mossB5", (2.9, -7.2, -0.7), (0, 0, -15), 1.3),
]
for name, loc, rot, s in ROCK_LAYOUT:
    place(name, loc, rot, s)

bpy.context.view_layer.update()
_dg_rocks = bpy.context.evaluated_depsgraph_get()


def rock_top(x, y, z_from=30.0):
    hit, loc, *_ = sc.ray_cast(_dg_rocks, Vector((x, y, z_from)), Vector((0, 0, -1)))
    return loc.z if hit else -99.0


# boulders along the river on the plateau, dropped onto the surface
for name, (x, y), rz, s in [("boulder02", (6.4, 3.4), 12, 1.05), ("mossA3", (11.6, 2.9), -8, 1.2),
                            ("mossA2", (7.2, 5.6), 40, 1.0), ("mossB6", (12.4, 5.2), 70, 1.1)]:
    # settle on the lowest ground under the footprint, so a rock on a slope or a river bank does not hang
    ground = min(rock_top(x + dx, y + dy) for dx in (-0.9, 0, 0.9) for dy in (-0.9, 0, 0.9))
    place(name, (x, y, min(rock_top(x, y) - 0.35, ground - 0.15)), (0, 0, rz), s)
# ------------------------------------------------------------------ water geometry
WATER_MAT = C.simple_material("Water", (0.75, 0.85, 0.9), roughness=0.05, alpha=0.85)
FOAM_MAT = C.simple_material("Foam", (0.95, 0.97, 1.0), roughness=0.6)
POOL_MAT = C.simple_material("PoolWater", (0.1, 0.16, 0.18), roughness=0.03, alpha=0.8)


def ribbon(name, centre, width_at, nx, mat):
    """Ribbon along a centreline [(point Vector, across Vector)], UV0 = metres, UV1 = normalised."""
    verts, uv0, uv1, s = [], [], [], 0.0
    rows = len(centre)
    for j, (p, across) in enumerate(centre):
        if j:
            s += (p - centre[j - 1][0]).length
        w = width_at(j / (rows - 1))
        for i in range(nx + 1):
            a = i / nx
            verts.append(p + across * ((a - 0.5) * w))
            uv0.append((a * w, s))
            uv1.append((a, j / (rows - 1)))
    faces = [(j * (nx + 1) + i, j * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i)
             for j in range(rows - 1) for i in range(nx)]
    obj = C.mesh_object(name, verts, faces, WATER)
    me = obj.data
    for layer_name, per_v in (("UVMap", uv0), ("Flow", uv1)):
        layer = me.uv_layers.new(name=layer_name)
        for li in me.loops:
            layer.data[li.index].uv = per_v[li.vertex_index]
    me.materials.append(mat)
    C.smooth(obj, 80)
    return obj, s


def fall(name, lip, z_bot, width, v_out, out_dir, apron=0.9, ny=44, spread=0.16):
    """A falling sheet: flat apron over the lip, then a true projectile curve down to z_bot."""
    out_dir = Vector((out_dir.x, out_dir.y, 0)).normalized()
    across = Vector((-out_dir.y, out_dir.x, 0)).normalized()
    if across.x < 0:
        across = -across
    t_end = math.sqrt(2 * (lip.z - z_bot) / L.GRAVITY)
    pts = [lip - out_dir * apron * (1 - k / 4) + Vector((0, 0, 0.05 * (1 - k / 4))) for k in range(4)]
    for j in range(ny + 1):
        t = t_end * j / ny
        pts.append(lip + out_dir * (v_out * t) - Vector((0, 0, 0.5 * L.GRAVITY * t * t)))
    obj, length = ribbon(name, [(p, across) for p in pts], lambda f: width * (1 + spread * f), 18, WATER_MAT)
    impact = lip + out_dir * (v_out * t_end) - Vector((0, 0, lip.z - z_bot))
    return obj, length, impact


def polyline(ctrl, per_seg):
    pts = []
    for i in range(len(ctrl) - 1):
        for k in range(per_seg):
            pts.append(ctrl[i].lerp(ctrl[i + 1], k / per_seg))
    pts.append(ctrl[-1].copy())
    return pts


def flat_centre(pts):
    out = []
    for i, p in enumerate(pts):
        d = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
        d.z = 0
        out.append((p, Vector((-d.y, d.x, 0)).normalized()))
    return out


streams, impacts = [], []
for k, (f, w, v) in enumerate(L.FALLS):
    lip = L.lip_point(f)
    obj, length, imp = fall(f"Fall_Main_{k}", lip, L.BASIN_Z, w, v, L.OUT_DIR)
    impacts.append(imp)
    streams.append({"name": obj.name, "length": round(length, 3), "width": w, "tier": "upper",
                    "impact": C.to_three(imp)})

# upper fall from the notch in the back cliff onto the river behind the main lip
LIP_C = L.lip_point(0.5)


def river_z(p):
    back = max(0.0, (Vector((p.x, p.y, 0)) - Vector((LIP_C.x, LIP_C.y, 0))).dot(-L.OUT_DIR))
    return LIP_C.z + T.PLATEAU_RISE * back + 0.1


z_imp = river_z(HIGH_LIP)
for _ in range(3):
    _, _, imp_hi = fall("Fall_High", HIGH_LIP, z_imp, L.HIGH_FALL_WIDTH, L.HIGH_FALL_V, NOTCH_N)
    bpy.data.objects.remove(bpy.data.objects["Fall_High"], do_unlink=True)
    z_imp = river_z(imp_hi)
hi_obj, hi_len, imp_hi = fall("Fall_High", HIGH_LIP, z_imp, L.HIGH_FALL_WIDTH, L.HIGH_FALL_V, NOTCH_N, ny=36)
impacts.append(imp_hi)
streams.append({"name": hi_obj.name, "length": round(hi_len, 3), "width": L.HIGH_FALL_WIDTH, "tier": "upper",
                "impact": C.to_three(imp_hi)})
# the short channel on top of the back cliff that feeds the notch
# kept short: the camera sits about level with the notch, so a long channel would read as a flat tongue
high_pts = [HIGH_LIP - NOTCH_N * b for b in (1.9, 1.4, 1.1, 0.95)]
for p in high_pts:
    p.z = L.HIGH_LIP_Z + T.PLATEAU_RISE * (p - HIGH_LIP).length + 0.04
ribbon("River_High", [(p, Vector((NOTCH_T.x, NOTCH_T.y, 0))) for p in high_pts], lambda f: 1.05 + 0.15 * f, 10, WATER_MAT)

# river: starts just behind where the upper fall lands and fans out to the whole lip
flow_dir = Vector((LIP_C.x - imp_hi.x, LIP_C.y - imp_hi.y, 0)).normalized()
RIVER_START = imp_hi - flow_dir * 1.1
river_ctrl = [RIVER_START, RIVER_START.lerp(LIP_C, 0.45), LIP_C - L.OUT_DIR * 0.95]
river_pts = polyline(river_ctrl, 8)
for p in river_pts:
    p.z = river_z(p)
LIP_SLOPE = (L.LIP_R - L.LIP_L).normalized()        # the lip is not level: the river surface tilts with it near the edge
river_centre = [(p, L.LIP_DIR.lerp(LIP_SLOPE, min(1.0, k / (len(river_pts) - 1) * 1.6)).normalized())
                for k, p in enumerate(river_pts)]
ribbon("River_Top", river_centre, lambda f: 2.6 + 2.3 * f, 18, WATER_MAT)

# stream from the basin to the kicker, draped onto the rocks
stream_pts = polyline(L.STREAM_CTRL + [L.KICKER - Vector((0, 0, 0.12))], 7)
for p in stream_pts[3:]:
    p.z = max(p.z, rock_top(p.x, p.y, p.z + 1.2) + 0.05)
ribbon("Stream_Basin", flat_centre(stream_pts), lambda f: 2.1 - 0.8 * f, 12, WATER_MAT)

# the stream spills over the kicker's side into a small pool and runs out to the front-left
spill_dir = (L.SPILL_END[0] - L.KICKER)
cas_obj, cas_len, cas_imp = fall("Fall_Spill", L.KICKER + Vector((0.25, 0.55, -0.2)), L.LOWER_POOL_Z, 1.0, 0.9,
                                 spill_dir, apron=0.4, ny=24, spread=0.3)
streams.append({"name": cas_obj.name, "length": round(cas_len, 3), "width": 1.0, "tier": "lower",
                "impact": C.to_three(cas_imp)})
out_pts = polyline([cas_imp + Vector((0, 0, 0.02))] + L.SPILL_END, 6)
for p in out_pts[2:]:
    p.z = max(p.z - 0.1, rock_top(p.x, p.y, p.z + 1.2) + 0.05)
ribbon("Stream_Out", flat_centre(out_pts), lambda f: 1.4 - 0.5 * f, 10, WATER_MAT)


def pool_disc(name, centre, ax_a, ax_b, ra, rb, level, foam_from, mat):
    """Irregular elliptical pool; UV0 = world metres, UV1.x = foam density from the impacts."""
    rings, segs = 12, 56
    verts, uv0, uv1 = [centre.copy()], [(centre.x, centre.y)], [(1.0, 0.0)]
    for r in range(1, rings + 1):
        for k in range(segs):
            a = 2 * math.pi * k / segs
            wob = 1 + 0.12 * math.sin(3 * a + 1.3) + 0.07 * math.sin(7 * a + 0.4)
            p = centre + (ax_a * math.cos(a) * ra + ax_b * math.sin(a) * rb) * wob * (r / rings)
            p.z = level
            verts.append(p)
            d = min((Vector((p.x, p.y, 0)) - Vector((i.x, i.y, 0))).length for i in foam_from)
            uv0.append((p.x, p.y))
            uv1.append((math.exp(-d / 1.4), r / rings))
    faces = [(0, 1 + k, 1 + (k + 1) % segs) for k in range(segs)]
    for r in range(1, rings):
        for k in range(segs):
            a0, a1 = 1 + (r - 1) * segs + k, 1 + (r - 1) * segs + (k + 1) % segs
            faces.append((a0, a1, a1 + segs, a0 + segs))
    pool = C.mesh_object(name, verts, faces, WATER)
    for layer_name, per_v in (("UVMap", uv0), ("Flow", uv1)):
        layer = pool.data.uv_layers.new(name=layer_name)
        for li in pool.data.loops:
            layer.data[li.index].uv = per_v[li.vertex_index]
    pool.data.materials.append(mat)
    C.smooth(pool, 80)
    bed = C.mesh_object(name + "Bed", [Vector((v.x, v.y, level - 0.7 - 0.3 * (1 - (v - centre).length / max(ra, rb))))
                                       for v in verts], faces, WATER)
    bed.data.materials.append(C.simple_material("PoolBed", (0.03, 0.035, 0.035), roughness=0.9))
    return pool


# basin under the falls (named "Pool" for the browser's water material)
basin_c = Vector((LIP_C.x, LIP_C.y, L.BASIN_Z)) + L.OUT_DIR * 1.75
pool_disc("Pool", basin_c, L.LIP_DIR, L.OUT_DIR, 3.1, 1.75, L.BASIN_Z, impacts, POOL_MAT)
lower_c = cas_imp + Vector((-0.2, -0.3, 0))
pool_disc("Pool_Lower", Vector((lower_c.x, lower_c.y, L.LOWER_POOL_Z)), Vector((1, 0, 0)), Vector((0, 1, 0)),
          1.3, 0.9, L.LOWER_POOL_Z, [cas_imp], POOL_MAT)


def foam_blob(name, centre, rx, ry, height, axis_a=Vector((1, 0, 0)), axis_b=Vector((0, 1, 0)), mat=FOAM_MAT):
    rings_, segs_ = 6, 40
    vs, u1 = [centre + Vector((0, 0, height))], [(0.0, 0.0)]
    for r in range(1, rings_ + 1):
        f = r / rings_
        for k in range(segs_):
            a = 2 * math.pi * k / segs_
            wob = 1 + 0.18 * math.sin(5 * a + r) * f
            off = (axis_a * math.cos(a) * rx + axis_b * math.sin(a) * ry) * f * wob
            vs.append(centre + off + Vector((0, 0, height * (1 - f * f))))
            u1.append((f, k / segs_))
    fs = [(0, 1 + k, 1 + (k + 1) % segs_) for k in range(segs_)]
    for r in range(1, rings_):
        for k in range(segs_):
            a0, a1 = 1 + (r - 1) * segs_ + k, 1 + (r - 1) * segs_ + (k + 1) % segs_
            fs.append((a0, a1, a1 + segs_, a0 + segs_))
    o = C.mesh_object(name, vs, fs, WATER)
    for layer_name in ("UVMap", "Flow"):
        layer = o.data.uv_layers.new(name=layer_name)
        for li in o.data.loops:
            v = vs[li.vertex_index]
            layer.data[li.index].uv = (v.x, v.y) if layer_name == "UVMap" else u1[li.vertex_index]
    o.data.materials.append(mat)
    C.smooth(o, 80)
    return o


for k, ((f, w, v), imp) in enumerate(zip(L.FALLS, impacts)):
    foam_blob(f"Foam_Pool_{k}", imp + Vector((0, 0, 0.02)), w * 0.62 + 0.45, 0.8, 0.24, L.LIP_DIR, L.OUT_DIR)
foam_blob("Foam_Spill", cas_imp + Vector((0, 0, 0.02)), 0.9, 0.7, 0.16)
foam_blob("Foam_High", imp_hi + Vector((0, 0, 0.02)), 1.0, 0.8, 0.14, Vector((NOTCH_T.x, NOTCH_T.y, 0)), NOTCH_N)


# ------------------------------------------------------------------ lower cascade: the basin overflows into the lake
# Through the gap in the rim, right below the main falls: the water runs across the shelf, drops off its edge
# onto a small ledge, and falls again into the lake, so the falls visibly continue all the way down.
CASC_X = 7.3
bpy.context.view_layer.update()
_dg_c = bpy.context.evaluated_depsgraph_get()


def cliff_top_at(x, y):
    o_ = Vector((x, y, 8.0))
    for _ in range(8):
        hit, loc, _n, _i, obj, _m = sc.ray_cast(_dg_c, o_, Vector((0, 0, -1)), distance=20.0)
        if not hit:
            return -99.0
        if obj.name == "Cliff_Main":
            return loc.z
        o_ = loc - Vector((0, 0, 0.01))
    return -99.0


y_edge = -2.6
while y_edge > -7.0 and cliff_top_at(CASC_X, y_edge - 0.05) > L.BASIN_Z - 0.3:
    y_edge -= 0.05
LEDGE_Z = 1.95
casc0, casc0_len, casc_imp0 = fall("Fall_Cascade_0", Vector((CASC_X, y_edge, L.BASIN_Z - 0.02)), LEDGE_Z, 1.4, 1.3,
                                   Vector((0, -1, 0)), apron=max(0.6, -2.6 - y_edge), ny=26, spread=0.2)
casc_dir1 = Vector((-0.15, -1, 0)).normalized()
casc_lip1 = casc_imp0 + casc_dir1 * 0.55 + Vector((0, 0, 0.0))
casc1, casc1_len, casc_imp1 = fall("Fall_Cascade_1", casc_lip1, L.LAKE_Z, 1.6, 1.6, casc_dir1, apron=0.55, ny=26,
                                   spread=0.25)
for nm, ln, w, imp_ in (("Fall_Cascade_0", casc0_len, 1.4, casc_imp0), ("Fall_Cascade_1", casc1_len, 1.6, casc_imp1)):
    streams.append({"name": nm, "length": round(ln, 3), "width": w, "tier": "lower", "impact": C.to_three(imp_)})
foam_blob("Foam_Ledge", casc_imp0 + Vector((0, 0, 0.03)), 0.85, 0.5, 0.12)
foam_blob("Foam_Cascade", Vector((casc_imp1.x, casc_imp1.y - 0.2, L.LAKE_Z + 0.02)), 1.5, 1.0, 0.16)
casc_pts = [Vector((CASC_X, -2.6, L.BASIN_Z)), Vector((CASC_X, y_edge, L.BASIN_Z)), casc_imp0, casc_lip1, casc_imp1]
print(f"[cascade] shelf edge at y={y_edge:.2f}, ledge impact {tuple(round(v, 2) for v in casc_imp0)}, "
      f"lake impact {tuple(round(v, 2) for v in casc_imp1)}")

# ------------------------------------------------------------------ rock base under the falls' foot
def build_rock_base():
    """
    The basin rim, the stream and the kicker were laid out over dry ground, but the lake now fills the
    valley floor, so they would hang in the air above the water. A solid rock base rises from the lake
    to carry them. It is shaped from below:
    - under every rock it reaches a little way into the rock's foot;
    - under the stream it stays just below the water, with low banks on both sides;
    - under the shelf's overhang it fills up to the shelf;
    - elsewhere it falls steeply into the lake.
    It stays clear of the spill sheet, so that water still falls freely beside the kicker.
    """
    import numpy as np
    from mathutils import noise

    bpy.context.view_layer.update()
    dgb = bpy.context.evaluated_depsgraph_get()
    STEP, X0, X1, Y0, Y1 = 0.15, -2.2, 15.8, -9.3, 3.8
    xs = np.arange(X0, X1 + 1e-6, STEP)
    ys = np.arange(Y0, Y1 + 1e-6, STEP)
    nx, ny = len(xs), len(ys)
    NONE = -50.0
    S = np.full((ny, nx), NONE)
    bottoms = {o.name: min((o.matrix_world @ Vector(c)).z for c in o.bound_box) for o in ROCKS.objects}

    def first_support(x, y):
        o_ = Vector((x, y, -3.0))
        for _ in range(8):
            hit, loc, nrm, _i, obj, _m = sc.ray_cast(dgb, o_, Vector((0, 0, 1)), distance=40.0)
            if not hit:
                return NONE
            n_ = obj.name
            if "_inst" in n_:                                   # a rock: rise into its foot, never up its sides
                # (rocks up on the plateau stand on the cliff top already)
                return min(loc.z + 0.15, bottoms[n_] + 0.35) if bottoms[n_] < L.BASIN_Z else NONE
            if n_.startswith("Cliff_"):                         # the shelf's overhang (not the plateau high above)
                return loc.z + 0.15 if loc.z < L.BASIN_Z - 0.1 else NONE
            if n_.startswith("PoolBed"):
                return loc.z + 0.1
            o_ = loc + Vector((0, 0, 0.01))                     # water, foam and falls: look past them
        return NONE

    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            S[j, i] = first_support(float(x), float(y))

    # the stream: a bed just under the water and banks a little above it, except at its two ends
    for pts, w_at in ((stream_pts, lambda f: 2.1 - 0.8 * f), (out_pts, lambda f: 1.4 - 0.5 * f)):
        seg = [(pts[k], pts[k + 1]) for k in range(len(pts) - 1)]
        lens = [(b - a).length for a, b in seg]
        total = sum(lens)
        for j, y in enumerate(ys):
            for i, x in enumerate(xs):
                q = Vector((x, y, 0))
                best, acc, z_s, f_s = 1e9, 0.0, 0.0, 0.0
                for (a, b), ln in zip(seg, lens):
                    a2, b2 = Vector((a.x, a.y, 0)), Vector((b.x, b.y, 0))
                    ab = b2 - a2
                    t = max(0.0, min(1.0, (q - a2).dot(ab) / max(ab.length_squared, 1e-9)))
                    d = (q - (a2 + ab * t)).length
                    if d < best:
                        best, z_s, f_s = d, a.z + (b.z - a.z) * t, (acc + t * ln) / total
                    acc += ln
                half = w_at(f_s) / 2
                if best < half - 0.15:
                    S[j, i] = max(S[j, i], z_s - 0.15)
                elif best < half + 0.6 and 0.04 < f_s < 0.93:
                    S[j, i] = max(S[j, i], z_s + 0.12)

    # the cascade's ledge: a bed just under its water, banks on both sides from the shelf down to the lake
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            if casc_lip1.y - 0.5 < y < y_edge + 0.2:
                off = abs(x - (CASC_X + (y - y_edge) * 0.15 * 0.5))
                if off < 0.75 and casc_lip1.y - 0.1 < y < casc_imp0.y + 0.35:
                    S[j, i] = max(S[j, i], LEDGE_Z - 0.12)
                elif 0.95 < off < 1.6:
                    S[j, i] = max(S[j, i], min(L.BASIN_Z - 0.2, LEDGE_Z + 0.35 + 0.5 * max(0.0, y - casc_imp0.y)))

    supported = S > L.LAKE_Z + 0.05
    S[~supported] = NONE

    # fill outwards: the rock falls away from every support at a steep slope, into the lake
    K = 1.5
    H = S.copy()
    for _ in range(40):
        P = np.pad(H, 1, constant_values=NONE)
        nb = [P[1:-1, :-2], P[1:-1, 2:], P[:-2, 1:-1], P[2:, 1:-1]]
        dg_ = [P[:-2, :-2], P[:-2, 2:], P[2:, :-2], P[2:, 2:]]
        H = np.maximum.reduce([H] + [n_ - K * STEP for n_ in nb] + [n_ - K * STEP * 1.4142 for n_ in dg_])
    # soften the cone edges, but never drop below a support
    for _ in range(2):
        P = np.pad(H, 1, mode="edge")
        H = (P[:-2, :-2] + P[:-2, 1:-1] + P[:-2, 2:] + P[1:-1, :-2] + P[1:-1, 1:-1] + P[1:-1, 2:]
             + P[2:, :-2] + P[2:, 1:-1] + P[2:, 2:]) / 9.0
        H = np.where(supported, np.maximum(H, S - 0.03), H)

    # strata: the base is the same layered rock as the cliff above, so its slopes break into ledges
    # (narrow flat treads and near-vertical risers about 0.75 m tall) instead of a smooth mound.
    # Flat beds under rocks and water stay as they are. The terrace only ever cuts down, never up.
    STRATA = 0.75
    gy_, gx_ = np.gradient(H, STEP)
    slope = np.hypot(gx_, gy_)
    phase = np.array([[0.35 * noise.noise(Vector((float(x) * 0.16, float(y) * 0.16, 2.0))) for x in xs] for y in ys])
    u_ = H / STRATA + phase
    fr = u_ - np.floor(u_)
    k_ = np.clip((fr - 0.55) / 0.45, 0.0, 1.0)
    H_t = (np.floor(u_) + k_ * k_ * (3 - 2 * k_) - phase) * STRATA
    blend = np.clip((slope - 0.45) / 0.5, 0.0, 1.0)
    H = np.where(supported, H, H + (np.minimum(H_t, H) - H) * blend)

    # keep the falling sheets free: no rock within reach of them, nor in the water where they land
    sv = [o.matrix_world @ v.co for nm in ("Fall_Spill", "Fall_Cascade_0", "Fall_Cascade_1")
          for o in [sc.objects[nm]] for v in o.data.vertices]
    for v in sv:
        i0, i1 = int((v.x - 0.4 - X0) / STEP), int((v.x + 0.4 - X0) / STEP) + 1
        j0, j1 = int((v.y - 0.4 - Y0) / STEP), int((v.y + 0.4 - Y0) / STEP) + 1
        for j in range(max(j0, 0), min(j1, ny)):
            for i in range(max(i0, 0), min(i1, nx)):
                if math.hypot(xs[i] - v.x, ys[j] - v.y) < 0.35:
                    H[j, i] = min(H[j, i], v.z - 0.22)
    for j in range(ny):
        for i in range(nx):
            if math.hypot(xs[i] - cas_imp.x, ys[j] - cas_imp.y) < 0.75:
                H[j, i] = min(H[j, i], L.LAKE_Z - 0.3)
            if math.hypot(xs[i] - casc_imp1.x, ys[j] - casc_imp1.y) < 1.1:
                H[j, i] = min(H[j, i], L.LAKE_Z - 0.3)
            if math.hypot(xs[i] - casc_imp0.x, ys[j] - casc_imp0.y) < 0.5:     # a small plunge hollow on the ledge
                H[j, i] = min(H[j, i], LEDGE_Z - 0.25)

    # mesh: weathered rock, faces only where the base rises near or above the water
    seed = Vector((31.7, 12.3, 5.1))
    verts, index = [], {}
    for j in range(ny):
        for i in range(nx):
            if H[j, i] < L.LAKE_Z - 0.9:
                continue
            p = Vector((float(xs[i]), float(ys[j]), float(H[j, i])))
            q = p * 0.55 + seed
            # strong grain where the base is steep, gentle on its flat top (where rocks and water rest)
            gx, gy = (H[j, min(i + 1, nx - 1)] - H[j, max(i - 1, 0)]), (H[min(j + 1, ny - 1), i] - H[max(j - 1, 0), i])
            steep = min(1.0, math.hypot(gx, gy) / (2 * STEP) / 1.2)
            p.z += (0.03 + 0.07 * steep) * noise.fractal(q, 0.55, 2.1, 4)
            p.x += 0.18 * steep * noise.noise(q + Vector((7.1, 0, 0)))
            p.y += 0.18 * steep * noise.noise(q + Vector((0, 4.7, 0)))
            index[(j, i)] = len(verts)
            verts.append(p)
    faces = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            c = [(j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i)]
            if all(k in index for k in c):
                faces.append(tuple(index[k] for k in c))
    base = C.mesh_object("Cliff_Base", verts, faces, ROCKS)
    me = base.data
    # box mapping at the cliff's texture scale, so steep sides show rock grain instead of a stretched smear
    layer = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        n_ = poly.normal
        ax = max(range(3), key=lambda a: abs(n_[a]))
        for li in poly.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            layer.data[li].uv = ((v.x / 6.0, v.y / 6.0) if ax == 2 else (v.y / 6.0, v.z / 6.0) if ax == 0
                                 else (v.x / 6.0, v.z / 6.0))
    # the cliff's own rock (same textures, so they are exported once), named apart so the browser can give
    # it the cliff's tan: it sits lower, in the cliff's shade and the spray, which would otherwise grey it
    base_mat = CLIFF_MAT.copy()
    base_mat.name = "CliffBase"
    for nd in base_mat.node_tree.nodes:
        if nd.type == "MIX" and nd.data_type == "RGBA":
            nd.inputs["B"].default_value = (0.96, 0.9, 0.76, 1.0)
    me.materials.append(base_mat)
    C.smooth(base, 50)
    print(f"[base] rock base: {len(verts)} verts, {C.tri_count(base)} tris, top {float(H.max()):.2f} m, "
          f"{int(supported.sum())} supported cells")
    return base


build_rock_base()

# ------------------------------------------------------------------ vegetation (ray-cast onto rock tops)
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
water_names = {o.name for o in WATER.objects}


def surface_at(x, y):
    hit, loc, nrm, _, obj, _ = sc.ray_cast(dg, Vector((x, y, 40)), Vector((0, 0, -1)))
    if hit and obj.name not in water_names and (obj.name.split("_inst")[0] in lib or obj.name.startswith("Cliff_")):
        return loc, nrm
    return None, None


def dist_to_polyline(p, pts):
    best = 1e9
    q = Vector((p.x, p.y, 0))
    for a, b in zip(pts, pts[1:]):
        a2, b2 = Vector((a.x, a.y, 0)), Vector((b.x, b.y, 0))
        ab = b2 - a2
        t = max(0.0, min(1.0, (q - a2).dot(ab) / max(ab.length_squared, 1e-9)))
        best = min(best, (q - (a2 + ab * t)).length)
    return best


def near_water(p):
    # the falls: between the lip line and the basin
    rel = Vector((p.x - LIP_C.x, p.y - LIP_C.y, 0))
    along, out = rel.dot(L.LIP_DIR), rel.dot(L.OUT_DIR)
    if abs(along) < 2.9 and -1.2 < out < 3.6 and p.z > L.BASIN_Z - 0.3:
        return True
    if dist_to_polyline(p, river_pts) < 2.0 and p.z > 10.0:
        return True
    if dist_to_polyline(p, high_pts + [HIGH_LIP, imp_hi]) < 1.6 and p.z > 11.0:
        return True
    if dist_to_polyline(p, stream_pts + out_pts) < 1.1:
        return True
    if dist_to_polyline(p, casc_pts) < 1.0:
        return True
    return False


placed = {"fern": 0, "shrub": 0, "sorrel": 0}
for _ in range(4200):
    x, y = random.uniform(-1.5, 16.5), random.uniform(-8, 9)
    loc, nrm = surface_at(x, y)
    if loc is None or nrm.z < 0.62 or near_water(loc):
        continue
    r = random.random()
    if r < 0.55 and placed["fern"] < 70:
        kind, s = f"fern{random.randint(1, 4)}", random.uniform(1.1, 1.9)
    elif placed["sorrel"] < 24:
        kind, s = "sorrel", random.uniform(4.0, 6.0)
    else:
        continue
    placed[kind.rstrip("1234")] += 1
    place(kind, loc, (random.uniform(-8, 8), random.uniform(-8, 8), random.uniform(0, 360)), s, PLANTS, sink=0.04)
print("[plants]", placed)

# ---- forest canopy: impostor cards (rendered by 00_impostors.py) along the cliff rims, facing the camera
import json as _json  # noqa: E402

IMP_DIR = os.path.join(C.BUILD, "impostors")
imp = {}
for fn in sorted(os.listdir(IMP_DIR)):
    if fn.endswith(".json"):
        with open(os.path.join(IMP_DIR, fn)) as fh:
            imp[fn[:-5]] = _json.load(fh)
# (variant prefix, weight, target height range in metres)
CANOPY = [("island_tree_02", 3, (6.0, 9.0)), ("searsia_lucida", 6, (2.8, 5.0)), ("fir_sapling", 3, (4.0, 7.0)),
          ("shrub_02", 4, (1.6, 2.8))]
pool_ = [(k, rng) for pre, wt, rng in CANOPY for k in imp if k.startswith(pre) and imp[k]["height"] > 0.7
         for _ in range(wt)]


RIM_LONG_SIDE = 1024     # rim trees are about 50 m from the camera: 600 px on screen at most


def rim_copy(path, non_color=False):
    img = bpy.data.images.load(path, check_existing=False)
    if non_color:
        img.colorspace_settings.name = "Non-Color"     # before scaling: changing it reloads the file
    w, h = img.size
    k = RIM_LONG_SIDE / max(w, h)
    if k < 1:
        img.scale(max(4, int(w * k)), max(4, int(h * k)))
    return img


def card_material(variant):
    mat = bpy.data.materials.new("Card_" + variant)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = rim_copy(os.path.join(IMP_DIR, variant + ".png"))
    tex.extension = "CLIP"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    npath = os.path.join(IMP_DIR, variant + "_n.png")
    if os.path.exists(npath):                     # baked canopy normals: the browser lights the card in 3D
        ntex = nt.nodes.new("ShaderNodeTexImage")
        ntex.image = rim_copy(npath, non_color=True)
        ntex.extension = "CLIP"
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(ntex.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.85
    try:
        mat.surface_render_method = "DITHERED"
    except AttributeError:
        pass
    return mat


cards = {}            # variant -> (verts, faces, uvs)


def add_card(variant, base, height, flip):
    w = imp[variant]["width"] * height / imp[variant]["height"]
    to_cam = Vector((L.CAM_POS.x - base.x, L.CAM_POS.y - base.y, 0)).normalized()
    side = Vector((-to_cam.y, to_cam.x, 0))     # camera-right
    vs, fs, uv = cards.setdefault(variant, ([], [], []))
    i0 = len(vs)
    for (a, b) in ((-0.5, 0), (0.5, 0), (0.5, 1), (-0.5, 1)):
        vs.append(base + side * (a * w) + Vector((0, 0, b * height)) + to_cam * 0.0)
        uv.append(((0.5 - a) if flip else (a + 0.5), b))
    fs.append((i0, i0 + 1, i0 + 2, i0 + 3))


def rim_points(sample, length, top_fn, flat_zones, step):
    s = 0.4
    while s < length - 0.4:
        p, t = sample(s)
        n = Vector((-t.y, t.x, 0))
        if all(not (a - 1.2 < s < b + 1.2) for a, b in flat_zones):
            yield s, Vector((p.x, p.y, top_fn(s))), n
        s += step * random.uniform(0.6, 1.4)


n_cards = 0
walls = [(cliff_sample, cliff_len, cliff_top, [(S_LIP_R - 0.15, S_LIP_L + 0.15)], 0.75),
         (back_sample, BACK_LEN, back_top, [(S_NOTCH - 0.6, S_NOTCH + 0.6)], 0.95)]
for sample, length, top_fn, zones, step in walls:
    for s, rim, n in rim_points(sample, length, top_fn, zones, step):
        for _ in range(2):
            q = rim - n * random.uniform(0.5, 4.5) + Vector((random.uniform(-0.4, 0.4), random.uniform(-0.4, 0.4), 0))
            if q.x > 21 or q.x < -7:
                continue
            loc, nrm = surface_at(q.x, q.y)
            if loc is None or nrm.z < 0.45 or near_water(loc) or loc.z < 8.0:
                continue
            variant, (h0, h1) = random.choice(pool_)
            add_card(variant, loc - Vector((0, 0, 0.25)), random.uniform(h0, h1), random.random() < 0.5)
            n_cards += 1

PLANT_CARDS = []
for variant, (vs, fs, uv) in cards.items():
    o = C.mesh_object("tree_" + variant, vs, fs, PLANTS)
    layer = o.data.uv_layers.new(name="UVMap")
    for li in o.data.loops:
        layer.data[li.index].uv = uv[li.vertex_index]
    o.data.materials.append(card_material(variant))
    PLANT_CARDS.append(o)
print(f"[canopy] {n_cards} cards in {len(cards)} meshes")

# ------------------------------------------------------------------ character path + anchors
# drop onto the river, ride it over the lip, fall with the water into the basin, ride the stream,
# launch off the kicker. Points are the body centre (a little above the water surface).
BODY = 0.28
touch = high_pts[1] + Vector((0, 0, BODY))
path = [touch + Vector((0, 0, 0.2)), touch, high_pts[2] + Vector((0, 0, BODY)), high_pts[3] + Vector((0, 0, BODY)),
        HIGH_LIP - NOTCH_N * 0.35 + Vector((0, 0, BODY + 0.04)), HIGH_LIP + Vector((0, 0, BODY))]
hi_v = 2.0
hi_t = math.sqrt(2 * (HIGH_LIP.z - z_imp) / L.GRAVITY)
for j in range(1, 9):
    t = hi_t * j / 8
    path.append(HIGH_LIP + NOTCH_N * (hi_v * t) + Vector((0, 0, BODY - 0.5 * L.GRAVITY * t * t)))
land_hi = path[-1]
for f in (0.3, 0.55, 0.8):
    p = land_hi.lerp(LIP_C - L.OUT_DIR * 0.35, f)
    p.z = river_z(p) + BODY
    path.append(p)
lip_pt = LIP_C + Vector((0, 0, 0.18))
path.append(lip_pt)
marker_lip = len(path) - 1
v_off = 2.4
t_end = math.sqrt(2 * (lip_pt.z - (L.BASIN_Z + BODY)) / L.GRAVITY)
for j in range(1, 13):
    t = t_end * j / 12
    path.append(lip_pt + L.OUT_DIR * (v_off * t) - Vector((0, 0, 0.5 * L.GRAVITY * t * t)))
marker_land = len(path) - 1
land = path[-1]
first_stream = L.STREAM_CTRL[0] + Vector((0, 0, BODY))
path.append(land.lerp(first_stream, 0.5) + Vector((0, 0, 0.02)))
# run-up: stream points up to 0.9 m before the kicker, then a short ramp over the kicker's lip
k_dir = Vector((L.KICKER.x - L.STREAM_CTRL[-1].x, L.KICKER.y - L.STREAM_CTRL[-1].y, 0)).normalized()
for p in stream_pts[1:-1:2]:
    if (Vector((p.x, p.y, 0)) - Vector((L.KICKER.x, L.KICKER.y, 0))).dot(-k_dir) > 0.9:
        path.append(p + Vector((0, 0, BODY)))
path += [L.KICKER - k_dir * 0.45 + Vector((0, 0, BODY - 0.04)), L.KICKER + Vector((0, 0, BODY + 0.1)),
         L.KICKER + k_dir * 0.4 + Vector((0, 0, BODY + 0.32))]
markers = {"touchdown": 1, "lip": marker_lip, "ledge": marker_land, "launch": len(path) - 1}

scene_json = {
    "units": "metres, Three.js axes (y up)",
    "path": [C.to_three(p) for p in path],
    "pathMarkers": markers,
    "streams": streams,
    "pool": {"centre": C.to_three(basin_c), "level": L.BASIN_Z},
    "mistEmitters": [C.to_three(i) for i in impacts] + [C.to_three(cas_imp), C.to_three(casc_imp1)],
    "highLip": C.to_three(HIGH_LIP),
    "lake": {"level": L.LAKE_Z},
    "lip": C.to_three(LIP_C),
    "camera": {"position": C.to_three(L.CAM_POS), "target": C.to_three(L.CAM_TARGET), "vfov": L.CAM_VFOV_DEG},
    "waterfallBounds": {"min": C.to_three((-1.5, 8.0, -1.0)), "max": C.to_three((16.5, -7.5, 18.0))},
}
C.write_json(os.path.join(C.WEB_MODELS, "scene.json"), scene_json)

# ------------------------------------------------------------------ export + preview
rocks_and_plants = list(ROCKS.objects) + list(PLANTS.objects)
C.export_glb(os.path.join(C.WEB_MODELS, "environment.glb"), rocks_and_plants,
             export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
             export_image_format="WEBP", export_image_quality=90)
C.export_glb(os.path.join(C.WEB_MODELS, "water.glb"), list(WATER.objects), export_materials="PLACEHOLDER")

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(C.BUILD, "environment.blend"))
if not NO_RENDER:
    C.setup_preview(L)
    C.dark_backdrop()
    # path preview: a thin tube so the route can be checked against the rocks
    cu = bpy.data.curves.new("PathPreview", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 0.06
    sp = cu.splines.new("POLY")
    sp.points.add(len(path) - 1)
    for i, p in enumerate(path):
        sp.points[i].co = (*p, 1)
    po = bpy.data.objects.new("PathPreview", cu)
    sc.collection.objects.link(po)
    cu.materials.append(C.simple_material("PathRed", (1, 0.05, 0.02), emission=((1, 0.1, 0.05), 3)))
    C.render_still(os.path.join(C.BUILD, "preview_environment.png"))
