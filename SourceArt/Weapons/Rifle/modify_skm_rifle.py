"""Modify the direct SKM_Rifle export into SKM_Rifle_Blaster.

Run inside Blender (unit scale 0.01). It re-imports SKM_Rifle.fbx into an empty scene each time, so it is repeatable:

    exec(open(r"E:/source/repos/.unreal/ThirdPersonShooter5_8/SourceArt/Weapons/Rifle/modify_skm_rifle.py").read())
    export()   # writes SKM_Rifle_Blaster.blend / .fbx

Edits, all in rig space (cm; x forward, y left, z up; origin = Grip bone):
  1. stock cut off at x = CUT_X; the open ends filled, and a butt cap lofted from the cut outline closes the back,
     easing from the squarish receiver into a rounded square with a rounded edge
  2. the upper casing (receiver shell + rail + sights + bolt/ejection parts) lowered so it is centred on the barrel axis;
     its top ends up CASING_TOP_ABOVE_AXIS above the barrel axis; it is then cut back to just in front of the rail
     (CASING_FRONT_GAP past its end connector) and capped, leaving the barrel exposed in front of it
  3. the original square-ended barrel replaced by a round one (BARREL_R, narrower than the casing so the casing wraps
     it) running from inside the casing to MUZZLE_X, rounded muzzle
  4. magazine and its receptor (the old well lip + release button) turned 90 degrees to stick out horizontally from
     the LEFT side (+y) at barrel height
  5. folding-stock hinge plates on both sides of the underbarrel, pivot boss just past the end of the barrel
  6. rear sight replaced by a small scope with glass lenses on an ACOG-style mount; the rail's rear end mirrors its front end

Bones are untouched (names, hierarchy, rest pose). The magazine stays 100% on the Magazine bone and the new barrel is
100% on the Barrel bone. Moved parts keep their bones, so sockets that sit on moved geometry need updating in UE:
the Muzzle socket (Barrel bone) and AimSocket (Grip bone); export() prints the new values.
"""
import bpy, bmesh, math
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

DIR = r"E:/source/repos/.unreal/ThirdPersonShooter5_8/SourceArt/Weapons/Rifle/"
CUT_X = -9.6                    # rear end of the receiver
AXIS_Z = 8.95                   # barrel axis height (Bolt/Barrel bones sit at z 8.93)
BARREL_R = 2.4                  # barrel outer radius: inside the casing's 2.59 half width, so the casing wraps it
CASING_X1 = 38.52               # original front face of the casing (= Barrel bone x)
MUZZLE_X = CASING_X1 + 5.08     # muzzle end, 2 in in front of the original casing front
CASING_FRONT_GAP = 0.45         # casing is cut this far in front of the rail's end connector

CASING_TOP_ABOVE_AXIS = 3.0     # casing top height above the barrel axis (casing centred on the axis)
REAR_LEN = 2.2                  # how far the butt cap sticks out behind the casing
RAIL_PERIOD = 6 * 0.6177        # rail repeat: six teeth (0.6177 cm each) ~ one side slot (3.698)
RAIL_REPEATS = 5                # repeats cut out of the middle; puts the rail's end connector at the magazine's front
RAIL_CUT_X = 8.54               # rear cut, on a tooth crest between two side slots (the front cut lands on a crest too)
PORT_CLEAR = 2.54              # plain barrel left at each end of the exposed barrel (1 in)
PORT_R = 0.42                  # port hole radius
PORT_PITCH = 1.55              # spacing between ports along a row
PORT_ANGLES = (-18, 18, 54, 90, 126, 162, 198)  # rows, degrees around the barrel from +y (left) over the top (90)
PORT_DEPTH_R = 1.25            # blind holes go down to this radius
PORT_SEG = 72                  # barrel segments around
PORT_RING_STEP = 0.4           # ring spacing along the exposed barrel
PORT_HOLE_SEG = 16             # segments around each hole
SCOPE_X0 = 1.6                 # scope rear (eyepiece) end; its mount clamps on the toothed rail just in front of the rear end connector
SCOPE_LEN = 11.5               # scope length; the objective bell faces the muzzle
SCOPE_AXIS_Z = 16.0            # scope axis height (rail top is 13.99)
METAL_SLOT = "M_Blaster_Metal"  # material slot for the parts this script adds (barrel, hinge, scope body, caps)
GLASS_SLOT = "M_Blaster_Glass"  # material slot for the scope lenses
FRONT_SIGHT_X0 = 30.0          # parts of the front sight in front of this that stand above the rail are cut flush
MAG_TOP_Z = 1.1                # top of the magazine where it entered the old (bottom) well


# ---------------------------------------------------------------- fresh import
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
for coll in (bpy.data.meshes, bpy.data.armatures, bpy.data.materials, bpy.data.actions, bpy.data.images, bpy.data.cameras,
             bpy.data.lights):
    for d in list(coll):
        coll.remove(d)
sc = bpy.context.scene
sc.unit_settings.system, sc.unit_settings.scale_length, sc.render.fps = "METRIC", 0.01, 30
bpy.ops.import_scene.fbx(filepath=DIR + "SKM_Rifle.fbx", global_scale=1.0, automatic_bone_orientation=False, use_anim=False)
ARM = bpy.data.objects["Root"]
OB = next(o for o in bpy.data.objects if o.type == "MESH")
OB.name = OB.data.name = "SKM_Rifle_Blaster"
wrapper = ARM.parent
if wrapper and wrapper.type == "EMPTY":  # drop the FBX wrapper empty, keep the armature where it is
    mw = ARM.matrix_world.copy()
    ARM.parent = None
    ARM.matrix_world = mw
    bpy.data.objects.remove(wrapper)

TO_RIG = ARM.matrix_world.inverted() @ OB.matrix_world
bm = bmesh.new()
bm.from_mesh(OB.data)
bm.transform(TO_RIG)
deform = bm.verts.layers.deform.verify()
uvl = bm.loops.layers.uv.active
gidx = {g.name: g.index for g in OB.vertex_groups}
G_GRIP, G_MAG, G_BARREL, G_TRIG = gidx["Grip"], gidx["Magazine"], gidx["Barrel"], gidx["Trigger"]
report = {}

# UV source: every original vertex's position and one of its UVs, for texturing the new parts
uv_src = [(v.co.copy(), v.link_loops[0][uvl].uv.copy()) for v in bm.verts if v.link_loops]


def islands(verts):
    seen, out = set(), []
    for v in verts:
        if v in seen:
            continue
        st, comp = [v], []
        seen.add(v)
        while st:
            a = st.pop()
            comp.append(a)
            for e in a.link_edges:
                b = e.other_vert(a)
                if b not in seen:
                    seen.add(b)
                    st.append(b)
        out.append(comp)
    return out


def bone_of(v):
    d = v[deform]
    return max(d.items(), key=lambda kv: kv[1])[0] if d else None


def bounds(vs):
    return (Vector([min(v.co[i] for v in vs) for i in range(3)]), Vector([max(v.co[i] for v in vs) for i in range(3)]))


def lathe(prof, bone, seg=40, axis_z=AXIS_Z, sharp_deg=35, target=None):
    """Surface of revolution about the x-parallel axis at (y 0, z axis_z); prof = [(x, r)], r == 0 closes to a pole.
    Built into bm, or into target (another bmesh) when given."""
    bm_ = target if target is not None else bm
    dl = bm_.verts.layers.deform.verify()
    rings = []
    for x, r in prof:
        if r <= 1e-6:
            rings.append([bm_.verts.new((x, 0.0, axis_z))])
        else:
            rings.append([bm_.verts.new((x, r * math.cos(2 * math.pi * i / seg), axis_z + r * math.sin(2 * math.pi * i / seg)))
                          for i in range(seg)])
    faces = []
    for a, b in zip(rings, rings[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            if len(a) == 1:
                faces.append(bm_.faces.new((a[0], b[j], b[i])))
            elif len(b) == 1:
                faces.append(bm_.faces.new((a[i], a[j], b[0])))
            else:
                faces.append(bm_.faces.new((a[i], a[j], b[j], b[i])))
    verts = [v for r in rings for v in r]
    for v in verts:
        v[dl][bone] = 1.0
    bmesh.ops.recalc_face_normals(bm_, faces=faces)
    for f in faces:
        f.smooth = True
        f.normal_update()
    for e in {e for f in faces for e in f.edges}:  # crease the steps, keep the tube smooth
        if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(sharp_deg):
            e.smooth = False
    return faces


new_faces = []      # everything this script adds, textured afterwards from the nearest original surface

# ---------------------------------------------------------------- 1. cut the stock, fill the open ends
bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(CUT_X, 0, 0), plane_no=(-1, 0, 0),
                       clear_outer=True)
cut_edges = [e for e in bm.edges if e.is_boundary and all(abs(v.co.x - CUT_X) < 1e-3 for v in e.verts)]


def chains(edges):
    """Group edges into vertex chains (closed loops, or open runs whose ends get joined by the fill face)."""
    left, out = set(edges), []
    while left:
        e = left.pop()
        chain = list(e.verts)
        for end in (1, 0):
            while True:
                tip = chain[-1] if end else chain[0]
                nxt = next((f for f in tip.link_edges if f in left), None)
                if not nxt:
                    break
                left.discard(nxt)
                o = nxt.other_vert(tip)
                if o in chain:
                    break
                chain.append(o) if end else chain.insert(0, o)
        out.append(chain)
    return out


fills = []
for ch in chains(cut_edges):
    if len(ch) >= 3:
        try:
            fills.append(bm.faces.new(ch))
        except ValueError:
            pass
fills = bmesh.ops.triangulate(bm, faces=fills, quad_method="BEAUTY", ngon_method="BEAUTY")["faces"]
report["rear fills"] = len(fills)

# ---------------------------------------------------------------- 2. remove the old barrel (square cap and all)
old_barrel = set()
for comp in islands(bm.verts):
    lo, hi = bounds(comp)
    if any(bone_of(v) == G_BARREL for v in comp) or (lo.x > CASING_X1 + 0.02 and hi.z > 6.35):
        old_barrel.update(comp)
report["old barrel verts removed"] = len(old_barrel)
bmesh.ops.delete(bm, geom=list(old_barrel), context="VERTS")

# ---------------------------------------------------------------- 3. lower the upper casing onto the barrel axis
comps = islands(bm.verts)
casing = max((c for c in comps if bone_of(c[0]) == G_GRIP), key=lambda c: (bounds(c)[1].x - bounds(c)[0].x) *
             (bounds(c)[1].z - bounds(c)[0].z) if bounds(c)[0].z > 6.0 else 0)
clo, chi = bounds(casing)
drop = chi.z - (AXIS_Z + CASING_TOP_ABOVE_AXIS)
upper = [v for c in comps if bounds(c)[0].z >= clo.z - 0.15 and bounds(c)[1].x <= CASING_X1 + 0.1
         and not any(bone_of(v) in (G_MAG, G_TRIG) for v in c) for v in c]
for v in upper:
    v.co.z -= drop
report["casing"] = f"z {clo.z:.2f}..{chi.z:.2f} lowered {drop:.2f} ({len(upper)} verts incl. rail, sights, bolt, cover)"

# ---------------------------------------------------------------- 3b. take the front sight down to the rail
# On top of the casing sit the rail (two side strips, the toothed top strip ending at x 34.2, and a smooth end piece
# running to x 38.1) and the two sights. The front sight's tower (x 30.6..35.2) stands up to z ~16 above the rail's
# top: every part of it in front of FRONT_SIGHT_X0 is sliced flush at the rail top and capped, so the full rail and
# its smooth end stay. The rear sight (x 1..2) is left alone.
casing_top = chi.z - drop
on_top = [c for c in islands(bm.verts) if bounds(c)[0].z >= casing_top - 0.06 and bone_of(c[0]) == G_GRIP]
rail_top = bounds(max(on_top, key=lambda c: bounds(c)[1].x - bounds(c)[0].x if bounds(c)[1].z - bounds(c)[0].z < 1.2
                      else 0))[1].z  # the long, flat toothed strip
cut, gone = 0, 0
for c in on_top:
    lo, hi = bounds(c)
    if lo.x < FRONT_SIGHT_X0 or hi.z <= rail_top + 0.02:
        continue
    if lo.z >= rail_top - 0.02:
        gone += len(c)
        bmesh.ops.delete(bm, geom=c, context="VERTS")
        continue
    es = list({e for v in c for e in v.link_edges})
    fs = list({f for v in c for f in v.link_faces})
    bmesh.ops.bisect_plane(bm, geom=c + es + fs, plane_co=(0, 0, rail_top), plane_no=(0, 0, 1), clear_outer=True)
    cut += 1
sight_edges = [e for e in bm.edges if e.is_boundary and all(abs(v.co.z - rail_top) < 1e-3 and v.co.x >= FRONT_SIGHT_X0
                                                            for v in e.verts)]
sight_caps = []
for ch in chains(sight_edges):
    if len(ch) >= 3:
        try:
            sight_caps.append(bm.faces.new(ch))
        except ValueError:
            pass
sight_caps = bmesh.ops.triangulate(bm, faces=sight_caps, quad_method="BEAUTY", ngon_method="BEAUTY")["faces"]
new_faces += sight_caps
report["front sight"] = (f"sliced flush with the rail top (z {rail_top:.2f}): {gone} verts removed, {cut} parts cut, "
                         f"{len(sight_caps)} cap tris")

# ---------------------------------------------------------------- 3c. shorten the rail from the middle
# The rail repeats every RAIL_PERIOD (one side slot + six teeth). RAIL_REPEATS whole repeats are cut out between
# RAIL_CUT_X and RAIL_CUT_X + span (both cuts fall between slots), everything on top of the casing in front of the cut
# (the rest of the rail, its end connector and the front sight mount) slides back by span, and the seam is welded.
# The rear end, with the rear sight, stays where it is.
span = RAIL_REPEATS * RAIL_PERIOD
ca, cb = RAIL_CUT_X, RAIL_CUT_X + span
on_top = [c for c in islands(bm.verts) if bounds(c)[0].z >= casing_top - 0.06 and bone_of(c[0]) == G_GRIP
          and bounds(c)[1].x > ca] if RAIL_REPEATS > 0 else []
top_verts = [v for c in on_top for v in c]
for plane in (ca, cb):
    vs = [v for v in top_verts if v.is_valid]
    es = list({e for v in vs for e in v.link_edges})
    fs = list({f for v in vs for f in v.link_faces})
    res = bmesh.ops.bisect_plane(bm, geom=vs + es + fs, plane_co=(plane, 0, 0), plane_no=(1, 0, 0))
    top_verts = list({v for v in vs if v.is_valid} | {g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)})
eps = 1e-4
middle = [v for v in top_verts if ca + eps < v.co.x < cb - eps]
bmesh.ops.delete(bm, geom=middle, context="VERTS")
front = [v for v in top_verts if v.is_valid and v.co.x >= cb - eps]
for v in front:
    v.co.x -= span
seam = [v for v in top_verts if v.is_valid and abs(v.co.x - ca) < 1e-3]
welded = len(seam)
bmesh.ops.remove_doubles(bm, verts=seam, dist=0.03)
welded -= len([v for v in seam if v.is_valid])
rail_end = max((v.co.x for v in front if v.is_valid), default=float("nan"))
report["rail"] = (f"cut {RAIL_REPEATS} repeats ({span:.2f} cm) from x {ca}..{cb:.2f}; {len(middle)} verts removed, "
                  f"{welded} seam verts welded; rail now ends at x {rail_end:.2f}")

# ---------------------------------------------------------------- 3d. cut the casing back to just in front of the rail
# The casing (and everything lowered with it: bolt, inner shell pieces) is cut at casing_front, with the open ends
# filled; the plate below then closes the face and the barrel runs out of it. The underbarrel is not touched.
rail_end_x = rail_end if rail_end == rail_end else CASING_X1 - 1.0  # nan-safe: no rail cut -> keep the long casing
casing_front = min(rail_end_x + CASING_FRONT_GAP, CASING_X1)
upper_set = {v for v in upper if v.is_valid}
to_cut = [c for c in islands(bm.verts) if c[0] in upper_set and bounds(c)[1].x > casing_front]
cut_n = 0
for c in to_cut:
    es = list({e for v in c for e in v.link_edges})
    fs = list({f for v in c for f in v.link_faces})
    bmesh.ops.bisect_plane(bm, geom=c + es + fs, plane_co=(casing_front, 0, 0), plane_no=(1, 0, 0), clear_outer=True)
    cut_n += 1
upper = [v for v in upper if v.is_valid]
front_edges = [e for e in bm.edges if e.is_boundary and all(abs(v.co.x - casing_front) < 1e-3 for v in e.verts)]
front_cut_verts = {v for e in front_edges for v in e.verts}
front_fills = []
for ch in chains(front_edges):
    if len(ch) >= 3:
        try:
            front_fills.append(bm.faces.new(ch))
        except ValueError:
            pass
front_fills = bmesh.ops.triangulate(bm, faces=front_fills, quad_method="BEAUTY", ngon_method="BEAUTY")["faces"]
new_faces += front_fills
report["casing front"] = f"cut back to x {casing_front:.2f} ({cut_n} parts cut, {len(front_fills)} fill tris)"

# the casing's front was an open rectangle sized for the old square barrel: close it with a plate over its outline
def hull2d(pts):
    pts = sorted(set(pts))

    def half(seq):
        out = []
        for p in seq:
            while len(out) >= 2 and ((out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                                     - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])) <= 0:
                out.pop()
            out.append(p)
        return out
    return half(pts)[:-1] + half(list(reversed(pts)))[:-1]


front_pts = [(round(v.co.y, 3), round(v.co.z, 3)) for v in front_cut_verts if v.is_valid
             and v.co.z > AXIS_Z - CASING_TOP_ABOVE_AXIS - 0.2]
outline = hull2d(front_pts)
# The plate sits wholly in front of the cut: if it reached back into the casing, its side walls would lie on the
# casing's own walls and z-fight with them.
PLATE_X0, PLATE_X1 = casing_front + 0.005, casing_front + 0.46
pf = [bm.verts.new((PLATE_X0, y, z)) for y, z in outline]
pb_ = [bm.verts.new((PLATE_X1, y, z)) for y, z in outline]
plate = [bm.faces.new(pf[::-1]), bm.faces.new(pb_)]
n = len(outline)
plate += [bm.faces.new((pf[i], pf[(i + 1) % n], pb_[(i + 1) % n], pb_[i])) for i in range(n)]
for v in pf + pb_:
    v[deform][G_GRIP] = 1.0
bmesh.ops.recalc_face_normals(bm, faces=plate)
new_faces += plate
report["casing front plate"] = f"{n}-point outline"

# ---------------------------------------------------------------- 4. new round barrel, 2 in out of the casing, rounded muzzle
x0, x1 = casing_front - 1.0, MUZZLE_X
R = BARREL_R
# The exposed tube (casing_front .. muzzle lip) gets extra rings so the port cuts stay small and shade cleanly.
tube_x = [x0, PLATE_X1 + 0.2]
while tube_x[-1] + PORT_RING_STEP < x1 - 1.3:
    tube_x.append(tube_x[-1] + PORT_RING_STEP)
prof = [(x0, 0.0)] + [(x, R) for x in tube_x] + [
    (x1 - 1.25, R), (x1 - 1.1, R + 0.15), (x1 - 0.55, R + 0.15),
    (x1 - 0.28, R + 0.08), (x1 - 0.1, R - 0.12), (x1, R - 0.45), (x1, 1.35), (x1 - 0.15, 1.12),
    (x1 - 0.15, 1.0), (x1 - 1.6, 1.0), (x1 - 1.6, 0.0)]
tb = bmesh.new()
lathe(prof, G_BARREL, seg=PORT_SEG, sharp_deg=50, target=tb)

# ---------------------------------------------------------------- 4b. heat/gas ports drilled into the barrel
# Staggered rows of blind round holes over the upper two thirds of the exposed barrel (the underbarrel hides the rest
# half), keeping PORT_CLEAR (1 in) plain at both ends: behind the first port is the casing face, in front of the
# last is the muzzle. Drilled with an exact boolean on a temporary object, then copied into bm as Barrel geometry.
px0, px1 = PLATE_X1 + PORT_CLEAR + PORT_R, x1 - PORT_CLEAR - PORT_R  # 1 in clear in front of the casing plate
n_cols = int((px1 - px0) / PORT_PITCH) + 1
pitch = (px1 - px0) / (n_cols - 1)
cut = bmesh.new()
ports = 0
for ri, ang in enumerate(PORT_ANGLES):
    a = math.radians(ang)
    d = Vector((0.0, math.cos(a), math.sin(a)))
    rot = d.to_track_quat("Z", "X").to_matrix().to_4x4()
    cols = [px0 + i * pitch for i in range(n_cols)]
    if round((ang - 18) / 36) % 2:  # stagger alternate rows by half a pitch (the 18 deg row is unstaggered)
        cols = [c + pitch / 2 for c in cols[:-1]]
    for cx in cols:
        centre = Vector((cx, 0.0, AXIS_Z)) + d * ((PORT_DEPTH_R + R + 0.5) / 2)
        bmesh.ops.create_cone(cut, cap_ends=True, segments=PORT_HOLE_SEG, radius1=PORT_R, radius2=PORT_R,
                              depth=R + 0.5 - PORT_DEPTH_R, matrix=Matrix.Translation(centre) @ rot)
        ports += 1
me_b = bpy.data.meshes.new("_tmp_barrel"); tb.to_mesh(me_b); tb.free()
me_c = bpy.data.meshes.new("_tmp_ports"); cut.to_mesh(me_c); cut.free()
ob_b = bpy.data.objects.new("_tmp_barrel", me_b); ob_c = bpy.data.objects.new("_tmp_ports", me_c)
for o in (ob_b, ob_c):
    sc.collection.objects.link(o)
mod = ob_b.modifiers.new("ports", "BOOLEAN"); mod.operation = "DIFFERENCE"; mod.solver = "EXACT"; mod.object = ob_c
dg = bpy.context.evaluated_depsgraph_get()
em = ob_b.evaluated_get(dg).to_mesh()
bvs = [bm.verts.new(v.co) for v in em.vertices]
for v in bvs:
    v[deform][G_BARREL] = 1.0
bar = []
for p_ in em.polygons:
    try:
        f = bm.faces.new([bvs[i] for i in p_.vertices])
    except ValueError:
        continue
    f.smooth = True
    bar.append(f)
ob_b.evaluated_get(dg).to_mesh_clear()
for o, m in ((ob_b, me_b), (ob_c, me_c)):
    bpy.data.objects.remove(o); bpy.data.meshes.remove(m)
bmesh.ops.recalc_face_normals(bm, faces=bar)
for f in bar:
    f.normal_update()
for e in {e for f in bar for e in f.edges}:
    if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(50):
        e.smooth = False
new_faces += bar
report["ports"] = (f"{ports} ports (r {PORT_R}, {len(PORT_ANGLES)} rows x ~{n_cols}) on x {px0 - PORT_R:.2f}..{px1 + PORT_R:.2f}; "
                   f"barrel exposed x {PLATE_X1:.2f}..{x1:.2f}")

# ---------------------------------------------------------------- 5. rear: butt cap lofted from the receiver outline
# The butt cap is lofted from the receiver's own cut outline (convex hull of everything cut at CUT_X), so it starts
# flush with the squarish receiver; over REAR_BLEND it eases into a rounded square (superellipse) of the same width and
# height, then rolls over a REAR_ROUND fillet into a flat back face.
REAR_BLEND, REAR_ROUND, REAR_SEG = 1.4, 0.45, 64
cut_pts = [(round(v.co.y, 3), round(v.co.z, 3)) for v in bm.verts if abs(v.co.x - CUT_X) < 1e-3]
butt = hull2d(cut_pts)
bz0, bz1 = min(p[1] for p in butt), max(p[1] for p in butt)
by = max(abs(p[0]) for p in butt)
bc = Vector((0.0, (bz0 + bz1) / 2))
bh = (bz1 - bz0) / 2


def hull_r(t):
    """Distance from bc to the butt outline along angle t (in the yz plane)."""
    d = Vector((math.cos(t), math.sin(t)))
    best = 0.0
    for i in range(len(butt)):
        p, q = Vector(butt[i]) - bc, Vector(butt[(i + 1) % len(butt)]) - bc
        e = q - p
        den = d.x * e.y - d.y * e.x
        if abs(den) < 1e-9:
            continue
        s = (p.x * e.y - p.y * e.x) / den       # along the ray
        u = (p.x * d.y - p.y * d.x) / den       # along the edge
        if s > 0 and -1e-6 <= u <= 1 + 1e-6:
            best = max(best, s)
    return best


def squircle_r(t, n=4.0):
    c, s = abs(math.cos(t)), abs(math.sin(t))
    return 1.0 / ((c / by) ** n + (s / bh) ** n) ** (1.0 / n)


angles = [2 * math.pi * i / REAR_SEG for i in range(REAR_SEG)]
r0 = [hull_r(t) for t in angles]
r1 = [squircle_r(t) for t in angles]
stations = []                                   # (x, blend 0..1, inset)
for k in range(6):
    s = k / 5
    stations.append((CUT_X - REAR_BLEND * s, s * s * (3 - 2 * s), 0.0))
body_end = CUT_X - (REAR_LEN - REAR_ROUND)
stations.append((body_end, 1.0, 0.0))
for k in range(1, 7):                           # quarter-round fillet into the back face
    a = math.radians(90 * k / 6)
    stations.append((body_end - REAR_ROUND * math.sin(a), 1.0, REAR_ROUND * (1 - math.cos(a))))
rings = []
for x, s, inset in stations:
    ring = []
    for t, ra, rb in zip(angles, r0, r1):
        r = max(ra + (rb - ra) * s - inset, 0.05)
        ring.append(bm.verts.new((x, bc.x + r * math.cos(t), bc.y + r * math.sin(t))))
    rings.append(ring)
pole = bm.verts.new((stations[-1][0], bc.x, bc.y))
rear = []
for a_, b_ in zip(rings, rings[1:]):
    for i in range(REAR_SEG):
        j = (i + 1) % REAR_SEG
        rear.append(bm.faces.new((a_[i], a_[j], b_[j], b_[i])))
rear += [bm.faces.new((rings[-1][i], rings[-1][(i + 1) % REAR_SEG], pole)) for i in range(REAR_SEG)]
for v in [v for r in rings for v in r] + [pole]:
    v[deform][G_GRIP] = 1.0
bmesh.ops.recalc_face_normals(bm, faces=rear)
for f in rear:
    f.smooth = True
for f in rear[-REAR_SEG:]:                      # the flat back face shades flat
    f.smooth = False
new_faces += rear
report["butt cap"] = (f"lofted from a {len(butt)}-point cut outline (y +-{by:.2f}, z {bz0:.2f}..{bz1:.2f}) to a "
                      f"rounded square, back face at x {stations[-1][0]:.2f}")

# ---------------------------------------------------------------- 6. magazine: horizontal, out of the left side, at barrel height
mag = [v for v in bm.verts if bone_of(v) == G_MAG]
# the source mesh skins the magazine's floor-plate rivet (49 verts, z ~ -10) to Grip; it belongs to the magazine
strays = [v for comp in islands(bm.verts)
          if all(10.4 < v.co.x < 18.9 and v.co.z < -1.5 and abs(v.co.y) < 1.4 for v in comp)
          and any(bone_of(v) != G_MAG for v in comp) for v in comp]
for v in strays:
    v[deform].clear()
    v[deform][G_MAG] = 1.0
mag += [v for v in strays if v not in set(mag)]

# the magazine receptor: the well lip that hung under the lower receiver (walls at x 10..18.7, z 0..1.4) and the
# magazine release button at its front. It moves with the magazine, so it now sits on the left casing wall.
receptor = [v for comp in islands(bm.verts)
            if bone_of(comp[0]) == G_GRIP and all(9.9 < v.co.x < 18.7 and v.co.z < 1.45 and abs(v.co.y) < 1.35
                                                 for v in comp) for v in comp]
RECEPTOR_TOP_Z = max(v.co.z for v in receptor)
wall_y = max(v.co.y for v in casing if v.is_valid)
# place the receptor's mouth (its old top edge) on the casing wall; the magazine keeps its seat inside the receptor
mag_in_y = wall_y - 0.1 + (RECEPTOR_TOP_Z - MAG_TOP_Z)
xc = sum(v.co.x for v in mag) / len(mag)
xf = (Matrix.Translation((xc, mag_in_y, AXIS_Z)) @ Matrix.Rotation(math.radians(90), 4, "X")  # -z (down) -> +y (left)
      @ Matrix.Translation((-xc, 0.0, -MAG_TOP_Z)))
bmesh.ops.transform(bm, matrix=xf, verts=mag + receptor)
mlo, mhi = bounds(mag)
rlo, rhi = bounds(receptor)
report["magazine"] = f"{len(mag)} verts (re-skinned {len(strays)}), x {mlo.x:.1f}..{mhi.x:.1f} y {mlo.y:.1f}..{mhi.y:.1f} z {mlo.z:.1f}..{mhi.z:.1f}"
report["receptor"] = f"{len(receptor)} verts, now y {rlo.y:.2f}..{rhi.y:.2f} z {rlo.z:.2f}..{rhi.z:.2f} (casing wall y {wall_y:.2f})"


# ---------------------------------------------------------------- 7. folding-stock hinge under the barrel
def slab(pts_xz, y0, y1, bone, bevel=0.0, cuts=()):
    """Polygon in the XZ plane extruded across y0..y1; `cuts` adds edge loops at those x (so the plate can bend there)."""
    a = [bm.verts.new((x, y0, z)) for x, z in pts_xz]
    b = [bm.verts.new((x, y1, z)) for x, z in pts_xz]
    faces = [bm.faces.new(a), bm.faces.new(list(reversed(b)))]
    k = len(pts_xz)
    faces += [bm.faces.new((a[i], a[(i + 1) % k], b[(i + 1) % k], b[i])) for i in range(k)]
    for v in a + b:
        v[deform][bone] = 1.0
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    if bevel:
        res = bmesh.ops.bevel(bm, geom=[e for f in faces[:2] for e in f.edges], offset=bevel, segments=2,
                              affect="EDGES", profile=0.5, clamp_overlap=True)
        faces = [f for f in faces if f.is_valid] + res["faces"]
    for cx in cuts:
        vs = {v for f in faces if f.is_valid for v in f.verts}
        es = {e for f in faces if f.is_valid for e in f.edges}
        res = bmesh.ops.bisect_plane(bm, geom=list(vs) + list(es) + [f for f in faces if f.is_valid],
                                     plane_co=(cx, 0, 0), plane_no=(1, 0, 0))
        faces = list({f for g in res["geom"] if isinstance(g, bmesh.types.BMFace) for f in [g]} |
                     {f for f in faces if f.is_valid})
    caps = [f for f in faces if f.is_valid and len(f.verts) > 4]
    faces = [f for f in faces if f.is_valid and f not in caps]
    faces += bmesh.ops.triangulate(bm, faces=caps, quad_method="BEAUTY", ngon_method="BEAUTY")["faces"]
    # Bevel rebuilds the side faces next to the bevelled edges, and those come back in neither list, so return every face
    # of the slab (it is its own island). Missing faces kept slot 0 with UV (0, 0) and rendered as shiny black.
    seed = next(v for f in faces if f.is_valid for v in f.verts)
    faces = list({f for v in islands([seed])[0] for f in v.link_faces})
    return faces


def cyl_y(cx, cz, r, y0, y1, bone, seg=20):
    """Cylinder along y (pins and screw heads)."""
    a = [bm.verts.new((cx + r * math.cos(2 * math.pi * i / seg), y0, cz + r * math.sin(2 * math.pi * i / seg))) for i in range(seg)]
    b = [bm.verts.new((v.co.x, y1, v.co.z)) for v in a]
    faces = [bm.faces.new(a), bm.faces.new(list(reversed(b)))]
    faces += [bm.faces.new((a[i], a[(i + 1) % seg], b[(i + 1) % seg], b[i])) for i in range(seg)]
    for v in a + b:
        v[deform][bone] = 1.0
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces[2:]:
        f.smooth = True
    return faces


ub = [v for c in islands(bm.verts) if bone_of(c[0]) == G_GRIP for v in c
      if 16.0 < v.co.x <= CASING_X1 + 0.05 and v.co.z < 6.8 and abs(v.co.y) < 2.6]
ub_y = max(v.co.y for v in ub)                       # underbarrel side wall
barrel_end = x1
pc = Vector((barrel_end + 0.55, 0, 4.55))            # pivot boss centre, just past the barrel's bottom end
pr = 1.15
arc = [(pc.x + pr * math.cos(math.radians(a)), pc.z + pr * math.sin(math.radians(a))) for a in range(90, -91, -15)]
hinge_pts = ([(30.8, 5.45), (pc.x - 0.6, pc.z + pr)] + arc[1:] +
             [(39.6, 3.45), (38.7, 3.4), (38.7, 3.95), (37.6, 3.95), (37.6, 3.3), (33.2, 3.55), (31.2, 4.05),
              (30.4, 4.6), (30.45, 5.15)])
# The rear half lies flat along the underbarrel; from HINGE_BEND_X (just in front of the notch and the underbarrel's
# end, so nothing clips) the front half bends up HINGE_ANGLE over a short smooth zone, and toes in so the two outer
# ends sit HINGE_TOE closer to the centre line than the inner ends.
HINGE_BEND_X = 38.75
HINGE_ANGLE = math.radians(20)
HINGE_UP = 1                 # 1: the front half bends up towards the barrel, -1: down
HINGE_BEND_LEN = 1.6
HINGE_TOE = 0.35
HINGE_BEND_Z = 4.55          # neutral line of the bend (mid height of the plate)
bend_cuts = [HINGE_BEND_X + HINGE_BEND_LEN * k / 5 for k in range(6)]
hinge_by_side = {1: [], -1: []}
for s in (1, -1):
    y0, y1 = sorted((s * (ub_y + 0.05), s * (ub_y + 0.5)))
    hinge_by_side[s] += slab(hinge_pts, y0, y1, G_GRIP, bevel=0.12, cuts=bend_cuts)
    yo = s * (ub_y + 0.5)
    for (hx, hz, hr) in ((pc.x, pc.z, 0.62), (33.4, 4.6, 0.34)):  # pivot screw head and the rear screw
        hy0, hy1 = sorted((yo - s * 0.05, yo + s * 0.32))
        hinge_by_side[s] += cyl_y(hx, hz, hr, hy0, hy1, G_GRIP)
pin = cyl_y(pc.x, pc.z, 0.42, -(ub_y + 0.1), ub_y + 0.1, G_GRIP)  # pivot pin between the plates


def bend(p, side):
    """Bend the point about the y axis past HINGE_BEND_X (up for HINGE_UP=1, down for -1), toeing in towards the front."""
    s = p.x - HINGE_BEND_X
    if s <= 0:
        return p
    h = p.z - HINGE_BEND_Z
    rho = HINGE_BEND_LEN / HINGE_ANGLE
    phi = min(s, HINGE_BEND_LEN) / rho
    k = HINGE_UP
    x = HINGE_BEND_X + (rho - k * h) * math.sin(phi)            # arc around a centre above (up) or below (down)
    z = HINGE_BEND_Z + k * rho - k * (rho - k * h) * math.cos(phi)
    if s > HINGE_BEND_LEN:  # straight beyond the bend zone
        d = s - HINGE_BEND_LEN
        x += d * math.cos(HINGE_ANGLE)
        z += k * d * math.sin(HINGE_ANGLE)
    front_len = (pc.x + pr) - HINGE_BEND_X
    y = p.y - side * HINGE_TOE * min(s / front_len, 1.0)
    return Vector((x, y, z))


for s, faces in hinge_by_side.items():
    for v in {v for f in faces for v in f.verts}:
        v.co = bend(v.co, s)
for v in {v for f in pin for v in f.verts}:
    v.co = bend(v.co, 1 if v.co.y > 0 else -1)
hinge = hinge_by_side[1] + hinge_by_side[-1] + pin
for f in hinge:
    f.normal_update()
new_faces += hinge
hinge_v = {v for f in hinge for v in f.verts}
report["hinge clipping barrel (verts)"] = sum(1 for v in hinge_v if x0 <= v.co.x <= x1 + 0.05
                                              and math.hypot(v.co.y, v.co.z - AXIS_Z) < BARREL_R + 0.16)
tip = bend(Vector((pc.x + pr, ub_y + 0.05, pc.z)), 1)
report["hinge"] = (f"plates at |y| {ub_y + 0.05:.2f}..{ub_y + 0.5:.2f} from x 30.4; bends {math.degrees(HINGE_ANGLE):.0f} deg "
                   f"{'up' if HINGE_UP > 0 else 'down'} "
                   f"from x {HINGE_BEND_X}; front tip now x {tip.x:.2f} z {tip.z:.2f}, inner |y| {tip.y:.2f}")
new_faces = [f for f in set(new_faces) if f.is_valid]

# ---------------------------------------------------------------- 8. rear sight -> small scope
# The flip-up rear sight (aperture loop, its base and spring bits at x -2..3 on top of the rail's rear end) is removed
# and a small scope sits over the rear of the rail: rounded eyepiece, ribbed rear body, a narrow waist, then a flared
# objective bell at the front, on an ACOG-style mount (riser block on a rail clamp with a thumb knob). The rail's rear
# end is rebuilt as a mirror of its front end (8a).
rear_sight = [c for c in islands(bm.verts) if bone_of(c[0]) == G_GRIP and len(c) != 8
              and bounds(c)[0].x >= -2.0 and bounds(c)[1].x <= 3.0 and bounds(c)[0].z >= rail_top - 2.2
              and bounds(c)[1].z > rail_top - 0.8]
rs_n = sum(len(c) for c in rear_sight)
rs_top = max(bounds(c)[1].z for c in rear_sight)
bmesh.ops.delete(bm, geom=[v for c in rear_sight for v in c], context="VERTS")
# the sight's clamp screw, which poked out of both sides of the rail at x ~2.9
sight_screw = [c for c in islands(bm.verts) if bone_of(c[0]) == G_GRIP and bounds(c)[0].x > 2.6
               and bounds(c)[1].x < 3.2 and bounds(c)[1].y > 1.35 and rail_top - 2.0 < bounds(c)[0].z < rail_top]
bmesh.ops.delete(bm, geom=[v for c in sight_screw for v in c], context="VERTS")

# ---------------------------------------------------------------- 8a. the rail starts the way it ends
# Everything of the rail in front of the toothed strip's front end (side strips' ends, the end connector with its latch
# and cross pin) is copied, mirrored about the toothed strip's middle and welded on at its rear end, replacing the
# plain stub the rear sight sat on, so both ends of the rail match.
rail_isl = [c for c in islands(bm.verts) if bone_of(c[0]) == G_GRIP and bounds(c)[0].z >= casing_top - 0.06
            and bounds(c)[1].z <= rail_top + 0.02 and bounds(c)[1].x <= casing_front + 0.01]
teeth = max((c for c in rail_isl if bounds(c)[1].z > rail_top - 0.02 and bounds(c)[0].z > rail_top - 0.9),
            key=lambda c: bounds(c)[1].x - bounds(c)[0].x)
tx0, tx1 = bounds(teeth)[0].x, bounds(teeth)[1].x
mirror_x = (tx0 + tx1) / 2
cut_f, cut_r = tx1 + 0.005, tx0 - 0.005                 # mirror images of each other
new_set = set(new_faces)
# parts wholly in front of the cut, plus the side strips running the full length (the sliced front-sight stump that
# straddles the cut is left out: only a thin sliver of it would come across)
src = [c for c in rail_isl if bounds(c)[0].x > cut_f - 0.02 or (bounds(c)[0].x < cut_r and bounds(c)[1].x > cut_f)]
src_v = [v for c in src for v in c]
src_e = list({e for v in src_v for e in v.link_edges})
src_f = list({f for v in src_v for f in v.link_faces})
dup = bmesh.ops.duplicate(bm, geom=src_v + src_e + src_f)
dup_new = [dup["face_map"][f] for f in src_f if f in new_set]   # copies of front-sight caps stay on the metal slot
dup_geom = dup["geom"]
res = bmesh.ops.bisect_plane(bm, geom=dup_geom, plane_co=(cut_f, 0, 0), plane_no=(1, 0, 0), clear_inner=True)
dup_v = [v for v in {g for g in dup_geom + res["geom"] if isinstance(g, bmesh.types.BMVert)} if v.is_valid]
for v in dup_v:
    v.co.x = 2 * mirror_x - v.co.x
dup_f = list({f for v in dup_v for f in v.link_faces})
bmesh.ops.reverse_faces(bm, faces=dup_f)                # mirroring turned them inside out
for f in dup_f:
    f.normal_update()
new_faces += [f for f in dup_new if f.is_valid]
rear = [v for c in rail_isl if bounds(c)[0].x < cut_r for v in c if v.is_valid]
rear_e = list({e for v in rear for e in v.link_edges})
rear_f = list({f for v in rear for f in v.link_faces})
bmesh.ops.bisect_plane(bm, geom=rear + rear_e + rear_f, plane_co=(cut_r, 0, 0), plane_no=(1, 0, 0), clear_inner=True)
seam = [v for v in bm.verts if abs(v.co.x - cut_r) < 1e-3 and v.co.z > casing_top - 0.1]
n_seam = len(seam)
bmesh.ops.remove_doubles(bm, verts=seam, dist=0.02)
new_faces = [f for f in new_faces if f.is_valid]   # the weld can merge away faces
# the two cross sections do not match everywhere: close what is left open at the seam
seam_open = [e for e in bm.edges if e.is_boundary and all(abs(v.co.x - cut_r) < 1e-3 and v.co.z > casing_top - 0.1
                                                          for v in e.verts)]
seam_fill = bmesh.ops.holes_fill(bm, edges=seam_open, sides=0)["faces"]
for f in seam_fill:
    f.normal_update()
open_seam = sum(1 for e in bm.edges if e.is_boundary and all(abs(v.co.x - cut_r) < 1e-3 and v.co.z > casing_top - 0.1
                                                             for v in e.verts))
report["rail rear end"] = (f"front end (x {cut_f:.2f}..) mirrored about x {mirror_x:.2f} to x "
                           f"{min(v.co.x for v in dup_v if v.is_valid):.2f}..{cut_r:.2f}; {n_seam} seam verts welded, {len(seam_fill)} fill faces, "
                           f"{open_seam} open seam edges; sight screw {sum(len(c) for c in sight_screw)} verts removed")

# At the front, the sliced front-sight stump closes the top of the rail between the toothed strip and the latch; it is
# not mirrored (only a sliver of it would come across), so a short block of the toothed strip's cross section closes
# that gap at the rear instead.
GAP_LEN = 0.62                 # runs slightly under the latch so no slit is left
gap_fill = slab([(tx0 - GAP_LEN, rail_top - 0.77), (tx0, rail_top - 0.77), (tx0, rail_top), (tx0 - GAP_LEN, rail_top)],
                -1.26, 1.26, G_GRIP)

xb, xf, sz = SCOPE_X0, SCOPE_X0 + SCOPE_LEN, SCOPE_AXIS_Z
# Each end is open: a rim, a lens retaining step, then a bore running back into the tube to a closed back wall. The
# bore (the "inside") gets the rail's matte black; a domed glass lens (GLASS_SLOT) sits in the bore just behind the rim,
# so the lens reads as tinted glass with depth behind it.
EYE_R, OBJ_R = 0.74, 1.12            # bore radii behind the lens retaining steps
EYE_LENS_X, OBJ_LENS_X = xb + 0.355, xf - 0.355  # just in front of each retaining step
scope_prof = [
    (xb + 1.4, 0.0), (xb + 1.4, EYE_R), (xb + 0.36, EYE_R), (xb + 0.36, 0.8), (xb + 0.04, 0.82),     # eyepiece bore
    (xb, 0.86), (xb, 0.98), (xb + 0.08, 1.08), (xb + 0.25, 1.14),                                   # eyepiece rim
    (xb + 0.5, 1.15), (xb + 3.4, 1.15), (xb + 3.5, 1.23), (xb + 3.9, 1.23), (xb + 4.0, 1.15),       # body + rib
    (xb + 4.25, 1.15), (xb + 4.9, 0.86), (xb + 6.6, 0.86),                                          # waist
    (xb + 7.6, 1.0), (xb + 8.6, 1.35), (xb + 9.3, 1.5), (xf - 0.3, 1.5),                            # objective bell
    (xf - 0.08, 1.46), (xf, 1.36), (xf, 1.22), (xf - 0.36, 1.2), (xf - 0.36, OBJ_R),                # objective rim
    (xf - 1.9, OBJ_R), (xf - 1.9, 0.0)]                                                             # objective bore
scope_all = lathe(scope_prof, G_GRIP, seg=48, axis_z=sz, sharp_deg=40)
BORES = ((xb + 0.36, xb + 1.4, EYE_R), (xf - 1.9, xf - 0.36, OBJ_R))  # (x from, x to, radius) behind each lens step


def in_bore(v):
    r = math.hypot(v.co.y, v.co.z - sz)
    return any(x0_ - 1e-3 <= v.co.x <= x1_ + 1e-3 and r <= rb + 1e-3 for x0_, x1_, rb in BORES)


scope_bore = [f for f in scope_all if all(in_bore(v) for v in f.verts)]   # the scope's inside
bore_set = set(scope_bore)
scope = [f for f in scope_all if f not in bore_set]


def lens(x_rim, r, dome, facing):
    """Domed glass disc in the bore at x_rim, bulging `dome` towards `facing` (-1 eyepiece, +1 objective)."""
    prof = [(x_rim + facing * dome * (1 - (k / 6) ** 2), r * k / 6) for k in range(7)]
    prof[0] = (prof[0][0], 0.0)
    fs = lathe(prof, G_GRIP, seg=48, axis_z=sz, sharp_deg=80)
    if sum(f.normal.x for f in fs) * facing < 0:   # lathe picks a side for an open disc: face it out of the scope
        for f in fs:
            f.normal_flip()
    return fs


scope_glass = lens(EYE_LENS_X, 0.8, 0.06, -1) + lens(OBJ_LENS_X, 1.2, 0.08, 1)  # sized to the rim wall at the step
# ACOG-style mount: a riser block under the scope's straight body, standing on a rail clamp that wraps the rail's top
# and sides, with a knurled thumb knob on the right and a hex nut on the left.


def slab_yz(pts_yz, x0, x1, bone, bevel=0.0):
    """Polygon in the YZ plane extruded along x (slab() built in swapped axes, then swapped back)."""
    fs = slab(pts_yz, x0, x1, bone, bevel=bevel)
    for v in {v for f in fs for v in f.verts}:
        v.co.x, v.co.y = v.co.y, v.co.x
    bmesh.ops.recalc_face_normals(bm, faces=fs)
    for f in fs:
        f.normal_update()
    return fs


def knob_y(cx, cz, r, y0, y1, bone, ribs=14, rib_depth=0.05):
    """Knurled knob along y: a cylinder whose rim alternates r / r - rib_depth, capped both ends."""
    n = ribs * 2
    rr = [r if i % 2 == 0 else r - rib_depth for i in range(n)]
    a = [bm.verts.new((cx + rr[i] * math.cos(2 * math.pi * i / n), y0, cz + rr[i] * math.sin(2 * math.pi * i / n)))
         for i in range(n)]
    b = [bm.verts.new((v.co.x, y1, v.co.z)) for v in a]
    fs = [bm.faces.new(a), bm.faces.new(list(reversed(b)))]
    fs += [bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i])) for i in range(n)]
    for v in a + b:
        v[deform][bone] = 1.0
    bmesh.ops.recalc_face_normals(bm, faces=fs)
    return fs


mount_faces = []
# The mount sits under the middle of the scope, across the waist. The waist is its narrowest part (r 0.86), so the riser
# is a wide lower block topped by a narrower neck whose top corners meet the waist: everywhere else the tube is wider,
# so the neck's top stays inside it with no gap.
mount_cx = xb + 5.85                                 # middle of the scope's waist
clamp_x0, clamp_x1 = mount_cx - 1.9, mount_cx + 1.9  # on the toothed strip
clamp_top, clamp_bot, jaw_in, jaw_out = rail_top + 0.45, rail_top - 1.05, 1.31, 1.62
mount_faces += slab_yz([(-jaw_out, clamp_bot), (-jaw_in, clamp_bot), (-jaw_in, rail_top + 0.02), (jaw_in, rail_top + 0.02),
                        (jaw_in, clamp_bot), (jaw_out, clamp_bot), (jaw_out, clamp_top - 0.2), (jaw_out - 0.2, clamp_top),
                        (-jaw_out + 0.2, clamp_top), (-jaw_out, clamp_top - 0.2)], clamp_x0, clamp_x1, G_GRIP, bevel=0.05)
blk_x0, blk_x1, blk_w, blk_top = mount_cx - 1.6, mount_cx + 1.6, 1.0, sz - 1.05     # lower block, just under the waist
mount_faces += slab([(blk_x0, clamp_top - 0.05), (blk_x1, clamp_top - 0.05), (blk_x1, blk_top - 0.25),
                     (blk_x1 - 0.25, blk_top), (blk_x0 + 0.25, blk_top), (blk_x0, blk_top - 0.25)],
                    -blk_w, blk_w, G_GRIP, bevel=0.06)
neck_w = 0.7
neck_top = sz - math.sqrt(0.86 ** 2 - neck_w ** 2)
mount_faces += slab([(blk_x0 + 0.35, blk_top - 0.05), (blk_x1 - 0.35, blk_top - 0.05), (blk_x1 - 0.35, neck_top + 0.03),
                     (blk_x0 + 0.35, neck_top + 0.03)], -neck_w, neck_w, G_GRIP, bevel=0.04)
knob_x, knob_z = mount_cx, rail_top - 0.45
mount_faces += knob_y(knob_x, knob_z, 0.55, -jaw_out + 0.02, -jaw_out - 0.6, G_GRIP)         # thumb knob (right)
mount_faces += cyl_y(knob_x, knob_z, 0.4, -jaw_out - 0.58, -jaw_out - 0.7, G_GRIP, seg=28)   # its end cap
mount_faces += cyl_y(knob_x, knob_z, 0.36, jaw_out - 0.02, jaw_out + 0.22, G_GRIP, seg=6)    # hex nut (left)
for s in (1, -1):                                                                           # block cross bolt
    y0_, y1_ = sorted((s * (blk_w - 0.02), s * (blk_w + 0.08)))
    mount_faces += cyl_y(mount_cx, (clamp_top + blk_top) / 2, 0.2, y0_, y1_, G_GRIP, seg=20)
# Scope detail, on top of the unchanged body: a knurled focus ring on the eyepiece body, knurling on the power ring,
# a turret housing round the middle of the waist (over the mount), elevation (top) and windage (right) turrets with
# knurled caps, and a thin seam ring on the objective bell.


def turned(c, axis, prof, ribs=0, depth=0.0, seg=48, bone=G_GRIP):
    """Closed solid of revolution about `axis` ('x', 'y', 'z', or '-y') through c. prof = [(h, r, knurled)];
    knurled rings alternate r / r - depth around the axis (ribs ridges). Rings with r == 0 close to a pole."""
    n = ribs * 2 if ribs else seg
    sgn = -1.0 if axis.startswith("-") else 1.0
    ax = axis[-1]
    rings = []
    for h, r, kn in prof:
        if r <= 1e-6:
            rings.append([None])
            continue
        ring = []
        for i in range(n):
            t = 2 * math.pi * i / n
            rr = r - depth if (kn and i % 2) else r
            a, b, hh = rr * math.cos(t), rr * math.sin(t), sgn * h
            p = {"x": (c.x + hh, c.y + a, c.z + b), "y": (c.x + a, c.y + hh, c.z + b), "z": (c.x + a, c.y + b, c.z + hh)}[ax]
            ring.append(bm.verts.new(p))
        rings.append(ring)
    for k, ring in enumerate(rings):                     # poles
        if ring == [None]:
            h = sgn * prof[k][0]
            p = {"x": (c.x + h, c.y, c.z), "y": (c.x, c.y + h, c.z), "z": (c.x, c.y, c.z + h)}[ax]
            rings[k] = [bm.verts.new(p)]
    fs = []
    for a_, b_ in zip(rings, rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            if len(a_) == 1:
                fs.append(bm.faces.new((a_[0], b_[j], b_[i])))
            elif len(b_) == 1:
                fs.append(bm.faces.new((a_[i], a_[j], b_[0])))
            else:
                fs.append(bm.faces.new((a_[i], a_[j], b_[j], b_[i])))
    for v in {v for f in fs for v in f.verts}:
        v[deform][bone] = 1.0
    bmesh.ops.recalc_face_normals(bm, faces=fs)
    for f in fs:
        f.normal_update()
        f.smooth = not ribs                              # knurling reads crisper flat-shaded
    for e in {e for f in fs for e in f.edges}:
        if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(35):
            e.smooth = False
    return fs


SC = Vector((0.0, 0.0, sz))
detail = []
# focus ring on the eyepiece body (body radius 1.15)
detail += turned(SC + Vector((xb + 0.9, 0, 0)), "x", [(0.0, 1.1, False), (0.0, 1.17, False), (0.08, 1.22, True),
                                                       (1.22, 1.22, True), (1.3, 1.17, False), (1.3, 1.1, False)],
                 ribs=36, depth=0.045)
# knurling over the power ring (rib r 1.23, x xb+3.5..3.9)
detail += turned(SC + Vector((xb + 3.5, 0, 0)), "x", [(0.0, 1.2, False), (0.02, 1.27, True), (0.38, 1.27, True),
                                                       (0.4, 1.2, False)], ribs=40, depth=0.06)
# thin seam rings: behind the eyepiece rim, and on the objective bell (r 1.5)
detail += turned(SC + Vector((xb + 0.55, 0, 0)), "x", [(0.0, 1.12, False), (0.0, 1.18, False), (0.1, 1.18, False),
                                                        (0.1, 1.12, False)])
detail += turned(SC + Vector((xf - 1.35, 0, 0)), "x", [(0.0, 1.47, False), (0.0, 1.54, False), (0.14, 1.54, False),
                                                        (0.14, 1.47, False)])
# turret housing round the waist (r 0.86), centred over the mount
detail += turned(SC + Vector((mount_cx - 0.65, 0, 0)), "x", [(0.0, 0.84, False), (0.0, 0.92, False), (0.12, 1.02, False),
                                                              (1.18, 1.02, False), (1.3, 0.92, False), (1.3, 0.84, False)])
# turrets: a plain base out of the housing, a wider knurled cap, a flat top with a centre screw
turret = [(0.6, 0.0, False), (0.6, 0.4, False), (1.18, 0.4, False), (1.18, 0.5, False), (1.24, 0.54, True),
          (1.52, 0.54, True), (1.58, 0.5, False), (1.58, 0.0, False)]
for axis in ("z", "-y"):
    detail += turned(SC + Vector((mount_cx, 0, 0)), axis, turret, ribs=22, depth=0.05)
    detail += turned(SC + Vector((mount_cx, 0, 0)), axis, [(1.57, 0.0, False), (1.57, 0.16, False), (1.63, 0.16, False),
                                                           (1.63, 0.0, False)], seg=16)
new_faces += detail
report["scope detail"] = f"{len(detail)} faces: focus ring, power ring knurl, 2 seam rings, turret housing, 2 turrets"

new_faces += scope + mount_faces                     # the mount takes the scope body's metal material
report["scope"] = (f"rear sight removed ({rs_n} verts, {len(rear_sight)} parts, was up to z {rs_top:.2f}); scope x {xb}..{xf}, "
                   f"axis z {sz}, objective r 1.5; ACOG-style mount centred at x {mount_cx:.2f}: clamp x "
                   f"{clamp_x0:.2f}..{clamp_x1:.2f} (rail teeth {tx0:.2f}..{tx1:.2f}), neck up to z {neck_top:.2f}")

# ---------------------------------------------------------------- texture the new parts from the nearest original surface
# Per-vertex nearest lookups gave blotchy, stretched texels on the tubes, so every new face gets one UV: the texel of
# the plain left side of the casing, i.e. a flat patch of the same material.
kd = KDTree(len(uv_src))
for i, (p, _) in enumerate(uv_src):
    kd.insert(p, i)
kd.balance()
PLAIN_UV = uv_src[kd.find(Vector((26.0, 2.6, 10.3)))[1]][1]
for f in new_faces + scope_glass:
    for l in f.loops:
        l[uvl].uv = PLAIN_UV

# The scope's bores and the rail's seam fills and gap filler stay on the rifle material (slot 0) and are box-projected into a small square
# in the middle of the UVs of the rail's largest flat side face, so every texture the material reads (diffuse, AO/
# roughness/metal, normal, masks) is the rail's own. A single shared texel would give zero-area UVs, which leaves
# Unreal no tangents for the normal map, and a patch found elsewhere in the texture can differ in the mask texture.
bm.normal_update()  # bm.transform(TO_RIG) left the imported normals in the old frame
rail_parts = [f for f in scope_bore + seam_fill + gap_fill if f.is_valid]
skip = set(rail_parts) | set(new_faces) | set(scope) | set(scope_glass)
rail_sides = [f for f in bm.faces if f.is_valid and f not in skip and f.material_index == 0
              and tx0 + 4.0 < f.calc_center_median().x < tx1 - 1.0 and rail_top - 1.2 < f.calc_center_median().z < rail_top
              and abs(f.normal.y) > 0.95]
rail_face = max(rail_sides, key=lambda f: f.calc_area())
fuv = [l[uvl].uv.copy() for l in rail_face.loops]
uc = sum(fuv, Vector((0.0, 0.0))) / len(fuv)
side = 0.3 * min(max(u.x for u in fuv) - min(u.x for u in fuv), max(u.y for u in fuv) - min(u.y for u in fuv))
span = max(max(v.co[i] for f in rail_parts for v in f.verts) - min(v.co[i] for f in rail_parts for v in f.verts)
           for i in range(3))
lo = Vector([min(v.co[i] for f in rail_parts for v in f.verts) for i in range(3)])
for f in rail_parts:
    f.material_index = 0
    ax = max(range(3), key=lambda i: abs(f.normal[i]))     # project along the face's dominant axis
    a, b = [i for i in range(3) if i != ax]
    for l in f.loops:
        p = l.vert.co - lo
        l[uvl].uv = uc + (Vector((p[a], p[b])) / span - Vector((0.5, 0.5))) * side

# The other new parts get their own material slot (METAL_SLOT, index 1) and the lenses a glass slot (GLASS_SLOT,
# index 2), so Unreal can give them separate materials; the original parts keep slot 0, the rifle material.
for slot in (METAL_SLOT, GLASS_SLOT):
    if slot not in OB.data.materials:
        OB.data.materials.append(bpy.data.materials.get(slot) or bpy.data.materials.new(slot))
metal_idx = list(OB.data.materials.keys()).index(METAL_SLOT)
glass_idx = list(OB.data.materials.keys()).index(GLASS_SLOT)
n_metal = 0
for f in new_faces:
    if f.is_valid:
        f.material_index = metal_idx
        n_metal += 1
for f in scope_glass:
    f.material_index = glass_idx
report["materials"] = (f"slot 0 {OB.data.materials[0].name} (original parts; scope mount + bores box-projected into the UVs of a "
                       f"{rail_face.calc_area():.2f} cm2 rail side face at uv {uc.x:.3f},{uc.y:.3f}, square {side:.4f}; {len(rail_parts)} faces), "
                       f"slot {metal_idx} {METAL_SLOT} ({n_metal} faces), slot {glass_idx} {GLASS_SLOT} "
                       f"({len(scope_glass)} lens faces)")

# ---------------------------------------------------------------- write back
bm.normal_update()
# The mirrored rail end copied the imported custom normals, which are stored relative to each corner's own frame and
# so come out wrong on mirrored geometry: mark its faces so their corners fall back to automatic normals below.
dup_layer = bm.faces.layers.int.new("mirror_dup")
for f in dup_f:
    if f.is_valid:
        f[dup_layer] = 1
bm.transform(TO_RIG.inverted())
bm.to_mesh(OB.data)
bm.free()
OB.data.update()
_me = OB.data
_flags = [0] * len(_me.polygons)
_me.attributes["mirror_dup"].data.foreach_get("value", _flags)
_cn = [tuple(c.vector) for c in _me.corner_normals]
for p in _me.polygons:
    if _flags[p.index]:
        for li in p.loop_indices:
            _cn[li] = (0.0, 0.0, 0.0)         # zero = automatic normal
_me.normals_split_custom_set(_cn)
_me.attributes.remove(_me.attributes["mirror_dup"])
SOCKETS = {  # sockets whose geometry moved (UE socket values: x fwd, y RIGHT, z up, relative to the bone)
    "Muzzle (Barrel)": (round(x1 - CASING_X1, 3), 0.0, round(AXIS_Z - 8.93, 3)),
    "AimSocket (Grip)": (0.0, 0.0, SCOPE_AXIS_Z),  # sight line now runs down the scope axis
}
for k, v in report.items():
    print(f"{k}: {v}")
print("verts", len(OB.data.vertices), "| new socket values:", SOCKETS)


def export():
    """Save SKM_Rifle_Blaster.blend and write SKM_Rifle_Blaster.fbx (armature `Root` = UE's Root bone, no leaf bones)."""
    for pb in ARM.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.ops.wm.save_as_mainfile(filepath=DIR + "SKM_Rifle_Blaster.blend")
    for o in bpy.context.view_layer.objects:
        o.hide_set(False)
        o.select_set(o in (ARM, OB))
    bpy.context.view_layer.objects.active = ARM
    bpy.ops.export_scene.fbx(filepath=DIR + "SKM_Rifle_Blaster.fbx", use_selection=True,
                             object_types={"ARMATURE", "MESH"}, global_scale=1.0, apply_unit_scale=True,
                             add_leaf_bones=False, bake_anim=False, mesh_smooth_type="FACE",
                             use_armature_deform_only=False, primary_bone_axis="Y", secondary_bone_axis="X",
                             axis_forward="-Z", axis_up="Y")
    print("exported; update these sockets in UE:", SOCKETS)
