"""Procedural grenade-throw animation for SKM_Manny (run inside Blender with SKM_Manny.blend open).

    exec(open(r"E:/source/repos/.unreal/ThirdPersonShooter5_8/SourceArt/Mannequin/grenade_throw_anim.py").read())

Starts from the first frame of MM_Rifle_Idle_Hipfire (poses/MM_Rifle_Idle_Hipfire_f1.json, the
sequence AM_MM_Rifle_Idle_Hipfire plays), then:
  1. both hands reach down to the left hip (grab the grenade)
  2. hands sweep up across the body toward the upper right
  3. the left hand pulls away from the right as they cross the chest (pulling the pin)
  4. the right hand winds up behind the shoulder, throws forward and follows through,
     then the pose recovers to the hip-fire start so it can blend back into the rifle idle.

Only the upper body moves (spine/neck/head/clavicles/arms); pelvis and legs keep the start
pose. Hands are driven by armature-space position keys solved with an analytic two-bone IK
(elbow direction from a pole hint), because this rig's bone tails don't point down the limbs.
Armature axes: character faces -Y, left is +X, up is +Z, 1 unit = 1 cm.
"""
import bpy, json, math, os
from mathutils import Matrix, Vector, Quaternion, Euler

ARM_NAME = "root"
ACTION = "MM_Rifle_Grenade_Throw"
FPS = 30
HERE = r"E:\source\repos\.unreal\ThirdPersonShooter5_8\SourceArt\Mannequin"
BASE_POSE = os.path.join(HERE, "poses", "MM_Rifle_Idle_Hipfire_f1.json")
EXPORT = True
OUT_FBX = os.path.join(HERE, "Anims", ACTION + ".fbx")

# ---------------------------------------------------------------- keys (frame -> value)
# Hand targets, armature space (cm). None = the start pose's own hand position.
# Throw beats: 0 start | 12-16 grab at hip | 26 hands together | 31 pin out | 34-41 wind-up onto the
# back leg | 41-42 hold at full lay-back | 43 hips/elbow lead | 45-46 whip + release | 50-56 follow
# through over the front leg | 66-80 recover to the rifle pose.
HAND_L = [
    (0, None),
    (6, (17.0, -42.0, 118.0)),   # lowering in front of the body, left of the right hand
    (12, (27.0, -17.0, 98.0)),   # at the left hip, outside the hip/thigh
    (16, (27.0, -18.0, 97.0)),   # grab
    (21, (19.0, -38.0, 114.0)),
    (26, (13.0, -45.0, 122.0)),  # sweeping up in front of the chest, grenade between the hands
    (31, (26.0, -44.0, 128.0)),  # pulls away: pin out
    (36, (29.0, -50.0, 138.0)),  # glove arm comes up to point at the target
    (41, (30.0, -53.0, 142.0)),
    (44, (34.0, -40.0, 134.0)),  # pulls in and down as the hips fire...
    (47, (34.0, -30.0, 124.0)),  # ...tucked to the left side at release
    (52, (31.0, -36.0, 118.0)),
    (58, (28.0, -38.0, 116.0)),
    (68, (15.0, -52.0, 134.0)),  # recovering in front of the body
    (80, None),                  # back to the rifle start pose
]
HAND_R = [
    (0, None),
    (6, (-9.0, -44.0, 120.0)),   # lowering in front of the belly
    (12, (9.0, -32.0, 106.0)),   # in front of the left hip, next to the left hand
    (16, (9.0, -33.0, 105.0)),
    (21, (-1.0, -38.0, 118.0)),
    (26, (-7.0, -40.0, 129.0)),  # crossing in front of the chest with the grenade
    (31, (-24.0, -26.0, 146.0)), # keeps travelling up/right
    (35, (-36.0, -4.0, 154.0)),  # taking the ball back
    (39, (-45.0, 18.0, 162.0)),
    (41, (-46.0, 24.0, 165.0)),  # full lay-back: hand behind the head, elbow out at shoulder height
    (43, (-42.0, 16.0, 169.0)),  # elbow starts forward first, hand still trailing behind
    (45, (-26.0, -18.0, 172.0)), # forearm whips over the top
    (46, (-12.0, -44.0, 163.0)), # release, arm extended out in front and high
    (48, (2.0, -54.0, 140.0)),
    (51, (13.0, -50.0, 112.0)),  # follow-through down across the body toward the front leg
    (56, (15.0, -46.0, 106.0)),
    (68, (-13.0, -44.0, 126.0)), # recovering
    (80, None),
]
# Elbow hints, as offsets from the shoulder (upperarm head), armature axes.
POLE_L = [(0, (35.0, 15.0, -30.0)), (12, (35.0, 5.0, -25.0)), (41, (32.0, 8.0, -30.0)),
          (44, (26.0, 24.0, -28.0)), (48, (20.0, 34.0, -28.0)),   # glove arm tucks: elbow back past the ribs
          (56, (20.0, 34.0, -28.0)), (64, (27.0, 22.0, -30.0)), (80, (35.0, 15.0, -30.0))]
POLE_R = [(0, (-35.0, 15.0, -30.0)), (6, (-20.0, -35.0, -15.0)), (12, (-8.0, -45.0, -15.0)),
          (26, (-15.0, -40.0, -15.0)), (35, (-40.0, 0.0, -10.0)), (41, (-40.0, 4.0, -4.0)),
          (43, (-32.0, -18.0, 6.0)), (45, (-30.0, -20.0, 12.0)), (46, (-26.0, -24.0, 8.0)),
          (51, (-12.0, -45.0, -15.0)), (56, (-14.0, -42.0, -18.0)), (68, (-20.0, -35.0, -20.0)),
          (80, (-35.0, 15.0, -30.0))]
# Finger grip, 0 = open/flat, 1 = closed around a grenade. FINGER_BASE = weight of the rifle-grip
# fingers from the start pose (1 at the start and end, 0 while handling the grenade).
GRIP_R = [(0, 0.3), (8, 0.05), (13, 0.35), (17, 0.72), (45, 0.72), (46, 0.5), (48, 0.0), (56, 0.25), (80, 0.3)]
GRIP_L = [(0, 0.3), (8, 0.05), (13, 0.35), (17, 0.8), (26, 0.8), (29, 0.95), (33, 0.95),
          (37, 0.15), (41, 0.2), (46, 0.55), (52, 0.4), (80, 0.3)]
FINGER_BASE = [(0, 1.0), (7, 0.0), (66, 0.0), (78, 1.0), (80, 1.0)]
FINGER_CURL = {"01": 55.0, "02": 70.0, "03": 50.0}   # degrees per joint at grip 1
THUMB_CURL = {"01": 30.0, "02": 40.0, "03": 45.0}
# Hips. Rotation in degrees (x = tip forward, y = tilt left, z = turn left); location in cm
# (+y = back onto the right/back foot, -y = forward onto the left/front foot). The feet stay planted
# (leg IK). The hips lead the throw: they turn back early and fire forward before the shoulders.
PELVIS_ROT = [(0, (0, 0, 0)), (14, (4, 2, 8)), (26, (1, 0, 2)), (34, (0, -1, -6)), (40, (-2, -3, -17)),
              (42, (-2, -3, -18)), (44, (2, 1, 4)), (47, (6, 3, 20)), (52, (10, 3, 26)),
              (60, (7, 2, 20)), (80, (0, 0, 0))]
PELVIS_LOC = [(0, (0, 0, 0)), (14, (1, -2, -4)), (26, (0, 0, -1)), (34, (-1, 2, -1)), (41, (-2, 7, -3)),
              (43, (-1, 3, -3)), (47, (2, -6, -3)), (52, (3, -9, -6)), (60, (2, -6, -4)), (80, (0, 0, 0))]
# Upper body above the hips, degrees, armature-rest axes: x = pitch forward(+), y = side-bend left(+),
# z = turn left(+). Spread over spine_01..05, each segment lagging the one below by SPINE_LAG frames
# so the torso uncoils hips -> chest instead of turning as one block.
SPINE = [
    (0, (0, 0, 0)),
    (12, (16, 5, 22)),    # bend down and turn toward the left hip (brings the right shoulder forward)
    (16, (16, 5, 22)),
    (26, (5, 0, 8)),
    (31, (0, -4, -10)),
    (35, (-4, -6, -22)),
    (41, (-10, -10, -30)),  # coiled: shoulders turned further than the hips, leaning back, glove side up
    (42, (-10, -10, -30)),
    (44, (-4, -4, -14)),    # shoulders still behind the hips (hip-shoulder separation)
    (46, (10, 10, 14)),     # release: trunk tilts to the glove side and comes forward
    (49, (20, 9, 20)),
    (53, (26, 7, 20)),      # bent over the front leg in the follow-through
    (60, (18, 4, 14)),
    (80, (0, 0, 0)),
]
SPINE_LAG = 0.8
HEAD_COUNTER = (0.5, 0.6, 0.85)   # share of the hip+spine pitch/tilt/turn the neck+head undo (eyes on target)
# Right shoulder blade: +z protracts (shoulder forward), -z retracts, -y lifts.
CLAV_R = [(0, (0, 0, 0)), (6, (0, 0, 12)), (12, (0, 0, 22)), (16, (0, 0, 22)), (26, (0, 0, 16)),
          (31, (0, -6, 4)), (35, (0, -10, -6)), (41, (0, -16, -12)), (43, (0, -12, -6)),
          (46, (0, 2, 12)), (51, (0, 0, 24)), (56, (0, 0, 20)), (68, (0, 0, 12)), (80, (0, 0, 0))]
# Throwing wrist: laid back (extended) through the cock, snapped through at release.
WRIST_R = [(0, (0, 0, 0)), (35, (-15, 0, 0)), (41, (-35, 0, 0)), (44, (-25, 0, 0)), (46, (25, 0, 0)),
           (50, (18, 0, 0)), (60, (8, 0, 0)), (80, (0, 0, 0))]

SPINE_BONES = ["spine_01", "spine_02", "spine_03", "spine_04", "spine_05"]
IK_FOLLOW = [("ik_hand_gun", "hand_r"), ("ik_hand_r", "hand_r"), ("ik_hand_l", "hand_l"),
             ("ik_foot_l", "foot_l"), ("ik_foot_r", "foot_r")]

# ---------------------------------------------------------------- helpers
def catmull(keys, f, base=None):
    """Smooth curve through keyed values (tuples/Vectors); None entries are replaced by base."""
    pts = [(k, Vector(base if v is None else v)) for k, v in keys]
    if f <= pts[0][0]: return pts[0][1].copy()
    if f >= pts[-1][0]: return pts[-1][1].copy()
    for i in range(len(pts) - 1):
        f0, p1 = pts[i]; f1, p2 = pts[i + 1]
        if f0 <= f <= f1:
            p0 = pts[i - 1][1] if i > 0 else p1
            p3 = pts[i + 2][1] if i + 2 < len(pts) else p2
            # scale neighbour tangents by segment lengths so uneven key spacing stays smooth
            fp = pts[i - 1][0] if i > 0 else f0 - (f1 - f0)
            fn = pts[i + 2][0] if i + 2 < len(pts) else f1 + (f1 - f0)
            m1 = (p2 - p0) * ((f1 - f0) / max(f1 - fp, 1e-6))
            m2 = (p3 - p1) * ((f1 - f0) / max(fn - f0, 1e-6))
            t = (f - f0) / (f1 - f0); t2, t3 = t * t, t * t * t
            return ((2*t3 - 3*t2 + 1) * p1 + (t3 - 2*t2 + t) * m1 + (-2*t3 + 3*t2) * p2 + (t3 - t2) * m2)

def euler_q(v):
    return Euler((math.radians(v[0]), math.radians(v[1]), math.radians(v[2])), "XYZ").to_quaternion()

def rotate_bone_about_head(pb, q_world):
    """Rotate a posed bone (and so its children) by q_world about its own head, armature space."""
    m = pb.matrix.copy()
    h = m.translation.copy()
    pb.matrix = Matrix.Translation(h) @ q_world.to_matrix().to_4x4() @ Matrix.Translation(-h) @ m

def add_rest_delta(arm, pb, q):
    """Apply a rest-axis rotation delta on top of the bone's current local pose."""
    r = arm.data.bones[pb.name].matrix_local.to_3x3()
    ql = (r.inverted() @ q.to_matrix() @ r).to_quaternion()
    pb.rotation_quaternion = ql @ pb.rotation_quaternion

FINGERS = ["index", "middle", "ring", "pinky"]

def finger_axes(arm, side):
    """Curl axis (rest armature space) per finger joint; positive rotation bends toward the palm.

    Palm-ward is taken from the start pose, whose fingers are already curled around the rifle
    grip: the knuckle-to-tip offset, minus its component along the metacarpal, points palm-ward.
    Call with the start pose applied.
    """
    bones, pb = arm.data.bones, arm.pose.bones
    to_rest = bones[f"hand_{side}"].matrix_local.to_3x3() @ pb[f"hand_{side}"].matrix.to_3x3().inverted()
    acc = Vector()
    for fn in FINGERS:
        m, k, t = (pb[f"{fn}_{s}_{side}"].head for s in ("metacarpal", "01", "03"))
        meta = (k - m).normalized(); v = t - k
        acc += v - meta * v.dot(meta)
    palm = (to_rest @ acc).normalized()
    # the thumb folds across the palm toward the finger knuckles, not straight down the palm normal
    across = (bones[f"middle_01_{side}"].head_local - bones[f"thumb_01_{side}"].head_local).normalized()
    thumb_dir = (palm + across).normalized()
    axes = {}
    for fn in FINGERS + ["thumb"]:
        for j in ("01", "02", "03"):
            b = bones[f"{fn}_{j}_{side}"]
            d = ((b.children[0].head_local - b.head_local) if b.children else (b.head_local - b.parent.head_local)).normalized()
            axes[b.name] = d.cross(thumb_dir if fn == "thumb" else palm).normalized()
    return axes

def pose_fingers(arm, axes, grip, base_weight, base):
    for name, a in axes.items():
        j = name.split("_")[1]
        ang = (THUMB_CURL if name.startswith("thumb") else FINGER_CURL)[j] * grip
        r = arm.data.bones[name].matrix_local.to_3x3()
        q_curl = (r.inverted() @ Quaternion(a, math.radians(ang)).to_matrix() @ r).to_quaternion()
        q_base = Quaternion(base[name]["rot"])
        if q_curl.dot(q_base) < 0: q_curl.negate()
        arm.pose.bones[name].rotation_quaternion = q_curl.slerp(q_base, min(max(base_weight, 0.0), 1.0))

def two_bone_ik(arm, upper, lower, hand, target, pole_off):
    dg = bpy.context.view_layer
    pu, pl, ph = arm.pose.bones[upper], arm.pose.bones[lower], arm.pose.bones[hand]
    S = pu.head.copy(); E = pl.head.copy(); W = ph.head.copy()
    L1 = (E - S).length; L2 = (W - E).length
    T = Vector(target)
    d = T - S; dist = min(max(d.length, abs(L1 - L2) + 1e-3), (L1 + L2) * 0.999)
    dirv = d.normalized(); T = S + dirv * dist
    a = (L1 * L1 - L2 * L2 + dist * dist) / (2 * dist)
    h = math.sqrt(max(L1 * L1 - a * a, 0.0))
    p = Vector(pole_off); p = p - dirv * p.dot(dirv)
    p = p.normalized() if p.length > 1e-6 else Vector((0, 0, -1))
    E_goal = S + dirv * a + p * h
    rotate_bone_about_head(pu, (E - S).rotation_difference(E_goal - S)); dg.update()
    E2 = pl.head.copy(); W2 = ph.head.copy()
    rotate_bone_about_head(pl, (W2 - E2).rotation_difference(T - E2)); dg.update()

# ---------------------------------------------------------------- build
def build():
    arm = bpy.data.objects[ARM_NAME]
    base = json.load(open(BASE_POSE))
    dg = bpy.context.view_layer
    arm.animation_data_create(); arm.animation_data.action = None

    def set_base():
        for pb in arm.pose.bones:
            v = base[pb.name]; pb.rotation_mode = "QUATERNION"
            pb.location = v["loc"]; pb.rotation_quaternion = v["rot"]; pb.scale = v["scale"]
        dg.update()

    set_base()
    pb = arm.pose.bones
    base_l = pb["hand_l"].head.copy(); base_r = pb["hand_r"].head.copy()
    feet = {s: (pb[f"foot_{s}"].matrix.copy(), pb[f"calf_{s}"].head - pb[f"thigh_{s}"].head) for s in ("l", "r")}
    axes = {"l": finger_axes(arm, "l"), "r": finger_axes(arm, "r")}
    scalar = lambda keys, f: catmull([(k, (v, 0.0)) for k, v in keys], f).x
    rest = {b.name: b.matrix_local.copy() for b in arm.data.bones}
    end = HAND_L[-1][0]
    samples = []
    for f in range(0, end + 1):
        set_base()
        # hips: turn/tilt about the pelvis, shift weight; then re-plant both feet with leg IK
        hip_rot = catmull(PELVIS_ROT, f)
        m = pb["pelvis"].matrix.copy(); h = m.translation.copy()
        pb["pelvis"].matrix = (Matrix.Translation(catmull(PELVIS_LOC, f)) @ Matrix.Translation(h)
                               @ euler_q(hip_rot).to_matrix().to_4x4() @ Matrix.Translation(-h) @ m)
        dg.update()
        for s in ("l", "r"):
            foot_m, knee_off = feet[s]
            two_bone_ik(arm, f"thigh_{s}", f"calf_{s}", f"foot_{s}", foot_m.translation, knee_off)
            pb[f"foot_{s}"].matrix = foot_m; dg.update()
        # torso uncoils bottom-up: each spine segment samples the curve a little later than the one below
        for k, n in enumerate(SPINE_BONES):
            add_rest_delta(arm, pb[n], euler_q(catmull(SPINE, f - SPINE_LAG * k) / len(SPINE_BONES)))
        total = hip_rot + catmull(SPINE, f - SPINE_LAG * (len(SPINE_BONES) - 1))
        counter = Vector((-total.x * HEAD_COUNTER[0], -total.y * HEAD_COUNTER[1], -total.z * HEAD_COUNTER[2])) / 2.0
        for n in ("neck_01", "head"): add_rest_delta(arm, pb[n], euler_q(counter))
        add_rest_delta(arm, arm.pose.bones["clavicle_r"], euler_q(catmull(CLAV_R, f)))
        dg.update()
        two_bone_ik(arm, "upperarm_l", "lowerarm_l", "hand_l", catmull(HAND_L, f, base_l), catmull(POLE_L, f))
        two_bone_ik(arm, "upperarm_r", "lowerarm_r", "hand_r", catmull(HAND_R, f, base_r), catmull(POLE_R, f))
        add_rest_delta(arm, arm.pose.bones["hand_r"], euler_q(catmull(WRIST_R, f)))
        wb = scalar(FINGER_BASE, f)
        pose_fingers(arm, axes["l"], scalar(GRIP_L, f), wb, base)
        pose_fingers(arm, axes["r"], scalar(GRIP_R, f), wb, base)
        dg.update()
        for ik, src in IK_FOLLOW:
            arm.pose.bones[ik].matrix = arm.pose.bones[src].matrix @ rest[src].inverted() @ rest[ik]
            dg.update()
        samples.append({pb.name: (pb.location.copy(), pb.rotation_quaternion.copy()) for pb in arm.pose.bones})

    old = bpy.data.actions.get(ACTION)
    if old: bpy.data.actions.remove(old)
    act = bpy.data.actions.new(ACTION); act.use_fake_user = True
    arm.animation_data.action = act
    for pb in arm.pose.bones:
        prev = None; rots = []
        for s in samples:
            q = s[pb.name][1].copy()
            if prev is not None and prev.dot(q) < 0: q.negate()
            prev = q; rots.append(q)
        for prop, n, getter in (("rotation_quaternion", 4, lambda i, k: rots[i][k]),
                                ("location", 3, lambda i, k: samples[i][pb.name][0][k])):
            for k in range(n):
                fc = act.fcurve_ensure_for_datablock(arm, f'pose.bones["{pb.name}"].{prop}', index=k, group_name=pb.name)
                fc.keyframe_points.clear(); fc.keyframe_points.add(len(samples))
                co = []
                for i in range(len(samples)): co += [i, getter(i, k)]
                fc.keyframe_points.foreach_set("co", co)
                for kp in fc.keyframe_points: kp.interpolation = "LINEAR"
                fc.update()
    act.use_frame_range = True; act.frame_start, act.frame_end = 0, end
    scn = bpy.context.scene; scn.render.fps = FPS; scn.frame_start, scn.frame_end = 0, end
    return arm, act

# ---------------------------------------------------------------- UpperBody-slot variant
# ABP_Mannequin_Base plays the UpperBody slot through a Layered Blend per Bone using
# SK_Mannequin's UpperBodyLowerBodySplitMask with mesh-space rotation blending: each bone's
# component-space rotation becomes slerp(locomotion, montage, weight). These are that mask's weights
# (read from the skeleton editor); bones not listed take their parent's weight.
UPPERBODY_MASK = {"root": 0.0, "pelvis": 0.1, "spine_01": 0.2, "spine_02": 0.3, "spine_03": 0.4,
                  "spine_04": 0.5, "spine_05": 0.6, "neck_01": 0.75, "neck_02": 1.0, "head": 1.0,
                  "clavicle_l": 0.75, "clavicle_r": 0.75, "clavicle_out_l": 1.0, "clavicle_scap_l": 1.0,
                  "clavicle_out_r": 1.0, "clavicle_scap_r": 1.0, "upperarm_l": 1.0, "upperarm_r": 1.0,
                  "ik_hand_root": 1.0, "ik_foot_root": 0.0, "interaction": 0.0, "center_of_mass": 0.0,
                  "thigh_l": 0.0, "thigh_r": 0.0}
# How much of the full-body chest orientation each spine bone carries in the intended in-game pose.
# The pelvis stays with locomotion, so its turn is spread up the spine instead (hips folded into spine).
SPINE_SHARE = {"spine_01": 0.5, "spine_02": 0.65, "spine_03": 0.8, "spine_04": 0.9, "spine_05": 1.0}
ACTION_UB = ACTION + "_UpperBody"
PREVIEW_UB = ACTION + "_UpperBody_InGame"   # what the mask produces over the start pose (for checks)
OUT_FBX_UB = os.path.join(HERE, "Anims", ACTION_UB + ".fbx")

def mask_weight(arm, name):
    b = arm.data.bones[name]
    while b is not None:
        if b.name in UPPERBODY_MASK: return UPPERBODY_MASK[b.name]
        b = b.parent
    return 0.0

def _qpow(q, t):
    """q^t for a unit quaternion (rotate the same axis t times as far)."""
    q = q.normalized()
    if q.w < 0: q = -q
    ang = 2.0 * math.acos(min(1.0, q.w))
    if ang < 1e-8: return Quaternion()
    return Quaternion(q.axis, ang * t)

def build_upperbody(arm, src_action, base):
    """Make the montage action that, after the UpperBody mask blends it over the start pose,
    gives the full-body throw's upper body with the hips left to locomotion. Returns
    (montage_action, in_game_preview_action, max_extrapolated_angle_deg)."""
    bones = list(arm.data.bones)               # parents come before children
    rest_q = {b.name: b.matrix_local.to_quaternion() for b in bones}
    w = {b.name: mask_weight(arm, b.name) for b in bones}
    scn = bpy.context.scene; dg = bpy.context.view_layer
    arm.animation_data.action = None
    for pb in arm.pose.bones:
        v = base[pb.name]; pb.rotation_mode = "QUATERNION"
        pb.location = v["loc"]; pb.rotation_quaternion = v["rot"]; pb.scale = v["scale"]
    dg.update()
    q_base = {pb.name: pb.matrix.to_quaternion() for pb in arm.pose.bones}
    arm.animation_data.action = src_action
    f0, f1 = int(src_action.frame_range[0]), int(src_action.frame_range[1])
    out_m, out_u, worst = [], [], 0.0
    for f in range(f0, f1 + 1):
        scn.frame_set(f); dg.update()
        q_t = {pb.name: pb.matrix.to_quaternion() for pb in arm.pose.bones}
        q_u, q_m = {}, {}
        for b in bones:
            n = b.name; qb = q_base[n]; wt = w[n]
            if n == "pelvis" or wt <= 0.0:
                q_u[n] = qb.copy()
            elif n in SPINE_SHARE:
                d = qb.rotation_difference(q_t[n]); q_u[n] = qb @ _qpow(d, SPINE_SHARE[n])
            else:
                q_u[n] = q_t[n].copy()
            if n == "pelvis" or wt <= 0.0:
                q_m[n] = qb.copy()
            elif wt >= 1.0:
                q_m[n] = q_u[n].copy()
            else:
                d = qb.rotation_difference(q_u[n])
                e = _qpow(d, 1.0 / wt)
                worst = max(worst, math.degrees(2.0 * math.acos(min(1.0, abs(e.normalized().w)))))
                q_m[n] = qb @ e
        def to_local(q_cs):
            loc = {}
            for b in bones:
                if b.parent is None: lq = rest_q[b.name].inverted() @ q_cs[b.name]
                else: lq = (q_cs[b.parent.name] @ rest_q[b.parent.name].inverted() @ rest_q[b.name]).inverted() @ q_cs[b.name]
                loc[b.name] = lq.normalized()
            return loc
        out_m.append(to_local(q_m)); out_u.append(to_local(q_u))

    def write(name, frames):
        old = bpy.data.actions.get(name)
        if old: bpy.data.actions.remove(old)
        act = bpy.data.actions.new(name); act.use_fake_user = True
        arm.animation_data.action = act
        for pb in arm.pose.bones:
            prev = None; rots = []
            for fr in frames:
                q = fr[pb.name].copy()
                if prev is not None and prev.dot(q) < 0: q.negate()
                prev = q; rots.append(q)
            locv = base[pb.name]["loc"]
            for prop, cnt, get in (("rotation_quaternion", 4, lambda i, k: rots[i][k]), ("location", 3, lambda i, k: locv[k])):
                for k in range(cnt):
                    fc = act.fcurve_ensure_for_datablock(arm, f'pose.bones["{pb.name}"].{prop}', index=k, group_name=pb.name)
                    fc.keyframe_points.clear(); fc.keyframe_points.add(len(frames))
                    co = []
                    for i in range(len(frames)): co += [f0 + i, get(i, k)]
                    fc.keyframe_points.foreach_set("co", co)
                    for kp in fc.keyframe_points: kp.interpolation = "LINEAR"
                    fc.update()
        act.use_frame_range = True; act.frame_start, act.frame_end = f0, f1
        return act
    preview = write(PREVIEW_UB, out_u)
    montage = write(ACTION_UB, out_m)
    return montage, preview, worst

def export(arm, act, path=None):
    path = path or OUT_FBX
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for o in bpy.context.view_layer.objects: o.select_set(False)
    arm.hide_viewport = False; arm.hide_set(False)
    arm.select_set(True); bpy.context.view_layer.objects.active = arm
    arm.animation_data.action = act
    bpy.ops.export_scene.fbx(
        filepath=path, use_selection=True, object_types={"ARMATURE"}, apply_unit_scale=True,
        global_scale=1.0, add_leaf_bones=False, armature_nodetype="NULL", bake_anim=True,
        bake_anim_use_all_bones=True, bake_anim_use_nla_strips=False, bake_anim_use_all_actions=False,
        bake_anim_force_startend_keying=True, bake_anim_step=1.0, bake_anim_simplify_factor=0.0)

RAY_DIRS = [Vector(d).normalized() for d in ((0.13, -1, 0.07), (1, 0.21, -0.05), (-1, 0.09, 0.17),
                                                 (0.07, 1, 0.11), (0.05, -0.12, 1))]

def _crossings(tree, origin, direction, max_hits=12):
    hits, p = 0, origin.copy()
    for _ in range(max_hits):
        loc, _, _, _ = tree.ray_cast(p, direction, 400.0)
        if loc is None: break
        hits += 1; p = loc + direction * 0.01
    return hits

def check_clipping(arm, mesh_obj, frames, shoulder_skip=14.0, tol=0.3):
    """Per frame, how deep arm vertices sit inside the torso/legs (cm).

    A vertex belongs to the bone with its largest skin weight. Arm vertices within
    `shoulder_skip` cm of their own shoulder joint are ignored (that's where arm and torso
    legitimately meet). Returns {frame: (max_depth_left, max_depth_right, verts_over_tol)}.
    """
    from mathutils.bvhtree import BVHTree
    def subtree(root):
        out, st = set(), [arm.data.bones[root]]
        while st:
            b = st.pop(); out.add(b.name); st.extend(b.children)
        return out
    arm_l, arm_r = subtree("upperarm_l"), subtree("upperarm_r")
    shoulder = {"clavicle_l", "clavicle_r", "clavicle_out_l", "clavicle_out_r", "clavicle_scap_l", "clavicle_scap_r"}
    gname = {g.index: g.name for g in mesh_obj.vertex_groups}
    owner = []
    for v in mesh_obj.data.vertices:
        best = max(v.groups, key=lambda g: g.weight, default=None)
        owner.append(gname.get(best.group) if best else None)
    side = ["L" if o in arm_l else "R" if o in arm_r else None for o in owner]
    body = [s is None and o is not None and o not in shoulder for s, o in zip(side, owner)]
    polys = [p.vertices[:] for p in mesh_obj.data.polygons if all(body[i] for i in p.vertices)]
    arm_polys = {s: [p.vertices[:] for p in mesh_obj.data.polygons if all(side[i] == s for i in p.vertices)]
                 for s in ("L", "R")}
    scn = bpy.context.scene; out = {}
    for f in frames:
        scn.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
        ev = mesh_obj.evaluated_get(dg); me = ev.to_mesh()
        mw = mesh_obj.matrix_world
        co = [mw @ v.co for v in me.vertices]
        tree = BVHTree.FromPolygons(co, polys)
        sh = {"L": arm.pose.bones["upperarm_l"].head, "R": arm.pose.bones["upperarm_r"].head}
        worst = {"L": 0.0, "R": 0.0}; n = 0
        for i, s in enumerate(side):
            if s is None or (co[i] - sh[s]).length < shoulder_skip: continue
            loc, nrm, _, dist = tree.find_nearest(co[i])
            if loc is None or dist < tol or dist > 25.0: continue
            if (co[i] - loc).dot(nrm) >= 0: continue
            # confirm with ray parity (majority of directions): robust to the open shoulder holes
            if sum(_crossings(tree, co[i], d) % 2 for d in RAY_DIRS) >= 3:
                worst[s] = max(worst[s], dist); n += 1
        # arm against arm (hands meet at the hip and cross at the chest): left verts in the right arm
        other = BVHTree.FromPolygons(co, arm_polys["R"])
        for i, s in enumerate(side):
            if s != "L" or (co[i] - sh["L"]).length < shoulder_skip: continue
            loc, nrm, _, dist = other.find_nearest(co[i])
            if loc is None or dist < tol or dist > 15.0 or (co[i] - loc).dot(nrm) >= 0: continue
            if (loc - sh["R"]).length < shoulder_skip: continue
            if sum(_crossings(other, co[i], d) % 2 for d in RAY_DIRS) >= 3:
                worst["L"] = max(worst["L"], dist); n += 1
        ev.to_mesh_clear()
        out[f] = (round(worst["L"], 2), round(worst["R"], 2), n)
    return out

arm, act = build()
act_ub, preview_ub, ub_worst = build_upperbody(arm, act, json.load(open(BASE_POSE)))
if EXPORT:
    export(arm, act)
    export(arm, act_ub, OUT_FBX_UB)
arm.animation_data.action = act
print("built", act.name, act_ub.name, tuple(act.frame_range), "max mask over-rotation %.0f deg" % ub_worst,
      "exported" if EXPORT else "")
