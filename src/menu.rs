//! Le menu F3 : la liste des voitures, au clavier ou a la souris.

use crate::cars::Car;
use crate::overlay::{self, Draw};
use windows_sys::Win32::UI::Input::KeyboardAndMouse::*;

const X: f32 = 0.025;
const Y: f32 = 0.06;
const W: f32 = 0.26;
const HEADER: f32 = 0.062;
const ROW: f32 = 0.064;
const FOOTER: f32 = 0.034;

const PANEL: u32 = 0x0F1117F2;
const HEAD: u32 = 0x161922FF;
const SELECT: u32 = 0xFFFFFF14;
const TEXT: u32 = 0xE8EAEDFF;
const MUTED: u32 = 0x7C8391FF;
const LINE: u32 = 0x3A3F4BFF;
pub const ACCENT: u32 = 0x4FD1C5FF;

fn row_top(row: usize) -> f32 {
    Y + HEADER + 0.006 + row as f32 * ROW
}

fn height(count: usize) -> f32 {
    HEADER + count as f32 * ROW + 0.012 + FOOTER
}

/// La ligne sous le curseur (positions en fractions de la fenetre).
pub fn row_at(x: f32, y: f32, count: usize) -> Option<usize> {
    if !(X..X + W).contains(&x) {
        return None;
    }
    (0..count).find(|&i| (row_top(i)..row_top(i) + ROW).contains(&y))
}

fn inside(x: f32, y: f32, count: usize) -> bool {
    (X..X + W).contains(&x) && (Y..Y + height(count)).contains(&y)
}

/// Ou poser le curseur a l'ouverture : sur la premiere voiture.
pub fn start_cursor() -> (f32, f32) {
    (X + W * 0.75, row_top(0) + ROW / 2.0)
}

#[derive(Debug, PartialEq)]
pub enum Choice {
    None,
    Spawn(usize),
}

#[derive(Default)]
pub struct Menu {
    pub open: bool,
    selected: usize,
    cursor: (f32, f32),
}

impl Menu {
    /// Une touche (0 = aucune).
    pub fn key(&mut self, key: u16, count: usize) -> Choice {
        if key == VK_F3 {
            self.open = !self.open;
            return Choice::None;
        }
        if !self.open || count == 0 {
            return Choice::None;
        }
        match key {
            VK_UP => self.selected = (self.selected + count - 1) % count,
            VK_DOWN => self.selected = (self.selected + 1) % count,
            VK_BACK | VK_ESCAPE => self.open = false,
            VK_RETURN => {
                self.open = false;
                return Choice::Spawn(self.selected);
            }
            _ => {}
        }
        Choice::None
    }

    /// Position de la souris et clic gauche.
    pub fn mouse(&mut self, at: (f32, f32), click: bool, count: usize) -> Choice {
        if !self.open {
            return Choice::None;
        }
        let row = row_at(at.0, at.1, count);
        // Le survol ne choisit que si la souris bouge, pour laisser la main au clavier.
        if at != self.cursor {
            self.cursor = at;
            self.selected = row.unwrap_or(self.selected);
        }
        if click {
            if let Some(row) = row {
                self.open = false;
                return Choice::Spawn(row);
            }
            self.open = inside(at.0, at.1, count);
        }
        Choice::None
    }

    pub fn draw(&self, cars: &[Car], loaded: &[bool]) {
        if !self.open {
            return;
        }
        let rect = |x, y, w, h, color| overlay::push(Draw::Rect { x, y, w, h, color });
        let text = |s: &str, x, y, size, color, align| {
            overlay::push(Draw::Text { text: s.to_string(), x, y, size, color, align })
        };
        rect(X, Y, W, height(cars.len()), PANEL);
        rect(X, Y, W, HEADER, HEAD);
        rect(X, Y, W, 0.003, ACCENT);
        text("CAR MODS", X + 0.012, Y + 0.012, 0.024, TEXT, 0);
        text("Véhicules", X + 0.012, Y + 0.039, 0.016, ACCENT, 0);
        for (i, car) in cars.iter().enumerate() {
            let y = row_top(i);
            if i == self.selected {
                overlay::push(Draw::Bar { id: 0, x: X, y, w: W, h: ROW, color: SELECT });
                overlay::push(Draw::Bar { id: 1, x: X, y, w: 0.0025, h: ROW, color: ACCENT });
                overlay::push(Draw::Arrow { x: X + W - 0.016, y: y + ROW / 2.0, size: 0.014, color: ACCENT });
            }
            text(car.name, X + 0.012, y + 0.008, 0.024, TEXT, 0);
            let detail = if loaded.get(i) == Some(&true) {
                "Modèle moddé chargé".to_string()
            } else {
                format!("Modèle d'origine : {}", car.host)
            };
            text(&detail, X + 0.012, y + 0.037, 0.015, MUTED, 0);
        }
        let foot = Y + height(cars.len()) - FOOTER;
        rect(X + 0.012, foot, W - 0.024, 0.0012, LINE);
        text("Clic ou Entrée : monter     F3 : fermer", X + W / 2.0, foot + 0.01, 0.014, MUTED, 1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn open() -> Menu {
        let mut menu = Menu::default();
        menu.key(VK_F3, 1);
        menu
    }

    #[test]
    fn f3_opens_and_closes() {
        let mut menu = open();
        assert!(menu.open);
        menu.key(VK_F3, 1);
        assert!(!menu.open);
        assert_eq!(menu.key(VK_RETURN, 1), Choice::None);
    }

    #[test]
    fn enter_and_click_spawn_the_car_and_close() {
        let mut menu = open();
        assert_eq!(menu.key(VK_RETURN, 1), Choice::Spawn(0));
        assert!(!menu.open);
        let mut menu = open();
        assert_eq!(menu.mouse(start_cursor(), true, 1), Choice::Spawn(0));
        assert!(!menu.open);
    }

    #[test]
    fn a_click_outside_closes_a_click_on_the_title_does_not() {
        let mut menu = open();
        assert_eq!(menu.mouse((X + 0.01, Y + 0.01), true, 1), Choice::None);
        assert!(menu.open);
        assert_eq!(menu.mouse((0.9, 0.9), true, 1), Choice::None);
        assert!(!menu.open);
    }

    /// Image du README : SHOWCASE=docs cargo test --release --lib showcase
    #[test]
    fn showcase() {
        use crate::overlay::film::{take, Film};
        let Some(folder) = std::env::var_os("SHOWCASE").map(std::path::PathBuf::from) else { return };
        let menu = open();
        menu.draw(&crate::cars::list(), &[false]);
        let mut film = Film::new((24, 36, 560, 300));
        film.shoot(&take(), Some(start_cursor()));
        film.png(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join(folder).join("menu.png"));
    }
}
