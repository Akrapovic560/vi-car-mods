"""Lecture des ressources GTA V (PC « legacy ») : .yft (vehicule) et .ytd (textures).

Seul le necessaire a la conversion : squelette, shaders et leurs textures, geometries (avec le vrai
format de sommet), dessins enfants (roues), et images des textures en petite taille.
"""
import io
import struct
from dataclasses import dataclass, field

import numpy as np


def joaat(text):
    h = 0
    for c in text.lower().encode():
        h = (h + c) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= h >> 11
    return (h + (h << 15)) & 0xFFFFFFFF


def segment_size(flags):
    """Taille d'un segment d'apres ses drapeaux RSC7."""
    counts = [(flags >> 27) & 1, (flags >> 26) & 1, (flags >> 25) & 1, (flags >> 24) & 1,
              (flags >> 17) & 0x7F, (flags >> 11) & 0x3F, (flags >> 7) & 0xF, (flags >> 5) & 0x3, (flags >> 4) & 1]
    base = 0x200 << (flags & 0xF)
    return base * sum(c << i for i, c in enumerate(counts))


class Resource:
    """Une ressource RSC7 decompressee : segment systeme (pointeurs 0x5...) et graphique (0x6...)."""

    def __init__(self, rsc7):
        import zlib
        if rsc7[:4] != b"RSC7":
            raise ValueError("pas une ressource RSC7")
        _, sys_flags, gfx_flags = struct.unpack_from("<3I", rsc7, 4)
        data = zlib.decompress(rsc7[16:], -15)
        n = segment_size(sys_flags)
        self.sys, self.gfx = data[:n], data[n:]

    def at(self, ptr):
        """(segment, decalage) d'un pointeur, ou None."""
        kind = ptr >> 28
        if kind == 5:
            return self.sys, ptr & 0x0FFFFFFF
        if kind == 6:
            return self.gfx, ptr & 0x0FFFFFFF
        return None

    def ptr(self, off):
        """Pointeur systeme lu a `off` du segment systeme, rendu en decalage (ou None)."""
        v = struct.unpack_from("<Q", self.sys, off)[0]
        return v & 0x0FFFFFFF if v >> 28 == 5 else None

    def u16(self, off):
        return struct.unpack_from("<H", self.sys, off)[0]

    def u32(self, off):
        return struct.unpack_from("<I", self.sys, off)[0]

    def text(self, off):
        end = self.sys.index(b"\0", off)
        return self.sys[off:end].decode("ascii", "replace")

    def plist(self, off):
        """Liste de pointeurs (pointeur u64, nombre u16) -> decalages."""
        p, n = struct.unpack_from("<QH", self.sys, off)
        if p >> 28 != 5:
            return []
        base = p & 0x0FFFFFFF
        return [self.ptr(base + 8 * i) for i in range(n)]


def quat_matrix(x, y, z, w):
    """Matrice 3x3 (convention ligne : v' = v @ M) d'un quaternion."""
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)],
        [2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)],
        [2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)],
    ])


@dataclass
class Bone:
    name: str
    parent: int
    local: np.ndarray            # 4x4, convention ligne
    world: np.ndarray = None


def read_skeleton(res, skel):
    bones_off = res.ptr(skel + 0x20)
    count = res.u16(skel + 0x5E)
    bones = []
    for i in range(count):
        e = bones_off + i * 0x50
        q = struct.unpack_from("<4f", res.sys, e)
        t = struct.unpack_from("<3f", res.sys, e + 0x10)
        parent = struct.unpack_from("<h", res.sys, e + 0x32)[0]
        name_off = res.ptr(e + 0x38)
        m = np.eye(4)
        m[:3, :3] = quat_matrix(*q)
        m[3, :3] = t
        bones.append(Bone(res.text(name_off) if name_off else f"os_{i}", parent, m))
    for b in bones:
        b.world = b.local if b.parent < 0 else b.local @ bones[b.parent].world
    return bones


# Format des sommets : composants dans cet ordre, type sur 4 bits dans `types`
COMPONENTS = ["position", "weights", "indices", "normal", "colour0", "colour1"] + \
    [f"uv{i}" for i in range(8)] + ["tangent", "binormal"]
TYPE_SIZE = {0: 2, 1: 4, 2: 4, 3: 8, 4: 4, 5: 8, 6: 12, 7: 16, 8: 4, 9: 4, 10: 4}


def vertex_layout(flags, types):
    off, layout = 0, {}
    for i, name in enumerate(COMPONENTS):
        if flags >> i & 1:
            t = types >> (4 * i) & 0xF
            layout[name] = (off, t)
            off += TYPE_SIZE[t]
    return layout, off


@dataclass
class Geometry:
    shader: int                  # indice dans le groupe de shaders
    positions: np.ndarray        # (n, 3)
    normals: np.ndarray          # (n, 3)
    uvs: np.ndarray              # (n, 2) ou None
    bones: np.ndarray            # (n,) indice d'os du squelette
    tris: np.ndarray             # (m, 3)


def read_geometries(res, model, bone_fallback=0):
    geoms = []
    shader_map = res.ptr(model + 0x20)
    binding = res.u32(model + 0x28)
    skinned = (binding >> 8) & 0xFF
    rigid_bone = (binding >> 24) & 0xFF
    for gi, go in enumerate(res.plist(model + 0x08)):
        vb, ib = res.ptr(go + 0x18), res.ptr(go + 0x38)
        stride = res.u16(vb + 0x08)
        count = res.u32(vb + 0x18)
        data = res.ptr(vb + 0x10)
        info = res.ptr(vb + 0x30)
        flags, types = res.u32(info), struct.unpack_from("<Q", res.sys, info + 8)[0]
        layout, size = vertex_layout(flags, types)
        if size != stride:
            raise ValueError(f"format de sommet inattendu ({flags:#x}, {types:#x}) : {size} != {stride}")
        raw = np.frombuffer(res.sys, np.uint8, count * stride, data).reshape(count, stride)

        def floats(name, n):
            off, t = layout[name]
            if t in (5, 6, 7):
                return raw[:, off:off + 4 * n].copy().view(np.float32).reshape(count, n).astype(np.float64)
            if t in (1, 3):
                return raw[:, off:off + 2 * n].copy().view(np.float16).reshape(count, n).astype(np.float64)
            raise ValueError(f"type {t} pour {name}")

        pos = floats("position", 3)
        nrm = floats("normal", 3) if "normal" in layout else np.tile([0, 0, 1.0], (count, 1))
        uvs = floats("uv0", 2) if "uv0" in layout else None
        if skinned and "indices" in layout:
            woff, ioff = layout["weights"][0], layout["indices"][0]
            lane = raw[:, woff:woff + 4].argmax(axis=1)
            local = raw[np.arange(count), ioff + lane].astype(np.int64)
            ids_off, ids_n = res.ptr(go + 0x68), res.u16(go + 0x72)
            table = np.frombuffer(res.sys, np.uint16, ids_n, ids_off) if ids_off and ids_n else None
            bones = table[np.minimum(local, ids_n - 1)].astype(np.int64) if table is not None else local
        else:
            bones = np.full(count, rigid_bone if not skinned else bone_fallback, np.int64)
        n_idx, idx_off = res.u32(ib + 0x08), res.ptr(ib + 0x10)
        tris = np.frombuffer(res.sys, np.uint16, n_idx, idx_off).astype(np.int64).reshape(-1, 3)
        ok = (tris < count).all(1) & (tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])
        nl = np.linalg.norm(nrm, axis=1, keepdims=True)
        nrm = np.where(nl > 1e-6, nrm / np.maximum(nl, 1e-12), [0, 0, 1.0])
        geoms.append(Geometry(res.u16(shader_map + 2 * gi), pos, nrm, uvs, bones, tris[ok]))
    return geoms


@dataclass
class Shader:
    name: int                    # joaat du nom (vehicle_paint1...)
    textures: dict = field(default_factory=dict)   # joaat du parametre -> nom de texture


def read_shaders(res, group):
    shaders = []
    for so in res.plist(group + 0x10):
        params = res.ptr(so + 0x00)
        name = res.u32(so + 0x08)
        n = res.sys[so + 0x10]
        kinds = [res.sys[params + 16 * i] for i in range(n)]
        data_size = sum(16 * k for k in kinds)
        hashes = struct.unpack_from(f"<{n}I", res.sys, params + 16 * n + data_size)
        sh = Shader(name)
        for i, k in enumerate(kinds):
            if k == 0:
                tex = res.ptr(params + 16 * i + 8)
                if tex:
                    name_off = res.ptr(tex + 0x28)
                    if name_off:
                        sh.textures[hashes[i]] = res.text(name_off).lower()
        shaders.append(sh)
    return shaders


@dataclass
class Drawable:
    offset: int
    skeleton: list
    shaders: list
    lods: list                   # [[Geometry...] par niveau]


def read_drawable(res, drw):
    group = res.ptr(drw + 0x10)
    skel = res.ptr(drw + 0x18)
    lods = []
    for lod in range(4):
        lo = res.ptr(drw + 0x50 + lod * 8)
        geoms = []
        if lo:
            for model in res.plist(lo):
                geoms += read_geometries(res, model)
        lods.append(geoms)
    return Drawable(drw, read_skeleton(res, skel) if skel else [], read_shaders(res, group) if group else [], lods)


def read_fragment(res):
    """Le dessin principal et les dessins enfants qui ont de la geometrie (roues...)."""
    main = res.ptr(0x30)
    vft = struct.unpack_from("<Q", res.sys, main)[0]
    children = []
    for off in range(0, len(res.sys) - 8, 16):
        if off != main and struct.unpack_from("<Q", res.sys, off)[0] == vft:
            try:
                d = read_drawable(res, off)
            except (ValueError, struct.error, TypeError):
                continue
            if any(d.lods):
                children.append(d)
    return read_drawable(res, main), children


def embedded_textures(res):
    """Dictionnaire de textures inclus dans un .yft (groupe de shaders du dessin principal)."""
    group = res.ptr(res.ptr(0x30) + 0x10)
    td = res.ptr(group + 0x08) if group else None
    return read_texture_dict(res, td) if td else {}


# --- Textures ---------------------------------------------------------------------------------------------

FOURCC = {0x31545844: ("DXT1", 8), 0x33545844: ("DXT3", 16), 0x35545844: ("DXT5", 16),
          0x31495441: ("ATI1", 8), 0x32495441: ("ATI2", 16), 0x20374342: ("BC7", 16)}
RAW = {21: ("BGRA", 4), 32: ("RGBA", 4), 28: ("A", 1), 50: ("L", 1)}


@dataclass
class Texture:
    name: str
    width: int
    height: int
    levels: int
    fmt: int
    data: tuple                  # (segment, decalage)


def read_texture_dict(res, td):
    out = {}
    for tex in res.plist(td + 0x30):
        name = res.text(res.ptr(tex + 0x28)).lower()
        w, h = res.u16(tex + 0x50), res.u16(tex + 0x52)
        fmt, levels = res.u32(tex + 0x58), res.sys[tex + 0x5D]
        ptr = struct.unpack_from("<Q", res.sys, tex + 0x70)[0]
        where = res.at(ptr)
        if where:
            out[name] = Texture(name, w, h, levels, fmt, where)
    return out


def texture_image(tex, max_size=256):
    """Image RGB (numpy uint8) du plus grand niveau de mip qui tient dans max_size, ou None."""
    from PIL import Image
    if tex.fmt in FOURCC:
        kind, block = FOURCC[tex.fmt]
        size = lambda w, h: max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * block
    elif tex.fmt in RAW:
        kind, px = RAW[tex.fmt]
        size = lambda w, h: w * h * px
    else:
        return None
    seg, off = tex.data
    w, h = tex.width, tex.height
    for _ in range(max(1, tex.levels) - 1):
        if max(w, h) <= max_size:
            break
        off += size(w, h)
        w, h = max(1, w // 2), max(1, h // 2)
    blob = seg[off:off + size(w, h)]
    if len(blob) < size(w, h):
        return None
    if tex.fmt in RAW:
        if kind in ("A", "L"):
            a = np.frombuffer(blob, np.uint8).reshape(h, w)
            return np.repeat(a[:, :, None], 3, 2)
        a = np.frombuffer(blob, np.uint8).reshape(h, w, 4)
        return a[:, :, [2, 1, 0]] if kind == "BGRA" else a[:, :, :3]
    head = bytearray(128)
    struct.pack_into("<4s7I", head, 0, b"DDS ", 124, 0x1007, h, w, len(blob), 0, 1)
    struct.pack_into("<2I", head, 76, 32, 0x4)
    if kind == "BC7":
        struct.pack_into("<4s", head, 84, b"DX10")
        head += struct.pack("<5I", 98, 3, 0, 1, 0)
    else:
        struct.pack_into("<4s", head, 84, kind.encode())
    struct.pack_into("<I", head, 108, 0x1000)
    try:
        img = Image.open(io.BytesIO(bytes(head) + blob)).convert("RGB")
    except Exception:
        return None
    return np.asarray(img)
