"""Dessine le pack hors du jeu, pour le verifier : python render.py <pack> <vida/tools> <image.png>"""
import sys
from pathlib import Path

import numpy as np

import gta5_to_elegy as car

pack, tools, image = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
vida = car.load_vida(tools)
sys.path.insert(0, str(Path(tools) / "check"))
from render import look, write_png  # noqa: E402  (le moteur de rendu de VIda-R34)
import render as raster             # noqa: E402

gpu = (pack / "car" / next(p.name for p in (pack / "car").glob("elegy_hi_gpu0_*.bin"))).read_bytes()
COLOURS = [("paint", (30, 90, 200)), ("door_paint", (30, 90, 200)), ("big", (75, 75, 80)), ("trim", (30, 30, 34)),
           ("door_trim", (45, 45, 50)), ("glass", (150, 200, 220)), ("lamps", (255, 240, 170)), ("lens", (210, 30, 30))]
tris, colours = [], []
slots = [(car.HI[k], c) for k, c in COLOURS] + [(s, (120, 80, 55)) for s in car.HI["interior"]]
for slot, colour in slots:
    t = vida.draw_tris(gpu, *slot)
    if len(t):
        tris.append(t)
        colours.append(np.tile(colour, (len(t), 1)))
tris, colours = np.concatenate(tris), np.concatenate(colours)
# Les roues, que le jeu ajoute : des disques gris, pour juger des passages de roue
for x in (-0.766, 0.766):
    for y in (car.ELEGY_FRONT_Y, car.ELEGY_REAR_Y):
        a = np.linspace(0, 2 * np.pi, 25)
        ring = np.c_[np.full(25, x), y + 0.33 * np.cos(a), car.ELEGY_WHEEL_Z + 0.33 * np.sin(a)]
        disc = np.array([[(x, y, car.ELEGY_WHEEL_Z), ring[i], ring[i + 1]] for i in range(24)])
        tris = np.concatenate([tris, disc])
        colours = np.concatenate([colours, np.tile((110, 110, 110), (24, 1))])

VIEWS = [((-5.5, 4.5, 1.8), 34), ((-7.5, 0.0, 0.5), 34), ((5.0, -5.0, 2.0), 34), ((0.0, 7.0, 0.8), 24)]
shots = []
for eye, fov in VIEWS:
    shot = Path(image).with_suffix(f".{len(shots)}.png")
    raster.render(tris, colours, look(eye, (0, 0, 0.3)), str(shot), W=760, H=460, fov=fov, bg=(200.0, 205.0, 215.0))
    shots.append(shot)
from PIL import Image  # noqa: E402

sheet = Image.new("RGB", (1520, 920))
for i, shot in enumerate(shots):
    sheet.paste(Image.open(shot), ((i % 2) * 760, (i // 2) * 460))
    shot.unlink()
sheet.save(image)
print(f"{len(tris)} triangles -> {image}")
