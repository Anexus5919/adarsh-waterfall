"""
Stage 5: the birds. Two species that live around a lake below a waterfall, modelled at real size:
a gull (white body, grey mantle, black wing tips) and a barn swallow (steel-blue back, rust throat,
cream belly, forked tail). Wings are lofted airfoils (rounded leading edge, thin trailing edge) with
a broad arm, a swept pointed hand and feather tips along the trailing edge.

The flap is done in the browser shader. Each vertex carries UV "Wing" = (signed span 0..1, chord 0..1;
0 on the body), and each object stores its shoulder and wrist joints (three.js local axes:
x span, y up, z forward) as custom properties, exported as glTF extras.

Run:  blender --background --python-exit-code 1 --python 05_birds.py [-- --no-render]
Out:  public/models/birds.glb, blender/build/birds.blend, blender/build/preview_birds.png
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C          # noqa: E402

NO_RENDER = "--no-render" in sys.argv
sc = C.reset_scene()
BIRDS = C.collection("Birds")


def bl(p):
    """three-local (x span, y up, z forward) -> Blender (x, -z, y)."""
    return Vector((p[0], -p[2], p[1]))


def spline(pts, s):
    """Cubic Hermite through (s, value) pairs with finite-difference tangents."""
    if s <= pts[0][0]:
        return pts[0][1]
    if s >= pts[-1][0]:
        return pts[-1][1]
    i = max(k for k in range(len(pts) - 1) if pts[k][0] <= s)
    (s0, v0), (s1, v1) = pts[i], pts[i + 1]

    def tangent(k):
        a, b = pts[max(k - 1, 0)], pts[min(k + 1, len(pts) - 1)]
        return (b[1] - a[1]) / (b[0] - a[0])

    h = s1 - s0
    t = (s - s0) / h
    m0, m1 = tangent(i) * h, tangent(i + 1) * h
    t2, t3 = t * t, t * t * t
    return (2 * t3 - 3 * t2 + 1) * v0 + (t3 - 2 * t2 + t) * m0 + (-2 * t3 + 3 * t2) * v1 + (t3 - t2) * m1


def lerp3(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def smoothstep(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


SPECIES = {
    "gull": dict(
        body=[(-0.22, 0.030, 0.022, 0.005), (-0.16, 0.058, 0.050, 0.0), (-0.07, 0.080, 0.075, -0.010),
              (0.02, 0.085, 0.080, -0.008), (0.10, 0.070, 0.068, 0.004), (0.16, 0.052, 0.050, 0.020),
              (0.20, 0.046, 0.046, 0.032), (0.235, 0.048, 0.048, 0.036), (0.265, 0.036, 0.038, 0.034),
              (0.29, 0.016, 0.020, 0.028), (0.32, 0.010, 0.014, 0.025), (0.345, 0.005, 0.008, 0.021)],
        beak_tip=(0.0, 0.017, 0.362), tail_cap=(0.0, 0.006, -0.235),
        root_x=0.05, half_span=0.70, wrist=0.42, wing_y=0.022,
        le=[(0, 0.075), (0.2, 0.085), (0.42, 0.100), (0.6, 0.068), (0.8, 0.005), (0.9, -0.040), (1.0, -0.125)],
        te=[(0, -0.120), (0.2, -0.135), (0.42, -0.130), (0.6, -0.118), (0.8, -0.100), (0.9, -0.098), (1.0, -0.125)],
        thick=0.13, camber=0.05, serr=((0.06, 0.40, 6, 0.006), (0.47, 0.965, 6, 0.022)),
        tail=dict(z0=-0.18, w0=0.035, w1=0.075, hh0=0.010, hh1=0.003, yc=0.004,
                  end=lambda xn: -0.35 + 0.025 * xn * xn),
        beak_from=0.285, eye_z=0.235,
    ),
    "swallow": dict(
        body=[(-0.05, 0.012, 0.010, 0.0), (-0.02, 0.020, 0.018, -0.002), (0.01, 0.022, 0.020, -0.003),
              (0.035, 0.020, 0.018, 0.0), (0.05, 0.016, 0.016, 0.004), (0.062, 0.015, 0.015, 0.005),
              (0.072, 0.010, 0.010, 0.004), (0.080, 0.004, 0.004, 0.003)],
        beak_tip=(0.0, 0.003, 0.088), tail_cap=(0.0, 0.0, -0.056),
        root_x=0.012, half_span=0.165, wrist=0.33, wing_y=0.006,
        le=[(0, 0.018), (0.2, 0.024), (0.33, 0.030), (0.55, 0.020), (0.75, -0.005), (0.9, -0.035), (1.0, -0.075)],
        te=[(0, -0.030), (0.2, -0.032), (0.33, -0.028), (0.55, -0.025), (0.75, -0.035), (0.9, -0.055), (1.0, -0.075)],
        thick=0.10, camber=0.05, serr=((0.06, 0.31, 5, 0.0015), (0.36, 0.95, 6, 0.003)),
        tail=dict(z0=-0.045, w0=0.012, w1=0.026, hh0=0.004, hh1=0.0012, yc=0.0,
                  end=lambda xn: -0.085 - 0.085 * abs(xn) ** 1.7),
        beak_from=0.078, eye_z=0.066,
    ),
}


# ------------------------------------------------------------------ plumage
def colour(kind, part, s=0.0, u=0.0, top=True, z=0.0, ang=0.0):
    if kind == "gull":
        white, grey, black = (0.93, 0.94, 0.95), (0.50, 0.57, 0.66), (0.05, 0.05, 0.06)
        if part == "beak":
            return (0.86, 0.70, 0.16)
        if part == "eye":
            return (0.08, 0.07, 0.06)
        if part == "tail":
            return white
        if part == "body":
            back = math.sin(ang) > 0.55 and -0.12 < z < 0.09
            return grey if back else white
        # wing
        tip = smoothstep(0.72, 0.80, s)
        if u >= 0.999:                       # trailing edge: white band on the arm, black on the hand
            return lerp3(white, black, tip)
        if top:
            c = lerp3(grey, black, tip)
            if s > 0.95:
                c = white                    # small white "mirror" at the very tip
            if u <= 0.001:
                c = lerp3((0.80, 0.82, 0.84), black, tip)
            return c
        return lerp3(white, (0.22, 0.22, 0.24), smoothstep(0.76, 0.86, s))
    # barn swallow
    blue, rust, cream, under = (0.035, 0.05, 0.10), (0.50, 0.17, 0.07), (0.86, 0.79, 0.68), (0.50, 0.46, 0.42)
    if part == "beak" or part == "eye":
        return (0.03, 0.03, 0.03)
    if part == "tail":
        return blue
    if part == "body":
        up = math.sin(ang)
        if z > 0.045 and (up < 0.2 or z > 0.07):
            return rust                      # throat and forehead
        return blue if up > -0.1 else cream
    if top or u <= 0.001:
        return blue
    return lerp3(under, (0.25, 0.24, 0.24), smoothstep(0.6, 0.9, s))


# ------------------------------------------------------------------ geometry
class Builder:
    def __init__(self):
        self.v, self.f, self.col, self.uv = [], [], [], []

    def add(self, p, col, uv=(0.0, 0.0)):
        self.v.append(bl(p))
        self.col.append(col)
        self.uv.append(uv)
        return len(self.v) - 1

    def ring_strip(self, a, b):
        n = len(a)
        for k in range(n):
            self.f.append((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))

    def fan(self, ring, centre, reverse=False):
        n = len(ring)
        for k in range(n):
            tri = (ring[k], ring[(k + 1) % n], centre)
            self.f.append(tri[::-1] if reverse else tri)


def build_body(B, kind, P):
    rings = []
    n = 12
    for (z, hw, hh, yc) in P["body"]:
        ring = []
        for k in range(n):
            a = 2 * math.pi * k / n
            sy = math.sin(a)
            y = yc + (hh if sy > 0 else hh * 1.08) * sy
            part = "beak" if z >= P["beak_from"] else "body"
            if abs(z - P["eye_z"]) < 1e-6 and 0.15 < sy < 0.75:
                part = "eye"
            ring.append(B.add((hw * math.cos(a), y, z), colour(kind, part, z=z, ang=a)))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        B.ring_strip(a, b)
    B.fan(rings[-1], B.add(P["beak_tip"], colour(kind, "beak")))
    B.fan(rings[0], B.add(P["tail_cap"], colour(kind, "body", z=-1, ang=-1)), reverse=True)


def build_tail(B, kind, P):
    T = P["tail"]
    n, rings = 12, []
    for t in (0.0, 0.25, 0.5, 0.75, 1.0):
        w = T["w0"] + (T["w1"] - T["w0"]) * t
        hh = T["hh0"] + (T["hh1"] - T["hh0"]) * t
        ring = []
        for k in range(n):
            a = 2 * math.pi * k / n
            xn = math.cos(a)
            z = T["z0"] + (T["end"](xn) - T["z0"]) * t
            ring.append(B.add((w * xn, T["yc"] + hh * math.sin(a), z), colour(kind, "tail")))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        B.ring_strip(a, b)
    B.fan(rings[0], B.add((0, T["yc"], T["z0"] + 0.01), colour(kind, "tail")), reverse=True)
    end = rings[-1]
    B.fan(end, B.add((0, T["yc"], T["end"](0.0) - 0.001), colour(kind, "tail")))


def serration(P, s):
    for a, b, n, depth in P["serr"]:
        if a <= s <= b:
            f = ((s - a) / (b - a) * n) % 1.0
            return depth * math.sqrt(max(0.0, 1 - (2 * f - 1) ** 2))
    return 0.0


def build_wing(B, kind, P, side):
    us = (0.12, 0.38, 0.70)
    N = 46
    loops = []
    for i in range(N):
        s = 0.985 * i / (N - 1)
        x = P["root_x"] + s * (P["half_span"] - P["root_x"])
        zle = spline(P["le"], s)
        zte = spline(P["te"], s) - serration(P, s)
        c = zle - zte
        tr = P["thick"] * (1 - s) + 0.03

        def pt(u, top):
            th = c * tr * 2.6 * math.sqrt(u) * (1 - u)
            cam = c * P["camber"] * math.sin(math.pi * u) * (1 - 0.5 * s)
            y = P["wing_y"] + cam + (0.5 * th if top else -0.5 * th)
            return (side * x, y, zle - u * c)

        loop = [B.add(pt(0.0, True), colour(kind, "wing", s, 0.0, True), (side * s, 0.0))]
        for u in us:
            loop.append(B.add(pt(u, True), colour(kind, "wing", s, u, True), (side * s, u)))
        loop.append(B.add(pt(1.0, True), colour(kind, "wing", s, 1.0, True), (side * s, 1.0)))
        for u in reversed(us):
            loop.append(B.add(pt(u, False), colour(kind, "wing", s, u, False), (side * s, u)))
        loops.append(loop)
    for a, b in zip(loops, loops[1:]):
        B.ring_strip(a, b)
    tip_z = spline(P["le"], 1.0)
    tip = B.add((side * P["half_span"], P["wing_y"], tip_z), colour(kind, "wing", 1.0, 0.5, True), (side * 1.0, 0.5))
    B.fan(loops[-1], tip)
    B.f.append(tuple(reversed(loops[0])))       # root cap, hidden inside the body


def build_bird(kind):
    P = SPECIES[kind]
    B = Builder()
    build_body(B, kind, P)
    build_tail(B, kind, P)
    build_wing(B, kind, P, 1.0)
    build_wing(B, kind, P, -1.0)

    obj = C.mesh_object("Bird_" + kind.capitalize(), B.v, B.f, BIRDS)
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    layer = me.uv_layers.new(name="Wing")
    cl = me.color_attributes.new(name="Col", type="BYTE_COLOR", domain="CORNER")
    for li in me.loops:
        layer.data[li.index].uv = B.uv[li.vertex_index]
        cl.data[li.index].color = (*B.col[li.vertex_index], 1.0)
    me.color_attributes.active_color = cl

    mat = C.simple_material("Bird_" + kind, (1, 1, 1), roughness=0.85)
    nt = mat.node_tree
    attr = nt.nodes.new("ShaderNodeVertexColor")
    attr.layer_name = "Col"
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    nt.links.new(attr.outputs["Color"], bsdf.inputs["Base Color"])
    me.materials.append(mat)

    # joints in three-local axes for the browser flap
    wx = P["root_x"] + P["wrist"] * (P["half_span"] - P["root_x"])
    wc = spline(P["le"], P["wrist"]) - spline(P["te"], P["wrist"])
    obj["shoulder"] = [P["root_x"] + 0.01, P["wing_y"], spline(P["le"], 0.0) - 0.3 * (spline(P["le"], 0.0) - spline(P["te"], 0.0))]
    obj["wrist"] = [wx, P["wing_y"], spline(P["le"], P["wrist"]) - 0.25 * wc]
    obj["wristS"] = P["wrist"]
    obj["halfSpan"] = P["half_span"]
    print(f"[birds] {obj.name}: {C.tri_count(obj)} tris, {len(me.vertices)} verts")
    return obj


gull = build_bird("gull")
swallow = build_bird("swallow")

C.export_glb(os.path.join(C.WEB_MODELS, "birds.glb"), [gull, swallow],
             export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
             export_vertex_color="ACTIVE", export_all_vertex_colors=True, export_materials="EXPORT")
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(C.BUILD, "birds.blend"))

# ------------------------------------------------------------------ preview
if not NO_RENDER:
    def show(src, loc, rot, scale=1.0):
        o = src.copy()
        sc.collection.objects.link(o)
        o.location = loc
        o.rotation_euler = [math.radians(a) for a in rot]
        o.scale = (scale, scale, scale)

    show(gull, (-1.15, 0, 0.75), (55, 0, 0))            # from above and behind the head
    show(gull, (0.55, 0, 0.75), (-35, 0, 25))           # from below, banking
    show(gull, (-1.15, 0, -0.25), (0, 0, 90))           # side
    show(swallow, (0.55, 0, -0.3), (55, 0, -20), 3.5)   # swallow from above (scaled up)
    for o in (gull, swallow):
        o.hide_render = True

    cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
    sc.collection.objects.link(cam)
    cam.location = (-0.3, -4.2, 0.25)
    cam.rotation_euler = (math.radians(90), 0, 0)
    cam.data.lens = 50
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = 1600, 900
    for name in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            sc.render.engine = name
            break
        except TypeError:
            continue
    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    sc.world = world
    if world.node_tree is None:
        world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.42, 0.58, 0.78, 1)
    bg.inputs["Strength"].default_value = 0.9
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy = 3.5
    sun.rotation_euler = (math.radians(40), math.radians(-30), math.radians(20))
    sc.collection.objects.link(sun)
    sc.view_settings.view_transform = "AgX"
    C.render_still(os.path.join(C.BUILD, "preview_birds.png"))
