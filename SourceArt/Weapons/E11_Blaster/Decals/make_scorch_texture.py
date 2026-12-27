"""Generate T_BlasterScorch, the mask texture for the blaster scorch decal.

Every channel is a mask, so import the PNG with sRGB off (TC_Masks):

  R  scorch opacity: an irregular burn with soft radial streaks, solid in the middle.
  G  glow mask: a hot core, 1 at the centre falling to 0 at its ragged edge. The
     material cools the glow by raising a threshold on it, so the glow shrinks
     from the edge inward instead of just dimming.
  B  soot variation: fine noise for the base colour.

Run with any Python that has numpy (Blender's bundled one works):

  "C:/Program Files/Blender Foundation/Blender 5.3/5.3/python/bin/python.exe" make_scorch_texture.py
"""

import os
import struct
import zlib

import numpy as np

SIZE = 512
SEED = 11
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "T_BlasterScorch.png")

rng = np.random.default_rng(SEED)


def value_noise(size, cells):
    """Smooth tileable value noise in [0, 1]: random grid, bicubic-ish (smoothstep) interpolation."""
    grid = rng.random((cells, cells))
    t = np.arange(size) * cells / size
    i0 = np.floor(t).astype(int)
    f = t - i0
    f = f * f * (3 - 2 * f)
    i1 = (i0 + 1) % cells
    a = grid[np.ix_(i0, i0)]
    b = grid[np.ix_(i0, i1)]
    c = grid[np.ix_(i1, i0)]
    d = grid[np.ix_(i1, i1)]
    fx = f[None, :]
    fy = f[:, None]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def fbm(size, base_cells, octaves):
    out = np.zeros((size, size))
    amp, total = 1.0, 0.0
    for o in range(octaves):
        out += amp * value_noise(size, base_cells * 2 ** o)
        total += amp
        amp *= 0.5
    return out / total


def angular_noise(theta, harmonics):
    """Periodic noise around the circle, so the outline has no seam."""
    out = np.zeros_like(theta)
    for k in range(1, harmonics + 1):
        out += rng.normal() / k * np.cos(k * theta + rng.random() * 2 * np.pi)
    return out / np.abs(out).max()


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


# Polar coordinates with r = 1 at the texture edge.
c = (np.arange(SIZE) + 0.5) / SIZE * 2 - 1
x, y = np.meshgrid(c, c)
r = np.hypot(x, y)
theta = np.arctan2(y, x)

grain = fbm(SIZE, 8, 5)
soot = fbm(SIZE, 16, 4)
soot = (soot - soot.min()) / (soot.max() - soot.min())  # B: soot variation, full range

def blur(img, sigma):
    """Gaussian blur through the FFT (the texture is padded by its empty border, so wrap-around is harmless)."""
    f = np.fft.fftfreq(SIZE)
    k = np.exp(-2 * (np.pi * sigma * SIZE) ** 2 * (f[:, None] ** 2 + f[None, :] ** 2))
    return np.real(np.fft.ifft2(np.fft.fft2(img) * k))


# R: the burn, an irregular splat rather than a disc.
# The blast leans one way, as if the bolt came in at an angle: lobes, spray and speckles favour it.
lean = rng.random() * 2 * np.pi
lean_dir = np.array([np.cos(lean), np.sin(lean)])
fine = fbm(SIZE, 24, 4)

def rays(count, width_range, reach_range, spread):
    """Tapering rays from the centre, most of them around the lean direction."""
    out = np.zeros_like(r)
    for _ in range(count):
        a0 = lean + rng.normal(0, spread) if rng.random() < 0.75 else rng.random() * 2 * np.pi
        side = 0.5 + 0.5 * np.cos(a0 - lean)
        width = rng.uniform(*width_range)
        reach = rng.uniform(*reach_range) * (0.7 + 0.6 * side)
        d = np.angle(np.exp(1j * (theta - a0)))  # wrapped angular distance
        taper = np.clip(1 - r / reach, 0, 1)
        out = np.maximum(out, np.exp(-(d / (width * (0.3 + taper))) ** 2) * taper ** 0.7 * rng.uniform(0.6, 1.0))
    return out


# Body: a few overlapping stretched blobs around the hit point, plus thick rays so spikes grow out of it.
body = np.zeros_like(r)
for i in range(6):
    centre = np.zeros(2) if i == 0 else rng.normal(0, 0.08, 2) + lean_dir * rng.uniform(0.0, 0.1)
    radius = rng.uniform(0.11, 0.19)
    stretch = rng.uniform(1.0, 1.8)
    rot = rng.random() * np.pi
    u = (x - centre[0]) * np.cos(rot) + (y - centre[1]) * np.sin(rot)
    v = -(x - centre[0]) * np.sin(rot) + (y - centre[1]) * np.cos(rot)
    body = np.maximum(body, np.exp(-((u / (radius * stretch)) ** 2 + (v / radius) ** 2)))
body = np.maximum(body, rays(28, (0.05, 0.16), (0.4, 0.65), 1.2) * 0.75)
# A sharp, noise-broken edge: the threshold wanders with fine noise, so the outline is torn rather than round.
body = smoothstep(0.34, 0.44, body + 0.25 * (grain - 0.5) + 0.4 * (fine - 0.5))

# Spray: thin streaks reaching further out, broken into dashes, softened like a smear.
spray = rays(40, (0.01, 0.035), (0.45, 0.85), 1.0)
spray *= smoothstep(0.3, 0.6, fine)
smear = np.clip(blur(spray, 0.006) * 1.4, 0, 1)

# Speckles: droplets clustered just outside the body, thinning with distance, more on the leaning side.
specks = np.zeros_like(r)
for _ in range(170):
    a0 = lean + rng.normal(0, 1.1) if rng.random() < 0.65 else rng.random() * 2 * np.pi
    dist = 0.26 + rng.exponential(0.12)
    if dist > 0.8:
        continue
    px, py = dist * np.cos(a0), dist * np.sin(a0)
    size = rng.uniform(0.002, 0.012) * (1.25 - dist)
    specks = np.maximum(specks, smoothstep(size * 1.5, size * 0.5, np.hypot(x - px, y - py)))

# Halo: a soft soot fringe around the body, like smoke settling.
halo = 0.55 * np.clip(blur(body, 0.04) * 1.5, 0, 1) * (0.6 + 0.4 * grain)

scorch = np.maximum.reduce([body, smear * 0.8, specks * 0.9, halo])
scorch *= 0.85 + 0.15 * grain  # mottled char rather than a flat fill
scorch *= 1 - smoothstep(0.86, 0.98, r)  # never touch the texture border

# G: the hot core. A gradient so a rising threshold eats it from the outside in.
core_edge = 0.12 + 0.025 * angular_noise(theta, 7) + 0.03 * (grain - 0.5)
glow = np.clip(1 - r / core_edge, 0, 1)
glow = np.clip(glow + 0.25 * (soot - 0.5) * smoothstep(0.0, 0.3, glow), 0, 1)
glow = glow ** 0.8



def write_png(path, rgba):
    h, w, _ = rgba.shape
    raw = b"".join(b"\x00" + rgba[row].tobytes() for row in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(raw, 9)))
        f.write(chunk(b"IEND", b""))


img = np.stack([scorch, glow, soot, np.ones_like(r)], axis=-1)
write_png(OUT, np.round(img * 255).astype(np.uint8))
print("wrote", OUT)
