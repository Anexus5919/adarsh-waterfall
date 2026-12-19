"""
Stage 2: "Adarsh Singh" as extruded, bevelled 3D type. The dot of the lowercase i is removed from the
glyph and rebuilt as its own sphere object (Name_IDot), so the website can hide it, animate it and
let the character become it.

Run:  blender --background --python-exit-code 1 --python 02_typography.py
In:   blender/build/environment.blend (from stage 1)
Out:  public/models/typography.glb, public/models/typography.json, blender/build/scene_typography.blend
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import layout as L  # noqa: E402

bpy.ops.wm.open_mainfile(filepath=os.path.join(C.BUILD, "environment.blend"))
sc = bpy.context.scene
TYPE = C.collection("Typography")

font = bpy.data.fonts.load(os.path.join(C.ASSETS, "fonts", "PlayfairDisplay.ttf"))
cu = bpy.data.curves.new("NameCurve", "FONT")
cu.body = L.TEXT_BODY
cu.font = font
cu.size = L.TEXT_SIZE
cu.space_character = 1.02
cu.extrude = L.TEXT_EXTRUDE
cu.bevel_depth = L.TEXT_BEVEL
cu.bevel_resolution = 3
cu.resolution_u = 5
src = bpy.data.objects.new("NameCurve", cu)
TYPE.objects.link(src)
bpy.context.view_layer.update()

dg = bpy.context.evaluated_depsgraph_get()
me = bpy.data.meshes.new_from_object(src.evaluated_get(dg))
bpy.data.objects.remove(src, do_unlink=True)

# split into connected islands (letters, counters stay attached to their letter)
bm = bmesh.new()
bm.from_mesh(me)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)  # caps, bevel and sides come out unwelded
bm.verts.ensure_lookup_table()
parent = list(range(len(bm.verts)))


def find(a):
    while parent[a] != a:
        parent[a] = parent[parent[a]]
        a = parent[a]
    return a


for e in bm.edges:
    a, b = find(e.verts[0].index), find(e.verts[1].index)
    if a != b:
        parent[a] = b
islands = {}
for v in bm.verts:
    islands.setdefault(find(v.index), []).append(v)


def bbox(vs):
    xs = [v.co.x for v in vs]; ys = [v.co.y for v in vs]
    return min(xs), max(xs), min(ys), max(ys)


# the dot: the smallest island that floats above the x-height
cands = []
for k, vs in islands.items():
    x0, x1, y0, y1 = bbox(vs)
    if y0 > 0.45 * L.TEXT_SIZE * 0.7:
        cands.append(((x1 - x0) * (y1 - y0), k))
assert cands, "no floating island found for the i dot"
dot_key = min(cands)[1]
dx0, dx1, dy0, dy1 = bbox(islands[dot_key])
dot_c = Vector(((dx0 + dx1) / 2, (dy0 + dy1) / 2, 0.0))
dot_r = 0.5 * max(dx1 - dx0, dy1 - dy0) * 1.06

# the i stem: the island directly below the dot
stem_key = min((abs((bbox(vs)[0] + bbox(vs)[1]) / 2 - dot_c.x), k) for k, vs in islands.items()
               if k != dot_key and bbox(vs)[0] <= dot_c.x <= bbox(vs)[1])[1]
stem_top_y = bbox(islands[stem_key])[3]
# per-glyph boxes (local x0, x1, top) so the browser can plan an arc that clears each letter
glyph_boxes = sorted((bbox(vs)[0], bbox(vs)[1], bbox(vs)[3]) for k, vs in islands.items() if k != dot_key)

bmesh.ops.delete(bm, geom=islands[dot_key], context="VERTS")
x_min = min(v.co.x for v in bm.verts)
x_max = max(v.co.x for v in bm.verts)
bm.to_mesh(me)
bm.free()

# stand the type up facing the camera (-Y), right edge at TEXT_RIGHT_X, front face at TEXT_Y
depth = L.TEXT_EXTRUDE + L.TEXT_BEVEL
place = Matrix.Translation((L.TEXT_RIGHT_X - x_max, L.TEXT_Y + depth, L.TEXT_BASELINE_Z)) @ Matrix.Rotation(math.radians(90), 4, "X")
me.transform(place)
me.name = "Name_Text"
text = bpy.data.objects.new("Name_Text", me)
TYPE.objects.link(text)
C.smooth(text, 32)

gold = C.simple_material("NameGold", (0.84, 0.70, 0.47), roughness=0.27, metallic=1.0)
me.materials.append(gold)

dot_world = place @ dot_c
bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=dot_r, location=dot_world)
dot = bpy.context.active_object
dot.name = dot.data.name = "Name_IDot"
C.move_to(dot, TYPE)
C.smooth(dot, 89)
dot.data.materials.append(gold)

stem_top_world = place @ Vector((dot_c.x, stem_top_y, 0))
info = {
    "dotCentre": C.to_three(dot_world),
    "dotRadius": round(dot_r, 4),
    "stemTop": C.to_three(stem_top_world),
    "textBounds": {"min": C.to_three(place @ Vector((x_min, -0.3 * L.TEXT_SIZE, depth))),
                   "max": C.to_three(place @ Vector((x_max, 0.95 * L.TEXT_SIZE, -depth)))},
    "glyphs": [[round(C.to_three(place @ Vector((g0, gt, 0)))[0], 4), round(C.to_three(place @ Vector((g1, gt, 0)))[0], 4),
                round(C.to_three(place @ Vector((g0, gt, 0)))[1], 4)] for g0, g1, gt in glyph_boxes],
    "font": "Playfair Display (SIL Open Font License)",
}
C.write_json(os.path.join(C.WEB_MODELS, "typography.json"), info)
print("[type]", info, "tris", C.tri_count(text))

C.export_glb(os.path.join(C.WEB_MODELS, "typography.glb"), [text, dot],
             export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(C.BUILD, "scene_typography.blend"))

if "--no-render" not in sys.argv:
    C.setup_preview(L)
    C.dark_backdrop()
    C.render_still(os.path.join(C.BUILD, "preview_typography.png"))
