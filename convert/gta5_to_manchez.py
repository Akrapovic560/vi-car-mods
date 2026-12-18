"""Convertit une moto GTA V (.yft) en pack de remplacement de la Manchez de GTA VI (Xbox 1.0.2.1).

La moto est posee sur la Manchez : memes essieux (hauteur), selle et poignees a leur place, roues de la
moto dessinees a la place de celles du jeu, direction et bras oscillant regles sur ceux de la moto.
Les fonctions d'ecriture de geometrie sont celles de VIda-R34 (https://github.com/Zelbrad/VIda-R34,
telechargees a part : elles ne sont pas incluses).

levels.rpf est seulement lu.
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import visibility                         # noqa: E402
import gta5          # noqa: E402
import host6         # noqa: E402
import rpf7          # noqa: E402
from gta5_to_elegy import load_vida   # noqa: E402

# --- La Manchez dans levels.rpf ----------------------------------------------------------------------------
# Blocs de chaque page (position du bloc zlib) et leurs tailles decompressees, pour verifier la version du jeu
PAGES = {
    "root_cpu": ((0x1182B6A010, 0x1182B74CD0), (131072, 46832)),
    "lo_gpu": ((0x1182B78E50,), (196608,)),
    "hi_cpu": ((0x1182E78010, 0x1182E82FF0), (131072, 36976)),
    "hi_gpu": ((0x1182E84F30, 0x1183064F10), (5046272, 36368)),
    "mid_cpu": ((0x118306A010, 0x11830776E0), (196608, 8384)),
    "mid_gpu": ((0x1183077F20, 0x11831867D0), (2818048, 23872)),
}
# Tous les blocs de la Manchez (pieces de tuning comprises) : de sa page racine a celle de la moto suivante
RANGE = (0x1182B6A010, 0x11833E5010)
# Rayon des pneus de la Manchez (physique) : avant, arriere
HOST_TYRE = (0.331, 0.321)

# Materiaux de GTA VI : bibliotheque commune a tous les vehicules (ids de VIda-R34 pour l'Elegy, retrouves
# sur la Manchez aux memes usages)
PAINT, BLACK, RUBBER, GUNMETAL, CHROME, DISC, FORK, SEAT = 0x00, 0x09, 0x0C, 0x1E, 0x1F, 0x21, 0xA3, 0x2E
# Pneus : en jeu, le 0x0C (caoutchouc selon VIda) rend brillant comme du chrome sur la Manchez, dans
# n'importe quel dessin ; le noir mat 0x09 de la carrosserie rend bien. Cle a part : KEEP les vise seuls.
TYRE, TYRE_MATERIAL = "tyre", BLACK

# Os de la moto GTA V -> os de la Manchez (sinon le chassis)
BONES = {
    "swingarm": "swingarm_mesh",
    "wheel_lr": "bikedisc_r", "bikedisc_r": "bikedisc_r",
    "handlebars": "handlebars_mesh", "hbgrip_l": "handlebars_mesh", "hbgrip_r": "handlebars_mesh",
    "misc_b": "handlebars_mesh",   # retroviseurs, sur le guidon
    "forks_u": "forks_u", "forks_l": "forks_l_mesh",
    "wheel_lf": "bikedisc_f", "bikedisc_f": "bikedisc_f",
    "headlight_l": "headlight_l", "headlight_r": "headlight_l", "extralight_1": "drlight_lf",
    "indicator_lf": "indicator_lf", "indicator_rf": "indicator_rf",
    "indicator_lr": "indicator_lr", "indicator_rr": "indicator_rr",
    "taillight_l": "taillight_l", "taillight_r": "taillight_l",
    "brakelight_l": "brakelight_l", "brakelight_r": "brakelight_l",
}
FRONT_LIGHTS = {"headlight_l", "drlight_lf", "indicator_lf", "indicator_rf"}
REAR_LIGHTS = {"taillight_l", "brakelight_l", "indicator_lr", "indicator_rr"}

SHADER_NAMES = ["vehicle_paint%d" % i for i in range(1, 10)] + ["vehicle_paint%d_enveff" % i for i in range(1, 10)] + [
    "vehicle_mesh", "vehicle_mesh_enveff", "vehicle_mesh2_enveff", "vehicle_vehglass", "vehicle_vehglass_inner",
    "vehicle_lights", "vehicle_lightsemissive", "vehicle_tire", "vehicle_badges", "vehicle_interior",
    "vehicle_interior2", "vehicle_shuts", "vehicle_decal", "vehicle_decal2", "vehicle_detail", "vehicle_detail2",
    "vehicle_dash_emissive", "vehicle_dash_emissive_opaque", "vehicle_emissive_opaque", "vehicle_emissive_alpha",
    "vehicle_licenseplate", "vehicle_blurredrotor", "vehicle_cloth", "vehicle_generic", "vehicle_track"]
SHADER = {gta5.joaat(n): n for n in SHADER_NAMES}
DIFFUSE = gta5.joaat("diffusesampler")


# --- Lecture du mod ----------------------------------------------------------------------------------------

def seven_zip():
    for p in (shutil.which("7z"), shutil.which("7za"), r"C:\Program Files\7-Zip\7z.exe", r"C:\Program Files (x86)\7-Zip\7z.exe"):
        if p and Path(p).is_file():
            return p
    sys.exit("7-Zip est necessaire pour ouvrir une archive .7z (https://www.7-zip.org)")


def mod_files(source, model, temp):
    """{nom: contenu RSC7} des fichiers <model>.yft / .ytd du mod : dlc.rpf, dossier, .zip ou .7z."""
    source = Path(source)
    wanted = {f"{model}.yft", f"{model}.ytd"}
    found = {}

    def from_rpf(data):
        for path, blob in rpf7.walk(data):
            name = path.rsplit("/", 1)[-1].lower()
            if name in wanted:
                found.setdefault(name, blob)

    if source.suffix.lower() == ".7z":
        subprocess.run([seven_zip(), "x", "-y", f"-o{temp}", str(source)], check=True, stdout=subprocess.DEVNULL)
        source = Path(temp)
    if source.is_dir():
        for f in source.rglob("*"):
            if f.is_file() and f.name.lower() in wanted:
                found.setdefault(f.name.lower(), f.read_bytes())
            elif f.is_file() and f.suffix.lower() == ".rpf":
                from_rpf(f.read_bytes())
    elif source.suffix.lower() == ".zip":
        with zipfile.ZipFile(source) as z:
            for n in z.namelist():
                name = n.rsplit("/", 1)[-1].lower()
                if name in wanted:
                    found.setdefault(name, z.read(n))
                elif name.endswith(".rpf"):
                    from_rpf(z.read(n))
    else:
        from_rpf(source.read_bytes())
    if f"{model}.yft" not in found:
        sys.exit(f"{model}.yft introuvable dans {source}")
    return found


# --- Geometrie de la moto, dans le repere de la Manchez -----------------------------------------------------

class Bike:
    def __init__(self, yft):
        res = gta5.Resource(yft)
        self.main, self.wheels = gta5.read_fragment(res)
        self.bones = self.main.skeleton
        self.names = [b.name for b in self.bones]

    def where(self, name):
        return self.bones[self.names.index(name)].world[3, :3].copy()

    def host_bone(self, i):
        while i >= 0:
            name = self.names[i]
            if name in BONES:
                return BONES[name]
            if name.startswith("wheelmeshbk_r"):
                return "bikedisc_r"
            if name.startswith("wheelmeshbk_f"):
                return "bikedisc_f"
            i = self.bones[i].parent
        return "chassis"

    def shader(self, k):
        sh = self.main.shaders[k]
        return SHADER.get(sh.name, f"{sh.name:#x}"), sh.textures.get(DIFFUSE, "")

    def wheel_drawable(self, front):
        """Le dessin enfant de la roue avant ou arriere (le plus proche du rayon des pneus de la moto)."""
        def radius(d):
            p = np.concatenate([g.positions for g in d.lods[0]])
            return np.hypot(p[:, 1], p[:, 2]).max()
        ds = sorted(self.wheels, key=radius)
        return (ds[-1] if front else ds[0]), radius(ds[-1] if front else ds[0])


def tyre_clearance(P, B, skip, centre, radius, half_width):
    """Plus petit jeu entre le pneu (cylindre) et la moto autour de lui."""
    d = P - centre
    rad = np.hypot(d[:, 1], d[:, 2])
    m = (np.abs(d[:, 0]) < half_width) & (rad > radius - 0.01) & ~np.isin(B, skip)
    return float((rad[m] - radius).min()) if m.any() else 1.0


def collect(bike, dz, layout):
    """Triangles de la moto classes par famille de dessin : {famille: {(cle, os): (sommets, normales, tris)}}.
    `layout` : position des essieux dans la Manchez et grandissement des roues."""
    fam = defaultdict(lambda: defaultdict(lambda: ([], [], [])))
    shift = np.array([0.0, 0.0, dz])
    skipped = defaultdict(int)

    def add(family, key, pos, nrm, tris):
        gv, gn, gt = fam[family][key]
        base = len(gv)
        used, inv = np.unique(tris.ravel(), return_inverse=True)
        gv.extend(map(tuple, pos[used]))
        gn.extend(map(tuple, nrm[used]))
        gt.extend(map(tuple, (inv.reshape(-1, 3) + base).tolist()))

    for g in bike.main.lods[0]:
        shader, tex = bike.shader(g.shader)
        pos = g.positions + shift
        for t_bones in np.unique(g.bones[g.tris[:, 0]]):
            tris = g.tris[g.bones[g.tris[:, 0]] == t_bones]
            xname = bike.names[t_bones]
            host = bike.host_bone(t_bones)
            if "badges" in shader:
                skipped[shader] += len(tris)
                continue
            pos_w = layout["lift"](pos, tris, host)
            if "licenseplate" in shader:   # la Manchez n'a pas de plaque : une plaque nue, acier satine
                add("body", (DISC, host), pos_w, g.normals, tris)
                continue
            if "lightsemissive" in shader or "lights" == shader[-6:]:
                if host == "chassis":   # feux sans os de lumiere : avec les phares
                    host = "headlight_l" if np.mean(pos_w[tris][:, :, 1]) > 0 else "taillight_l"
                family = "lamp_front" if host in FRONT_LIGHTS else "lamp_rear"
                if host == "drlight_lf":
                    family = "drl"
                add(family, ("lamp", host), pos_w, g.normals, tris)
            elif "vehglass" in shader:
                if host == "handlebars_mesh":
                    add("mirror", ("glass", host), pos_w, g.normals, tris)
                elif xname == "windscreen":   # bulle : verre sans feu
                    add("glass", ("screen", "chassis"), pos_w, g.normals, tris)
                else:   # optiques ; lens() donne ensuite a chaque optique le verre de son feu
                    add("glass", ("red" if "red" in tex else "clear", "chassis"), pos_w, g.normals, tris)
            elif "paint" in shader:
                add("paint", (PAINT, host), pos_w, g.normals, tris)
            elif xname == "bodyshell":
                add("seat", (SEAT, "chassis"), pos_w, g.normals, tris)
            elif "stopreflector" in tex:   # catadioptres : orange sur la fourche, rouge a l'arriere
                front = np.mean(pos_w[tris][:, :, 1]) > 0
                add("glass", ("amber_unlit" if front else "red_unlit", host), pos_w, g.normals, tris)
            elif tex == "red":             # bouton rouge du commodo
                add("glass", ("red_unlit", host), pos_w, g.normals, tris)
            elif "dash" in shader:         # ecran du tableau de bord : noir brillant, comme un ecran eteint
                add("glass", ("screen", host), pos_w, g.normals, tris)
            else:
                mat = material(tex)
                add("metal" if mat in (CHROME, FORK) else "body", (mat, host), pos_w, g.normals, tris)

    # Roues : dessins enfants, poses sur les essieux, a la taille des pneus de la Manchez
    for front in (True, False):
        d, _ = bike.wheel_drawable(front)
        centre = layout["front_axle" if front else "rear_axle"]
        k = layout["front_scale" if front else "rear_scale"]
        host = "bikedisc_f" if front else "bikedisc_r"
        for g in d.lods[0]:
            shader, tex = bike.shader(g.shader)
            p = g.positions * np.array([1.0, k, k]) + centre
            if "tire" in tex or "tyre" in tex:
                add("body", (TYRE, host), p, g.normals, g.tris)
            else:
                mat = material(tex)
                add("metal" if mat in (CHROME, FORK) else "body", (mat, host), p, g.normals, g.tris)
    if skipped:
        print("laisses de cote (textures non reproductibles) :", dict(skipped))
    return fam


def material(tex):
    tex = tex.lower()
    if "brakedisk" in tex or "brakedisc" in tex:
        return DISC
    if any(w in tex for w in ("aluminum", "aluminium", "steel", "chrome", "dualclutch", "silver")):
        return CHROME
    if any(w in tex for w in ("gold", "bronze")):
        return FORK
    if tex in ("grey", "gray", "mid_gray", "mid_grey"):
        return GUNMETAL
    if "tire" in tex or "tyre" in tex or "rubber" in tex:
        return BLACK
    return BLACK


FRONT_GLASS = {"headlight_l_glass", "drlight_lf_glass", "indicator_lf_glass", "indicator_rf_glass"}


def lens(fam, radius=0.09):
    """Les vitres pres d'un feu de la moto deviennent l'optique de ce feu : verre et os du feu de la Manchez
    (le verre s'eclaire avec lui). Le reste (bulle) garde un verre sans feu."""
    centres = {}
    for family in ("lamp_front", "lamp_rear", "drl"):
        for (kind, host), (verts, _, tris) in fam.get(family, {}).items():
            glass = host + "_glass" if host != "brakelight_l" else "taillight_l_glass"
            p = np.array(verts)[np.array(tris).ravel()]
            centres.setdefault(glass, []).append(p)
    if not centres or "glass" not in fam:
        return
    names = list(centres)
    clouds = [np.concatenate(centres[n]) for n in names]
    out = defaultdict(lambda: ([], [], []))
    for key, (verts, norms, tris) in fam["glass"].items():
        V, N, T = np.array(verts), np.array(norms), np.array(tris)
        if key[0] not in ("clear", "red") or key[1] != "chassis":
            out[key] = (verts, norms, tris)
            continue
        c = V[T].mean(1)
        # distance au plus proche point d'un feu ; la bulle (haute, sans feu dessous) reste
        dist = np.stack([np.min(np.linalg.norm(c[:, None] - cl[None, ::max(1, len(cl) // 400)], axis=2), 1)
                         for cl in clouds])
        near = dist.argmin(0)
        ok = dist.min(0) < radius
        for k in np.unique(np.where(ok, near, -1)):
            sel = (near == k) & ok if k >= 0 else ~ok
            sub = (("lens", names[k]) if k >= 0 else key)
            used, inv = np.unique(T[sel].ravel(), return_inverse=True)
            gv, gn, gt = out[sub]
            base = len(gv)
            gv.extend(map(tuple, V[used]))
            gn.extend(map(tuple, N[used]))
            gt.extend(map(tuple, (inv.reshape(-1, 3) + base).tolist()))
    fam["glass"] = out
    for key, (_, _, t) in sorted(out.items()):
        print(f"  vitres {key[0]:7s} {key[1]:20s} {len(t):5d} triangles")


STEERED = {"handlebars_mesh", "forks_u", "forks_l_mesh", "bikedisc_f"}


def cull_hidden(bike, fam, layout, angle=35.0):
    """Retire les triangles jamais vus de l'exterieur (voir visibility.py), guidon droit et braque des deux
    cotes ; les vitres restent toutes (elles ne cachent rien et laissent voir derriere elles)."""
    steer = bike.bones[bike.names.index("forks_u")].world
    axis = steer[2, :3] / np.linalg.norm(steer[2, :3])
    pivot = steer[3, :3] + [0.0, 0.0, layout["dz"]]
    items, T, opaque, turn = [], [], [], []
    for family, groups in fam.items():
        for key, (verts, norms, tris) in groups.items():
            if not tris:
                continue
            tri = np.array(verts)[np.array(tris)]
            items.append((family, key, len(tri)))
            T.append(tri)
            opaque.append(np.full(len(tri), family not in ("glass", "mirror")))
            turn.append(np.full(len(tri), key[1] in STEERED))
    T, opaque, turn = np.concatenate(T), np.concatenate(opaque), np.concatenate(turn)
    poses = [T]
    for a in (angle, -angle):
        K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
        r = np.radians(a)
        R = np.eye(3) + np.sin(r) * K + (1 - np.cos(r)) * K @ K
        P = T.copy()
        P[turn] = (P[turn] - pivot) @ R.T + pivot
        poses.append(P)
    seen = visibility.visible(poses, opaque) | ~opaque
    start, dropped = 0, defaultdict(int)
    for family, key, n in items:
        keep = seen[start:start + n]
        start += n
        verts, norms, tris = fam[family][key]
        T_ = np.array(tris)[keep]
        used, inv = np.unique(T_.ravel(), return_inverse=True)
        V, N = np.array(verts), np.array(norms)
        fam[family][key] = (list(map(tuple, V[used])), list(map(tuple, N[used])),
                            list(map(tuple, inv.reshape(-1, 3).tolist())))
        dropped[family] += int((~keep).sum())
    total = sum(n for _, _, n in items)
    print(f"  triangles caches retires : {sum(dropped.values())} sur {total} "
          f"({', '.join(f'{f} {n}' for f, n in dropped.items() if n)})")


# --- Mise en place : essieux, garde-boue, squelette ---------------------------------------------------------

def plan_layout(bike, skel):
    """Decalage vertical, essieux et grandissement des roues ; le garde-boue avant remonte si besoin."""
    host_f = skel.world(skel.index("wheel_lf"))[3, :3]
    host_r = skel.world(skel.index("wheel_lr"))[3, :3]
    bike_f, bike_r = bike.where("wheel_lf"), bike.where("wheel_lr")
    dz = float(((host_f[2] - bike_f[2]) + (host_r[2] - bike_r[2])) / 2)
    front_axle = bike_f + [0, 0, dz]
    rear_axle = bike_r + [0, 0, dz]
    (_, rf), (_, rr) = bike.wheel_drawable(True), bike.wheel_drawable(False)
    P = np.concatenate([g.positions for g in bike.main.lods[0]]) + [0, 0, dz]
    B = np.concatenate([g.bones for g in bike.main.lods[0]])
    discs = [bike.names.index(n) for n in ("bikedisc_f", "bikedisc_r")]
    front_k = HOST_TYRE[0] / rf
    lift = HOST_TYRE[0] - rf + 0.004 - tyre_clearance(P, B, discs, front_axle, rf, 0.07)
    rear_gap = tyre_clearance(P, B, discs, rear_axle + [0.021, 0, 0], rr, 0.09)
    rear_r = min(HOST_TYRE[1], rr + max(0.0, rear_gap - 0.004))
    rear_k = rear_r / rr
    print(f"decalage z {dz:+.3f} ; pneus {rf:.3f}/{rr:.3f} -> {HOST_TYRE[0]:.3f}/{rear_r:.3f} "
          f"(Manchez {HOST_TYRE[0]}/{HOST_TYRE[1]}) ; garde-boue avant releve de {max(lift, 0) * 100:.1f} cm")
    fork_dir = bike.bones[bike.names.index("forks_l")].world[2, :3]
    fork_dir = fork_dir / np.linalg.norm(fork_dir)

    def lift_fender(pos, tris, host):
        """Morceaux du garde-boue avant (au-dessus du pneu, sans descendre jusqu'a l'essieu) remontes le long
        de la fourche, pour laisser la place au pneu agrandi."""
        if host != "forks_l_mesh" or lift <= 0:
            return pos
        out = pos.copy()
        for comp in components(pos, tris):
            d = pos[comp] - front_axle
            rad = np.hypot(d[:, 1], d[:, 2])
            if d[:, 2].min() > 0.02 and np.abs(d[:, 0]).max() < 0.12 and rf - 0.02 < rad.min() < rf + lift:
                out[comp] += fork_dir * lift
                lifted.append((len(comp), d.min(0).round(2).tolist(), d.max(0).round(2).tolist()))
        return out

    lifted = []
    return {"dz": dz, "front_axle": front_axle, "rear_axle": rear_axle, "front_scale": front_k,
            "rear_scale": rear_k, "lift": lift_fender, "lifted": lifted}


def components(pos, tris):
    """Morceaux d'un maillage (sommets confondus soudes) : [indices des sommets]."""
    used = np.unique(tris)
    key = np.round(pos[used] * 10000).astype(np.int64)
    _, weld = np.unique(key, axis=0, return_inverse=True)
    vid = np.full(len(pos), -1)
    vid[used] = weld.ravel()
    t = vid[tris]
    label = np.arange(weld.max() + 1)
    while True:
        m = label[t].min(1)
        new = label.copy()
        for c in range(3):
            np.minimum.at(new, t[:, c], m)
        new = new[new]
        if np.array_equal(new, label):
            break
        label = new
    groups = defaultdict(list)
    for v in used:
        groups[label[vid[v]]].append(v)
    return [np.array(g) for g in groups.values()]


def rot_x(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, s], [0, -s, c]])


def frame(rot, pos, scale=1.0):
    m = np.eye(4)
    m[:3, :3] = rot * scale
    m[3, :3] = pos
    return m


def skeleton_targets(bike, skel, layout, lamps):
    """Nouvelles matrices monde des os de la Manchez."""
    I = skel.index
    W = {i: skel.world(i) for i in range(skel.count)}
    dz = np.array([0.0, 0.0, layout["dz"]])
    out = {}

    # Direction : l'axe (Z local) de la colonne de la moto, passant par son pivot
    steer = bike.bones[bike.names.index("forks_u")].world.copy()
    s_rot = steer[:3, :3] / np.linalg.norm(steer[:3, :3], axis=1)[:, None]
    s_pos = steer[3, :3] + dz
    old = W[I("wheel_turn_lf")]
    t = (old[3, 2] - s_pos[2]) / s_rot[2, 2]   # le point de l'axe a la hauteur du pivot d'origine
    pivot = s_pos + s_rot[2] * t
    for name in ("wheel_turn_lf", "handlebars", "forks_u", "handlebars_mod_attach", "handlebars_mesh"):
        out[I(name)] = frame(s_rot, pivot)
    out[I("forks_l_mesh")] = frame(s_rot, pivot)
    fa = layout["front_axle"].copy()
    fa[0] = 0.0
    out[I("wheel_lf_drive")] = frame(s_rot, fa)
    out[I("forks_mod_attach")] = frame(s_rot, fa)
    # Roues du jeu cachees (echelle 1/1000) ; disques et moyeux a l'echelle 1 pour la roue de la moto
    out[I("wheel_lf")] = frame(np.eye(3), fa, 0.001)
    for n in ("bikedisc_f", "hub_lf", "hub_rf"):
        out[I(n)] = frame(np.eye(3), fa)

    # Bras oscillant : pivot de la moto, axe X local vers la roue
    ra = layout["rear_axle"].copy()
    ra[0] = 0.0
    sw = bike.where("swingarm") + dz
    sw[0] = 0.0
    x = (ra - sw) / np.linalg.norm(ra - sw)
    y = np.array([1.0, 0.0, 0.0])
    z = np.cross(x, y)
    out[I("swingarm_lookat")] = frame(np.array([x, y, z]), sw)
    out[I("swingarm_mesh")] = frame(np.eye(3), sw)
    for n in ("wheel_parent_lr", "wheel_lr_drive", "swingarm_target"):
        out[I(n)] = frame(np.eye(3), ra)
    out[I("wheel_lr")] = frame(np.eye(3), ra, 0.001)
    for n in ("bikedisc_r", "hub_lr", "hun_rr", "sprocket", "sprocket_mesh"):
        out[I(n)] = frame(np.eye(3), ra)

    # Passager : sa selle est plus haute sur la moto
    seat_r = W[I("seat_r")].copy()
    seat_r[3, 2] += layout["seat_r_dz"]
    out[I("seat_r")] = seat_r

    # Feux : au centre de ceux de la moto
    for name, centre in lamps.items():
        m = W[I(name)].copy()
        m[3, :3] = centre
        out[I(name)] = m
        glass = name + "_glass"
        if glass in skel.names:
            out[I(glass)] = m.copy()
    for name, xname in (("exhaust", "exhaust"), ("engine", "engine")):
        if xname in bike.names:
            m = W[I(name)].copy()
            m[3, :3] = bike.where(xname) + dz
            out[I(name)] = m
    return out


# --- Ecriture des dessins ----------------------------------------------------------------------------------

class Palette:
    """Octets de materiau pris sur les sommets d'origine d'une page."""

    def __init__(self, gpu, draws):
        self.gpu, self.draws = gpu, [d for d in draws if d[0] is not None]
        self.samples = host6.materials(gpu, self.draws)
        self.own = {d[0]: host6.materials(gpu, [d]) for d in self.draws}

    def layout(self, vb):
        slots, _ = host6.vb_slots(self.gpu, vb)
        return tuple(sorted((k, st) for k, (o, st) in slots.items()))

    def material(self, mat, vb):
        """Octets d'un materiau pour le dessin `vb` : pris sur un sommet de ce dessin s'il en a (le meme numero
        de materiau n'a pas le meme rendu d'un dessin a l'autre : en jeu, le caoutchouc du grand dessin donnait
        du chrome dans le dessin des moyeux), sinon sur un dessin de meme disposition."""
        want = self.layout(vb)
        for (m, lay), (attrs, n, b) in self.own.get(vb, {}).items():
            if m == mat:
                return dict(attrs)
        if (mat, want) in self.samples:
            return dict(self.samples[(mat, want)][0])
        others = [v for (m, lay), v in self.samples.items() if m == mat]
        if not others:
            raise SystemExit(f"materiau {mat:#04x} absent de la page")
        attrs = dict(max(others, key=lambda v: v[1])[0])
        sizes = dict(want)
        own = max(((v, n) for (m, lay), (v, n, b) in self.samples.items() if lay == want), key=lambda t: t[1])[0]
        for s in list(attrs):
            if s not in sizes or len(attrs[s]) != sizes[s]:
                attrs.pop(s)
        for s, st in sizes.items():
            if s in (3, 4, 12, 13, 14, 15) and s not in attrs and s in own:
                attrs[s] = own[s]
        attrs[1] = attrs[1][:3] + bytes([mat]) if 1 in attrs else bytes([0, 0, 0, mat])
        return attrs

    def bone(self, vb, bone):
        """Octets du sommet d'origine le plus typique lie a `bone` dans ce VB."""
        slots, nv = host6.vb_slots(self.gpu, vb)
        bones = host6.vertex_bones(self.gpu, vb)
        idx = np.nonzero(bones == bone)[0]
        if not len(idx):
            return None
        o1 = slots[1][0]
        mats = [self.gpu[vb + o1 + v * 4 + 3] for v in idx]
        common = max(set(mats), key=mats.count)
        v = idx[[m == common for m in mats].index(True)]
        return {s: bytes(self.gpu[vb + o + v * st: vb + o + (v + 1) * st])
                for s, (o, st) in slots.items() if s in (1, 3, 4, 12, 13, 14, 15)}


# part minimale des triangles du mod gardee par materiau : la silhouette ronde des pneus se voit d'abord
KEEP = {TYRE: 0.40}


def allocate(groups, target, agg=4, spacing=8.0, floor=0.35):
    """Triangles a garder par piece d'un dessin, `target` en tout. Toutes les pieces sont simplifiees ensemble
    (les effondrements d'aretes les moins couteux d'abord, ou qu'ils soient) : les triangles vont la ou la
    forme en a besoin (pneus, jantes, aretes du carenage) plutot qu'une meme proportion par piece. Une piece
    plate (disque de frein) n'y couterait rien et disparaitrait : chacune garde au moins `floor` de sa part
    proportionnelle. Les pieces sont posees a `spacing` metres les unes des autres pendant le calcul."""
    import fast_simplification
    keys = [k for k, g in groups.items() if len(g[2])]
    total = sum(len(groups[k][2]) for k in keys)
    if total <= target:
        return {k: len(groups[k][2]) for k in keys}
    side = int(np.ceil(len(keys) ** (1 / 3)))
    pts, fcs, offsets, base = [], [], {}, 0
    for i, k in enumerate(keys):
        V = np.array(groups[k][0], dtype=np.float64)
        T = np.array(groups[k][2], dtype=np.int64)
        _, first, inv = np.unique(np.round(V * 5000.0).astype(np.int64), axis=0, return_index=True,
                                  return_inverse=True)
        F = inv.ravel()[T]
        F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]
        offsets[k] = np.array([i % side, (i // side) % side, i // (side * side)], dtype=np.float64) * spacing
        pts.append(V[first] + offsets[k])
        fcs.append(F + base)
        base += len(first)
    pts, fcs = np.concatenate(pts).astype(np.float32), np.concatenate(fcs).astype(np.int32)
    out_p, out_f = fast_simplification.simplify(pts, fcs, target_reduction=1 - target / len(fcs), agg=agg)
    cell = np.floor((out_p[out_f[:, 0]].astype(np.float64) + spacing / 2) / spacing).astype(np.int64)
    which = {tuple(np.round(off / spacing).astype(np.int64)): k for k, off in offsets.items()}
    got = dict.fromkeys(keys, 0)
    for c, n in zip(*np.unique(cell, axis=0, return_counts=True)):
        k = which.get(tuple(c))
        if k is not None:
            got[k] += int(n)
    low = {k: min(len(groups[k][2]), max(12, int(floor * target * len(groups[k][2]) / total),
                                         int(min(KEEP.get(k[0], 0) * len(groups[k][2]), 0.08 * target)))) for k in keys}
    extra = {k: max(0, got[k] - low[k]) for k in keys}
    room = target - sum(low.values())
    scale = min(1.0, room / max(1, sum(extra.values())))
    caps = {k: low[k] + int(extra[k] * scale) for k in keys}
    return caps


def pack_family(vida, gpu, pal, skel, groups, slot, tris, verts, label, attrs_of, agg=5, presimplify=False, **kw):
    if not groups or not any(len(g[2]) for g in groups.values()):
        print(f"  -- {label:22s} vide")
        return
    cache = {}

    def attrs(key):
        if key not in cache:
            cache[key] = attrs_of(key, slot[0])
        return cache[key]

    default = attrs(next(iter(groups)))
    kw.setdefault("crease_deg", 40.0)
    bone = lambda k: skel.index(k[1])
    if not presimplify:
        vida.pack_fit(gpu, *slot, groups, tris, verts, bone, attrs, default, label, agg=agg, **kw)
        return
    caps = allocate(groups, int(tris * 0.97), agg=agg)
    total = sum(len(g[2]) for g in groups.values())
    moved = sorted(caps, key=lambda k: -(caps[k] / max(1, len(groups[k][2]))))[:3]
    print(f"     {label}: repartition par la forme, {total} -> {sum(caps.values())} triangles ; les mieux "
          f"gardees : {', '.join(f'{k[1]} {caps[k]}/{len(groups[k][2])}' for k in moved)}")
    f = 1.0
    for _ in range(10):
        r = vida.simplify_grouped(groups, tris, verts, bone, attrs, agg=agg,
                                  cap_tris={k: max(12, int(c * f)) for k, c in caps.items()}, **kw)
        try:
            vida.pack_slot(gpu, *slot, r[0], r[1], r[2], r[3], default, r[4], label)
            return
        except AssertionError as e:
            print(f"     {label}: {e} ; budget -10 %")
            f *= 0.9
    raise SystemExit(f"{label} : ne tient pas dans son dessin")


def fit_small(vida, gpu, pal, skel, groups, slot, tris, verts, label, attrs_of, agg=7):
    if not groups or not any(len(g[2]) for g in groups.values()):
        print(f"  -- {label:22s} vide")
        return
    cache = {}

    def attrs(key):
        if key not in cache:
            cache[key] = attrs_of(key, slot[0])
        return cache[key]

    m = vida.simplify_grouped(groups, tris, verts, lambda k: skel.index(k[1]), attrs, agg=agg, keep_border=False)
    keep = len(m[2])
    while keep and not vida.mesh_fits(gpu, *slot, vida.sub_mesh(m, range(keep))):
        keep = int(keep * 0.93)
    part = vida.sub_mesh(m, range(keep))
    if keep < len(m[2]):
        print(f"  {label}: {len(m[2]) - keep} triangles de trop, laisses de cote")
    if keep:
        vida.pack_slot(gpu, *slot, part[0], part[1], part[2], part[3], attrs(next(iter(groups))), part[4], label)


def without_small(groups, size):
    """Les morceaux plus petits que `size` (diagonale, m) retires : vis, petits embouts... (niveaux eloignes)."""
    out = defaultdict(lambda: ([], [], []))
    for key, (v, n, t) in groups.items():
        if not t:
            continue
        P, T = np.array(v), np.array(t)
        keep = np.zeros(len(P), bool)
        for comp in components(P, T):
            q = P[comp]
            if np.linalg.norm(q.max(0) - q.min(0)) >= size:
                keep[comp] = True
        tk = T[keep[T].all(1)]
        if len(tk):
            used, inv = np.unique(tk.ravel(), return_inverse=True)
            out[key] = ([tuple(x) for x in P[used]], [n[i] for i in used], [tuple(x) for x in inv.reshape(-1, 3).tolist()])
    return out


def clustered(groups, cell):
    """Sommets fusionnes sur une grille de `cell` m (niveaux eloignes : les pieces separees se soudent et la
    simplification peut alors descendre)."""
    out = defaultdict(lambda: ([], [], []))
    for key, (v, n, t) in groups.items():
        if not t:
            continue
        P, N, T = np.array(v), np.array(n), np.array(t)
        _, inv, count = np.unique(np.floor(P / cell).astype(np.int64), axis=0, return_inverse=True, return_counts=True)
        inv = inv.ravel()
        Pc = np.zeros((len(count), 3))
        Nc = np.zeros((len(count), 3))
        np.add.at(Pc, inv, P)
        np.add.at(Nc, inv, N)
        Pc /= count[:, None]
        Nc /= np.maximum(np.linalg.norm(Nc, axis=1, keepdims=True), 1e-9)
        Tq = inv[T]
        Tq = Tq[(Tq[:, 0] != Tq[:, 1]) & (Tq[:, 1] != Tq[:, 2]) & (Tq[:, 0] != Tq[:, 2])]
        _, first = np.unique(np.sort(Tq, 1), axis=0, return_index=True)
        Tq = Tq[np.sort(first)]
        used, remap = np.unique(Tq.ravel(), return_inverse=True)
        out[key] = ([tuple(x) for x in Pc[used]], [tuple(x) for x in Nc[used]],
                    [tuple(x) for x in remap.reshape(-1, 3).tolist()])
    return out


def pack_far(vida, gpu, skel, make, slot, tris, verts, label, attrs_of, agg=8):
    """Niveau eloigne : grille de plus en plus grosse jusqu'a ce que la moto simplifiee tienne dans le dessin."""
    nv, _ = vida.parse_vb_info(gpu, slot[0])
    import struct
    w0, nt, vi = struct.unpack_from("<3I", gpu, slot[1])
    tris, verts = min(tris, nt), min(verts, nv)
    cache = {}

    def attrs(key):
        if key not in cache:
            cache[key] = attrs_of(key, slot[0])
        return cache[key]

    for cell in (0.015, 0.02, 0.03, 0.04, 0.05, 0.06, 0.08, 0.10):
        groups = make(cell)
        for t in (tris, int(tris * 0.85), int(tris * 0.7)):
            m = vida.simplify_grouped(groups, t, int(verts * t / tris), lambda k: skel.index(k[1]), attrs, agg=agg,
                                      keep_border=False, crease_deg=40.0)
            if m[2] and vida.mesh_fits(gpu, *slot, m):
                print(f"  {label}: grille {cell * 100:.1f} cm")
                vida.pack_slot(gpu, *slot, m[0], m[1], m[2], m[3], attrs(next(iter(groups))), m[4], label)
                return
    raise SystemExit(f"{label} : ne tient pas dans son dessin")


def merged(fam, names, small=0.0, cell=0.0):
    if cell:
        return clustered(merged(fam, names, small), cell)
    if small:
        return without_small(merged(fam, names), small)
    out = defaultdict(lambda: ([], [], []))
    for n in names:
        for k, (v, nn, t) in fam.get(n, {}).items():
            gv, gn, gt = out[k]
            base = len(gv)
            gv.extend(v)
            gn.extend(nn)
            gt.extend((a + base, b + base, c + base) for a, b, c in t)
    return out


# Dessins de la Manchez (VB, IB) par page
HI = {"body": (0x000000, 0x380010), "metal": (0x424EA0, 0x4BD1B0), "paint": (0x3EE550, 0x4A1E30),
      "seat": (0x495960, 0x4CBCF0), "lamp_rear": (0x4ABC00, 0x4D4740), "lamp_front": (0x488510, 0x4CE2E0),
      "drl": (0x4D1F10, 0x4CFC00), "glass": (0x453F70, 0x4C3CD0), "mirror": (0x4D7EF0, 0x4D8CF0)}
# (VIda ecrit au plus 65535 triangles par dessin)
HI_BUDGET = {"body": (65000, 64000), "metal": (4700, 3400), "paint": (7000, 4500), "seat": (1700, 1040),
             "lamp_rear": (670, 735), "lamp_front": (1030, 1020), "drl": (142, 148), "glass": (3150, 2460),
             "mirror": (32, 64)}
MID1 = {"body": (0x000000, 0x22F820), "paint": (0x259E50, 0x29B1C0), "seat": (0x2941C0, 0x2AE730),
        "lamps": (0x29E200, 0x2B2D90), "glass": (0x26EAF0, 0x2A58B0)}
MID1_BUDGET = {"body": (26500, 30000), "paint": (2060, 1730), "seat": (520, 315), "lamps": (185, 219),
               "glass": (1300, 1120)}
MID2 = {"body": (0x19EA50, 0x27D3C0), "paint": (0x289250, 0x2AF2D0), "seat": (0x2AC460, 0x2B5420),
        "lamps": (0x2A7750, 0x2B4700), "glass": (0x297DB0, 0x2B2840)}
MID2_BUDGET = {"body": (6800, 9800), "paint": (460, 500), "seat": (92, 85), "lamps": (103, 140), "glass": (200, 249)}
LO = (0x000000, 0x02A480)
# Sur la Manchez, phare, feu de jour et clignotants avant sont portes par la fourche et tournent avec le
# guidon ; sur le X-ADV ils sont dans le carenage, fixe. Leur support est rattache au chassis.
FIXED_TO_BODY = {"headlightcase_l": "chassis"}


def attrs_maker(pal, skel):
    lamp_samples = {}

    def attrs_of(key, vb):
        kind, host = key
        if kind == "lamp":
            got = pal.bone(vb, skel.index(host))
            if got is None:   # ce feu n'a pas de sommet dans ce dessin : celui d'un autre feu du dessin
                for other in FRONT_LIGHTS | REAR_LIGHTS:
                    got = pal.bone(vb, skel.index(other))
                    if got:
                        break
            lamp_samples[host] = got
            return got
        if kind == "lens":   # optique : le verre de ce feu (numero de feu et teinte compris)
            got = pal.bone(vb, skel.index(host))
            if got is None:
                got = pal.bone(vb, skel.index("headlight_l_glass" if host in FRONT_GLASS else "taillight_l_glass"))
            if got is not None:
                return got
            kind = "screen"
        if kind in ("screen", "clear", "red", "amber", "red_unlit", "amber_unlit", "glass"):
            # verre sans feu (celui du compteur) pour la bulle ; teintes rouge et orange des feux, que les
            # catadioptres gardent sans s'allumer (octet 2 du slot 1 : numero du feu, 0xff = aucun)
            bone = {"screen": "forks_u_dial_glass", "clear": "headlight_l_glass", "red": "taillight_l_glass",
                    "amber": "indicator_lf_glass", "red_unlit": "taillight_l_glass",
                    "amber_unlit": "indicator_lf_glass", "glass": "headlight_l_glass"}[kind]
            got = pal.bone(vb, skel.index(bone))
            if got is not None and kind.endswith("_unlit") and 1 in got:
                got = dict(got)
                got[1] = got[1][:2] + b"\xff" + got[1][3:]
            if got is None:
                for b in ("headlight_l_glass", "taillight_l_glass", "forks_u_dial_glass", "chassis"):
                    got = pal.bone(vb, skel.index(b))
                    if got:
                        break
            if got is None:
                got = pal.material(0xFF, vb)
            return got
        return pal.material(TYRE_MATERIAL if kind == TYRE else kind, vb)

    return attrs_of


def pack_hi(vida, gpu, pal, skel, fam):
    attrs_of = attrs_maker(pal, skel)
    for name in ("body", "metal", "paint", "seat"):
        pack_family(vida, gpu, pal, skel, fam.get(name), HI[name], *HI_BUDGET[name], f"HI {name}", attrs_of,
                    agg={"body": 4, "paint": 2}.get(name, 5), presimplify=True)
    for name in ("lamp_rear", "lamp_front", "drl", "glass", "mirror"):
        fit_small(vida, gpu, pal, skel, fam.get(name), HI[name], *HI_BUDGET[name], f"HI {name}", attrs_of)


def pack_mid(vida, gpu, pal, skel, fam):
    attrs_of = attrs_maker(pal, skel)
    for plan, budget, label, agg, far in ((MID1, MID1_BUDGET, "MID-1", 6, False), (MID2, MID2_BUDGET, "MID-2", 8, True)):
        for name, parts in (("body", ["body", "metal"]), ("paint", ["paint"]), ("seat", ["seat"])):
            if far:
                pack_far(vida, gpu, skel, lambda cell: merged(fam, parts, 0.06, cell), plan[name], *budget[name],
                         f"{label} {name}", attrs_of, agg=agg)
            else:
                pack_family(vida, gpu, pal, skel, merged(fam, parts, 0.02), plan[name], *budget[name],
                            f"{label} {name}", attrs_of, agg=agg, presimplify=True)
        fit_small(vida, gpu, pal, skel, merged(fam, ["lamp_front", "lamp_rear", "drl"]), plan["lamps"],
                  *budget["lamps"], f"{label} feux", attrs_of, agg=9)
        fit_small(vida, gpu, pal, skel, merged(fam, ["glass"]), plan["glass"], *budget["glass"], f"{label} vitres",
                  attrs_of, agg=9)


def pack_lo(vida, gpu, pal, skel, fam):
    attrs_of = attrs_maker(pal, skel)
    nv, _ = vida.parse_vb_info(gpu, LO[0])
    import struct
    _, nt, _ = struct.unpack_from("<3I", gpu, LO[1])
    # loin, une seule teinte par grande famille : peinture et le reste en noir
    far = defaultdict(lambda: ([], [], []))
    for (mat, bone), mesh in merged(fam, ["body", "metal", "paint", "seat"], 0.10).items():
        vida.merge_groups(far, {(PAINT if mat == PAINT else BLACK, bone): mesh})
    pack_far(vida, gpu, skel, lambda cell: clustered(far, cell), LO, nt, nv, "LO moto", attrs_of, agg=9)


# --- Programme ---------------------------------------------------------------------------------------------

def bone_strides(vida):
    """pack_slot de VIda n'ecrit les os (slot 8) que par pas de 1, 2 ou 8 octets ; les grands dessins de la
    Manchez en ont 4 (quatre os, un octet chacun). On les ecrit apres lui."""
    original = vida.pack_slot

    def pack_slot(gpu, vb_off, ib_off, verts, norms, tris, v_bones, default_attrs, v_attrs=None, label=""):
        original(gpu, vb_off, ib_off, verts, norms, tris, v_bones, default_attrs, v_attrs, label)
        slots, nv = host6.vb_slots(gpu, vb_off)
        if 8 in slots and slots[8][1] not in (1, 2, 8):
            off, st = slots[8]
            out = bytearray(nv * st)
            for i in range(nv):
                out[i * st] = (v_bones[i] if i < len(v_bones) else v_bones[0]) & 0xFF
            gpu[vb_off + off: vb_off + off + nv * st] = out

    vida.pack_slot = pack_slot


def lamp_centres(fam):
    """Centre des feux de la moto, par os de lumiere de la Manchez."""
    out = {}
    for family in ("lamp_front", "lamp_rear", "drl"):
        for (kind, host), (verts, _, _) in fam.get(family, {}).items():
            p = np.array(verts)
            out[host] = (p.min(0) + p.max(0)) / 2
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--mod", required=True, help="mod : dlc.rpf, dossier, .zip ou .7z")
    ap.add_argument("--model", required=True, help="nom du modele, ex. 25xadv750")
    ap.add_argument("--level", required=True, help="levels.rpf du jeu (lecture seule)")
    ap.add_argument("--vida", required=True, help="dossier tools de VIda-R34")
    ap.add_argument("--out", required=True, help="dossier du pack (patches.txt)")
    a = ap.parse_args()

    vida = load_vida(a.vida)
    bone_strides(vida)
    out = Path(a.out).resolve()
    with tempfile.TemporaryDirectory() as temp:
        files = mod_files(a.mod, a.model.lower(), temp)
    bike = Bike(files[f"{a.model.lower()}.yft"])
    print(f"moto : {len(bike.bones)} os, {sum(len(g.tris) for g in bike.main.lods[0])} triangles, "
          f"{len(bike.wheels)} roues")

    pages = {}
    for name, (offsets, sizes) in PAGES.items():
        page = host6.Page(a.level, offsets)
        if page.sizes != list(sizes):
            sys.exit(f"{name} : {page.sizes} au lieu de {list(sizes)}. Autre version du jeu : abandon.")
        pages[name] = page
    skels = {n: host6.Skeleton(pages[n].data) for n in ("root_cpu", "hi_cpu", "mid_cpu")}
    root = skels["root_cpu"]
    for n, s in skels.items():
        if s.names != root.names or any(not np.allclose(s.world(i), root.world(i), atol=1e-5) for i in range(s.count)):
            sys.exit(f"le squelette de {n} differe de celui de la racine : abandon")

    layout = plan_layout(bike, root)
    seat_r = bike.where("seat_r")[2] + layout["dz"] if "seat_r" in bike.names else None
    # selle passager : la moto (os a 5 cm de la selle) contre la Manchez (os a 1 cm) ; on garde l'ecart de selle
    layout["seat_r_dz"] = 0.0 if seat_r is None else max(0.0, (seat_r - 0.05) - (root.world(root.index("seat_r"))[3, 2] - 0.013))
    fam = collect(bike, layout["dz"], layout)
    lens(fam)
    cull_hidden(bike, fam, layout)
    for n_, lo_, hi_ in layout["lifted"]:
        print(f"  garde-boue : morceau de {n_} sommets remonte (autour de l'essieu {lo_} .. {hi_})")
    for f, groups in fam.items():
        print(f"  {f:10s} {sum(len(t) for _, _, t in groups.values()):7d} triangles")

    for name, packer, cpu in (("hi_gpu", pack_hi, "hi_cpu"), ("mid_gpu", pack_mid, "mid_cpu"),
                              ("lo_gpu", pack_lo, "root_cpu")):
        print(f"\n=== {name} ===")
        gpu = pages[name].data
        pal = Palette(bytes(gpu), host6.Draws(bytes(pages[cpu].data), bytes(gpu)).list if name != "lo_gpu"
                      else [LO])
        vida.collapse_all_vbs_raw(gpu)
        packer(vida, gpu, pal, root, fam)

    print("\n=== squelettes ===")
    targets = skeleton_targets(bike, root, layout, lamp_centres(fam))
    for name, parent in FIXED_TO_BODY.items():
        targets.setdefault(root.index(name), root.world(root.index(name)))
    for n, s in skels.items():
        for name, parent in FIXED_TO_BODY.items():
            s.reparent(s.index(name), s.index(parent))
        moved = s.set_worlds(targets)
        print(f"  {n} : {len(moved)} os deplaces")

    lines = [f"# Pack VI Car Mods : {a.model} sur la Manchez (GTA VI Xbox 1.0.2.1)"]
    folder = out / "bike"
    if folder.exists():
        shutil.rmtree(folder)
    host6.write_pages(pages, folder, a.model.lower(), lines)

    print("\n=== pieces de tuning ===")
    ours = {o for offsets, _ in PAGES.values() for o in offsets}
    n = 0
    for off, data in host6.chunks(a.level, *RANGE):
        if off in ours:
            continue
        buf = bytearray(data)
        if vida.collapse_all_vbs_raw(buf):
            file = folder / f"mod_{off:x}.bin"
            file.write_bytes(buf)
            lines.append(f"levels.rpf\t{off:#x}\t{len(buf)}\tbike\\{file.name}")
            n += 1
    print(f"  {n} blocs effaces")

    (out / "patches.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"\nPack ecrit : {out / 'patches.txt'} ({len(lines) - 1} blocs)")


if __name__ == "__main__":
    main()
