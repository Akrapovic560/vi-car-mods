"""Convertit une voiture GTA V (.yft) en pack de remplacement de l'Elegy '90 de GTA VI (Xbox 1.0.2.1).

Ecrit dans les blocs de geometrie de l'Elegy avec les fonctions de VIda-R34
(https://github.com/Zelbrad/VIda-R34, telecharges a part : ils ne sont pas inclus). Ici, rien n'est
propre a une voiture : chaque triangle est classe d'apres son shader, son os et sa place.

levels.rpf est seulement lu.
"""
import argparse
import struct
import sys
import types
import zipfile
import zlib
from collections import defaultdict
from pathlib import Path

import numpy as np

# Blocs de l'Elegy dans levels.rpf : (position, taille decompressee)
PAGES = {
    "elegy_hi_cpu0": (0x1139F54010, 393216), "elegy_mid_cpu0": (0x113A3D4010, 458752),
    "elegy_lo_cpu0": (0x1139C01010, 589824), "elegy_hi_gpu0": (0x1139F706C0, 8650752),
    "elegy_mid_gpu0": (0x113A3F2BE0, 8781824), "elegy_lo_gpu0": (0x1139C38270, 196608),
}
# Table des parents du squelette dans chaque bloc cpu0
SKELETONS = {"elegy_hi_cpu0": 0x2A730, "elegy_mid_cpu0": 0x2F250, "elegy_lo_cpu0": 0x629B0}
# Roues de l'Elegy (m) : voie avant / arriere, essieux, hauteur
ELEGY_FRONT_Y, ELEGY_REAR_Y, ELEGY_HALF_TRACK, ELEGY_WHEEL_Z = 1.311, -1.304, 0.766, -0.027

SHADERS = [f"vehicle_paint{i}" for i in range(1, 10)] + [f"vehicle_paint{i}_enveff" for i in range(1, 10)] + [
    "vehicle_paint3_lvr", "vehicle_vehglass", "vehicle_vehglass_inner", "vehicle_mesh", "vehicle_mesh_enveff",
    "vehicle_mesh2_enveff", "vehicle_interior", "vehicle_interior2", "vehicle_lights", "vehicle_lightsemissive",
    "vehicle_tire", "vehicle_badges", "vehicle_detail", "vehicle_detail2", "vehicle_decal", "vehicle_decal2",
    "vehicle_dash_emissive", "vehicle_emissive_opaque", "vehicle_emissive_alpha", "vehicle_licenseplate",
    "vehicle_shuts", "vehicle_blurredrotor", "vehicle_cloth", "vehicle_generic",
]


def attrs(one, tangent, twelve, three, four, extra=True, last=("0400fb1f", "0100ff1f"), thirteen=None):
    """Octets de materiau d'un sommet, repris de l'Elegy d'origine (valeurs de VIda-R34)."""
    a = {1: one, 11: tangent, 12: twelve, 3: three, 4: four, 14: last[0], 15: last[1]}
    if thirteen or extra:
        a[13] = thirteen or "ffffffff"
    return {k: bytes.fromhex(v) for k, v in a.items()}


PAINT = attrs("fefefe00", "00002020", "2280803f", "5500b61f", "5500b61f", extra=False)
BLACK = attrs("00000009", "00fa93fb", "7180803f", "2600e41f", "5f02af1b")
RUBBER = attrs("0000000c", "d641f1f0", "4180ff96", "fa07740f", "6a14e306")
GRAY = attrs("0000001e", "33ae41f3", "4e80803f", "b806980f", "6301bd1f", last=("0300fb1f", "0100ff1f"))
UNDER = attrs("0d08ea09", "ff1318e0", "6280803f", "c11e780f", "7a007c1f", extra=False)
DASH = attrs("0000052d", "f25b86dd", "0080803f", "41088e1c", "06f1870e")
LEATHER = attrs("00001f2c", "f7a376e0", "0080803f", "ca197b03", "ebf0920e")
GLASS = attrs("65b3ffff", "ff010020", "ffff0001", "a28af53ed048063e", "4012210e",
              last=("f50fd018", "e2065b0d"), thirteen="36000001")
WINDSCREEN = attrs("5d0dffff", "ffe9c02e", "ffff0001", "a5a3023f603d173e", "ba0eeb09",
                   last=("6d0b9a13", "0008a903"), thirteen="35feff00")
HEADLIGHT = attrs("00000017", "e8f9afdf", "0080803f", "6406b40b", "aa00671f",
                  last=("0400fb1f", "00100020"), thirteen="ffff0002")
TAILLIGHT = attrs("0000000b", "1906b0df", "0080803f", "6406b40b", "ab00671f",
                  last=("0400fb1f", "00100020"), thirteen="ffff0002")
LENS = attrs("3fff05ff", "ff0308e0", "0e00006d", "ec03ff13", "9921651d",
             last=("63f7991d", "0100ff1f"), thirteen="6d008000")
FAR_PAINT = attrs("fefefe00", "c5a220df", "1c55ff38", "c8a8da3835f97f3f", "930f7105",
                  last=("7d0c130e", "3a0dee15"), thirteen="ff2a0000")
FAR_DARK = attrs("00000023", "017eaef2", "c38080e2", "9c3c4b3f5098c33d", "cd1cc71a",
                 last=("cd1cc71a", "1c04411d"), thirteen="ff000000")
FAR_GLASS = attrs("687dffff", "f901801f", "ffff0001", "dcd3e43e10bfd43d", "24258d1d",
                  last=("9a135217", "261ca00a"), thirteen="20000003")

MATERIAL = {"paint": PAINT, "black": BLACK, "rubber": RUBBER, "gray": GRAY, "under": UNDER,
            "dash": DASH, "leather": LEATHER}


def load_vida(folder):
    folder = Path(folder)
    if not (folder / "pack_r34_into_elegy.py").is_file():
        sys.exit(f"Outils VIda-R34 introuvables dans {folder} (voir convert/README.md)")
    sys.path.insert(0, str(folder))
    stub = types.ModuleType("grille_lattice")   # propre a la R34, inutile ici
    stub.lattice = None
    sys.modules["grille_lattice"] = stub
    import pack_r34_into_elegy as vida
    for name in SHADERS:
        vida.KNOWN_SH[vida.joaat(name)] = name
    return vida


def extract_pages(level, out):
    out.mkdir(parents=True, exist_ok=True)
    with open(level, "rb") as f:
        for name, (offset, size) in PAGES.items():
            target = out / f"{name}.bin"
            if target.is_file() and target.stat().st_size == size:
                continue
            f.seek(offset)
            data = zlib.decompressobj(15).decompress(f.read(12_000_000))
            if len(data) != size:
                sys.exit(f"{name} : {len(data)} octets au lieu de {size}. Autre version du jeu : abandon.")
            target.write_bytes(data)
            print(f"extrait {name}")


def read_car(mod_zip, model, out):
    """Decompresse le .yft du modele leger depuis le zip du mod (dossier FiveM) ou un dossier."""
    out.mkdir(parents=True, exist_ok=True)
    wanted = f"{model}.yft"
    source = Path(mod_zip)
    if source.is_dir():
        raw = next(source.rglob(wanted)).read_bytes()
    else:
        with zipfile.ZipFile(source) as z:
            names = [n for n in z.namelist() if n.rsplit("/", 1)[-1].lower() == wanted]
            if not names:
                sys.exit(f"{wanted} absent de {source.name} (le mod doit fournir des .yft libres)")
            raw = z.read(names[0])
    if raw[:4] != b"RSC7":
        sys.exit(f"{wanted} n'est pas une ressource GTA V (RSC7)")
    path = out / f"{wanted}.bin"
    path.write_bytes(zlib.decompress(raw[16:], -15))
    return path


def bone_positions(path):
    """Position de chaque os de la voiture source : {nom: [positions]}."""
    buf = path.read_bytes()
    p = lambda o: struct.unpack_from("<Q", buf, o)[0] & 0x0FFFFFFF
    skel = p(p(0x30) + 0x18)
    table, count = p(skel + 0x20), struct.unpack_from("<H", buf, skel + 0x5E)[0]
    local, parent, names = [], [], []
    for i in range(count):
        e = table + i * 0x50
        local.append(np.array(struct.unpack_from("<3f", buf, e + 0x10)))
        parent.append(struct.unpack_from("<h", buf, e + 0x32)[0])
        n = p(e + 0x38)
        names.append(buf[n:buf.find(b"\0", n)].decode("ascii", "replace"))

    def world(i):
        return local[i] + (world(parent[i]) if parent[i] >= 0 else 0)

    found = defaultdict(list)
    for i, name in enumerate(names):
        found[name].append(world(i))
    return found


def fit(vida, bones):
    """Met la voiture a l'echelle pour que ses roues tombent sur celles de l'Elegy."""
    front, rear = bones["wheel_lf"][0], bones["wheel_lr"][0]
    length = (ELEGY_FRONT_Y - ELEGY_REAR_Y) / (front[1] - rear[1])
    width = ELEGY_HALF_TRACK / ((abs(front[0]) + abs(rear[0])) / 2)
    vida.Y_SCALE = length
    vida.X_SCALE = min(width, length * 1.04)
    vida.Z_SCALE = length * 1.015
    vida.Y_SHIFT = (ELEGY_FRONT_Y + ELEGY_REAR_Y) / 2 - length * (front[1] + rear[1]) / 2
    vida.Z_SHIFT = ELEGY_WHEEL_Z - vida.Z_SCALE * front[2]
    print(f"echelle x {vida.X_SCALE:.3f}  y {vida.Y_SCALE:.3f}  z {vida.Z_SCALE:.3f}  "
          f"decalage y {vida.Y_SHIFT:+.3f}  z {vida.Z_SHIFT:+.3f}")


def moved(vida, p):
    return (p[0] * vida.X_SCALE, p[1] * vida.Y_SCALE + vida.Y_SHIFT, p[2] * vida.Z_SCALE + vida.Z_SHIFT)


def classify(vida, bone, c, shader):
    """(famille, detail) d'un triangle, ou None s'il n'est pas repris."""
    x, y, z = c
    if bone.startswith(("hub_", "wheel_", "suspension_")) or "licenseplate" in shader:
        return None   # les roues et la plaque sont celles de GTA VI
    if "badges" in shader or "tire" in shader or "blurredrotor" in shader:
        return None   # logos a texture : ils feraient des carres
    side = "l" if x < 0 else "r"
    lamp = "out" if abs(x) > 0.55 else "in"
    part = {"door_dside_f": vida.B_DOOR_L, "door_pside_f": vida.B_DOOR_R, "bonnet": vida.B_BONNET,
            "boot": vida.B_BOOT, "mod_g": vida.B_BOOT, "steeringwheel": vida.B_STEERING}.get(bone, vida.B_CHASSIS)
    door = part in (vida.B_DOOR_L, vida.B_DOOR_R)
    engine = bone.startswith(("enginebay", "engineblock"))

    if "vehglass" in shader:
        window = {"windscreen": vida.B_WINDSCREEN, "windscreen_r": vida.B_WINDSCREEN_R,
                  "window_lf": vida.B_WIN_LF, "window_rf": vida.B_WIN_RF,
                  "window_lr": vida.B_WIN_LR, "window_rr": vida.B_WIN_RR,
                  "window_lm": vida.B_WIN_LR, "window_rm": vida.B_WIN_RR}.get(bone)
        if window is not None:
            return None if "inner" in shader else ("glass", ("screen" if bone == "windscreen" else "side", window))
        if y > 1.4 and z > 0.15:
            return ("glass", ("side", vida.B_CHASSIS))   # glaces des phares
        if y < -1.6 and z > 0.3 and abs(x) > 0.05:
            return ("lens", ("lens", getattr(vida, f"B_TLG_{side.upper()}_{lamp.upper()}")))
        return ("trim", ("black", part))
    if "lights" in shader:
        if y > 1.4:
            return ("lamp", ("head", getattr(vida, f"B_HL_{side.upper()}_{lamp.upper()}")))
        if y < -1.6:
            if bone.startswith("reversinglight"):
                return ("lamp", ("tail", 0x002E))
            return ("lamp", ("tail", getattr(vida, f"B_TL_{side.upper()}_{lamp.upper()}")))
        return None
    if "paint" in shader:
        if engine or bone == "trunkbay":
            return ("under", ("paint", vida.B_CHASSIS))
        return ("door_paint" if door else "paint", ("paint", part))
    if "dash" in shader or "emissive" in shader or "interior" in shader:
        return ("interior", ("dash", part))
    if engine or bone == "trunkbay":
        return ("engine", ("gray" if bone == "engineblock" else "under", vida.B_CHASSIS))
    if bone == "steeringwheel":
        return ("interior", ("leather", vida.B_STEERING))
    cabin = abs(x) < 0.74 and -1.35 < y < 0.80 and -0.05 < z < 0.86
    if door:
        return ("door_card" if cabin and abs(x) < 0.66 else "door_trim", ("black", part))
    if bone == "mod_w" or cabin and bone in ("chassis", "bodyshell", "door_dside_r", "door_pside_r"):
        return ("interior", ("leather" if z < 0.45 and abs(x) > 0.15 else "dash", vida.B_INTERIOR))
    if bone == "chassis" and z < 0.02:
        return ("under", ("under", vida.B_CHASSIS))
    return ("trim", ("gray" if y > 1.8 and z < 0.12 else "black", part))


def collect(vida, geoms):
    families = defaultdict(lambda: defaultdict(lambda: ([], [], [])))
    names = sorted({g["shader"] for g in geoms})
    for shader in names:
        unit = [g for g in geoms if g["shader"] == shader]
        groups = vida.extract_by_group(unit, lambda g: True, lambda b, c, gi, sh: classify(vida, b, c, sh))
        for (family, detail), mesh in groups.items():
            vida.merge_groups(families[family], {detail: mesh})
    return families


def material(key):
    return MATERIAL[key[0]]


def bone_of(key):
    return key[1]


def pack_lod(vida, gpu, families, plan, label):
    """Remplit les dessins d'un niveau de detail. `plan` donne les dessins et les budgets."""
    def mesh(family, tris, verts=10 ** 6, **kw):
        kw.setdefault("crease_deg", 40.0)
        return vida.simplify_grouped(families[family], tris, verts, bone_of, material, **kw)

    def fit_draw(family, slot, default, tris, verts, **kw):
        kw.setdefault("crease_deg", 40.0)
        vida.pack_fit(gpu, *slot, families[family], tris, verts, bone_of, material, default,
                      f"{label} {family}", **kw)

    fit_draw("paint", plan["paint"], PAINT, *plan["paint_budget"], agg=2)
    fit_draw("door_paint", plan["door_paint"], PAINT, *plan["door_budget"], agg=3)

    # Sous la caisse, moteur et peinture des bacs : le grand dessin, puis le surplus des plastiques
    under = mesh("under", plan["under"], agg=5)
    engine = mesh("engine", plan["engine"], agg=7, keep_border=False)
    base = vida.concat_mesh(under, engine)
    vida.pack_split(gpu, [(*plan["trim"], None, "plastiques"), (*plan["big"], base, "dessous et moteur")],
                    families["trim"], *plan["trim_budget"], bone_of, material, BLACK, f"{label} plastiques", agg=4,
                    crease_deg=40.0)

    door = vida.merge_groups(defaultdict(lambda: ([], [], [])), families["door_trim"])
    vida.merge_groups(door, families["door_card"])
    families["doors"] = door
    fit_draw("doors", plan["door_trim"], BLACK, *plan["door_trim_budget"], agg=4)

    vida.pack_split(gpu, [(*slot, None, f"habitacle {i + 1}") for i, slot in enumerate(plan["interior"])],
                    families["interior"], *plan["interior_budget"], bone_of, material, DASH, f"{label} habitacle",
                    agg=5)

    glass = vida.simplify_grouped(families["glass"], *plan["glass_budget"], bone_of,
                                  lambda k: WINDSCREEN if k[0] == "screen" else GLASS, agg=5)
    lamps = vida.simplify_grouped(families["lamp"], *plan["lamp_budget"], bone_of,
                                  lambda k: HEADLIGHT if k[0] == "head" else TAILLIGHT, agg=7, keep_border=False)
    lens = vida.simplify_grouped(families["lens"], *plan["lens_budget"], bone_of, lambda k: LENS, agg=7,
                                 keep_border=False)
    vida.stock_lamp_transfer(lamps, 0x6E00B0, (vida.B_TL_L_OUT, vida.B_TL_L_IN, vida.B_TL_R_OUT,
                                               vida.B_TL_R_IN, 0x002E), f"{label} feux", only_mat=0x17)
    vida.stock_lamp_transfer(lens, 0x767840, (vida.B_TLG_L_OUT, vida.B_TLG_L_IN, vida.B_TLG_R_OUT,
                                              vida.B_TLG_R_IN), f"{label} glaces de feux")
    for name, m, default in (("glass", glass, GLASS), ("lamps", lamps, HEADLIGHT), ("lens", lens, LENS)):
        if m[2]:
            fit_small(vida, gpu, plan[name], m, default, f"{label} {name}")


def fit_small(vida, gpu, slot, m, default, label):
    """Pour les petits dessins : retire des triangles tant que ca ne tient pas."""
    keep = len(m[2])
    while not vida.mesh_fits(gpu, *slot, vida.sub_mesh(m, range(keep))):
        keep = int(keep * 0.95)
    part = vida.sub_mesh(m, range(keep))
    if keep < len(m[2]):
        print(f"  {label}: {len(m[2]) - keep} triangles de trop, laisses de cote")
    vida.pack_slot(gpu, *slot, part[0], part[1], part[2], part[3], default, part[4], label)


HI = {
    "paint": (0x340880, 0x70EF50), "paint_budget": (26000, 18000),
    "door_paint": (0x6AFA20, 0x7E4570), "door_budget": (5200, 3900),
    "big": (0x000000, 0x5F4C10), "under": 14000, "engine": 12000,
    "trim": (0x4DDC90, 0x77F180), "trim_budget": (30000, 30000),
    "door_trim": (0x56F4A0, 0x7C1F80), "door_trim_budget": (8000, 8500),
    "interior": [(0x423D60, 0x734F50), (0x647430, 0x809E40), (0x7A28B0, 0x82A740), (0x791160, 0x832D00),
                 (0x67BC40, 0x7FBDF0)],
    "interior_budget": (30000, 30000),
    "glass": (0x74E880, 0x8223C0), "glass_budget": (1800, 1650),
    "lamps": (0x6E00B0, 0x8109D0), "lamp_budget": (3100, 3200),
    "lens": (0x767840, 0x8251B0), "lens_budget": (1600, 1600),
}
MID = {
    "paint": (0x3A48B0, 0x6E3610), "paint_budget": (18000, 14500),
    "door_paint": (0x652010, 0x7FA690), "door_budget": (4000, 3100),
    "big": (0x000000, 0x59C070), "under": 9000, "engine": 6000,
    "trim": (0x4DA140, 0x78B4A0), "trim_budget": (18000, 20000),
    "door_trim": (0x555B20, 0x7F3E10), "door_trim_budget": (3800, 4400),
    "interior": [(0x45D6D0, 0x75FA80), (0x6C27F0, 0x820890), (0x798DD0, 0x8465B0), (0x7B02C0, 0x8584B0),
                 (0x69F350, 0x81BEA0)],
    "interior_budget": (14000, 14000),
    "glass": (0x74D7C0, 0x833970), "glass_budget": (1300, 1150),
    "lamps": (0x713590, 0x835B80), "lamp_budget": (1200, 1350),
    "lens": (0x76EB00, 0x849730), "lens_budget": (850, 950),
}


def pack_mid_far(vida, gpu, families):
    """Deuxieme niveau du bloc mid (voiture a distance moyenne)."""
    def put(family_list, slot, tris, verts, default, label):
        groups = defaultdict(lambda: ([], [], []))
        for family in family_list:
            vida.merge_groups(groups, families[family])
        vida.pack_fit(gpu, *slot, groups, tris, verts, bone_of, material, default, f"MID-2 {label}", agg=8)

    put(["paint"], (0x5DD840, 0x800DB0), 3700, 3900, PAINT, "peinture")
    put(["trim"], (0x619850, 0x811FF0), 2500, 3500, BLACK, "plastiques")
    put(["under", "interior"], (0x2B47B0, 0x73B080), 8000, 11000, UNDER, "dessous et habitacle")
    put(["door_paint"], (0x7A5AC0, 0x84F030), 650, 700, PAINT, "portes")
    put(["door_trim"], (0x727720, 0x842FD0), 700, 1100, BLACK, "garnitures de portes")
    for family, slot, tris, verts, attr, label in (
            ("glass", (0x7ED3F0, 0x85E2F0), 360, 400, GLASS, "vitres"),
            ("lamp", (0x7D15A0, 0x85CD80), 360, 480, TAILLIGHT, "feux"),
            ("lens", (0x7DFB50, 0x85ED50), 320, 440, LENS, "glaces de feux")):
        m = vida.simplify_grouped(families[family], tris, verts, bone_of, lambda k: attr, agg=9, keep_border=False)
        if m[2]:
            fit_small(vida, gpu, slot, m, attr, f"MID-2 {label}")


def pack_far(vida, gpu, geoms, families):
    body = vida.extract_by_group(
        geoms, lambda g: True,
        lambda b, c, gi, sh: None if b.startswith(("hub_", "wheel_")) or "glass" in sh
        else ("paint" if "paint" in sh else "dark"))
    far = vida.simplify_grouped(body, 1700, 2000, lambda k: vida.B_CHASSIS,
                                lambda k: FAR_PAINT if k == "paint" else FAR_DARK, agg=9, keep_border=False)
    fit_small(vida, gpu, (0x000000, 0x027330), far, FAR_PAINT, "LO caisse")
    for slot, family, attr, bone, tris, verts in (((0x02AA20, 0x02CB20), "glass", FAR_GLASS, vida.B_WINDSCREEN, 66, 92),
                                                  ((0x02C230, 0x02CD30), "lens", LENS, None, 16, 40)):
        m = vida.simplify_grouped(families[family], tris, verts, bone_of if bone is None else (lambda k: bone),
                                  lambda k: attr, agg=9, keep_border=False)
        if m[2]:
            fit_small(vida, gpu, slot, m, attr, f"LO {family}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--mod", required=True, help="zip du mod (ou dossier) contenant <modele>.yft")
    ap.add_argument("--model", required=True, help="nom du modele, ex. m3g80")
    ap.add_argument("--level", required=True, help="levels.rpf du jeu (lecture seule)")
    ap.add_argument("--vida", required=True, help="dossier tools de VIda-R34")
    ap.add_argument("--work", required=True, help="dossier de travail")
    ap.add_argument("--out", required=True, help="dossier du pack (patches.txt)")
    a = ap.parse_args()

    vida = load_vida(a.vida)
    work, out = Path(a.work), Path(a.out).resolve()
    stock = work / "elegy"
    extract_pages(a.level, stock)
    car = read_car(a.mod, a.model, work / a.model)
    bones = bone_positions(car)
    fit(vida, bones)

    vida.WORK_ELEGY = stock
    vida.LEVELS_RPF = Path(a.level)
    vida.MODS_OUT_DIR = out / "car" / "mods"
    vida.WHEEL_SCALE = 1.06
    vida.HEADLIGHT_PITCH_DEG = -1.5
    (out / "car").mkdir(parents=True, exist_ok=True)

    near = vida.load_r34_geoms(car, lod_idx=0)
    pages = {}
    for name, plan, label in (("elegy_hi_gpu0", HI, "HI"), ("elegy_mid_gpu0", MID, "MID-1")):
        print(f"\n=== {name} ===")
        gpu = bytearray((stock / f"{name}.bin").read_bytes())
        vida.collapse_all_vbs_raw(gpu)
        families = collect(vida, near)
        pack_lod(vida, gpu, families, plan, label)
        if name == "elegy_mid_gpu0":
            pack_mid_far(vida, gpu, collect(vida, vida.load_r34_geoms(car, lod_idx=1)))
        pages[name] = gpu

    print("\n=== elegy_lo_gpu0 ===")
    gpu = bytearray((stock / "elegy_lo_gpu0.bin").read_bytes())
    vida.collapse_all_vbs_raw(gpu)
    far = vida.load_r34_geoms(car, lod_idx=3)
    pack_far(vida, gpu, far, collect(vida, vida.load_r34_geoms(car, lod_idx=2)))
    pages["elegy_lo_gpu0"] = gpu

    lines = [f"# Pack VI Car Mods : {a.model} sur l'Elegy '90 (GTA VI Xbox 1.0.2.1)"]

    def add(name, data):
        file = f"{name}_{a.model}.bin"
        (out / "car" / file).write_bytes(data)
        lines.append(f"levels.rpf\t{PAGES[name][0]:#x}\t{len(data)}\tcar\\{file}")

    for name, data in pages.items():
        add(name, data)

    # Squelettes : feux arriere aux places de ceux de la voiture
    def centre(family_bone):
        pts = [p for (kind, b), (verts, _, _) in collect(vida, near)["lamp"].items() if b == family_bone for p in verts]
        return tuple(float(c) for c in (np.min(pts, 0) + np.max(pts, 0)) / 2) if pts else None

    lights = {}
    for bone, twin in ((0x140, None), (0x142, 0x086), (0x144, 0x088), (0x146, None)):
        where = centre(bone)
        if where:
            lights[bone] = where
            if twin:
                lights[twin] = where
    if len(lights) == 6:
        for name, parents in SKELETONS.items():
            patched = work / a.model / f"{name}_patched.bin"
            vida.patch_elegy_skeleton_cpu0(stock / f"{name}.bin", patched, parents, extra=lights)
            add(name, patched.read_bytes())
    else:
        print("feux arriere non trouves : squelettes inchanges")

    # Pieces de tuning et second bloc de l'Elegy : effaces
    index = vida.MODS_OUT_DIR / "mods_patch_lines.txt"
    index.unlink(missing_ok=True)
    for line in vida.collapse_all_elegy_mods_and_gpu1():
        archive, offset, size, path = line.split("\t")
        lines.append(f"{archive}\t{offset}\t{size}\tcar\\mods\\{Path(path).name}")
    index.unlink(missing_ok=True)

    (out / "patches.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"\nPack ecrit : {out / 'patches.txt'} ({len(lines) - 1} blocs)")


if __name__ == "__main__":
    main()
