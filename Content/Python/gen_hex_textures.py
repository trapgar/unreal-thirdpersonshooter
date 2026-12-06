"""
Generate the flat-top hexagon cell textures used by the belt HUD (W_Belt_Item).

Produces two RGBA PNGs whose alpha carries the shape, white RGB so the widget's
ColorAndOpacity tints them:

    T_UI_Hex_Fill.png     solid hexagon          -> the dark cell backing
    T_UI_Hex_Border.png   hexagon outline ring   -> the white cell border

The hexagon exactly fills the UV box, so a widget sized at the hexagon's natural
1 : 0.866 ratio renders it regular (146x126 for the active cell; the neighbours are
the same widget scaled to 88x76 by a ScaleBox). The border is a true-distance ring,
equally thick on the flat and slanted edges, sized as a fraction of the cell width so
it scales with the cell: BORDER_PX Slate units on the active cell, which renders as
heavy as W_Quickbar's RoundedBox outlines (see BORDER_PX below). The smaller neighbour cells get a
proportionally thinner border, which is what the design wants.

Pure stdlib, no PIL. Runs under any Python 3, including the one Unreal ships at
Engine/Binaries/ThirdParty/Python3/Win64/python.exe - it does not need the editor:

    python Content/Python/gen_hex_textures.py [output_dir]

Then import the PNGs as Texture2D with Compression=UserInterface2D (TC_EditorIcon),
MipGenSettings=NoMipmaps and LODGroup=UI.
"""

import sys
import zlib, struct

W, H = 256, 222
SS = 4                 # supersamples per axis
CELL_W = 146.0         # active cell width in Slate units (W_Belt SizeBox_0)
# W_Quickbar's outlines are RoundedBox Width=2.25, but Slate's rounded-box shader
# centres its 1px AA ramp on the box edge and clips the outer half, so they render
# ~0.5px thinner than nominal. 1.55 was matched against them by measuring the
# integrated brightness across both edges in a PIE capture.
BORDER_PX = 1.55       # Slate units
BORDER = BORDER_PX / CELL_W     # ring thickness in cell-width units

ASPECT = H / W                  # ~0.866, the regular flat-top hexagon's height / width
NX, NY = 0.8660254, 0.5         # unit normal of the slanted edges (30 deg from vertical)
APOTHEM = 0.4330127             # centre-to-edge distance for circumradius 0.5


def sdf(qx, qy):
    """Signed distance (in cell-width units), negative inside the flat-top hexagon
    that exactly fills the UV box. qx, qy are UV offsets from the centre."""
    x, y = abs(qx), abs(qy) * ASPECT    # undo the box's aspect so distances are isotropic
    return max(NX * x + NY * y, y) - APOTHEM


def coverage(px, py, test):
    hits = 0
    for sy in range(SS):
        v = (py + (sy + 0.5) / SS) / H
        for sx in range(SS):
            u = (px + (sx + 0.5) / SS) / W
            if test(sdf(u - 0.5, v - 0.5)):
                hits += 1
    return hits / (SS * SS)


def build(path, test):
    rows = []
    for py in range(H):
        row = bytearray()
        for px in range(W):
            a = int(round(255 * coverage(px, py, test)))
            row += bytes((255, 255, 255, a))
        rows.append(row)
    raw = b"".join(b"\x00" + bytes(r) for r in rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


out = sys.argv[1].rstrip("/\\") + "/" if len(sys.argv) > 1 else "./"
print("T_UI_Hex_Fill.png   %d bytes" % build(out + "T_UI_Hex_Fill.png", lambda d: d <= 0.0))
print("T_UI_Hex_Border.png %d bytes" % build(out + "T_UI_Hex_Border.png", lambda d: -BORDER <= d <= 0.0))
