//! Creer la voiture, y asseoir le joueur, demarrer le moteur (depuis le script uniquement).

use crate::cars::{model_key, Car};
use crate::natives::*;
use crate::vicehook::{Api, Arg::*, Entity};

/// Images pendant lesquelles le moteur est rallume : l'entree dans la voiture peut le couper.
const ENGINE_FRAMES: u32 = 90;
const DRIVER: u64 = -1i64 as u64;

/// Vecteur du jeu : x et y dans la premiere cellule, z dans la seconde.
fn unpack(v: [u64; 2]) -> [f32; 3] {
    [f32::from_bits(v[0] as u32), f32::from_bits((v[0] >> 32) as u32), f32::from_bits(v[1] as u32)]
}

/// A pied, la voiture apparait sur le joueur ; deja en voiture, devant, pour ne pas les encastrer.
fn place(player: [f32; 3], forward: [f32; 3], driving: bool) -> [f32; 3] {
    let ahead = if driving { 6.0 } else { 0.0 };
    [player[0] + forward[0] * ahead, player[1] + forward[1] * ahead, player[2]]
}

unsafe fn engine_on(api: &Api, car: Entity) {
    // allume, immediatement, demarrage automatique permis
    api.call(SET_VEHICLE_ENGINE_ON, &[E(car), I(1), I(1), I(0)]);
}

#[derive(Default)]
pub struct Spawner {
    engine: Option<(Entity, u32)>,
}

impl Spawner {
    pub unsafe fn spawn(&mut self, api: &Api, car: &Car) -> bool {
        let ped = api.call(PLAYER_PED_ID, &[]);
        let driving = api.call(IS_PED_IN_ANY_VEHICLE, &[E(ped), I(0)])[0] & 0xFF != 0;
        let position = unpack(api.call(GET_ENTITY_COORDS, &[E(ped), I(1)]));
        let forward = unpack(api.call(GET_ENTITY_FORWARD_VECTOR, &[E(ped)]));
        let heading = f32::from_bits(api.call(GET_ENTITY_HEADING, &[E(ped)])[0] as u32);
        let key = model_key(car.model);
        let Some(vehicle) = api.spawn_vehicle(key, place(position, forward, driving), heading) else {
            crate::log::write(&format!("creation refusee : {} ({key:#018X})", car.model));
            return false;
        };
        api.call(SET_ENTITY_VISIBLE, &[E(vehicle), I(1)]);
        api.call(SET_VEHICLE_ON_GROUND_PROPERLY, &[E(vehicle), I(0), I(0), I(0)]);
        // Sortie de concession : pas de poussiere (le jeu en met au hasard)
        api.call(SET_VEHICLE_DIRT_LEVEL, &[E(vehicle), I(0.0f32.to_bits() as u64)]);
        // La creation a pris quelques images : on relit le personnage.
        let ped = api.call(PLAYER_PED_ID, &[]);
        api.call(SET_PED_INTO_VEHICLE, &[E(ped), E(vehicle), I(DRIVER)]);
        engine_on(api, vehicle);
        self.engine = Some((vehicle, ENGINE_FRAMES));
        true
    }

    /// Chaque image.
    pub unsafe fn tick(&mut self, api: &Api) {
        if let Some((car, frames)) = self.engine {
            let exists = api.call(DOES_ENTITY_EXIST, &[E(car)])[0] & 0xFF != 0;
            if exists {
                engine_on(api, car);
            }
            self.engine = (exists && frames > 1).then_some((car, frames - 1));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn on_foot_the_car_appears_on_the_player() {
        assert_eq!(place([1.0, 2.0, 3.0], [0.0, 1.0, 0.0], false), [1.0, 2.0, 3.0]);
        assert_eq!(place([1.0, 2.0, 3.0], [0.0, 1.0, 0.0], true), [1.0, 8.0, 3.0]);
    }
}
