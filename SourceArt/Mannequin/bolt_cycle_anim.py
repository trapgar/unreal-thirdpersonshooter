"""Procedural bolt-action cycle for SKM_Manny holding Sniper_Rifle_B (run inside Blender with SKM_Manny.blend open).

    exec(open(r"E:/source/repos/.unreal/ThirdPersonShooter5_8/SourceArt/Mannequin/bolt_cycle_anim.py").read())

Starts from frame 1 of MM_Rifle_Idle_Hipfire (poses/MM_Rifle_Idle_Hipfire_f1.json), the pose
AM_MM_Rifle_Idle_Hipfire plays. The left hand keeps the foregrip and the stock stays shouldered.
The right hand leaves the pistol grip, takes the bolt knob, lifts it, pulls it back, runs it forward,
locks it down and returns to the grip.

Sniper_Rifle_B has no bolt-handle bone. The handle is imagined at the back of the ejection port on the
right side of the receiver, hinged on the bolt body (the mesh's Slide_Bone strip): see KNOB / BOLT_AXIS,
in the rifle's own frame (Grip_Bone space: x forward, y left, z up, cm). In game the rifle hangs off
weapon_r, which is a child of hand_r, so weapon_r is counter-animated to keep the gun in the left hand
and on the shoulder while hand_r moves. ik_hand_gun follows the gun (where hand_r would be on the grip);
ik_hand_r / ik_hand_l follow the real hands.

Preview helpers (not exported): the rifle (SourceArt/Weapons/Sniper_Rifle_B.fbx) is parented to
weapon_r with the equip fragment's attach transform (0,0,-4), a proxy bolt handle is keyed on it, and
the rifle's Slide_Bone slides with the bolt.

Beats (30 fps): 0 start | 2-8 hand to the knob | 8-11 lift | 11-15 pull back | 18-22 push forward
| 22-25 lock down | 25-35 back to the grip | 40 end.
"""
import bpy, math, os, sys, importlib

HERE = r"E:\source\repos\.unreal\ThirdPersonShooter5_8\SourceArt\Mannequin"
sys.path.insert(0, HERE)
import anim_lib as L
importlib.reload(L)
from mathutils import Matrix, Vector, Quaternion

ARM_NAME = "root"
RIFLE_RIG = "Sniper_Rifle_B_Rig"
ACTION = "MM_Rifle_Bolt_Cycle"
FPS = 30
BASE_POSE = os.path.join(HERE, "poses", "MM_Rifle_Idle_Hipfire_f1.json")
EXPORT = True
OUT_FBX = os.path.join(HERE, "Anims", ACTION + ".fbx")
# The montage plays on ABP_Mannequin_Base's UpperBody slot (mesh-space mask), like the grenade throw, so
# it uses this variant: compensated so the mask's blend over the hip-fire idle gives the full-body pose.
ACTION_UB = ACTION + "_UpperBody"
PREVIEW_UB = ACTION + "_UpperBody_InGame"
OUT_FBX_UB = os.path.join(HERE, "Anims", ACTION_UB + ".fbx")
END = 40

# ---------------------------------------------------------------- the imagined bolt (rifle frame)
BOLT_AXIS = Vector((0.0, 0.0, 13.0))      # bolt body centre line (Slide_Bone strip sits at z 12.3-14)
KNOB = Vector((5.5, -6.5, -2.5))          # knob centre from the axis when locked: right side, angled down
LIFT_DEG = -60.0                          # rotation about the bolt axis (rifle +x) to unlock (knob swings up)
PULL_CM = 9.0                             # bolt travel
BOLT_ROT = [(0, 0.0), (8, 0.0), (11, 1.0), (22, 1.0), (25, 0.0), (40, 0.0)]     # share of LIFT_DEG
BOLT_PULL = [(0, 0.0), (11, 0.0), (15, 1.0), (18, 1.0), (22, 0.0), (40, 0.0)]   # share of PULL_CM

# ---------------------------------------------------------------- the gun (rifle frame, about the butt)
GUN_PIVOT = Vector((-18.0, 0.0, 6.0))     # stock against the shoulder
# x roll (+ = cant right side down), y pitch (+ = muzzle down), z yaw (+ = muzzle left); degrees
GUN_ROT = [(0, (0, 0, 0)), (6, (5, 1.5, 0)), (11, (7, 2.0, 0.5)), (15, (8, 2.5, 1.0)), (18, (8, 2.0, 1.0)),
           (22, (6, 1.0, 0.0)), (25, (6, 1.5, 0.0)), (32, (2, 0.5, 0)), (40, (0, 0, 0))]
# small jolts: pulled back with the bolt, nudged forward when it slams home (cm, rifle frame)
GUN_LOC = [(0, (0, 0, 0)), (11, (0, 0, 0)), (15, (-0.8, 0, -0.2)), (18, (-0.6, 0, -0.2)),
           (22, (0.3, 0, 0)), (26, (0, 0, -0.3)), (40, (0, 0, 0))]

# ---------------------------------------------------------------- right hand
# Hand frame at the knob, rifle frame: knuckles forward and up, palm toward the receiver, so the index
# finger hooks over the knob and the thumb comes under it.
KNOB_FINGERS = Vector((0.6, 0.25, 0.75))
KNOB_PALM = Vector((0.0, 1.0, -0.3))
HAND_FOLLOW_ROT = 0.4                     # how much of the knob's lift the hand's orientation takes
# 0 = on the pistol grip, 1 = on the knob
ON_KNOB = [(0, 0.0), (2, 0.0), (8, 1.0), (25, 1.0), (35, 0.0), (40, 0.0)]
ARC_OUT = Vector((0.0, -4.0, 3.0))        # path bulge (right and up) so the hand clears the receiver
GRIP_R = [(0, 0.0), (3, 0.0), (6, 0.3), (8, 0.65), (24, 0.65), (27, 0.3), (32, 0.0), (40, 0.0)]
FINGER_BASE_R = [(0, 1.0), (2, 1.0), (5, 0.0), (28, 0.0), (34, 1.0), (40, 1.0)]
# elbow hint, offset added to the start pose's (world): out to the right and down while on the bolt
POLE_R_ADD = [(0, (0, 0, 0)), (8, (-12, 4, -8)), (15, (-15, 10, -6)), (25, (-10, 4, -8)), (35, (0, 0, 0)), (40, (0, 0, 0))]
# right clavicle (rest-axis delta, degrees): pulled back a touch with the bolt
CLAV_R = [(0, (0, 0, 0)), (11, (0, 0, 0)), (15, (0, 0, 6)), (18, (0, 0, 6)), (22, (0, 0, 0)), (40, (0, 0, 0))]
# upper body (degrees, spread over the spine) and head: a small settle into the gun, eyes stay on target
SPINE = [(0, (0, 0, 0)), (10, (1.5, 0, -1)), (16, (1, 0, -2)), (24, (1.5, 0, -1)), (36, (0, 0, 0)), (40, (0, 0, 0))]
HEAD = [(0, (0, 0, 0)), (12, (2, 0, 0)), (24, (2, 0, 0)), (36, (0, 0, 0)), (40, (0, 0, 0))]


def smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def frame3(fingers, palm):
    x = fingers.normalized()
    y = (palm - x * palm.dot(x)).normalized()
    return Matrix((x, y, x.cross(y))).transposed()


def gun_delta(f):
    """Rigid motion of the gun in its own frame at frame f (4x4, rifle space)."""
    r = L.catmull(GUN_ROT, f)
    q = (Quaternion((1, 0, 0), math.radians(r[0])) @ Quaternion((0, 1, 0), math.radians(r[1]))
         @ Quaternion((0, 0, 1), math.radians(r[2])))
    return (Matrix.Translation(L.catmull(GUN_LOC, f)) @ Matrix.Translation(GUN_PIVOT)
            @ q.to_matrix().to_4x4() @ Matrix.Translation(-GUN_PIVOT))


def bolt_xf(f):
    """Bolt rigid transform in rifle space (rotation about the bolt axis, then pull back along -x)."""
    ang = math.radians(LIFT_DEG * L.scalar(BOLT_ROT, f))
    pull = PULL_CM * L.scalar(BOLT_PULL, f)
    return (Matrix.Translation((-pull, 0, 0)) @ Matrix.Translation(BOLT_AXIS)
            @ Matrix.Rotation(ang, 4, "X") @ Matrix.Translation(-BOLT_AXIS))


def rifle_frame(arm, rig):
    """Rifle space -> armature space, from the rig's world matrix (the armature object is identity)."""
    return arm.matrix_world.inverted() @ rig.matrix_world


def build():
    arm = bpy.data.objects[ARM_NAME]
    rig = bpy.data.objects[RIFLE_RIG]
    base = L.load_pose(BASE_POSE)
    dg = bpy.context.view_layer
    arm.animation_data_create(); arm.animation_data.action = None
    L.apply_pose(arm, base)
    pb = arm.pose.bones
    rest = {b.name: b.matrix_local.copy() for b in arm.data.bones}

    G0 = rifle_frame(arm, rig)            # rifle frame at the start pose
    G0i = G0.inverted()
    hand_r0 = pb["hand_r"].matrix.copy(); hand_l0 = pb["hand_l"].matrix.copy()
    weapon0 = pb["weapon_r"].matrix.copy()
    L.ik_bones_follow(arm, rest)
    ikgun0 = pb["ik_hand_gun"].matrix.copy()
    L.apply_pose(arm, base)
    pole_l0 = pb["lowerarm_l"].head - pb["upperarm_l"].head
    pole_r0 = pb["lowerarm_r"].head - pb["upperarm_r"].head
    axes_r = L.finger_axes(arm, "r")

    # right hand on the grip, in rifle space
    Hg = G0i @ hand_r0
    # right hand on the knob (locked), rifle space: orient, curl the fingers, then put the pinch on the knob
    R_knob = frame3(KNOB_FINGERS, KNOB_PALM)
    hm = hand_r0.to_3x3()
    fing_local = hm.inverted() @ (pb["middle_01_r"].head - pb["hand_r"].head).normalized()
    acc = Vector()
    for fn in L.FINGERS:
        mc, kn, tp = (pb[f"{fn}_{s}_r"].head for s in ("metacarpal", "01", "03"))
        meta = (kn - mc).normalized(); v = tp - kn
        acc += v - meta * v.dot(meta)
    palm_local = hm.inverted() @ acc.normalized()
    cur = frame3(fing_local, palm_local)              # hand-local finger/palm frame
    R_hand_knob_rifle = R_knob @ cur.inverted()       # hand rotation (rifle space) at the knob
    # pinch point offset in the hand bone's frame, with the knob grip applied
    L.pose_fingers(arm, axes_r, L.scalar(GRIP_R, 10), 0.0, base); dg.update()
    pinch = (pb["index_02_r"].head + pb["thumb_03_r"].head) * 0.5
    pinch_local = pb["hand_r"].matrix.inverted() @ pinch
    L.apply_pose(arm, base)
    knob0 = BOLT_AXIS + KNOB
    Hk0_rot = R_hand_knob_rifle.to_4x4()
    Hk0 = Matrix.Translation(knob0 - R_hand_knob_rifle @ pinch_local) @ Hk0_rot

    samples, bolt_keys = [], []
    for f in range(0, END + 1):
        L.apply_pose(arm, base)
        D = gun_delta(f)
        Gf = G0 @ D                                   # rifle space -> armature at this frame
        Dw = Gf @ G0i                                 # armature-space rigid delta of the gun
        # spine / head / clavicle
        for k, n in enumerate(L.SPINE_BONES):
            L.add_rest_delta(arm, pb[n], L.euler_q(L.catmull(SPINE, f - 0.8 * k) / len(L.SPINE_BONES)))
        head = L.catmull(HEAD, f) / 2.0
        for n in ("neck_01", "head"): L.add_rest_delta(arm, pb[n], L.euler_q(head))
        L.add_rest_delta(arm, pb["clavicle_r"], L.euler_q(L.catmull(CLAV_R, f)))
        dg.update()

        # left hand rides the foregrip
        tl = Dw @ hand_l0
        L.two_bone_ik(arm, "upperarm_l", "lowerarm_l", "hand_l", tl.translation, pole_l0)
        pb["hand_l"].matrix = tl; dg.update()

        # right hand: grip <-> knob in rifle space
        B = bolt_xf(f)
        q_b = B.to_quaternion()
        q_follow = Quaternion().slerp(q_b, HAND_FOLLOW_ROT)
        r_knob = q_follow @ Hk0_rot.to_quaternion()
        knob_f = B @ knob0
        pos_knob = knob_f - r_knob.to_matrix() @ pinch_local
        w = smooth(L.scalar(ON_KNOB, f))
        pos = Hg.translation.lerp(pos_knob, w) + ARC_OUT * (4.0 * w * (1.0 - w))
        rg = Hg.to_quaternion()
        if rg.dot(r_knob) < 0: rg.negate()
        rot = rg.slerp(r_knob, w)
        target = Gf @ (Matrix.Translation(pos) @ rot.to_matrix().to_4x4())
        L.two_bone_ik(arm, "upperarm_r", "lowerarm_r", "hand_r", target.translation,
                      pole_r0 + L.catmull(POLE_R_ADD, f))
        # orient the hand; give part of the forearm roll to the twist bones so the wrist doesn't candy-wrap
        hm_now = pb["hand_r"].matrix.to_3x3()
        q = (target.to_3x3() @ hm_now.inverted()).to_quaternion()
        L.rotate_bone_about_head(pb["hand_r"], q)
        ax = pb["lowerarm_r"].matrix.to_3x3().col[0].normalized()
        if q.w < 0: q.negate()
        roll = 2.0 * math.atan2(Vector(q[1:]).dot(ax), q.w)
        for n, share in (("lowerarm_twist_01_r", 0.6), ("lowerarm_twist_02_r", 0.3)):
            L.rotate_bone_about_head(pb[n], Quaternion(ax, roll * share))
        dg.update()
        L.pose_fingers(arm, axes_r, L.scalar(GRIP_R, f), L.scalar(FINGER_BASE_R, f), base)
        dg.update()

        # the gun stays with the shoulder and the left hand, not with hand_r
        pb["weapon_r"].matrix = Dw @ weapon0; dg.update()
        # ik bones: ik_hand_gun follows the gun; ik_hand_r / ik_hand_l / feet follow the real bones
        pb["ik_hand_gun"].matrix = Dw @ ikgun0; dg.update()
        for ik, src in L.IK_FOLLOW:
            if ik == "ik_hand_gun": continue
            pb[ik].matrix = pb[src].matrix @ rest[src].inverted() @ rest[ik]; dg.update()
        samples.append(L.snapshot(arm))
        bolt_keys.append(B)
    act = L.write_action(arm, ACTION, samples)
    scn = bpy.context.scene; scn.render.fps = FPS; scn.frame_start, scn.frame_end = 0, END
    return arm, rig, act, bolt_keys


def preview_bolt(rig, bolt_keys):
    """Key a proxy bolt handle and the rifle's Slide_Bone so the cycle reads in the viewport (not exported)."""
    name = "BoltHandle_Proxy"
    old = bpy.data.objects.get(name)
    if old:
        me = old.data; bpy.data.objects.remove(old)
        if me and me.users == 0: bpy.data.meshes.remove(me)
    import bmesh
    bm = bmesh.new()
    a, k = BOLT_AXIS, BOLT_AXIS + KNOB
    stem_dir = (k - a)
    stem = bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.45, radius2=0.45, depth=stem_dir.length)
    rot = Vector((0, 0, 1)).rotation_difference(stem_dir.normalized()).to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=Matrix.Translation((a + k) * 0.5) @ rot, verts=stem["verts"])
    ball = bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=1.1)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(k), verts=ball["verts"])
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    rig.users_collection[0].objects.link(ob)
    ob.parent = rig; ob.matrix_parent_inverse = Matrix()
    ob.rotation_mode = "QUATERNION"
    ob.animation_data_create()
    ob.animation_data.action = bpy.data.actions.new(name + "_Preview")
    for f, B in enumerate(bolt_keys):
        loc, q, _ = B.decompose()
        ob.location = loc; ob.rotation_quaternion = q
        ob.keyframe_insert("location", frame=f); ob.keyframe_insert("rotation_quaternion", frame=f)
    # bolt body: Slide_Bone slides back with the pull
    sb = rig.pose.bones.get("Slide_Bone")
    if sb:
        rig.animation_data_create()
        rig.animation_data.action = bpy.data.actions.new(RIFLE_RIG + "_BoltPreview")
        rest_m = rig.data.bones["Slide_Bone"].matrix_local
        for f, B in enumerate(bolt_keys):
            sb.matrix = Matrix.Translation((B.translation.x, 0, 0)) @ rest_m
            bpy.context.view_layer.update()
            sb.keyframe_insert("location", frame=f)
    return ob


arm, rig, act, bolt_keys = build()
preview_bolt(rig, bolt_keys)
act_ub, _, worst = L.build_upperbody(arm, act, L.load_pose(BASE_POSE), ACTION_UB, PREVIEW_UB, keep_loc=True)
if EXPORT:
    L.export_fbx(arm, act, OUT_FBX)
    L.export_fbx(arm, act_ub, OUT_FBX_UB)
arm.animation_data.action = act
bpy.context.scene.frame_set(0)
print("built", act.name, act_ub.name, tuple(act.frame_range), "max extrapolation %.1f deg" % worst,
      "exported" if EXPORT else "")
