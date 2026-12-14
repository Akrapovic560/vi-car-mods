//! VI Car Mods : F3 ouvre la liste des voitures, un clic et on est au volant.
#![cfg(windows)]

mod cars;
mod input;
mod log;
mod menu;
mod natives;
mod overlay;
mod product;
mod rawinput;
mod spawn;
mod vicehook;

use std::ffi::c_void;
use std::ptr::{null, null_mut};
use std::sync::atomic::{AtomicBool, Ordering::SeqCst};
use std::sync::OnceLock;
use std::time::{Duration, Instant};
use windows_sys::Win32::Foundation::*;
use windows_sys::Win32::System::LibraryLoader::{DisableThreadLibraryCalls, FreeLibraryAndExitThread};
use windows_sys::Win32::System::SystemServices::DLL_PROCESS_ATTACH;
use windows_sys::Win32::System::Threading::*;
use windows_sys::Win32::UI::WindowsAndMessaging::*;

static API: OnceLock<vicehook::Api> = OnceLock::new();
static STOP: AtomicBool = AtomicBool::new(false);
static STOPPED: AtomicBool = AtomicBool::new(false);

#[no_mangle]
pub extern "system" fn DllMain(module: HINSTANCE, reason: u32, _: *mut c_void) -> BOOL {
    if reason == DLL_PROCESS_ATTACH {
        unsafe {
            DisableThreadLibraryCalls(module);
            CloseHandle(CreateThread(null(), 0, Some(run), module, 0, null_mut()));
        }
    }
    TRUE
}

fn wide(s: &str) -> Vec<u16> {
    s.encode_utf16().chain([0]).collect()
}

unsafe extern "system" fn run(module: *mut c_void) -> u32 {
    let name = wide(&format!("Local\\{}_Eject_{}", product::ID, GetCurrentProcessId()));
    let eject = CreateEventW(null(), TRUE, FALSE, name.as_ptr());
    std::panic::set_hook(Box::new(|p| log::write(&format!("panic: {p}"))));

    let Some(api) = vicehook::Api::load() else {
        log::write("ViceHook absent ou trop ancien");
        let text = wide("ViceHook.dll n'est pas chargé dans le jeu : le menu ne peut pas fonctionner.");
        MessageBoxW(null_mut(), text.as_ptr(), wide(product::NAME).as_ptr(), MB_ICONWARNING | MB_TOPMOST);
        CloseHandle(eject);
        FreeLibraryAndExitThread(module, 0);
    };
    let api = API.get_or_init(|| api);
    log::write("charge");
    (api.script_register)(module, script);

    // Les crochets ont besoin d'une boucle de messages sur ce fil.
    let keyboard = SetWindowsHookExW(WH_KEYBOARD_LL, Some(input::keyboard_hook), module, 0);
    let mouse = SetWindowsHookExW(WH_MOUSE_LL, Some(input::mouse_hook), module, 0);
    rawinput::install();
    overlay::start();
    let mut msg: MSG = std::mem::zeroed();
    while MsgWaitForMultipleObjects(1, &eject, FALSE, 100, QS_ALLINPUT) != WAIT_OBJECT_0 {
        while PeekMessageW(&mut msg, null_mut(), 0, 0, PM_REMOVE) != 0 {}
    }
    UnhookWindowsHookEx(keyboard);
    UnhookWindowsHookEx(mouse);
    rawinput::remove();
    overlay::stop();

    STOP.store(true, SeqCst);
    for _ in 0..200 {
        if STOPPED.load(SeqCst) {
            break;
        }
        Sleep(10);
    }
    (api.script_unregister)(module);
    Sleep(200);
    CloseHandle(eject);
    FreeLibraryAndExitThread(module, 0)
}

/// Message court en haut de l'ecran.
fn toast(text: &str) {
    overlay::push(overlay::Draw::Rect { x: 0.34, y: 0.04, w: 0.32, h: 0.038, color: 0x0F1117F2 });
    overlay::push(overlay::Draw::Text { text: text.to_string(), x: 0.5, y: 0.048, size: 0.019,
        color: menu::ACCENT, align: 1 });
}

/// Tourne sur le fil de script du jeu : le seul endroit ou ses fonctions peuvent etre appelees.
unsafe extern "C" fn script() {
    let Some(api) = API.get() else { return };
    let cars = cars::list();
    let mut loaded = Vec::new();
    let mut menu = menu::Menu::default();
    let mut spawner = spawn::Spawner::default();
    let mut message: Option<(String, Instant)> = None;
    loop {
        if STOP.load(SeqCst) {
            if !STOPPED.swap(true, SeqCst) {
                log::write("ejecte");
            }
        } else {
            let was_open = menu.open;
            let mut choice = menu.key(input::take_key(), cars.len());
            if menu.open && !was_open {
                loaded = cars.iter().map(cars::pack_loaded).collect();
            }
            input::set_open(menu.open, menu::start_cursor());
            if choice == menu::Choice::None {
                choice = menu.mouse(input::cursor(), input::take_click(), cars.len());
                input::set_open(menu.open, menu::start_cursor());
            }
            if let menu::Choice::Spawn(i) = choice {
                let car = &cars[i];
                // La creation prend quelques images : le menu disparait tout de suite.
                overlay::publish();
                let text = if spawner.spawn(api, car) {
                    format!("{} : en route !", car.name)
                } else {
                    format!("Le jeu a refusé de créer {}", car.name)
                };
                message = Some((text, Instant::now()));
            }
            spawner.tick(api);
            menu.draw(&cars, &loaded);
            if let Some((text, at)) = &message {
                if !menu.open && at.elapsed() < Duration::from_millis(2500) {
                    toast(text);
                }
            }
            overlay::publish();
        }
        (api.script_wait)(0);
    }
}
