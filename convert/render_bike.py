"""Dessine un pack moto hors du jeu, pour le verifier : python render_bike.py <pack> <vida/tools> <image.png> [braquage]

Lit les blocs ecrits (page haute et squelette de la racine) ; avec un angle de braquage (degres), tourne
ce que porte la colonne de direction autour de son axe, comme le jeu.
"""
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host6                              # noqa: E402
import gta5_to_manchez as bike            # noqa: E402
from gta5_to_elegy import load_vida       # noqa: E402

pack, tools, image = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
steer = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
vida = load_vida(tools)
sys.path.insert(0, str(Path(tools) / "check"))
import render as raster                  # noqa: E402  (le moteur de rendu de VIda-R34)
from render import look                  # noqa: E402

folder = pack / "bike"


def page(name):
    parts = sorted(folder.glob(f"{name}_*_*.bin"), key=lambda p: int(p.name.split("_")[2]))
    return b"".join(p.read_bytes() for p in parts)


gpu = page("hi_gpu")
skel = host6.Skeleton(bytearray(page("root_cpu")))


def vertices(vb):
    bias = struct.unpack_from("<3f", gpu, vb + 0x60)
    swz, = struct.unpack_from("<I", gpu, vb + 0x6C)
    sc = struct.unpack_from("<3f", gpu, vb + 0x70)
    _, nv = host6.vb_slots(gpu, vb)
    w = np.frombuffer(gpu, np.uint32, nv * 2, vb + 0x80).reshape(-1, 2).astype(np.int64)
    a = sc[0] * (w[:, 0] >> 8) + bias[0]
    b = sc[1] * (((w[:, 1] & 0xFFFF) << 8) | (w[:, 0] & 0xFF)) + bias[1]
    c = sc[2] * (w[:, 1] >> 16) + bias[2]
    return np.c_[c, b, a] if swz == 0 else (np.c_[b, c, a] if swz == 1 else np.c_[a, b, c])


def triangles(ib):
    w0, nt, _ = struct.unpack_from("<3I", gpu, ib)
    nm = w0 & 0x1FFFF
    m = np.frombuffer(gpu, np.uint32, nm * 4, ib + 12).reshape(-1, 4).astype(np.int64)
    pt = np.frombuffer(gpu, np.uint32, nt, ib + 12 + nm * 16).astype(np.int64)
    vi_base = ib + 12 + nm * 16 + nt * 4
    mid = (pt >> 21) & 0x7FF
    bvi = ((m[mid, 0] << 2) & 0x10000) | (m[mid, 1] & 0xFFFF)
    out = []
    for sh in (0, 7, 14):
        idx = bvi + ((pt >> sh) & 0x7F)
        out.append(np.frombuffer(gpu, np.uint16, idx.max() + 1, vi_base)[idx])
    t = np.stack(out, 1).astype(np.int64)
    return t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]


COLOURS = {"lamp_rear": (230, 30, 30), "lamp_front": (255, 245, 190), "drl": (255, 255, 255),
           "glass": (150, 200, 225), "mirror": (150, 200, 225)}
# dessins opaques : couleur de demonstration par numero de materiau (slot 1)
MATERIALS = {bike.PAINT: (200, 200, 205), bike.BLACK: (45, 45, 50), bike.RUBBER: (18, 18, 18),
             bike.GUNMETAL: (95, 95, 100), bike.CHROME: (200, 200, 210), bike.DISC: (150, 150, 150),
             bike.FORK: (205, 160, 60), bike.SEAT: (95, 60, 40)}


def colours_of(name, vb, t):
    if name in COLOURS:
        return np.tile(COLOURS[name], (len(t), 1))
    slots, nv = host6.vb_slots(gpu, vb)
    mat = np.frombuffer(gpu, np.uint8, nv * 4, vb + slots[1][0]).reshape(-1, 4)[:, 3]
    return np.array([MATERIALS.get(int(m), (255, 0, 255)) for m in mat[t[:, 0]]])


steered = set(skel.subtree(skel.index("wheel_turn_lf")))
turn = skel.world(skel.index("wheel_turn_lf"))
axis, pivot = turn[2, :3] / np.linalg.norm(turn[2, :3]), turn[3, :3]
a = np.radians(steer)
K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
R = np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K
tris, colours = [], []
for name, (vb, ib) in bike.HI.items():
    P = vertices(vb)
    bones = host6.vertex_bones(gpu, vb)
    move = np.isin(bones, list(steered))
    P[move] = (P[move] - pivot) @ R.T + pivot
    t = triangles(ib)
    tris.append(P[t])
    colours.append(colours_of(name, vb, t))
tris, colours = np.concatenate(tris), np.concatenate(colours)
# sol de la Manchez (pneus de la physique) et silhouette du pilote (assise, poignees)
g = -0.167 - bike.HOST_TYRE[0]
floor = np.array([[(-0.6, -1.4, g), (0.6, -1.4, g), (0.6, 1.4, g)], [(-0.6, -1.4, g), (0.6, 1.4, g), (-0.6, 1.4, g)]])
tris = np.concatenate([tris, floor])
colours = np.concatenate([colours, np.tile((150, 160, 150), (2, 1))])

VIEWS = [((-4.2, 0.0, 0.25), 30), ((-3.0, 2.6, 1.2), 32), ((2.6, -3.0, 1.3), 32), ((0.0, 4.0, 1.6), 26)]
shots = []
for eye, fov in VIEWS:
    shot = Path(image).with_suffix(f".{len(shots)}.png")
    raster.render(tris, colours, look(eye, (0, 0, 0.15)), str(shot), W=760, H=460, fov=fov, bg=(200.0, 205.0, 215.0))
    shots.append(shot)
from PIL import Image  # noqa: E402

sheet = Image.new("RGB", (1520, 920))
for i, shot in enumerate(shots):
    sheet.paste(Image.open(shot), ((i % 2) * 760, (i // 2) * 460))
    shot.unlink()
sheet.save(image)
print(f"{len(tris)} triangles -> {image}")
