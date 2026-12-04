"""Procedural jetpack animation set for SKM_Manny (run inside Blender with SKM_Manny.blend open).

    exec(open(r"E:/source/repos/.unreal/ThirdPersonShooter5_8/SourceArt/Mannequin/jetpack_anims.py").read())

Every pose is written as per-bone rotation deltas in DEGREES, expressed in armature
axes at rest (FK: a bone's delta is applied in its parent's posed frame):
    +X  : spine/neck/head bend forward; arms & legs swing BACK; calf = knee bend; foot = point toes
    +Y  : lean/tilt toward the character's LEFT; a hanging left arm moves IN, a hanging leg moves RIGHT
    +Z  : turn left
Character faces -Y, left is +X, up is +Z, 1 unit = 1 cm. `_l` entries are mirrored onto
`_r` (x, -y, -z) unless the `_r` entry is given explicitly.

Re-running rebuilds every MM_Jetpack_* action, bakes the IK bones to follow the FK
hands/feet, and (with EXPORT = True) writes one FBX per action into ./Anims.
"""
import bpy, math, os
from mathutils import Euler, Quaternion, Matrix, Vector

ARM_NAME = "root"
FPS = 30
EXPORT = True
OUT_DIR = os.path.join(os.path.dirname(bpy.data.filepath) or r"E:\source\repos\.unreal\ThirdPersonShooter5_8\SourceArt\Mannequin", "Anims")
TAU = 2 * math.pi

# ----------------------------------------------------------------------------- pose math
def mirror_name(n):
    if n.endswith("_l"): return n[:-2] + "_r"
    if n.endswith("_r"): return n[:-2] + "_l"
    return n

class Pose:
    """bone -> Quaternion (armature-rest-frame delta), plus pelvis translation (cm)."""
    def __init__(self, rots=None, loc=None):
        self.rots = rots or {}
        self.loc = Vector(loc or (0, 0, 0))

    @staticmethod
    def of(spec, sym=True):
        spec = dict(spec)
        if sym:
            for k, v in list(spec.items()):
                if k.endswith("_l") and mirror_name(k) not in spec:
                    spec[mirror_name(k)] = (v[0], -v[1], -v[2])
        rots = {}
        for k, v in spec.items():
            if k == "loc": continue
            rots[k] = Euler((math.radians(v[0]), math.radians(v[1]), math.radians(v[2])), "XYZ").to_quaternion()
        return Pose(rots, spec.get("loc"))

    def then(self, other):
        """Apply `other` on top of self (other's rotation applied after, per bone)."""
        out = dict(self.rots)
        for k, q in other.rots.items():
            out[k] = q @ out.get(k, Quaternion())
        return Pose(out, self.loc + other.loc)

    def mirrored(self):
        out = {}
        for k, q in self.rots.items():
            out[mirror_name(k)] = Quaternion((q.w, q.x, -q.y, -q.z))
        return Pose(out, Vector((-self.loc.x, self.loc.y, self.loc.z)))

    def blend(self, other, s):
        out = {}
        for k in set(self.rots) | set(other.rots):
            a = self.rots.get(k, Quaternion()); b = other.rots.get(k, Quaternion())
            if a.dot(b) < 0: b = -b
            d = a.rotation_difference(b)  # a @ d == b; scaling d's angle allows overshoot (s > 1)
            out[k] = a @ Quaternion(d.axis, d.angle * s) if d.angle > 1e-6 else a.copy()
        return Pose(out, self.loc.lerp(other.loc, s))

def P(spec, sym=True): return Pose.of(spec, sym)
def smooth(s): s = min(max(s, 0.0), 1.0); return s * s * (3 - 2 * s)
def ease_back(s, k=1.4):
    """0..1 with a small overshoot past 1 before settling."""
    s = min(max(s, 0.0), 1.0); s -= 1
    return 1 + (k + 1) * s ** 3 + k * s ** 2

def keyed(keys, f):
    """keys: [(frame, Pose)], smoothstep-blended between neighbours."""
    if f <= keys[0][0]: return keys[0][1]
    for (f0, p0), (f1, p1) in zip(keys, keys[1:]):
        if f <= f1: return p0.blend(p1, smooth((f - f0) / (f1 - f0)))
    return keys[-1][1]

# ----------------------------------------------------------------------------- poses
STAND = P({
    "upperarm_l": (0, 18, 0), "lowerarm_l": (-5, 0, 0),
})

HOVER = P({
    "pelvis": (4, 0, 0),
    "spine_01": (2, 0, 0), "spine_02": (2, 0, 0), "spine_03": (1, 0, 0),
    "neck_01": (-4, 0, 0), "head": (-4, 0, 0),
    "clavicle_l": (0, 0, 0),
    "upperarm_l": (-6, 8, 0), "lowerarm_l": (-12, 0, 0), "hand_l": (0, 0, 8),
    "thigh_l": (-24, -2, 0), "calf_l": (40, 0, 0), "foot_l": (30, 0, 0),
    "thigh_r": (-12, 2, 0), "calf_r": (26, 0, 0), "foot_r": (26, 0, 0),
}, sym=True)

def hover_motion(t, amp=1.0):
    s, c = math.sin(TAU * t), math.cos(TAU * t)
    lag = math.sin(TAU * t - 0.8)
    return P({
        "loc": (0, 0, 1.5 * s * amp),
        "pelvis": (0.8 * c * amp, 1.0 * math.sin(TAU * t + 1.3) * amp, 1.5 * math.sin(TAU * t + 0.4) * amp),
        "spine_03": (-0.8 * s * amp, 0, 0),
        "head": (0.8 * s * amp, -0.8 * math.sin(TAU * t + 1.3) * amp, 0),
        "upperarm_l": (1.5 * lag * amp, -2.0 * lag * amp, 0),
        "lowerarm_l": (-2.0 * lag * amp, 0, 0),
        "thigh_l": (-2.0 * lag * amp, 0, 0), "calf_l": (4.0 * lag * amp, 0, 0),
        "thigh_r": (-2.0 * math.sin(TAU * t - 1.2) * amp, 0, 0), "calf_r": (4.0 * math.sin(TAU * t - 1.2) * amp, 0, 0),
        "foot_l": (2.0 * lag * amp, 0, 0), "foot_r": (2.0 * math.sin(TAU * t - 1.2) * amp, 0, 0),
    }, sym=False)

# slow strafe left: tilt the thrust axis left, legs trail right, head stays fairly level
STRAFE_L = P({
    "pelvis": (0, 14, 0),
    "spine_03": (0, -2, 0), "spine_04": (0, -2, 0), "spine_05": (0, -2, 0),
    "neck_01": (0, -3, 0), "head": (0, -3, 0),
    "upperarm_l": (0, 4, 0), "upperarm_r": (-4, 14, 0), "lowerarm_r": (-6, 0, 0),
    "thigh_l": (0, 7, 0), "thigh_r": (0, 9, 0), "calf_l": (4, 0, 0),
}, sym=False)

FWD = P({
    "pelvis": (12, 0, 0),
    "spine_02": (-2, 0, 0), "spine_03": (-2, 0, 0), "spine_04": (-1, 0, 0),
    "neck_01": (-6, 0, 0), "head": (-6, 0, 0),
    "upperarm_l": (12, 0, 0), "lowerarm_l": (8, 0, 0),
    "thigh_l": (10, 0, 0), "calf_l": (10, 0, 0), "foot_l": (6, 0, 0),
})
BWD = P({
    "pelvis": (-12, 0, 0),
    "spine_02": (1, 0, 0), "spine_03": (2, 0, 0),
    "neck_01": (4, 0, 0), "head": (4, 0, 0),
    "upperarm_l": (-6, -10, 0), "lowerarm_l": (8, 0, 0),
    "thigh_l": (-14, 0, 0), "calf_l": (12, 0, 0), "foot_l": (4, 0, 0),
})

FLY = P({
    "pelvis": (82, 0, 0),
    "spine_01": (-3, 0, 0), "spine_02": (-3, 0, 0), "spine_03": (-3, 0, 0), "spine_04": (-2, 0, 0), "spine_05": (-2, 0, 0),
    "neck_01": (-16, 0, 0), "neck_02": (-16, 0, 0), "head": (-18, 0, 0),
    "clavicle_l": (4, 0, 0),
    "upperarm_l": (20, 18, 0), "lowerarm_l": (25, 0, 0), "hand_l": (0, 0, 5),
    "thigh_l": (5, 3, 0), "calf_l": (10, 0, 0), "foot_l": (40, 0, 0),
    "thigh_r": (3, -3, 0), "calf_r": (16, 0, 0), "foot_r": (38, 0, 0),
})

def fly_motion(t, amp=1.0):
    s = math.sin(TAU * t)
    return P({
        "pelvis": (0.8 * math.sin(TAU * t + 0.5) * amp, 1.5 * s * amp, 0),
        "head": (0, -1.0 * s * amp, 0),
        "upperarm_l": (2.0 * math.sin(TAU * t + 1.0) * amp, 1.5 * s * amp, 0),
        "upperarm_r": (2.0 * math.sin(TAU * t + 2.2) * amp, -1.5 * s * amp, 0),
        "thigh_l": (1.5 * s * amp, 0, 0), "thigh_r": (-1.5 * s * amp, 0, 0),
        "calf_l": (2.5 * math.sin(TAU * t - 0.7) * amp, 0, 0), "calf_r": (-2.5 * math.sin(TAU * t - 0.7) * amp, 0, 0),
        "foot_l": (2.0 * math.sin(TAU * t - 1.2) * amp, 0, 0), "foot_r": (-2.0 * math.sin(TAU * t - 1.2) * amp, 0, 0),
    }, sym=False)

# banked left turn at speed (full pose, built on FLY)
FLY_LEAN_L = P({
    "pelvis": (82, 32, 0),
    "spine_01": (-3, 0, -2), "spine_02": (-3, 0, -2), "spine_03": (-3, 0, -2), "spine_04": (-2, 0, 0), "spine_05": (-2, 0, 0),
    "neck_01": (-16, 0, 4), "neck_02": (-16, 0, 6), "head": (-18, 4, 10),
    "clavicle_l": (4, 0, 0), "clavicle_r": (4, 0, 0),
    "upperarm_l": (24, 24, 0), "lowerarm_l": (25, 0, 0), "hand_l": (0, 0, 5),
    "upperarm_r": (14, -4, 0), "lowerarm_r": (18, 0, 0), "hand_r": (0, 0, -5),
    "thigh_l": (5, 10, 0), "calf_l": (14, 0, 0), "foot_l": (40, 0, 0),
    "thigh_r": (3, 6, 0), "calf_r": (18, 0, 0), "foot_r": (38, 0, 0),
}, sym=False)

FLY_UP = P({
    "pelvis": (58, 0, 0),
    "spine_01": (-3, 0, 0), "spine_02": (-3, 0, 0), "spine_03": (-3, 0, 0), "spine_04": (-2, 0, 0), "spine_05": (-2, 0, 0),
    "neck_01": (-10, 0, 0), "neck_02": (-10, 0, 0), "head": (-12, 0, 0),
    "clavicle_l": (6, 0, 0),
    "upperarm_l": (28, 14, 0), "lowerarm_l": (22, 0, 0), "hand_l": (0, 0, 5),
    "thigh_l": (-4, 3, 0), "calf_l": (24, 0, 0), "foot_l": (35, 0, 0),
    "thigh_r": (2, -3, 0), "calf_r": (20, 0, 0), "foot_r": (35, 0, 0),
})
FLY_DOWN = P({
    "pelvis": (102, 0, 0),
    "spine_01": (-3, 0, 0), "spine_02": (-3, 0, 0), "spine_03": (-3, 0, 0), "spine_04": (-2, 0, 0), "spine_05": (-2, 0, 0),
    "neck_01": (-22, 0, 0), "neck_02": (-22, 0, 0), "head": (-24, 0, 0),
    "clavicle_l": (6, 0, 0),
    "upperarm_l": (28, 24, 0), "lowerarm_l": (28, 0, 0), "hand_l": (0, 0, 5),
    "thigh_l": (6, 4, 0), "calf_l": (4, 0, 0), "foot_l": (45, 0, 0),
    "thigh_r": (6, -4, 0), "calf_r": (6, 0, 0), "foot_r": (45, 0, 0),
})

# braking flare used in the fly -> hover transition
FLARE = P({
    "pelvis": (-16, 0, 0),
    "spine_02": (3, 0, 0), "spine_03": (3, 0, 0),
    "neck_01": (6, 0, 0), "head": (6, 0, 0),
    "upperarm_l": (-22, -16, 0), "lowerarm_l": (-20, 0, 0), "hand_l": (0, 0, 8),
    "thigh_l": (-30, 0, 0), "calf_l": (40, 0, 0), "foot_l": (20, 0, 0),
    "thigh_r": (-22, 0, 0), "calf_r": (30, 0, 0), "foot_r": (20, 0, 0),
})

def crouch(a, extra=None):
    """Feet-planted crouch: knee angle 2a, pelvis drops to keep feet on the floor."""
    drop = 85.0 * (1 - math.cos(math.radians(a)))
    spec = {
        "loc": (0, 0, -drop),
        "thigh_l": (-a, 0, 0), "calf_l": (2 * a, 0, 0), "foot_l": (-a, 0, 0),
        "spine_01": (8, 0, 0), "spine_02": (6, 0, 0), "spine_03": (4, 0, 0),
        "neck_01": (-8, 0, 0), "head": (-6, 0, 0),
        "upperarm_l": (25, 18, 0), "lowerarm_l": (-20, 0, 0),
    }
    spec.update(extra or {})
    return P(spec)

# ----------------------------------------------------------------------------- animations
def hover_loop(dir_pose=None):
    def f(t):
        p = HOVER if dir_pose is None else HOVER.then(dir_pose)
        return p.then(hover_motion(t))
    return f

def fly_loop(base):
    return lambda t: base.then(fly_motion(t))

def takeoff(frame):
    keys = [
        (0, STAND),
        (8, crouch(30)),
        (13, P({"loc": (0, 0, 3), "foot_l": (22, 0, 0), "spine_01": (-3, 0, 0),
                "upperarm_l": (-35, 14, 0), "lowerarm_l": (-30, 0, 0)})),
        (21, P({"loc": (0, 0, 6), "pelvis": (6, 0, 0),
                "thigh_l": (-32, -2, 0), "calf_l": (52, 0, 0), "foot_l": (25, 0, 0),
                "thigh_r": (-22, 2, 0), "calf_r": (40, 0, 0), "foot_r": (25, 0, 0),
                "upperarm_l": (-12, -12, 0), "lowerarm_l": (-18, 0, 0),
                "neck_01": (-4, 0, 0), "head": (-4, 0, 0)}, sym=True)),
        (32, HOVER.then(P({"loc": (0, 0, 2), "thigh_l": (-4, 0, 0), "calf_l": (6, 0, 0)}))),
        (45, HOVER.then(hover_motion(0.0))),
    ]
    return keyed(keys, frame)

def hover_to_fly(frame, n=36):
    s = frame / n
    a = HOVER.then(hover_motion(0.0)); b = FLY.then(fly_motion(0.0))
    p = a.blend(b, ease_back(smooth(s * 1.05), 0.6))
    tuck = math.sin(math.pi * min(s * 1.25, 1.0))
    return p.then(P({"thigh_l": (-14 * tuck, 0, 0), "calf_l": (22 * tuck, 0, 0),
                     "upperarm_l": (14 * tuck, 0, 0), "head": (-6 * tuck, 0, 0)}))

def fly_to_hover(frame, n=40):
    keys = [
        (0, FLY.then(fly_motion(0.0))),
        (16, FLARE),
        (28, HOVER.then(P({"pelvis": (-3, 0, 0), "calf_l": (6, 0, 0), "loc": (0, 0, -2)}))),
        (n, HOVER.then(hover_motion(0.0))),
    ]
    return keyed(keys, frame)

ANIMS = [
    # name,                          frames, frame -> Pose
    ("MM_Jetpack_TakeOff",           45, takeoff),
    ("MM_Jetpack_Hover_Idle",        60, lambda f: hover_loop()(f / 60)),
    ("MM_Jetpack_Hover_Strafe_L",    60, lambda f: hover_loop(STRAFE_L)(f / 60)),
    ("MM_Jetpack_Hover_Strafe_R",    60, lambda f: HOVER.then(STRAFE_L).mirrored().then(hover_motion(f / 60))),
    ("MM_Jetpack_Hover_Fwd",         60, lambda f: hover_loop(FWD)(f / 60)),
    ("MM_Jetpack_Hover_Bwd",         60, lambda f: hover_loop(BWD)(f / 60)),
    ("MM_Jetpack_Fly",               30, lambda f: fly_loop(FLY)(f / 30)),
    ("MM_Jetpack_Fly_Lean_L",        30, lambda f: fly_loop(FLY_LEAN_L)(f / 30)),
    ("MM_Jetpack_Fly_Lean_R",        30, lambda f: FLY_LEAN_L.mirrored().then(fly_motion(f / 30))),
    ("MM_Jetpack_Fly_Lean_Up",       30, lambda f: fly_loop(FLY_UP)(f / 30)),
    ("MM_Jetpack_Fly_Lean_Down",     30, lambda f: fly_loop(FLY_DOWN)(f / 30)),
    ("MM_Jetpack_Hover_To_Fly",      36, hover_to_fly),
    ("MM_Jetpack_Fly_To_Hover",      40, fly_to_hover),
]

# ----------------------------------------------------------------------------- baking
IK_FOLLOW = [  # ik bone, FK bone it copies (component space), processed parents-first
    ("ik_foot_l", "foot_l"), ("ik_foot_r", "foot_r"),
    ("ik_hand_gun", "hand_r"), ("ik_hand_r", "hand_r"), ("ik_hand_l", "hand_l"),
]

def bake(arm):
    bones = arm.data.bones
    rest = {b.name: b.matrix_local.copy() for b in bones}
    rest3 = {n: m.to_3x3() for n, m in rest.items()}

    keyset = set()
    probe = [fn(0) for _, _, fn in ANIMS] + [fn(n) for _, n, fn in ANIMS]
    for p in probe: keyset |= set(p.rots)
    keyset = [n for n in keyset if n in bones]
    ik_names = [ik for ik, _ in IK_FOLLOW]
    order = {b.name: i for i, b in enumerate(bones)}  # bones are parent-before-child
    all_keyed = sorted(set(keyset) | set(ik_names), key=order.get)

    def local_basis(name, pose):
        q = pose.rots.get(name, Quaternion())
        r = rest3[name]
        ql = (r.inverted() @ q.to_matrix() @ r).to_quaternion()
        loc = (r.inverted() @ pose.loc) if name == "pelvis" else Vector()
        return ql, loc

    def fk(basis):
        M = {}
        for b in bones:
            ql, loc = basis.get(b.name, (Quaternion(), Vector()))
            B = Matrix.Translation(loc) @ ql.to_matrix().to_4x4()
            P_ = (M[b.parent.name] @ rest[b.parent.name].inverted()) if b.parent else Matrix.Identity(4)
            M[b.name] = P_ @ rest[b.name] @ B
        return M

    for name, n, fn in ANIMS:
        old = bpy.data.actions.get(name)
        if old: bpy.data.actions.remove(old)
        act = bpy.data.actions.new(name)
        act.use_fake_user = True
        arm.animation_data_create()
        arm.animation_data.action = act

        samples = {b: [] for b in all_keyed}
        prevq = {}
        for f in range(n + 1):
            pose = fn(f)
            basis = {b: local_basis(b, pose) for b in keyset}
            M = fk(basis)
            for ik, src in IK_FOLLOW:
                tgt = M[src] @ rest[src].inverted() @ rest[ik]
                par = bones[ik].parent.name
                B = (M[par] @ rest[par].inverted() @ rest[ik]).inverted() @ tgt
                loc, q, _ = B.decompose()
                basis[ik] = (q, loc)
                M[ik] = tgt  # children of this IK bone resolve against its new transform
            for b in all_keyed:
                q, loc = basis.get(b, (Quaternion(), Vector()))
                if b in prevq and prevq[b].dot(q) < 0: q = -q
                prevq[b] = q
                samples[b].append((f, q, loc))

        for b in all_keyed:
            grp = b
            paths = [("rotation_quaternion", 4)]
            if b == "pelvis" or b.startswith("ik_"): paths.append(("location", 3))
            for prop, cnt in paths:
                for i in range(cnt):
                    fc = act.fcurve_ensure_for_datablock(arm, f'pose.bones["{b}"].{prop}', index=i, group_name=grp)
                    fc.keyframe_points.clear()
                    fc.keyframe_points.add(len(samples[b]))
                    co = []
                    for f, q, loc in samples[b]:
                        co += [f, (q[i] if prop == "rotation_quaternion" else loc[i])]
                    fc.keyframe_points.foreach_set("co", co)
                    for kp in fc.keyframe_points: kp.interpolation = "LINEAR"
                    fc.update()
        act.use_frame_range = True
        act.frame_start, act.frame_end = 0, n
        is_loop = name not in ("MM_Jetpack_TakeOff", "MM_Jetpack_Hover_To_Fly", "MM_Jetpack_Fly_To_Hover")
        act.use_cyclic = is_loop
    return [a for a, _, _ in ANIMS]

def reset_pose(arm):
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = Quaternion(); pb.location = Vector(); pb.scale = Vector((1, 1, 1))

def export_all(arm):
    os.makedirs(OUT_DIR, exist_ok=True)
    scn = bpy.context.scene
    for o in bpy.context.view_layer.objects: o.select_set(False)
    arm.hide_viewport = False; arm.hide_set(False)  # hidden objects are silently skipped by the exporter
    arm.select_set(True); bpy.context.view_layer.objects.active = arm
    for name, n, _ in ANIMS:
        reset_pose(arm)
        arm.animation_data.action = bpy.data.actions[name]
        scn.frame_start, scn.frame_end = 0, n
        bpy.ops.export_scene.fbx(
            filepath=os.path.join(OUT_DIR, name + ".fbx"), use_selection=True, object_types={"ARMATURE"},
            apply_unit_scale=True, global_scale=1.0, add_leaf_bones=False, armature_nodetype="NULL",
            bake_anim=True, bake_anim_use_all_bones=True, bake_anim_use_nla_strips=False,
            bake_anim_use_all_actions=False, bake_anim_force_startend_keying=True,
            bake_anim_step=1.0, bake_anim_simplify_factor=0.0)

def main():
    arm = bpy.data.objects[ARM_NAME]
    bpy.context.scene.render.fps = FPS
    reset_pose(arm)
    names = bake(arm)
    if EXPORT: export_all(arm)
    arm.animation_data.action = bpy.data.actions["MM_Jetpack_Hover_Idle"]
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = 0, 60
    print("baked:", names, "exported:" if EXPORT else "", OUT_DIR if EXPORT else "")

main()
