"""Triangles vus de l'exterieur : la moto regardee de nombreuses directions, z-buffer par points.

Un dessin de GTA VI garde au plus 65 535 sommets : ce qui ne se voit jamais (dessous de la carrosserie,
moteur cache, faces internes) prend la place de ce qui se voit. Chaque triangle est echantillonne en
points ; vus d'une direction, les points des surfaces opaques remplissent un z-buffer, et un point est vu
s'il est devant (a `eps` pres). Un trou entre les points d'un ecran laisse voir derriere : l'erreur garde
des triangles, elle n'en retire jamais un visible.
"""
import numpy as np


def directions(n):
    """n directions reparties sur la sphere (spirale de Fibonacci)."""
    k = np.arange(n) + 0.5
    z = 1 - 2 * k / n
    r = np.sqrt(1 - z * z)
    a = np.pi * (1 + 5 ** 0.5) * k
    return np.c_[r * np.cos(a), r * np.sin(a), z]


def samples(T, spacing):
    """Points sur les triangles T (n, 3, 3) : centre et sommets ramenes vers lui, plus des points
    interieurs selon l'aire. Renvoie (points, triangle de chaque point)."""
    area = 0.5 * np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
    centre = T.mean(1)
    pts = [centre] + [centre + 0.8 * (T[:, j] - centre) for j in range(3)]
    owner = [np.arange(len(T))] * 4
    extra = np.minimum(np.ceil(area / spacing ** 2).astype(np.int64), 400)
    idx = np.repeat(np.arange(len(T)), extra)
    if len(idx):
        rng = np.random.default_rng(7)
        u, v = rng.random(len(idx)), rng.random(len(idx))
        flip = u + v > 1
        u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
        A = T[idx]
        pts.append(A[:, 0] + u[:, None] * (A[:, 1] - A[:, 0]) + v[:, None] * (A[:, 2] - A[:, 0]))
        owner.append(idx)
    return np.concatenate(pts), np.concatenate(owner)


def visible(poses, opaque, n_dirs=160, pixel=0.004, spacing=0.0025, eps=0.006):
    """poses : liste de tableaux (n, 3, 3) des memes triangles dans plusieurs positions (direction braquee...).
    opaque : (n,) booleen, les triangles qui cachent (pas les vitres). Renvoie (n,) : vu au moins une fois."""
    n = len(poses[0])
    seen = np.zeros(n, bool)
    for T in poses:
        P, owner = samples(T, spacing)
        occ = opaque[owner]
        for d in directions(n_dirs):
            u = np.cross(d, [0.0, 0.0, 1.0] if abs(d[2]) < 0.9 else [1.0, 0.0, 0.0])
            u /= np.linalg.norm(u)
            v = np.cross(d, u)
            x, y, z = P @ u, P @ v, P @ d
            ix = ((x - x.min()) / pixel).astype(np.int64)
            iy = ((y - y.min()) / pixel).astype(np.int64)
            cell = ix * (iy.max() + 1) + iy
            depth = np.full(cell.max() + 1, np.inf)
            np.minimum.at(depth, cell[occ], z[occ])
            hit = z <= depth[cell] + eps
            seen[owner[hit]] = True
    return seen
