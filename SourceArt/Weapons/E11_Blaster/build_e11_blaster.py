"""Build SK_E11_Blaster: an E-11 style blaster rifle on SK_Rifle's skeleton.

Run inside Blender with SK_Rifle.fbx imported (unit scale 0.01, automatic bone orientation OFF), armature object `Root`:

    exec(open(r"E:/source/repos/.unreal/ThirdPersonShooter5_8/SourceArt/Weapons/E11_Blaster/build_e11_blaster.py").read())

Everything is modelled in rig space (cm): x forward, y left, z up, origin = Grip bone (the right hand's socket).
The bones and their rest poses are untouched, so SK_Rifle's sockets (Muzzle on Barrel, hand_l, AimSocket, ShellEject)
and its fire/reload animations still line up. Each part is skinned 100% to one bone:

    Grip     receiver tube, end caps, sights, scope + rail, mag well, pistol grip, trigger guard, folded stock
    Barrel   muzzle assembly + front sight (x 57.5..70, same range the old barrel used)
    Magazine horizontal side-feed magazine sticking out of the LEFT side (+y), as on the E-11
    Bolt     cocking knob on the right side
    Door     ejection port cover on the right side
    Trigger  trigger blade
"""
import bpy, bmesh, math
from mathutils import Matrix, Vector

ARM = bpy.data.objects["Root"]
Z0 = 8.93            # barrel / receiver axis height (Bolt and Barrel bone z)
R = 2.6              # receiver tube radius
OUT_NAME = "SK_E11_Blaster"

# ---------------------------------------------------------------- setup
for o in list(bpy.data.objects):
    if o.name.startswith("E11_") or o.name == OUT_NAME:
        bpy.data.objects.remove(o)
coll = bpy.data.collections.get("E11_Parts") or bpy.data.collections.new("E11_Parts")
if coll.name not in bpy.context.scene.collection.children:
    bpy.context.scene.collection.children.link(coll)
coll.hide_viewport = coll.hide_render = False  # a hidden collection isn't evaluated, so the bevels would be lost
parts = []


def material(name, color, rough, metal, emit=None):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if emit:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1)
        bsdf.inputs["Emission Strength"].default_value = 3.0
    m.diffuse_color = (*color, 1)
    return m


BODY = material("M_E11_Body", (0.018, 0.018, 0.02), 0.22, 0.2)     # glossy black plastic/paint
METAL = material("M_E11_Metal", (0.05, 0.05, 0.055), 0.4, 0.9)     # dark gunmetal details
LENS = material("M_E11_Lens", (0.35, 0.02, 0.01), 0.05, 0.0, emit=(0.6, 0.03, 0.01))


def add(name, data, bone, mat, bevel=0.0, seg=2):
    if isinstance(data, bmesh.types.BMesh):
        me = bpy.data.meshes.new("E11_" + name)
        data.to_mesh(me)
        data.free()
        data = me
    data.materials.append(mat)
    ob = bpy.data.objects.new("E11_" + name, data)
    coll.objects.link(ob)
    ob.parent = ARM  # preview in rig space; the geometry is already rig-space
    if bevel:
        m = ob.modifiers.new("Bevel", "BEVEL")
        m.width, m.segments, m.limit_method, m.angle_limit = bevel, seg, "ANGLE", math.radians(40)
        m.miter_outer = "MITER_ARC"
    parts.append((ob, bone))
    return ob


def lathe(name, prof, bone, mat, seg=32, y=0.0, z=Z0, bevel=0.0):
    """Surface of revolution about an x-parallel axis; prof = [(x, r)], r == 0 closes to a pole."""
    bm = bmesh.new()
    rings = []
    for x, r in prof:
        if r <= 1e-6:
            rings.append([bm.verts.new((x, y, z))])
        else:
            rings.append([bm.verts.new((x, y + r * math.cos(2 * math.pi * i / seg), z + r * math.sin(2 * math.pi * i / seg)))
                          for i in range(seg)])
    for a, b in zip(rings, rings[1:]):
        if len(a) == 1 and len(b) == 1:
            continue
        for i in range(seg):
            j = (i + 1) % seg
            if len(a) == 1:
                bm.faces.new((a[0], b[j], b[i]))
            elif len(b) == 1:
                bm.faces.new((a[i], a[j], b[0]))
            else:
                bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    return add(name, bm, bone, mat, bevel)


def box(name, mn, mx, bone, mat, bevel=0.15, xf=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    c = Vector([(a + b) / 2 for a, b in zip(mn, mx)])
    s = [b - a for a, b in zip(mn, mx)]
    for v in bm.verts:  # xf (if given) carries its own scale; otherwise fit the unit cube to mn..mx
        v.co = (xf @ v.co) if xf else Vector((v.co.x * s[0], v.co.y * s[1], v.co.z * s[2])) + c
    return add(name, bm, bone, mat, bevel)


def slab(name, pts_xz, y0, y1, bone, mat, bevel=0.2, seg=2):
    """Polygon in the XZ plane extruded across y0..y1."""
    bm = bmesh.new()
    a = [bm.verts.new((x, y0, z)) for x, z in pts_xz]
    b = [bm.verts.new((x, y1, z)) for x, z in pts_xz]
    bm.faces.new(a)
    bm.faces.new(list(reversed(b)))
    n = len(pts_xz)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return add(name, bm, bone, mat, bevel, seg)


def sweep(name, pts, radius, bone, mat):
    cu = bpy.data.curves.new("E11_" + name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps, cu.resolution_u = radius, 3, True, 10
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    return add(name, cu, bone, mat)


def torus_y(name, cx, cz, major, minor, bone, mat, y=0.0, seg=24, rseg=10, sy=1.0):
    """Ring whose axis is the y axis (a sight guard seen from the side). sy squashes the tube along y."""
    bm = bmesh.new()
    rings = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        d = Vector((math.cos(a), 0, math.sin(a)))
        ring = []
        for k in range(rseg):
            b = 2 * math.pi * k / rseg
            p = Vector((cx, y, cz)) + d * (major + minor * math.cos(b)) + Vector((0, minor * sy * math.sin(b), 0))
            ring.append(bm.verts.new(p))
        rings.append(ring)
    for i in range(seg):
        a, b = rings[i], rings[(i + 1) % seg]
        for k in range(rseg):
            l = (k + 1) % rseg
            bm.faces.new((a[k], a[l], b[l], b[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    return add(name, bm, bone, mat)


def radial_xf(theta, length_x, x_center, radius, side=1):
    """Matrix placing a centred box on the receiver surface at angle theta from the top (side +1 = left/+y)."""
    t = side * theta
    pos = Vector((x_center, radius * math.sin(t), Z0 + radius * math.cos(t)))
    return Matrix.Translation(pos) @ Matrix.Rotation(-t, 4, "X")


# ---------------------------------------------------------------- Grip bone: receiver + furniture
# receiver tube with the rear end cap and the front collar
lathe("Receiver", [(-9.4, 0), (-9.4, 1.6), (-9.1, 2.5), (-8.3, 2.95), (-6.6, 2.95), (-6.3, 2.7), (-6.0, R),
                   (57.0, R), (57.0, 2.8), (58.6, 2.8), (58.6, 2.3), (58.6, 0)], "Grip", BODY, seg=40)
# rear cap ring groove detail
lathe("RearCapRing", [(-7.9, 2.9), (-7.9, 3.1), (-7.3, 3.1), (-7.3, 2.9)], "Grip", METAL, seg=40)

# T-track cooling ribs along the shroud (two per side) and the lower row of vent holes
for side in (1, -1):
    for th, L, xc in ((math.radians(42), 31.0, 40.0), (math.radians(78), 33.0, 39.0)):
        box(f"Rib_{th:.2f}_{side}", (0, 0, 0), (0, 0, 0), "Grip", BODY, bevel=0.45,
            xf=radial_xf(th, L, xc, R + 0.4, side) @ Matrix.Diagonal((L, 1.0, 1.1, 1)))
    for i in range(9):
        x = 25.5 + i * 3.5
        t = side * math.radians(122)
        lathe(f"Vent_{side}_{i}", [(-0.25, 0), (-0.25, 0.55), (0.25, 0.55), (0.25, 0)], "Grip", METAL, seg=16,
              y=0, z=0).data.transform(
            Matrix.Translation((x, (R - 0.1) * math.sin(t), Z0 + (R - 0.1) * math.cos(t)))
            @ Matrix.Rotation(-t, 4, "X") @ Matrix.Rotation(math.pi / 2, 4, "Y"))

# trigger group housing under the receiver and the pistol grip
box("TriggerHousing", (-3.2, -1.7, 5.0), (12.0, 1.7, 7.4), "Grip", BODY, bevel=0.35)
slab("PistolGrip", [(4.0, 6.0), (-1.5, 6.0), (-2.8, 0.0), (-4.6, -8.0), (-4.2, -9.6), (-0.3, -9.6),
                    (-0.1, -6.2), (2.5, 0.0), (3.2, 3.0)], -1.75, 1.75, "Grip", BODY, bevel=0.55, seg=3)
slab("GripPanelL", [(1.3, 1.8), (-1.6, 1.8), (-3.6, -7.2), (-1.2, -7.2), (0.6, -2.2)], 1.6, 1.95, "Grip", METAL, bevel=0.12)
slab("GripPanelR", [(1.3, 1.8), (-1.6, 1.8), (-3.6, -7.2), (-1.2, -7.2), (0.6, -2.2)], -1.95, -1.6, "Grip", METAL, bevel=0.12)
sweep("TriggerGuard", [(9.0, 0, 5.2), (9.0, 0, 3.0), (7.6, 0, 1.4), (5.0, 0, 1.0), (3.1, 0, 2.0), (2.7, 0, 3.4)],
      0.38, "Grip", BODY)
# power-cell selector stud on the left of the housing
lathe("SelectorStud", [(0, 0), (0, 0.75), (0.25, 0.75), (0.45, 0.55), (0.45, 0)], "Grip", METAL, seg=24, z=0).data.transform(
    Matrix.Translation((9.5, 1.7, 6.2)) @ Matrix.Rotation(math.pi / 2, 4, "Z"))

# horizontal magazine well on the LEFT side (+y)
box("MagWell", (10.0, 1.2, 5.0), (19.2, 6.0, 11.6), "Grip", BODY, bevel=0.3)
box("MagWellLip", (10.6, 5.9, 5.5), (18.6, 6.4, 11.1), "Grip", METAL, bevel=0.15)
# cocking slot on the right side (dark recess strip)
box("BoltSlot", (12.8, -2.75, 9.0), (25.0, -2.35, 9.9), "Grip", METAL, bevel=0.08)

# rear sight: base + ring guard; front of receiver gets nothing (front sight rides on the Barrel)
box("RearSightBase", (-6.0, -1.1, 10.9), (-2.6, 1.1, 12.2), "Grip", BODY, bevel=0.25)
torus_y("RearSightRing", -4.3, 13.6, 1.25, 0.35, "Grip", BODY, sy=2.2)
box("RearSightPost", (-4.55, -0.25, 11.8), (-4.05, 0.25, 14.0), "Grip", METAL, bevel=0.08)

# scope rail and the two scope mounts
box("ScopeRail", (0.5, -0.75, 11.2), (33.0, 0.75, 12.1), "Grip", BODY, bevel=0.2)
for x in (9.5, 23.5):
    box(f"ScopeMount_{x}", (x - 1.0, -0.6, 11.8), (x + 1.0, 0.6, 15.6), "Grip", BODY, bevel=0.2)
    lathe(f"ScopeMountRing_{x}", [(x - 1.1, 1.45), (x - 1.1, 1.75), (x + 1.1, 1.75), (x + 1.1, 1.45)], "Grip", METAL,
          z=16.5)

# scope along the AimSocket line (z 16.56): eyepiece at the rear, objective + red lens at the front
lathe("Scope", [(5.2, 0), (5.2, 1.0), (5.6, 1.3), (9.6, 1.3), (10.1, 1.1), (20.0, 1.1), (21.0, 1.45), (24.5, 1.65),
                (29.2, 1.65), (29.6, 1.45), (29.6, 1.15), (29.3, 1.15), (29.3, 0)], "Grip", BODY, z=16.5, seg=32)
lathe("ScopeLensFront", [(29.25, 0), (29.25, 1.12), (29.45, 0.9), (29.5, 0)], "Grip", LENS, z=16.5, seg=32)
lathe("ScopeLensRear", [(5.0, 0), (5.0, 0.7), (5.25, 0.85), (5.25, 0)], "Grip", LENS, z=16.5, seg=32)
box("ScopeTurret", (14.0, -0.7, 17.3), (16.4, 0.7, 18.3), "Grip", METAL, bevel=0.15)
lathe("ScopeKnob", [(0, 0), (0, 0.55), (1.1, 0.55), (1.1, 0)], "Grip", METAL, seg=20, z=0).data.transform(
    Matrix.Translation((15.2, 1.0, 16.5)) @ Matrix.Rotation(math.pi / 2, 4, "Z"))

# folded stock under the barrel: two struts from the rear hinge, butt plate under the front
box("StockHinge", (-7.5, -2.3, 4.0), (-4.5, 2.3, 6.4), "Grip", METAL, bevel=0.3)
for y in (1.85, -1.85):
    sweep(f"StockStrut_{y}", [(-6.0, y, 5.0), (8.0, y, 4.6), (25.0, y, 4.3), (39.0, y, 4.2)], 0.45, "Grip", BODY)
slab("StockButt", [(37.5, 5.2), (52.0, 5.2), (55.5, 4.4), (56.6, 3.0), (55.8, 1.4), (52.5, 0.9), (41.0, 2.0),
                   (37.0, 3.4)], -2.3, 2.3, "Grip", BODY, bevel=0.55, seg=3)
slab("StockButtPad", [(52.5, 5.0), (55.3, 4.3), (56.3, 3.0), (55.6, 1.6), (52.6, 1.15)], -2.4, 2.4, "Grip", METAL,
     bevel=0.2)
box("StockClip", (30.5, -1.2, 5.6), (32.5, 1.2, 6.8), "Grip", METAL, bevel=0.15)

# ---------------------------------------------------------------- Barrel bone: muzzle assembly (x 57.5..70)
lathe("Muzzle", [(58.5, 0), (58.5, 2.2), (62.0, 2.2), (62.0, 2.45), (64.0, 2.45), (64.3, 2.0), (67.0, 2.0),
                 (67.0, 2.3), (69.4, 2.3), (69.9, 1.9), (69.9, 0.9), (68.8, 0.9), (68.8, 0)], "Barrel", BODY, seg=32)
lathe("MuzzleBore", [(68.85, 0), (68.85, 0.88), (68.9, 0.88), (68.9, 0)], "Barrel", METAL, seg=24)
box("FrontSightBase", (60.5, -1.0, 10.6), (63.6, 1.0, 11.8), "Barrel", BODY, bevel=0.25)
torus_y("FrontSightRing", 62.0, 13.0, 1.05, 0.32, "Barrel", BODY, sy=2.0)
box("FrontSightPost", (61.8, -0.2, 11.5), (62.2, 0.2, 13.4), "Barrel", METAL, bevel=0.06)

# ---------------------------------------------------------------- moving parts
# horizontal magazine, inserted into the left-side well; the part inside the well gives it length when pulled
box("Magazine", (11.0, 2.0, 5.8), (18.2, 19.0, 10.8), "Magazine", METAL, bevel=0.3)
for yb in (9.0, 13.5):
    box(f"MagBand_{yb}", (10.8, yb, 5.6), (18.4, yb + 0.6, 11.0), "Magazine", METAL, bevel=0.15)
box("MagBase", (10.6, 18.9, 5.4), (18.6, 20.0, 11.2), "Magazine", BODY, bevel=0.3)

lathe("BoltKnob", [(0, 0), (0, 0.4), (1.6, 0.4), (1.8, 0.6), (2.4, 0.6), (2.5, 0.45), (2.5, 0)], "Bolt", METAL,
      seg=20, z=0).data.transform(Matrix.Translation((20.0, -2.2, 9.45)) @ Matrix.Rotation(-math.pi / 2, 4, "Z"))
box("EjectionCover", (7.0, -2.95, 7.4), (11.8, -2.45, 10.6), "Door", METAL, bevel=0.12)
slab("Trigger", [(4.0, 6.0), (4.9, 6.0), (4.8, 4.6), (4.45, 3.4), (3.9, 3.3), (4.25, 4.6)], -0.35, 0.35, "Trigger",
     METAL, bevel=0.1)


# ---------------------------------------------------------------- bake into one skinned mesh
def build():
    dg = bpy.context.evaluated_depsgraph_get()
    bm_all = bmesh.new()
    deform = bm_all.verts.layers.deform.verify()
    mats, bones = [], [b.name for b in ARM.data.bones]
    for ob, bone in parts:
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        tmp = bmesh.new()
        tmp.from_mesh(me)
        mi = {}
        for i, m in enumerate(me.materials):
            if m not in mats:
                mats.append(m)
            mi[i] = mats.index(m)
        for f in tmp.faces:
            f.material_index = mi.get(f.material_index, 0)
        tmp.to_mesh(me)
        tmp.free()
        nv = len(bm_all.verts)
        bm_all.from_mesh(me)  # appends
        bm_all.verts.ensure_lookup_table()
        gi = bones.index(bone)
        for v in bm_all.verts[nv:]:
            v[deform][gi] = 1.0
        bpy.data.meshes.remove(me)
    me = bpy.data.meshes.new(OUT_NAME)
    bm_all.to_mesh(me)
    bm_all.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(OUT_NAME, me)
    bpy.context.scene.collection.objects.link(ob)
    for b in bones:
        ob.vertex_groups.new(name=b)
    ob.parent = ARM
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = ARM
    return ob


out = build()
coll.hide_viewport = coll.hide_render = True

# shading and UVs
with bpy.context.temp_override(object=out, active_object=out, selected_objects=[out], selected_editable_objects=[out]):
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35))
bpy.context.view_layer.objects.active = out
for o in bpy.context.view_layer.objects:
    o.select_set(o == out)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.remove_doubles(threshold=0.0005)
bpy.ops.object.mode_set(mode="OBJECT")
while out.data.uv_layers:  # one clean UV channel for UE
    out.data.uv_layers.remove(out.data.uv_layers[0])
out.data.uv_layers.new(name="UVMap")
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.004)
bpy.ops.object.mode_set(mode="OBJECT")
print(OUT_NAME, len(out.data.vertices), "verts", len(out.data.polygons), "faces",
      sum(len(p.vertices) - 2 for p in out.data.polygons), "tris")
