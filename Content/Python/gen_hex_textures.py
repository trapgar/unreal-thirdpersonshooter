"""
Generate the flat-top hexagon cell textures used by the belt HUD (W_Belt_Item).

Produces two RGBA PNGs whose alpha carries the shape, white RGB so the widget's
ColorAndOpacity tints them:

    T_UI_Hex_Fill.png     solid hexagon          -> the dark cell backing
    T_UI_Hex_Border.png   hexagon outline ring   -> the white cell border

The hexagon exactly fills the UV box, so a widget sized at the hexagon's natural
1 : 0.866 ratio (73x63 for the active cell, 44x38 for the neighbours) renders it
regular. Border thickness is in UV units, so it scales with the cell - the smaller
neighbour cells get a proportionally thinner border, which is what the design wants.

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
BORDER_UV = 0.034      # border thickness in UV-x units (~2.5px on a 73px cell)

NX, NY = 0.8944272, 0.4472136   # unit normal of the diagonal edges
R = 0.4472136                   # support distance


def sdf(qx, qy):
    """Negative inside the flat-top hexagon that exactly fills the UV box."""
    diag = NX * abs(qx) + NY * abs(qy) - R
    flat = abs(qy) - 0.5
    return max(diag, flat)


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
print("T_UI_Hex_Border.png %d bytes" % build(out + "T_UI_Hex_Border.png", lambda d: -BORDER_UV <= d <= 0.0))
