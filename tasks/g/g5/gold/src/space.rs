//! Room-local spatial index and short-lived presentation events.
//! The index is rebuilt at the beginning of an effect pass. Mobs cannot move
//! or be erased inside that pass. Iterate set bits in spawn order, even when
//! targets share a cell, so the result matches a linear scan exactly.
use super::*;

pub const fn inside(x: i64, y: i64) -> bool {
    x >= 0 && x < 20 && y >= 0 && y < 12
}

pub struct Cells {
    rows: [[u64; 8]; 240],
}

impl Cells {
    pub fn new(enemies: &[Actor]) -> Self {
        let mut rows = [[0; 8]; 240];
        for (i, e) in enemies.iter().enumerate() {
            rows[(e.x + 20 * e.y) as usize][i / 64] |= 1u64 << (i % 64);
        }
        Self { rows }
    }
    pub fn query(&self, x: i64, y: i64, r: i64) -> impl Iterator<Item = usize> {
        let mut mask = [0u64; 8];
        for b in (y - r).max(0)..=(y + r).min(11) {
            for a in (x - r).max(0)..=(x + r).min(19) {
                let row = &self.rows[(a + 20 * b) as usize];
                for (dst, src) in mask.iter_mut().zip(row) {
                    *dst |= *src;
                }
            }
        }
        mask.into_iter().enumerate().flat_map(|(i, mut bits)| {
            std::iter::from_fn(move || {
                if bits == 0 {
                    return None;
                }
                let pos = bits.trailing_zeros() as usize;
                bits &= bits - 1;
                Some(i * 64 + pos)
            })
        })
    }
}

#[derive(Clone, Copy, Serialize, Deserialize, PartialEq)]
pub enum Style {
    Beam,
    Hit,
    Nova,
    Wave,
    Bolt,
    Mend,
    Frost,
    Root,
    Arrow,
    Mist,
    Blink,
    Oath,
    Strike,
}
#[derive(Clone, Copy, Serialize, Deserialize)]
pub struct Flash {
    pub from: (i64, i64),
    pub at: (i64, i64),
    pub style: Style,
    pub start: i64,
    pub span: i64,
    pub kind: usize,
    pub value: i64,
}
impl Flash {
    pub fn valid(&self) -> bool {
        inside(self.from.0, self.from.1)
            && inside(self.at.0, self.at.1)
            && (0..=1_000_000_000).contains(&self.start)
            && (1..=80).contains(&self.span)
            && self.kind < ELEMENTS.len()
            && self.value.abs_diff(0) < 10000000
    }
}
impl World {
    pub fn flash(
        &mut self,
        style: Style,
        from: (i64, i64),
        at: (i64, i64),
        el: &str,
        value: i64,
        span: i64,
    ) {
        let f = Flash {
            from,
            at,
            style,
            start: self.tick,
            span,
            kind: ELEMENTS.iter().position(|e| *e == el).unwrap_or(0),
            value,
        };
        if !f.valid() {
            return;
        }
        if self.flashes.len() >= 192 {
            // Evict the oldest group together to keep work bounded during bursts.
            self.flashes.drain(0..32);
        }
        self.flashes.push(f);
    }
    pub fn reveal(&mut self) {
        for y in (self.y - 5).max(0)..=(self.y + 5).min(11) {
            for x in (self.x - 6).max(0)..=(self.x + 6).min(19) {
                if (x - self.x).pow(2) * 25 + (y - self.y).pow(2) * 36 <= 900 {
                    self.explored[y as usize] |= 1 << x;
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn dense_cells_keep_exact_target_order() {
        let crowd: Vec<_> = (0..500)
            .map(|i| Actor {
                x: i * 7 % 20,
                y: (i / 3) % 12,
                ..Default::default()
            })
            .collect();
        let index = Cells::new(&crowd);
        for y in -1..=12 {
            for x in -1..=20 {
                for r in [0, 1, 3, 6] {
                    let want = crowd
                        .iter()
                        .enumerate()
                        .filter(|(_, m)| battle::distance(x, y, m) <= r)
                        .map(|(i, _)| i);
                    assert!(index.query(x, y, r).eq(want));
                }
            }
        }
    }
}
