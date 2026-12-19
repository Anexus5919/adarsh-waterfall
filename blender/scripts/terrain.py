"""
Procedural canyon geometry: layered cliff walls with plateaus, shelves for the cascade tiers and a
recess behind the falls. Built as displaced grids so the strata read the way real sedimentary cliffs
do (horizontal layers stepping in and out, vertical joints, weathering noise).
"""
import math
import random

import bpy
from mathutils import Vector, noise

import common as C

PLATEAU_RISE = 0.12          # the plateau climbs this many metres per metre back from the rim


def _polyline_frame(pts):
    """Arc-length parametrisation of a 2-D polyline: returns (length, sample(s) -> (point, tangent))."""
    seg = [(pts[i + 1] - pts[i]).length for i in range(len(pts) - 1)]
    total = sum(seg)

    def sample(s):
        s = max(0.0, min(total, s))
        acc = 0.0
        for i, l in enumerate(seg):
            if acc + l >= s or i == len(seg) - 1:
                f = (s - acc) / max(l, 1e-9)
                p = pts[i].lerp(pts[i + 1], f)
                t = (pts[i + 1] - pts[i]).normalized()
                # smooth the tangent across corners
                if f < 0.25 and i > 0:
                    t = ((pts[i] - pts[i - 1]).normalized().lerp(t, 0.5 + 2 * f)).normalized()
                elif f > 0.75 and i < len(seg) - 1:
                    t = (t.lerp((pts[i + 2] - pts[i + 1]).normalized(), (f - 0.75) * 2)).normalized()
                return p, t
            acc += l
        return pts[-1], (pts[-1] - pts[-2]).normalized()

    return total, sample


class Strata:
    """Layer boundaries with random set-backs: d(z) steps between layers like stacked sandstone beds."""

    def __init__(self, z0, z1, seed, thick=(0.5, 1.9), amp=0.65):
        rnd = random.Random(seed)
        self.bounds, self.offs = [z0 - 1.0], []
        z = z0 - 1.0
        while z < z1 + 2.0:
            z += rnd.uniform(*thick)
            self.bounds.append(z)
            self.offs.append(rnd.uniform(-amp, amp) + rnd.choice((0, 0, 0.35 * amp)))
        self.offs.append(0.0)

    def __call__(self, z):
        for i in range(len(self.bounds) - 1):
            if z < self.bounds[i + 1]:
                lo, hi = self.bounds[i], self.bounds[i + 1]
                f = (z - lo) / (hi - lo)
                # each bed bulges slightly and its lower edge undercuts a little (weathered overhangs)
                return self.offs[i] + 0.12 * math.sin(math.pi * f) - 0.18 * max(0.0, 0.18 - f) / 0.18
        return self.offs[-1]


def cliff_wall(name, foot, z_base, top_fn, coll, mat, *, seed=0, cell=0.22, plateau=7.0, amp=0.65,
               shelves=(), recesses=(), flat=(), uv_tile=5.0, crack=0.45):
    """
    foot:    list of Vector (x, y, 0) along the wall foot; the face looks to the left of the walking
             direction (choose the order so that is towards the camera)
    top_fn:  s (metres along the foot) -> height of the cliff top
    shelves: (s0, s1, z_top, depth, under) protruding ledges with flat tops at z_top
    recesses:(s0, s1, z0, z1, depth) areas pushed back into the wall (behind the falls)
    flat:    (s0, s1) water lips: the top edge sits exactly on the foot line, the face below is undercut
             so falling water always clears it, and the plateau behind becomes a smooth riverbed
    """
    rnd = random.Random(seed)
    length, sample = _polyline_frame(foot)
    nu = max(8, int(length / cell))
    z_top_max = max(top_fn(length * i / nu) for i in range(nu + 1))
    strata = Strata(z_base, z_top_max, seed, amp=amp)
    nx = noise.random_unit_vector
    ox = Vector((rnd.uniform(0, 100), rnd.uniform(0, 100), rnd.uniform(0, 100)))

    # vertical sampling: uniform cells plus exact rows at shelf tops so their surfaces are flat
    zs = []
    nv = int((z_top_max - z_base) / cell) + 1
    for j in range(nv + 1):
        zs.append(z_base + (z_top_max - z_base) * j / nv)
    for sh in shelves:
        zs += [sh[2] - 0.03, sh[2] + 0.03]
    zs = sorted(set(round(z, 4) for z in zs))
    plateau_rows = max(4, int(plateau / (cell * 2.5)))

    def flat_w(s):
        w = 0.0
        for (s0, s1) in flat:
            w = max(w, min(1.0, (s - (s0 - 0.8)) / 0.8, ((s1 + 0.8) - s) / 0.8))
        return max(0.0, w)

    def back_dir(s):
        # heavily smoothed normal, so plateau rows do not fold over each other on tight bends
        acc = Vector((0, 0, 0))
        for k in range(-6, 7):
            acc += sample(s + k * 0.6)[1]
        acc.normalize()
        return Vector((-acc.y, acc.x, 0))      # smoothed face normal; the plateau runs the opposite way

    verts, uvs = [], []
    rows = len(zs) + plateau_rows
    for i in range(nu + 1):
        s = length * i / nu
        p, t = sample(s)
        n = Vector((-t.y, t.x, 0))        # left of the walking direction = the face normal
        top = top_fn(s)
        wf = flat_w(s)
        for z in zs:
            zz = min(z, top)
            q = Vector((s * 0.21, zz * 0.21, 0)) + ox
            d = strata(zz) * (0.6 + 0.8 * noise.noise(Vector((s * 0.05, 3.1, 0)) + ox))
            d += 0.55 * noise.fractal(q, 0.55, 2.1, 5)                                 # weathering
            jn = noise.noise(Vector((s * 0.9, 0.0, 7.0)) + ox)                       # vertical joints
            d -= crack * max(0.0, jn - 0.35) * 2.2
            d += 0.25 * noise.fractal(Vector((s * 0.7, zz * 0.7, 9)) + ox, 0.5, 2.0, 3)
            if wf > 0 and zz > z_base + 1.0 and top - zz >= 0.2:
                d -= wf * max(0.0, d + 0.45)          # undercut below a water lip
            for (s0, s1, zt, depth, under) in shelves:
                if s0 - 1.5 < s < s1 + 1.5 and zt - under <= zz <= zt + 0.031:
                    fx = min(1.0, (s - (s0 - 1.5)) / 1.5, ((s1 + 1.5) - s) / 1.5)
                    fz = 1.0 if zz > zt - 0.04 else ((zz - (zt - under)) / under) ** 1.6
                    d += depth * max(0.0, fx) * fz * (0.85 + 0.3 * noise.noise(Vector((s * 0.4, zz, 2)) + ox))
            for (s0, s1, z0, z1, depth) in recesses:
                if s0 - 1.0 < s < s1 + 1.0 and z0 - 1.0 < zz < z1 + 0.5:
                    fx = min(1.0, (s - (s0 - 1.0)), ((s1 + 1.0) - s))
                    fz = min(1.0, (zz - (z0 - 1.0)), ((z1 + 0.5) - zz) * 2)
                    d -= depth * max(0.0, fx) * max(0.0, fz)
            # the very top rounds over into the plateau (except on a water lip: sharp, undercut edge)
            if top - zz < 0.6:
                d -= (0.6 - (top - zz)) * 0.9 * (1 - wf)
            if wf > 0 and top - zz < 0.2:
                d *= 1 - wf
            verts.append(Vector((p.x, p.y, zz)) + n * d)
            uvs.append((s / uv_tile, zz / uv_tile))
        # plateau: from the rim back into the wall, with gentle undulation (trees stand here)
        rim = verts[-1]
        bdir = back_dir(s)
        for k in range(1, plateau_rows + 1):
            back = plateau * k / plateau_rows
            h = 0.35 * noise.fractal(Vector((s * 0.12, back * 0.12, 4)) + ox, 0.5, 2.0, 3)
            h = h * (1 - wf) + wf * (PLATEAU_RISE * back - 0.12 * min(1.0, back / 0.6))
            if wf == 0:
                h += 0.05 + PLATEAU_RISE * back * 0.6
            v = Vector((rim.x, rim.y, top + h)) - (n * min(back, 0.5) + bdir * max(0.0, back - 0.5))
            verts.append(v)
            uvs.append((s / uv_tile, (top + back) / uv_tile))
    faces = []
    for i in range(nu):
        for j in range(rows - 1):
            a = i * rows + j
            faces.append((a, a + 1, a + rows + 1, a + rows))
    obj = C.mesh_object(name, verts, faces, coll)
    me = obj.data
    layer = me.uv_layers.new(name="UVMap")
    for li in me.loops:
        layer.data[li.index].uv = uvs[li.vertex_index]
    me.materials.append(mat)
    C.smooth(obj, 60)
    obj["sample"] = 0
    return obj, length, sample


def textured_material(name, tex_dir, tex_id, tint=(1, 1, 1), roughness_mul=1.0):
    """Principled material from a Poly Haven texture set (diffuse, OpenGL normal, ARM)."""
    import os
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    diff = nt.nodes.new("ShaderNodeTexImage")
    diff.image = bpy.data.images.load(C.tex_file(tex_dir, tex_id, "diff"))
    nrm = nt.nodes.new("ShaderNodeTexImage")
    nrm.image = bpy.data.images.load(C.tex_file(tex_dir, tex_id, "nor_gl"))
    nrm.image.colorspace_settings.name = "Non-Color"
    arm = nt.nodes.new("ShaderNodeTexImage")
    arm.image = bpy.data.images.load(C.tex_file(tex_dir, tex_id, "arm"))
    arm.image.colorspace_settings.name = "Non-Color"
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    if tint != (1, 1, 1):
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        mix.inputs["B"].default_value = (*tint, 1.0)
        nt.links.new(diff.outputs["Color"], mix.inputs["A"])
        nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(diff.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(nrm.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(arm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    return mat
