//! Les voitures du menu (data/cars.txt) et la detection de leur pack de modele.

const CARS: &str = include_str!("../data/cars.txt");

pub struct Car {
    pub name: &'static str,
    /// Modele du jeu a creer.
    pub model: &'static str,
    /// Nom de ce modele pour le joueur.
    pub host: &'static str,
    pub marker: &'static str,
}

pub fn list() -> Vec<Car> {
    CARS.lines()
        .map(str::trim)
        .filter(|l| !l.is_empty() && !l.starts_with('#'))
        .filter_map(|line| {
            let mut f = line.split('|');
            Some(Car { name: f.next()?, model: f.next()?, host: f.next()?, marker: f.next()? })
        })
        .collect()
}

fn mentions(manifest: &str, marker: &str) -> bool {
    let marker = marker.to_ascii_lowercase();
    manifest.lines().any(|l| !l.starts_with('#') && l.to_ascii_lowercase().contains(&marker))
}

/// Le manifeste que l'emulateur lit : `LARP_RPF_PATCH`, sinon `cars\patches.txt` a cote de lui.
fn manifest() -> Option<std::path::PathBuf> {
    std::env::var_os("LARP_RPF_PATCH")
        .map(Into::into)
        .or_else(|| Some(std::env::current_exe().ok()?.parent()?.join("cars").join("patches.txt")))
}

/// L'emulateur a-t-il un pack pour cette voiture ?
pub fn pack_loaded(car: &Car) -> bool {
    manifest()
        .and_then(|path| std::fs::read_to_string(path).ok())
        .is_some_and(|manifest| mentions(&manifest, car.marker))
}

/// Cle 64 bits d'un modele : moitie basse de MurmurHash3 x64 128 du nom en minuscules.
pub fn model_key(name: &str) -> u64 {
    fn fmix(mut k: u64) -> u64 {
        k ^= k >> 33;
        k = k.wrapping_mul(0xff51afd7ed558ccd);
        k ^= k >> 33;
        k = k.wrapping_mul(0xc4ceb9fe1a85ec53);
        k ^ (k >> 33)
    }
    const C1: u64 = 0x87c37b91114253d5;
    const C2: u64 = 0x4cf5ad432745937f;
    let data = name.to_ascii_lowercase().into_bytes();
    let (mut h1, mut h2) = (0u64, 0u64);
    let mut blocks = data.chunks_exact(16);
    for b in &mut blocks {
        let k1 = u64::from_le_bytes(b[..8].try_into().unwrap());
        let k2 = u64::from_le_bytes(b[8..].try_into().unwrap());
        h1 ^= k1.wrapping_mul(C1).rotate_left(31).wrapping_mul(C2);
        h1 = h1.rotate_left(27).wrapping_add(h2).wrapping_mul(5).wrapping_add(0x52dce729);
        h2 ^= k2.wrapping_mul(C2).rotate_left(33).wrapping_mul(C1);
        h2 = h2.rotate_left(31).wrapping_add(h1).wrapping_mul(5).wrapping_add(0x38495ab5);
    }
    let mut tail = [0u8; 16];
    tail[..blocks.remainder().len()].copy_from_slice(blocks.remainder());
    let k1 = u64::from_le_bytes(tail[..8].try_into().unwrap());
    let k2 = u64::from_le_bytes(tail[8..].try_into().unwrap());
    h2 ^= k2.wrapping_mul(C2).rotate_left(33).wrapping_mul(C1);
    h1 ^= k1.wrapping_mul(C1).rotate_left(31).wrapping_mul(C2);
    h1 ^= data.len() as u64;
    h2 ^= data.len() as u64;
    h1 = h1.wrapping_add(h2);
    h2 = h2.wrapping_add(h1);
    fmix(h1).wrapping_add(fmix(h2))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_m3_then_the_x_adv() {
        let cars = list();
        assert_eq!(cars.len(), 2);
        assert_eq!((cars[0].name, cars[0].model, cars[0].marker), ("BMW M3 G80", "elegy", "m3g80"));
        assert_eq!((cars[1].name, cars[1].model, cars[1].marker), ("Honda X-ADV 750", "manchez", "25xadv750"));
    }

    #[test]
    fn model_keys() {
        // Cle confirmee en jeu par les auteurs de Kerosene.
        assert_eq!(model_key("player_story000_00"), 0x6B13B6B43F959856);
        assert_eq!(model_key("CYPHER"), model_key("cypher"));
    }

    #[test]
    fn a_pack_is_recognised_by_its_manifest() {
        assert!(mentions("# x\nlevels.rpf\t0x1\t2\tcypher_M3G80_gpu0.bin", "m3g80"));
        assert!(!mentions("# pack m3g80 desactive\nlevels.rpf\t0x1\t2\telegy_r34.bin", "m3g80"));
        // manifeste de plusieurs packs (install.ps1) : chemins prefixes par le dossier du pack
        let both = "# VI Car Mods\nlevels.rpf\t0x1\t2\tm3g80\\car\\a.bin\nlevels.rpf\t0x3\t4\t25xadv750\\bike\\b.bin";
        assert!(mentions(both, "m3g80") && mentions(both, "25xadv750"));
    }
}
