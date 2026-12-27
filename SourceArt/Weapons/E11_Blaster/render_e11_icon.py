"""Render the E-11's HUD weapon card (Icon/T_UI_WeaponCard_E11_Blaster.png) from its mesh.

    blender -b SourceArt/Weapons/Rifle/SKM_Rifle_Blaster.blend --python SourceArt/Weapons/E11_Blaster/render_e11_icon.py

SKM_Rifle_Blaster.blend is the source of the in-game SKM_E11_Blaster. SK_E11_Blaster.blend, next to this script, is an
earlier design that the game doesn't use.

M_UI_Icon_Base only reads the texture's alpha, so the icon is a white shape on transparency: 512x256 with the barrel
pointing right, like the other weapon cards. A depth render is used to punch out the barrel vents and to cut a thin gap
where one part sits in front of another. The .blend is not saved.
"""
import os

import bpy
import numpy as np
from mathutils import Matrix

W, H, SS = 512, 256, 4  # output size, supersampling
MARGIN = 14             # px left and right of the gun
GAP_PX, GAP_STEP = 3, 0.45    # gap width (output px) and the depth step (cm) that earns one
HOLE_PX, HOLE_STEP = 10, 0.5  # widest hole (output px) and least depth (cm) to punch out

here = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(here, "Icon", "T_UI_WeaponCard_E11_Blaster.png")
depth_path = os.path.join(bpy.app.tempdir, "e11_depth.exr")
os.makedirs(os.path.dirname(out), exist_ok=True)

scene = bpy.context.scene
gun = bpy.data.objects["SKM_Rifle_Blaster"]
for o in bpy.data.objects:
    o.hide_render = o is not gun

# The mesh points down -Y with Z up. Look along +X, at its right side, so the barrel points right.
points = [gun.matrix_world @ v.co for v in gun.data.vertices]
y0, y1 = min(p.y for p in points), max(p.y for p in points)
z0, z1 = min(p.z for p in points), max(p.z for p in points)
cam = bpy.data.objects.new("IconCam", bpy.data.cameras.new("IconCam"))
scene.collection.objects.link(cam)
cam.data.type = "ORTHO"
cam.data.ortho_scale = (y1 - y0) * W / (W - 2 * MARGIN)
cam.data.clip_end = 1000
cam.matrix_world = Matrix(((0, 0, -1, -200), (-1, 0, 0, (y0 + y1) / 2), (0, 1, 0, (z0 + z1) / 2), (0, 0, 0, 1)))
scene.camera = cam

# Emit world X (cm), i.e. depth along the view, into a float image.
mat = bpy.data.materials.new("IconDepth")
mat.use_nodes = True
nt = mat.node_tree
nt.nodes.clear()
geo, sep = nt.nodes.new("ShaderNodeNewGeometry"), nt.nodes.new("ShaderNodeSeparateXYZ")
off = nt.nodes.new("ShaderNodeMath")
off.inputs[1].default_value = 100  # keeps the emission positive
emit, surf = nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial")
nt.links.new(geo.outputs["Position"], sep.inputs[0])
nt.links.new(sep.outputs[0], off.inputs[0])
nt.links.new(off.outputs[0], emit.inputs[0])
nt.links.new(emit.outputs[0], surf.inputs[0])
bpy.context.view_layer.material_override = mat

render = scene.render
render.engine = "CYCLES"
scene.cycles.samples = 1  # one sample per supersampled pixel keeps depth edges hard
scene.cycles.use_denoising = False
render.resolution_x, render.resolution_y, render.resolution_percentage = W * SS, H * SS, 100
render.film_transparent = True
render.image_settings.file_format = "OPEN_EXR"
render.image_settings.color_mode = "RGBA"
render.image_settings.color_depth = "32"
render.filepath = depth_path
bpy.ops.render.render(write_still=True)

img = bpy.data.images.load(depth_path)
px = np.array(img.pixels[:], dtype=np.float32).reshape(H * SS, W * SS, 4)
solid = px[..., 3] > 0.5
FAR = 1000.0
depth = np.where(solid, px[..., 0], FAR)  # smaller = nearer the viewer


def spread(a, r, pick):
    """Min or max of `a` over a disc of radius r."""
    res = a.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                res = pick(res, np.roll(a, (dy, dx), (0, 1)))
    return res


# Gap: a pixel just behind the edge of a nearer part.
gap = depth - spread(depth, GAP_PX * SS, np.minimum) > GAP_STEP
# Hole: a pixel deeper than its surroundings on every side (morphological opening of the depth).
r = HOLE_PX * SS // 2
hole = depth - spread(spread(depth, r, np.minimum), r, np.maximum) > HOLE_STEP

alpha = (solid & ~gap & ~hole).astype(np.float32)
alpha = alpha.reshape(H, SS, W, SS).mean(axis=(1, 3))
rgba = np.ones((H, W, 4), dtype=np.float32)
rgba[..., 3] = alpha
icon = bpy.data.images.new("Icon", W, H, alpha=True)
icon.alpha_mode = "STRAIGHT"
icon.pixels = rgba.ravel()
icon.filepath_raw = out
icon.file_format = "PNG"
icon.save()
print("Wrote", out)
