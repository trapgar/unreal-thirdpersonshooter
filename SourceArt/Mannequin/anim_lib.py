"""Shared helpers for the procedural SKM_Manny animation scripts (run inside Blender).

Extracted from grenade_throw_anim.py so new scripts don't copy them again. Armature axes:
character faces -Y, left is +X, up is +Z, 1 unit = 1 cm. Load from a script with

    import sys; sys.path.insert(0, HERE); import importlib, anim_lib; importlib.reload(anim_lib)
"""
import bpy, json, math, os
from mathutils import Matrix, Vector, Quaternion, Euler

FINGERS = ["index", "middle", "ring", "pinky"]
FINGER_CURL = {"01": 55.0, "02": 70.0, "03": 50.0}   # degrees per joint at grip 1
THUMB_CURL = {"01": 30.0, "02": 40.0, "03": 45.0}
SPINE_BONES = ["spine_01", "spine_02", "spine_03", "spine_04", "spine_05"]
IK_FOLLOW = [("ik_hand_gun", "hand_r"), ("ik_hand_r", "hand_r"), ("ik_hand_l", "hand_l"),
             ("ik_foot_l", "foot_l"), ("ik_foot_r", "foot_r")]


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
            fp = pts[i - 1][0] if i > 0 else f0 - (f1 - f0)
            fn = pts[i + 2][0] if i + 2 < len(pts) else f1 + (f1 - f0)
            m1 = (p2 - p0) * ((f1 - f0) / max(f1 - fp, 1e-6))
            m2 = (p3 - p1) * ((f1 - f0) / max(fn - f0, 1e-6))
            t = (f - f0) / (f1 - f0); t2, t3 = t * t, t * t * t
            return ((2*t3 - 3*t2 + 1) * p1 + (t3 - 2*t2 + t) * m1 + (-2*t3 + 3*t2) * p2 + (t3 - t2) * m2)


def scalar(keys, f):
    return catmull([(k, (v, 0.0)) for k, v in keys], f).x


def euler_q(v):
    return Euler((math.radians(v[0]), math.radians(v[1]), math.radians(v[2])), "XYZ").to_quaternion()


def load_pose(path):
    return json.load(open(path))


def apply_pose(arm, base):
    for pb in arm.pose.bones:
        v = base[pb.name]; pb.rotation_mode = "QUATERNION"
        pb.location = v["loc"]; pb.rotation_quaternion = v["rot"]; pb.scale = v["scale"]
    bpy.context.view_layer.update()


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


def finger_axes(arm, side):
    """Curl axis (rest armature space) per finger joint; positive rotation bends toward the palm.
    Palm-ward is taken from the current pose's curled fingers. Call with the start pose applied."""
    bones, pb = arm.data.bones, arm.pose.bones
    to_rest = bones[f"hand_{side}"].matrix_local.to_3x3() @ pb[f"hand_{side}"].matrix.to_3x3().inverted()
    acc = Vector()
    for fn in FINGERS:
        m, k, t = (pb[f"{fn}_{s}_{side}"].head for s in ("metacarpal", "01", "03"))
        meta = (k - m).normalized(); v = t - k
        acc += v - meta * v.dot(meta)
    palm = (to_rest @ acc).normalized()
    across = (bones[f"middle_01_{side}"].head_local - bones[f"thumb_01_{side}"].head_local).normalized()
    thumb_dir = (palm + across).normalized()
    axes = {}
    for fn in FINGERS + ["thumb"]:
        for j in ("01", "02", "03"):
            b = bones[f"{fn}_{j}_{side}"]
            d = ((b.children[0].head_local - b.head_local) if b.children else (b.head_local - b.parent.head_local)).normalized()
            axes[b.name] = d.cross(thumb_dir if fn == "thumb" else palm).normalized()
    return axes


def pose_fingers(arm, axes, grip, base_weight, base, finger_curl=FINGER_CURL, thumb_curl=THUMB_CURL):
    """grip 0 = flat, 1 = closed; base_weight blends toward the start pose's fingers."""
    for name, a in axes.items():
        j = name.split("_")[1]
        ang = (thumb_curl if name.startswith("thumb") else finger_curl)[j] * grip
        r = arm.data.bones[name].matrix_local.to_3x3()
        q_curl = (r.inverted() @ Quaternion(a, math.radians(ang)).to_matrix() @ r).to_quaternion()
        q_base = Quaternion(base[name]["rot"])
        if q_curl.dot(q_base) < 0: q_curl.negate()
        arm.pose.bones[name].rotation_quaternion = q_curl.slerp(q_base, min(max(base_weight, 0.0), 1.0))


def two_bone_ik(arm, upper, lower, hand, target, pole_off):
    """Analytic two-bone IK (bone tails on this rig don't point down the limbs)."""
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


def plant_feet(arm, feet):
    """Re-plant feet captured as {side: (foot_matrix, knee_offset)} after moving the pelvis."""
    pb = arm.pose.bones
    for s, (foot_m, knee_off) in feet.items():
        two_bone_ik(arm, f"thigh_{s}", f"calf_{s}", f"foot_{s}", foot_m.translation, knee_off)
        pb[f"foot_{s}"].matrix = foot_m; bpy.context.view_layer.update()


def capture_feet(arm):
    pb = arm.pose.bones
    return {s: (pb[f"foot_{s}"].matrix.copy(), pb[f"calf_{s}"].head - pb[f"thigh_{s}"].head) for s in ("l", "r")}


def ik_bones_follow(arm, rest):
    for ik, src in IK_FOLLOW:
        arm.pose.bones[ik].matrix = arm.pose.bones[src].matrix @ rest[src].inverted() @ rest[ik]
        bpy.context.view_layer.update()


def snapshot(arm):
    return {pb.name: (pb.location.copy(), pb.rotation_quaternion.copy()) for pb in arm.pose.bones}


def write_action(arm, name, samples, f0=0):
    """Write per-frame snapshot() samples as a linear-keyed action (quaternion hemisphere fixed)."""
    old = bpy.data.actions.get(name)
    if old: bpy.data.actions.remove(old)
    act = bpy.data.actions.new(name); act.use_fake_user = True
    arm.animation_data_create(); arm.animation_data.action = act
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
                for i in range(len(samples)): co += [f0 + i, getter(i, k)]
                fc.keyframe_points.foreach_set("co", co)
                for kp in fc.keyframe_points: kp.interpolation = "LINEAR"
                fc.update()
    act.use_frame_range = True; act.frame_start, act.frame_end = f0, f0 + len(samples) - 1
    return act


# ---------------------------------------------------------------- UpperBody-slot variant
# ABP_Mannequin_Base plays the UpperBody slot through a Layered Blend per Bone using
# SK_Mannequin's UpperBodyLowerBodySplitMask with mesh-space rotation blending. These are that
# mask's weights; bones not listed take their parent's weight.
UPPERBODY_MASK = {"root": 0.0, "pelvis": 0.1, "spine_01": 0.2, "spine_02": 0.3, "spine_03": 0.4,
                  "spine_04": 0.5, "spine_05": 0.6, "neck_01": 0.75, "neck_02": 1.0, "head": 1.0,
                  "clavicle_l": 0.75, "clavicle_r": 0.75, "clavicle_out_l": 1.0, "clavicle_scap_l": 1.0,
                  "clavicle_out_r": 1.0, "clavicle_scap_r": 1.0, "upperarm_l": 1.0, "upperarm_r": 1.0,
                  "ik_hand_root": 1.0, "ik_foot_root": 0.0, "interaction": 0.0, "center_of_mass": 0.0,
                  "thigh_l": 0.0, "thigh_r": 0.0}
# Share of the full-body chest orientation each spine bone carries in game (pelvis stays with
# locomotion, so its rotation is spread up the spine).
SPINE_SHARE = {"spine_01": 0.5, "spine_02": 0.65, "spine_03": 0.8, "spine_04": 0.9, "spine_05": 1.0}


def mask_weight(arm, name):
    b = arm.data.bones[name]
    while b is not None:
        if b.name in UPPERBODY_MASK: return UPPERBODY_MASK[b.name]
        b = b.parent
    return 0.0


def _qpow(q, t):
    q = q.normalized()
    if q.w < 0: q = -q
    ang = 2.0 * math.acos(min(1.0, q.w))
    if ang < 1e-8: return Quaternion()
    return Quaternion(q.axis, ang * t)


def build_upperbody(arm, src_action, base, montage_name, preview_name, keep_loc=False):
    """Make the montage action that, after the UpperBody mask blends it over the start pose,
    gives src_action's upper body with the hips left to locomotion. Returns
    (montage_action, in_game_preview_action, max_extrapolated_angle_deg).

    The preview action is also the right source for a full-weight, local-space masked slot:
    pelvis and legs at the start pose, the hips' rotation spread up the spine (SPINE_SHARE).
    Pass montage_name=None to build only that (montage_action is then None).
    keep_loc=True keeps src_action's bone translations for the masked-in bones (other than the
    pelvis) instead of the start pose's, e.g. a counter-animated weapon_r."""
    bones = list(arm.data.bones)
    rest_q = {b.name: b.matrix_local.to_quaternion() for b in bones}
    w = {b.name: mask_weight(arm, b.name) for b in bones}
    scn = bpy.context.scene; dg = bpy.context.view_layer
    arm.animation_data.action = None
    apply_pose(arm, base)
    q_base = {pb.name: pb.matrix.to_quaternion() for pb in arm.pose.bones}
    arm.animation_data.action = src_action
    f0, f1 = int(src_action.frame_range[0]), int(src_action.frame_range[1])
    out_m, out_u, worst = [], [], 0.0
    for f in range(f0, f1 + 1):
        scn.frame_set(f); dg.update()
        q_t = {pb.name: pb.matrix.to_quaternion() for pb in arm.pose.bones}
        l_t = {pb.name: pb.location.copy() for pb in arm.pose.bones}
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
                moved = keep_loc and b.name != "pelvis" and w[b.name] > 0.0
                loc[b.name] = (l_t[b.name].copy() if moved else Vector(base[b.name]["loc"]), lq.normalized())
            return loc
        out_m.append(to_local(q_m)); out_u.append(to_local(q_u))
    preview = write_action(arm, preview_name, out_u, f0)
    montage = write_action(arm, montage_name, out_m, f0) if montage_name else None
    return montage, preview, worst


def export_fbx(arm, act, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for o in bpy.context.view_layer.objects: o.select_set(False)
    arm.hide_viewport = False; arm.hide_set(False)   # hidden armature -> empty 4 KB FBX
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
    """Per frame, how deep arm vertices sit inside the torso/legs and the other arm (cm).
    Returns {frame: (max_depth_left, max_depth_right, verts_over_tol)}."""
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
            if sum(_crossings(tree, co[i], d) % 2 for d in RAY_DIRS) >= 3:
                worst[s] = max(worst[s], dist); n += 1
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
