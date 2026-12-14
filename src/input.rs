//! Clavier et souris : F3 ouvre le menu ; tant qu'il est ouvert, ses touches et la souris
//! sont retenues (le jeu ne les voit pas).
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering::SeqCst};
use windows_sys::Win32::Foundation::{LPARAM, LRESULT, POINT, RECT, WPARAM};
use windows_sys::Win32::System::Threading::GetCurrentProcessId;
use windows_sys::Win32::UI::Input::KeyboardAndMouse::*;
use windows_sys::Win32::UI::WindowsAndMessaging::*;

static HELD: [AtomicBool; 256] = [const { AtomicBool::new(false) }; 256];
static OPEN: AtomicBool = AtomicBool::new(false);
/// Derniere touche du menu, lue par le script (0 = aucune).
static KEY: AtomicU32 = AtomicU32::new(0);
static CURSOR_X: AtomicU32 = AtomicU32::new(0x3F00_0000); // 0.5
static CURSOR_Y: AtomicU32 = AtomicU32::new(0x3F00_0000);
static LEFT: AtomicBool = AtomicBool::new(false);
/// Boutons dont on a retenu l'appui (gauche, droit, molette).
static BUTTONS: [AtomicBool; 3] = [const { AtomicBool::new(false) }; 3];

unsafe fn game_in_front() -> bool {
    let mut pid = 0;
    GetWindowThreadProcessId(GetForegroundWindow(), &mut pid);
    pid == GetCurrentProcessId()
}

/// Menu ouvert, jeu au premier plan.
pub fn active() -> bool {
    OPEN.load(SeqCst) && unsafe { game_in_front() }
}

/// Dit par le script si le menu est ouvert ; `cursor` est la position de depart.
pub fn set_open(open: bool, cursor: (f32, f32)) {
    if open && !OPEN.load(SeqCst) {
        CURSOR_X.store(cursor.0.to_bits(), SeqCst);
        CURSOR_Y.store(cursor.1.to_bits(), SeqCst);
        LEFT.store(false, SeqCst);
    }
    OPEN.store(open, SeqCst);
}

pub fn take_key() -> u16 {
    KEY.swap(0, SeqCst) as u16
}

pub fn take_click() -> bool {
    LEFT.swap(false, SeqCst)
}

pub fn cursor() -> (f32, f32) {
    (f32::from_bits(CURSOR_X.load(SeqCst)), f32::from_bits(CURSOR_Y.load(SeqCst)))
}

fn menu_key(vk: u16) -> bool {
    vk == VK_F3 || OPEN.load(SeqCst) && matches!(vk, VK_UP | VK_DOWN | VK_RETURN | VK_BACK | VK_ESCAPE)
}

pub unsafe extern "system" fn keyboard_hook(code: i32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    if code >= 0 {
        let vk = (*(lp as *const KBDLLHOOKSTRUCT)).vkCode as u16;
        let held = &HELD[(vk & 0xFF) as usize];
        let pressed = wp as u32 == WM_KEYDOWN || wp as u32 == WM_SYSKEYDOWN;
        if pressed && menu_key(vk) && game_in_front() {
            // La repetition ne compte que pour se deplacer.
            let repeat = held.swap(true, SeqCst);
            if !repeat || matches!(vk, VK_UP | VK_DOWN) {
                KEY.store(vk as u32, SeqCst);
            }
            return 1;
        }
        // Relachement d'une touche dont le jeu n'a pas vu l'appui.
        if !pressed && held.swap(false, SeqCst) {
            return 1;
        }
    }
    CallNextHookEx(std::ptr::null_mut(), code, wp, lp)
}

unsafe fn move_cursor(to: POINT) {
    let mut now = POINT { x: 0, y: 0 };
    let mut rect: RECT = std::mem::zeroed();
    GetCursorPos(&mut now);
    GetClientRect(GetForegroundWindow(), &mut rect);
    if rect.right <= 0 || rect.bottom <= 0 {
        return;
    }
    // La souris est retenue : l'ecart avec sa position actuelle est le mouvement demande.
    let step = |value: &AtomicU32, delta: i32, size: i32| {
        let v = f32::from_bits(value.load(SeqCst)) + delta as f32 / size as f32;
        value.store(v.clamp(0.0, 0.998).to_bits(), SeqCst);
    };
    step(&CURSOR_X, to.x - now.x, rect.right);
    step(&CURSOR_Y, to.y - now.y, rect.bottom);
}

pub unsafe extern "system" fn mouse_hook(code: i32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    if code >= 0 {
        let message = wp as u32;
        let active = active();
        let button = match message {
            WM_LBUTTONDOWN | WM_LBUTTONUP => Some(0),
            WM_RBUTTONDOWN | WM_RBUTTONUP => Some(1),
            WM_MBUTTONDOWN | WM_MBUTTONUP => Some(2),
            _ => None,
        };
        let down = matches!(message, WM_LBUTTONDOWN | WM_RBUTTONDOWN | WM_MBUTTONDOWN);
        if let Some(i) = button {
            if down && active {
                BUTTONS[i].store(true, SeqCst);
                if i == 0 {
                    LEFT.store(true, SeqCst);
                }
                return 1;
            }
            if !down && BUTTONS[i].swap(false, SeqCst) {
                return 1;
            }
        } else if active {
            if message == WM_MOUSEMOVE {
                move_cursor((*(lp as *const MSLLHOOKSTRUCT)).pt);
            }
            return 1; // ni camera ni molette tant que le menu est ouvert
        }
    }
    CallNextHookEx(std::ptr::null_mut(), code, wp, lp)
}
