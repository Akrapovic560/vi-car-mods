"""Lecture des archives GTA V RPF7 non chiffrees (dlc.rpf des mods, chiffrement "OPEN" ou aucun).

    for path, data in walk(open("dlc.rpf", "rb").read()):
        ...   # path : chemin complet, archives imbriquees comprises ; data : octets du fichier

Les ressources (.yft, .ytd...) sont rendues telles qu'en fichier libre : en-tete RSC7 + donnees.
"""
import struct
import zlib

MAGIC = 0x52504637          # "RPF7"
OPEN = 0x4E45504F           # chiffrement "OPEN" (= aucun)
DIRECTORY = 0x7FFFFF00
BLOCK = 512


def entries(archive):
    """[(chemin, octets)] de tous les fichiers d'une archive RPF7 en memoire."""
    magic, count, names_len, crypto = struct.unpack_from("<4I", archive, 0)
    if magic != MAGIC:
        raise ValueError("pas une archive RPF7")
    if crypto not in (0, OPEN):
        raise ValueError(f"archive chiffree ({crypto:#x}) : non prise en charge")
    table = archive[16:16 + count * 16]
    names = archive[16 + count * 16:16 + count * 16 + names_len]

    def name(offset):
        return names[offset:names.index(b"\0", offset)].decode("utf-8", "replace")

    out = []

    def visit(index, prefix):
        raw = table[index * 16:(index + 1) * 16]
        first, second = struct.unpack_from("<2I", raw, 0)
        if second == DIRECTORY:
            start, n = struct.unpack_from("<2I", raw, 8)
            here = f"{prefix}{name(first)}/" if index else prefix
            for child in range(start, start + n):
                visit(child, here)
            return
        word = struct.unpack_from("<Q", raw, 0)[0]
        offset_name = word & 0xFFFF
        size = (word >> 16) & 0xFFFFFF
        block = (word >> 40) & 0xFFFFFF
        resource = bool(block & 0x800000)
        block &= 0x7FFFFF
        path = prefix + name(offset_name)
        start = block * BLOCK
        if resource:
            sys_flags, gfx_flags = struct.unpack_from("<2I", raw, 8)
            if size == 0xFFFFFF:      # tres gros fichier : sa taille est ecrite dans l'en-tete
                head = archive[start:start + 16]
                size = (head[7] << 0) | (head[14] << 8) | (head[5] << 16) | (head[2] << 24)
            # En-tete RSC7 refait d'apres l'entree (celui de l'archive peut porter la taille)
            version = ((sys_flags >> 28) & 0xF) << 4 | ((gfx_flags >> 28) & 0xF)
            header = struct.pack("<4s3I", b"RSC7", version, sys_flags, gfx_flags)
            out.append((path, header + archive[start + 16:start + size]))
        else:
            real, encrypted = struct.unpack_from("<2I", raw, 8)
            if encrypted:
                raise ValueError(f"{path} est chiffre : non pris en charge")
            data = archive[start:start + (size or real)]
            out.append((path, zlib.decompress(data, -15) if size else data))

    visit(0, "")
    return out


def walk(archive, prefix=""):
    """Comme entries(), en ouvrant aussi les .rpf contenus dans l'archive."""
    for path, data in entries(archive):
        if path.lower().endswith(".rpf") and data[:4] == b"7FPR":
            yield from walk(data, prefix + path + "/")
        else:
            yield prefix + path, data
