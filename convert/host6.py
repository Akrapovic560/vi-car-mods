"""Pages d'un vehicule de GTA VI (Xbox 1.0.2.1) dans levels.rpf : lecture, squelette, dessins.

Une page est faite d'un ou plusieurs blocs zlib consecutifs ; chaque bloc est remplace a part
(patches.txt : position du bloc, taille decompressee, fichier).
"""
import re
import struct
import zlib
from pathlib import Path

import numpy as np

ZLIB = re.compile(rb"\x78[\x01\x5e\x9c\xda]")


class Page:
    """Blocs `offsets` de levels.rpf mis bout a bout."""

    def __init__(self, level, offsets):
        self.offsets = list(offsets)
        self.parts = []
        with open(level, "rb") as f:
            for off in self.offsets:
                f.seek(off)
                self.parts.append(zlib.decompressobj(15).decompress(f.read(12_000_000)))
        self.sizes = [len(p) for p in self.parts]
        self.data = bytearray(b"".join(self.parts))

    def split(self):
        """[(position du bloc, contenu)] du contenu actuel."""
        out, pos = [], 0
        for off, n in zip(self.offsets, self.sizes):
            out.append((off, bytes(self.data[pos:pos + n])))
            pos += n
        return out


def chunks(level, start, end):
    """Tous les blocs zlib de [start, end) : [(position, contenu)]."""
    with open(level, "rb") as f:
        f.seek(start)
        buf = f.read(end - start + 12_000_000)
    pos, out = 0, []
    while pos < end - start:
        m = ZLIB.search(buf, pos)
        if not m or m.start() >= end - start:
            break
        s = m.start()
        d = zlib.decompressobj(15)
        try:
            data = d.decompress(buf[s:s + 12_000_000])
            if d.eof and len(data) >= 512:
                out.append((start + s, data))
                pos = s + max(1, len(buf[s:s + 12_000_000]) - len(d.unused_data))
                continue
        except zlib.error:
            pass
        pos = s + 1
    return out


def quat_to_m3(x, y, z, w):
    """Rotation d'un quaternion, convention ligne (v' = v @ M)."""
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)],
        [2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)],
        [2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)],
    ])


def m3_to_quat(m):
    """Inverse de quat_to_m3 (matrice de rotation pure)."""
    r = m.T   # convention colonne
    t = np.trace(r)
    if t > 0:
        s = np.sqrt(t + 1) * 2
        w, x, y, z = 0.25 * s, (r[2, 1] - r[1, 2]) / s, (r[0, 2] - r[2, 0]) / s, (r[1, 0] - r[0, 1]) / s
    elif r[0, 0] > r[1, 1] and r[0, 0] > r[2, 2]:
        s = np.sqrt(1 + r[0, 0] - r[1, 1] - r[2, 2]) * 2
        w, x, y, z = (r[2, 1] - r[1, 2]) / s, 0.25 * s, (r[0, 1] + r[1, 0]) / s, (r[0, 2] + r[2, 0]) / s
    elif r[1, 1] > r[2, 2]:
        s = np.sqrt(1 + r[1, 1] - r[0, 0] - r[2, 2]) * 2
        w, x, y, z = (r[0, 2] - r[2, 0]) / s, (r[0, 1] + r[1, 0]) / s, 0.25 * s, (r[1, 2] + r[2, 1]) / s
    else:
        s = np.sqrt(1 + r[2, 2] - r[0, 0] - r[1, 1]) * 2
        w, x, y, z = (r[1, 0] - r[0, 1]) / s, (r[0, 2] + r[2, 0]) / s, (r[1, 2] + r[2, 1]) / s, 0.25 * s
    q = np.array([x, y, z, w])
    return q / np.linalg.norm(q)


class Skeleton:
    """Squelette d'une page cpu : os de 0x50 octets, matrices locales (DEF) et inverses (INV)."""

    def __init__(self, buf):
        self.buf = buf
        p = buf.find(struct.pack("<Q", 0x50000110))
        if p < 0:
            raise ValueError("pas de squelette dans cette page")
        w = [struct.unpack_from("<Q", buf, p - 0x20 + 8 * k)[0] & 0x0FFFFFFF for k in range(9)]
        self.bones_off, self.inv_off, self.def_off, self.par_off = w[4], w[5], w[6], w[7]
        self.count = (self.def_off - self.bones_off) // 0x50
        if self.inv_off != self.def_off + self.count * 0x40:
            raise ValueError("squelette inattendu")
        self.parent = list(struct.unpack_from(f"<{self.count}h", buf, self.par_off))
        self.names = []
        for i in range(self.count):
            e = self.entry(i)
            o = struct.unpack_from("<Q", buf, e + 0x30)[0] & 0x0FFFFFFF
            self.names.append(buf[o:buf.index(b"\0", o)].decode("ascii"))
            if struct.unpack_from("<h", buf, e + 0x46)[0] != self.parent[i]:
                raise ValueError("table des parents incoherente")

    def entry(self, i):
        return self.bones_off + i * 0x50

    def index(self, name):
        return self.names.index(name)

    def _m4(self, base, i):
        raw = np.array(struct.unpack_from("<16f", self.buf, base + i * 0x40), dtype=np.float64).reshape(4, 4)
        m = np.eye(4)
        m[:, :3] = raw[:, :3]
        return m, raw[:, 3].copy()

    def _put(self, base, i, m, w):
        out = m.copy()
        out[:, 3] = w
        struct.pack_into("<16f", self.buf, base + i * 0x40, *[float(v) for v in out.reshape(16)])

    def local(self, i):
        return self._m4(self.def_off, i)[0]

    def world(self, i):
        return np.linalg.inv(self._m4(self.inv_off, i)[0])

    def children(self, i):
        return [c for c in range(self.count) if self.parent[c] == i]

    def subtree(self, i):
        out, todo = [], [i]
        while todo:
            b = todo.pop()
            out.append(b)
            todo.extend(self.children(b))
        return out

    def reparent(self, i, p):
        """Rattache l'os i a l'os p (table des parents et fiche de l'os). Sa matrice monde est a redonner a
        set_worlds. p doit venir avant i : le jeu calcule les os dans l'ordre."""
        if not 0 <= p < i:
            raise ValueError("le nouveau parent doit preceder l'os")
        self.parent[i] = p
        struct.pack_into("<h", self.buf, self.par_off + 2 * i, p)
        struct.pack_into("<h", self.buf, self.entry(i) + 0x46, p)

    def set_worlds(self, worlds):
        """Nouvelles matrices monde {os: 4x4} ; les autres os gardent leur matrice locale.
        Ecrit DEF, INV et la pose par defaut (quaternion, translation, echelle) de l'os."""
        current = {i: self.world(i) for i in range(self.count)}
        target = {}
        for i in range(self.count):   # les parents viennent avant leurs enfants
            if i in worlds:
                target[i] = worlds[i]
            else:
                p = self.parent[i]
                target[i] = self.local(i) @ (target[p] if p >= 0 else np.eye(4))
        for i in range(self.count):
            p = self.parent[i]
            loc = target[i] @ np.linalg.inv(target[p]) if p >= 0 else target[i]
            m, w = self._m4(self.def_off, i)
            self._put(self.def_off, i, loc, w)
            _, w = self._m4(self.inv_off, i)
            self._put(self.inv_off, i, np.linalg.inv(target[i]), w)
            scale = np.linalg.norm(loc[:3, :3], axis=1)
            rot = loc[:3, :3] / scale[:, None]
            e = self.entry(i)
            struct.pack_into("<4f", self.buf, e, *[float(v) for v in m3_to_quat(rot)])
            struct.pack_into("<3f", self.buf, e + 0x10, *[float(v) for v in loc[3, :3]])
            old = struct.unpack_from("<3f", self.buf, e + 0x20)
            if not np.allclose(scale, 1, atol=1e-5) or not np.allclose(old, 1, atol=1e-5):
                struct.pack_into("<3f", self.buf, e + 0x20, *[float(v) for v in scale])
        return {i: target[i] for i in range(self.count) if not np.allclose(target[i], current[i], atol=1e-6)}


class Draws:
    """Table des dessins d'une page (cpu) dont la geometrie est dans `gpu`."""

    def __init__(self, cpu, gpu):
        self.cpu, self.gpu = cpu, gpu
        vbp = [c for c in range(0, len(cpu) - 8, 8) if self._is_vb(self._p6(c))]
        if not vbp:
            raise ValueError("aucun dessin")
        vb_tab = vbp[0]
        n = (vbp[-1] - vb_tab) // 0xA0 + 1
        score = lambda c: sum(1 for k in range(n) if self._p6(c + k * 0x60) is not None
                              and not self._is_vb(self._p6(c + k * 0x60)))
        ib_tab = max(range(0, vb_tab, 8), key=score) if score(max(range(0, vb_tab, 8), key=score)) == n else None
        self.list = []
        for k in range(n):
            vb = self._p6(vb_tab + k * 0xA0)
            ib = self._p6(ib_tab + k * 0x60) if ib_tab is not None else None
            self.list.append((vb, ib))

    def _p6(self, c):
        if c < 0 or c + 8 > len(self.cpu):
            return None
        v, = struct.unpack_from("<Q", self.cpu, c)
        return v & 0x0FFFFFFF if v >> 28 == 6 and (v & 0x0FFFFFFF) < len(self.gpu) else None

    def _is_vb(self, g):
        return g is not None and self.gpu[g:g + 4] == b"\x42\x40\x00\x00"


def vb_slots(gpu, vb):
    """{slot: (decalage, pas)} et nombre de sommets d'un VB."""
    hdr = struct.unpack_from("<20I", gpu, vb)
    slots = sorted([(i, (x >> 8) * 2) for i, x in enumerate(hdr[:18]) if x], key=lambda t: t[1])
    nv = (slots[1][1] - 0x80) // 8
    out = {}
    for j, (idx, off) in enumerate(slots):
        st = (slots[j + 1][1] - off) // nv if j + 1 < len(slots) else (8 if idx == 17 else 4)
        out[idx] = (off, st)
    return out, nv


def vertex_bones(gpu, vb):
    """Os de chaque sommet (slot 8, sinon slot 17 rigide), -1 si inconnu."""
    slots, nv = vb_slots(gpu, vb)
    if 8 in slots:
        off, st = slots[8]
        return np.array([gpu[vb + off + v * st] if st == 1 else struct.unpack_from("<H", gpu, vb + off + v * st)[0]
                         for v in range(nv)])
    if 17 in slots:
        off, st = slots[17]
        u = [struct.unpack_from("<H", gpu, vb + off + v * 8)[0] for v in range(nv)]
        return np.array([x & 0x7FFF if x & 0x8000 else -1 for x in u])
    return np.full(nv, -1)


def materials(gpu, draws):
    """Echantillons de materiaux : {(id, disposition des slots): attributs} pris sur des sommets d'origine.
    Pour chaque materiau, le sommet le plus proche de la mediane de ses coordonnees de texture."""
    samples = {}
    for vb, ib in draws:
        if vb is None:
            continue
        slots, nv = vb_slots(gpu, vb)
        if 1 not in slots:
            continue
        layout = tuple(sorted((k, st) for k, (o, st) in slots.items()))
        o1 = slots[1][0]
        mats = np.array([gpu[vb + o1 + v * 4 + 3] for v in range(nv)])
        bones = vertex_bones(gpu, vb)
        for m in np.unique(mats):
            idx = np.nonzero(mats == m)[0]
            uv = []
            for v in idx:
                row = []
                for s in (3, 4):
                    if s in slots:
                        o, st = slots[s]
                        row += struct.unpack_from(f"<{st // 2}H", gpu, vb + o + v * st)
                uv.append(row)
            uv = np.array(uv, dtype=np.float64)
            best = idx[np.argmin(np.abs(uv - np.median(uv, axis=0)).sum(1))] if len(uv) else idx[0]
            attrs = {}
            for s, (o, st) in slots.items():
                if s in (1, 3, 4, 12, 13, 14, 15):
                    attrs[s] = bytes(gpu[vb + o + best * st: vb + o + (best + 1) * st])
            key = (int(m), layout)
            if key not in samples or len(idx) > samples[key][1]:
                samples[key] = (attrs, len(idx), bones[best])
    return samples


def write_pages(pages, folder, tag, lines):
    """Ecrit les blocs modifies d'un ensemble de pages et leurs lignes de patches.txt."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, page in pages.items():
        for k, (off, data) in enumerate(page.split()):
            file = folder / f"{name}_{k}_{tag}.bin"
            file.write_bytes(data)
            lines.append(f"levels.rpf\t{off:#x}\t{len(data)}\t{folder.name}\\{file.name}")
