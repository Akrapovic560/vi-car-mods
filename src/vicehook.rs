//! Fonctions exportees par ViceHook.dll, trouvees a l'execution.

use std::ffi::{c_void, CString};
use windows_sys::Win32::Foundation::{BOOL, HMODULE};
use windows_sys::Win32::System::LibraryLoader::{GetModuleHandleA, GetProcAddress};

type Script = unsafe extern "C" fn();

/// Entite du jeu (personnage, vehicule) : 16 octets. Tout a zero = aucune.
pub type Entity = [u64; 2];

#[derive(Clone, Copy)]
pub enum Arg {
    I(u64),
    /// Entite, ou vecteur x,y puis z.
    E([u64; 2]),
}

/// Vecteur passe par valeur a spawnVehicle.
#[repr(C)]
pub struct Vec3([f32; 4]);

pub struct Api {
    pub script_register: unsafe extern "C" fn(*mut c_void, Script),
    pub script_unregister: unsafe extern "C" fn(*mut c_void),
    pub script_wait: unsafe extern "C" fn(u32),
    native_init: unsafe extern "C" fn(u64),
    native_push: unsafe extern "C" fn(u64),
    native_call: unsafe extern "C" fn() -> *const u64,
    spawn: unsafe extern "C" fn(u64, Vec3, f32, *mut Entity) -> BOOL,
}

unsafe fn get<T>(module: HMODULE, name: &str) -> Option<T> {
    let name = CString::new(name).ok()?;
    let f = GetProcAddress(module, name.as_ptr().cast())?;
    Some(std::mem::transmute_copy(&f))
}

impl Api {
    pub unsafe fn load() -> Option<Self> {
        let m = GetModuleHandleA(b"ViceHook.dll\0".as_ptr());
        if m.is_null() {
            return None;
        }
        Some(Self {
            script_register: get(m, "scriptRegister")?,
            script_unregister: get(m, "scriptUnregister")?,
            script_wait: get(m, "scriptWait")?,
            native_init: get(m, "nativeInit")?,
            native_push: get(m, "nativePush64")?,
            native_call: get(m, "nativeCall")?,
            spawn: get(m, "spawnVehicle")?,
        })
    }

    /// Appelle une fonction du jeu (depuis le script uniquement).
    pub unsafe fn call(&self, id: u64, args: &[Arg]) -> [u64; 2] {
        (self.native_init)(id);
        for &arg in args {
            match arg {
                Arg::I(v) => (self.native_push)(v),
                Arg::E(v) => {
                    (self.native_push)(v[0]);
                    (self.native_push)(v[1]);
                }
            }
        }
        let result = (self.native_call)();
        if result.is_null() { [0; 2] } else { [*result, *result.add(1)] }
    }

    /// Cree un vehicule (attend quelques images).
    pub unsafe fn spawn_vehicle(&self, key: u64, at: [f32; 3], heading: f32) -> Option<Entity> {
        let mut out: Entity = [0; 2];
        let ok = (self.spawn)(key, Vec3([at[0], at[1], at[2], 0.0]), heading, &mut out);
        (ok != 0 && out != [0; 2]).then_some(out)
    }
}
