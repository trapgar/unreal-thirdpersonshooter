"""Procedural left-hand grab animation for SKM_Manny (run inside Blender with SKM_Manny.blend open).

    exec(open(r"E:/source/repos/.unreal/ThirdPersonShooter5_8/SourceArt/Mannequin/grab_item_anim.py").read())

Starts from frame 1 of MM_Rifle_Idle_Hipfire (poses/MM_Rifle_Idle_Hipfire_f1.json). The right hand
keeps the rifle; Manny leans forward a little, takes the left hand off the foregrip, reaches out
forward-left to about waist height, closes the hand on an item, draws it back to the body and
returns the hand to the foregrip so the action blends back into the rifle idle.

Beats (30 fps): 0 start | 4-8 hand leaves the grip | 17 full reach | 19-23 grab | 26-34 draw back
| 44 back on the grip | 48 end.
Armature axes: character faces -Y, left is +X, up is +Z, 1 unit = 1 cm.
"""
import bpy, os, sys, importlib

HERE = r"E:\source\repos\.unreal\ThirdPersonShooter5_8\SourceArt\Mannequin"
sys.path.insert(0, HERE)
import anim_lib as L
importlib.reload(L)
from mathutils import Vector

ARM_NAME = "root"
ACTION = "MM_Rifle_Grab_Item_L"
FPS = 30
BASE_POSE = os.path.join(HERE, "poses", "MM_Rifle_Idle_Hipfire_f1.json")
EXPORT = True
OUT_FBX = os.path.join(HERE, "Anims", ACTION + ".fbx")
# In game the grab plays on ABP_Mannequin_Base's UpperBodyLeftArm slot: a local-space Layered Blend
# per Bone masked to spine_01 and below minus clavicle_r, so only the spine/neck/head and left arm
# move and the right arm keeps whatever locomotion gives it. This variant leaves the pelvis at the
# start pose and spreads its lean up the spine instead.
ACTION_SL = ACTION + "_SpineLeftArm"
OUT_FBX_SL = os.path.join(HERE, "Anims", ACTION_SL + ".fbx")

# ---------------------------------------------------------------- keys (frame -> value)
# Left hand target, armature space (cm). None = the start pose's hand (on the foregrip).
ITEM = (26.0, -68.0, 102.0)          # where the hand closes: forward-left, about waist height
HAND_L = [
    (0, None),
    (5, (-4.0, -50.0, 136.0)),       # slides off the foregrip
    (10, (12.0, -56.0, 120.0)),      # arcing out to the left and down
    (17, (25.0, -68.0, 104.0)),      # reaching, hand just above the item
    (20, ITEM),                      # settle onto it
    (23, ITEM),                      # grab
    (27, (24.0, -62.0, 108.0)),      # lift
    (34, (20.0, -40.0, 120.0)),      # draw it in toward the body
    (40, (2.0, -46.0, 134.0)),       # back across to the rifle
    (44, None),
    (48, None),
]
# Elbow hint (offset from the shoulder): out to the side and down, a little forward when extended.
POLE_L = [(0, (35.0, 15.0, -30.0)), (10, (35.0, 5.0, -30.0)), (20, (30.0, 0.0, -35.0)),
          (27, (30.0, 5.0, -35.0)), (34, (35.0, 20.0, -25.0)), (48, (35.0, 15.0, -30.0))]
# Left hand orientation for the grab: the IK leaves the hand as it held the foregrip (palm up and in),
# so it is turned toward a grab frame (fingers forward and down, palm down) by HAND_ORIENT_W.
GRAB_FINGERS = (0.15, -1.0, -0.7)    # finger direction, armature axes
GRAB_PALM = (-0.25, -0.2, -1.0)      # palm normal: down, a little inward and forward
HAND_ORIENT_W = [(0, 0.0), (5, 0.0), (14, 0.9), (17, 1.0), (27, 1.0), (34, 0.6), (40, 0.0), (48, 0.0)]
# Finger grip 0 = open, 1 = closed. FINGER_BASE = weight of the start pose's foregrip fingers.
GRIP_L = [(0, 0.3), (8, 0.0), (17, 0.0), (19, 0.2), (22, 0.85), (36, 0.85), (44, 0.3), (48, 0.3)]
FINGER_BASE = [(0, 1.0), (6, 0.0), (40, 0.0), (45, 1.0), (48, 1.0)]
# Hips: rotation degrees (x tip forward, y tilt left, z turn left); location cm (-y = forward onto
# the front/left foot, -z = knees bend). Feet stay planted.
PELVIS_ROT = [(0, (0, 0, 0)), (17, (5, 1, 4)), (25, (5, 1, 4)), (38, (1, 0, 1)), (48, (0, 0, 0))]
PELVIS_LOC = [(0, (0, 0, 0)), (17, (1, -4, -3)), (25, (1, -4, -3)), (38, (0, -1, -1)), (48, (0, 0, 0))]
# Upper body over the hips (x pitch forward, y side-bend left, z turn left), spread over spine_01..05
# with each segment lagging the one below.
SPINE = [(0, (0, 0, 0)), (8, (4, 1, 4)), (17, (16, 6, 12)), (25, (16, 6, 12)),
         (34, (7, 2, 5)), (44, (1, 0, 0)), (48, (0, 0, 0))]
SPINE_LAG = 0.8
# Neck + head on top of the spine: eyes lead toward the item, then back to the aim.
HEAD = [(0, (0, 0, 0)), (6, (6, 0, 10)), (14, (12, 0, 12)), (26, (10, 0, 10)), (36, (2, 0, 2)), (48, (0, 0, 0))]
# Left shoulder blade: -z protracts (shoulder forward), +y lowers.
CLAV_L = [(0, (0, 0, 0)), (10, (0, 2, -6)), (18, (0, 6, -16)), (25, (0, 6, -16)), (34, (0, 2, -4)), (48, (0, 0, 0))]


def _frame(fingers, palm):
    """Orthonormal basis (columns: fingers, palm, side) from a finger direction and palm normal."""
    x = fingers.normalized()
    y = (palm - x * palm.dot(x)).normalized()
    return L.Matrix((x, y, x.cross(y))).transposed()


def build():
    arm = bpy.data.objects[ARM_NAME]
    base = L.load_pose(BASE_POSE)
    dg = bpy.context.view_layer
    arm.animation_data_create(); arm.animation_data.action = None
    L.apply_pose(arm, base)
    pb = arm.pose.bones
    base_l = pb["hand_l"].head.copy()
    feet = L.capture_feet(arm)
    axes = L.finger_axes(arm, "l")
    # finger direction and palm normal in the hand bone's local frame (from the start pose's grip)
    hm_inv = pb["hand_l"].matrix.to_3x3().inverted()
    fing_local = hm_inv @ (pb["middle_01_l"].head - pb["hand_l"].head).normalized()
    acc = Vector()
    for fn in L.FINGERS:
        mc, kn, tp = (pb[f"{fn}_{s}_l"].head for s in ("metacarpal", "01", "03"))
        meta = (kn - mc).normalized(); v = tp - kn
        acc += v - meta * v.dot(meta)
    palm_local = hm_inv @ acc.normalized()
    grab_frame = _frame(Vector(GRAB_FINGERS), Vector(GRAB_PALM))
    rest = {b.name: b.matrix_local.copy() for b in arm.data.bones}
    end = HAND_L[-1][0]
    samples = []
    for f in range(0, end + 1):
        L.apply_pose(arm, base)
        m = pb["pelvis"].matrix.copy(); h = m.translation.copy()
        pb["pelvis"].matrix = (L.Matrix.Translation(L.catmull(PELVIS_LOC, f)) @ L.Matrix.Translation(h)
                               @ L.euler_q(L.catmull(PELVIS_ROT, f)).to_matrix().to_4x4()
                               @ L.Matrix.Translation(-h) @ m)
        dg.update()
        L.plant_feet(arm, feet)
        for k, n in enumerate(L.SPINE_BONES):
            L.add_rest_delta(arm, pb[n], L.euler_q(L.catmull(SPINE, f - SPINE_LAG * k) / len(L.SPINE_BONES)))
        head = L.catmull(HEAD, f) / 2.0
        for n in ("neck_01", "head"): L.add_rest_delta(arm, pb[n], L.euler_q(head))
        L.add_rest_delta(arm, pb["clavicle_l"], L.euler_q(L.catmull(CLAV_L, f)))
        dg.update()
        L.two_bone_ik(arm, "upperarm_l", "lowerarm_l", "hand_l", L.catmull(HAND_L, f, base_l), L.catmull(POLE_L, f))
        w = min(max(L.scalar(HAND_ORIENT_W, f), 0.0), 1.0)
        if w > 1e-4:
            hm = pb["hand_l"].matrix.to_3x3()
            cur = _frame(hm @ fing_local, hm @ palm_local)
            q = (grab_frame @ cur.inverted()).to_quaternion()
            q = L.Quaternion().slerp(q, w)
            L.rotate_bone_about_head(pb["hand_l"], q)
            # share the forearm-roll part of that turn with the twist bones so the wrist skin
            # doesn't candy-wrap (twist_01 sits by the wrist, twist_02 mid-forearm)
            ax = pb["lowerarm_l"].matrix.to_3x3().col[0].normalized()
            if q.w < 0: q.negate()
            roll = 2.0 * L.math.atan2(Vector(q[1:]).dot(ax), q.w)
            for n, share in (("lowerarm_twist_01_l", 0.6), ("lowerarm_twist_02_l", 0.3)):
                L.rotate_bone_about_head(pb[n], L.Quaternion(ax, roll * share))
            dg.update()
        L.pose_fingers(arm, axes, L.scalar(GRIP_L, f), L.scalar(FINGER_BASE, f), base)
        dg.update()
        L.ik_bones_follow(arm, rest)
        samples.append(L.snapshot(arm))
    act = L.write_action(arm, ACTION, samples)
    scn = bpy.context.scene; scn.render.fps = FPS; scn.frame_start, scn.frame_end = 0, end
    return arm, act, base


arm, act, base = build()
_, act_sl, _ = L.build_upperbody(arm, act, base, None, ACTION_SL)
if EXPORT:
    L.export_fbx(arm, act, OUT_FBX)
    L.export_fbx(arm, act_sl, OUT_FBX_SL)
arm.animation_data.action = act
print("built", act.name, act_sl.name, tuple(act.frame_range), "exported" if EXPORT else "")
