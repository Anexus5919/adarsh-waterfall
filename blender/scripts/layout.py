"""
Shared scene layout. Every build script imports this, so the rocks, the water, the character path,
the typography and the website camera all agree on the same numbers.

Blender coordinates: Z up, the camera looks along +Y, so "front" is -Y.
glTF/Three.js converts (x, y, z) -> (x, z, -y).

Composition (after the reference): the rock mass rises to a tall tower on the right; the falls face
front-left; the water lands in a basin and a stream steps down towards the front-left, stopping
around the middle of the frame. The left half stays dark for the name.
"""
import math

from mathutils import Vector

GRAVITY = 9.81

# The lip runs from back-left to front-right and rises to the right, so the falls face front-left.
LIP_L = Vector((5.9, 1.4, 10.9))
LIP_R = Vector((10.3, -0.85, 11.3))
LIP_DIR = Vector((LIP_R.x - LIP_L.x, LIP_R.y - LIP_L.y, 0)).normalized()   # along the lip (left -> right)
OUT_DIR = Vector((LIP_DIR.y, -LIP_DIR.x, 0)).normalized()                   # the way the water leaves the lip
if OUT_DIR.y > 0:
    OUT_DIR = -OUT_DIR
LIP_YAW_DEG = math.degrees(math.atan2(LIP_DIR.y, LIP_DIR.x))


def lip_point(f):
    """Point on the lip, f = 0 (left end) .. 1 (right end)."""
    return LIP_L.lerp(LIP_R, f)


# Falls along the lip: (position on the lip 0..1, width m, outward speed m/s)
FALLS = [
    (0.14, 0.75, 1.15),
    (0.36, 1.45, 1.65),
    (0.62, 1.55, 1.8),
    (0.86, 0.9, 1.3),
]

BASIN_Z = 3.6                   # water level of the basin the falls land in
LOWER_POOL_Z = 0.55             # where the spill lands (the lake surface)
LAKE_Z = 0.5                    # the lake the waterfall drains into (rendered in the browser)

# Stream from the basin towards the front-left (water surface control points)
STREAM_CTRL = [
    Vector((5.3, -2.55, BASIN_Z - 0.02)),
    Vector((4.2, -3.25, BASIN_Z - 0.12)),
    Vector((3.35, -3.75, BASIN_Z - 0.45)),     # small cascade step
    Vector((2.3, -4.2, BASIN_Z - 0.62)),
    Vector((1.3, -4.5, BASIN_Z - 0.7)),
]
KICKER = Vector((0.3, -4.5, BASIN_Z - 0.2))     # rock lip at the end of the stream (launch point), aimed at the i
SPILL_END = [Vector((-0.2, -5.45, LOWER_POOL_Z + 0.1)), Vector((-0.9, -6.2, LOWER_POOL_Z)),
             Vector((-1.25, -7.0, LOWER_POOL_Z - 0.15))]

# Upper tier: a higher back cliff on the right with a notch; its fall feeds the river behind the main lip,
# so the water steps down from the upper right (notch -> river -> main falls -> basin -> stream -> spill)
BACK_FOOT = [Vector(p) for p in [(23.0, -3.5, 0), (18.5, 0.6, 0), (15.0, 3.9, 0), (12.6, 6.1, 0), (10.0, 8.2, 0),
                                 (6.5, 9.7, 0), (3.0, 11.2, 0), (0.6, 12.2, 0)]]
HIGH_NOTCH_XY = (12.6, 6.1)     # where the notch sits on BACK_FOOT
HIGH_LIP_Z = 15.4
HIGH_FALL_WIDTH = 1.25
HIGH_FALL_V = 1.25

# Character journey anchors (Blender coords) are derived from the notch in 01_environment.py;
# these are the fallbacks other stages read from scene.json
RIVER_BACK = Vector((11.85, 5.3, 11.95))
PATH_ENTRY_DROP = Vector((12.6, 6.1, 15.75))
PATH_TOUCHDOWN = Vector((11.85, 5.3, 12.2))

# Typography: lower left, level with the end of the stream
TEXT_BODY = "Adarsh Singh"
TEXT_RIGHT_X = -2.7      # right edge of the name
TEXT_BASELINE_Z = 1.1
TEXT_Y = -4.3            # depth of the text's front face
TEXT_SIZE = 3.25         # Blender font size (em)
TEXT_EXTRUDE = 0.16
TEXT_BEVEL = 0.03

# Camera used both for Blender previews and as the website's default framing (slightly from above)
CAM_TARGET = Vector((-0.6, 0.0, 7.0))
CAM_POS = Vector((-0.6, -44.0, 10.8))     # a low, almost level view: sky in the top third
CAM_VFOV_DEG = 30.0
