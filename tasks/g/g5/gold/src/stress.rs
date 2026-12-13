//! Isolated torus simulation. All coordinates wrap in u8. No per-tick heap work.
//! Effects commute within a cell. Keep contact multiplicity and damage together
//! in a single 32-bit accumulator. At most 500 hits / 2000 damage fit easily.
use serde_json::{json, Value};
const ACTORS: usize = 200 + 40;
const EFFECTS: usize = 500;
const REDUCE: u64 = 1_099_511_628_211;

#[derive(Clone, Copy, Default)]
struct Motion {
    x: u8,
    y: u8,
    dx: u8,
    dy: u8,
}

impl Motion {
    fn new(seed: u32, index: usize) -> Self {
        let z = seed.wrapping_add((index as u32).wrapping_mul(2_654_435_761));
        Self {
            x: z as u8,
            y: (z >> 8) as u8,
            dx: 1 + ((z >> 16) & 7) as u8,
            dy: 1 + ((z >> 20) & 7) as u8,
        }
    }
    #[cfg(test)]
    fn advance(&mut self) -> usize {
        self.x = self.x.wrapping_add(self.dx);
        self.y = self.y.wrapping_add(self.dy);
        (self.x as usize >> 3) | ((self.y as usize >> 3) << 5)
    }
}

// Positions and velocities are separate contiguous columns so LLVM can move
// multiple entities per vector. The two velocity fields represent stationary
// ground and its fifth-tick drift. Projectiles and auras move every tick.
struct Columns<const N: usize> {
    x: [u8; N],
    y: [u8; N],
    dx: [[u8; N]; 2],
    dy: [[u8; N]; 2],
}
impl<const N: usize> Columns<N> {
    fn new(seed: u32, first: usize) -> Self {
        let mut v = Self {
            x: [0; N],
            y: [0; N],
            dx: [[0; N]; 2],
            dy: [[0; N]; 2],
        };
        for i in 0..N {
            let m = Motion::new(seed, first + i);
            v.x[i] = m.x;
            v.y[i] = m.y;
            for step in 0..2 {
                if first + i >= ACTORS && (first + i - ACTORS) % 3 == 1 {
                    v.dx[step][i] = 2 * step as u8;
                    v.dy[step][i] = step as u8;
                } else {
                    v.dx[step][i] = m.dx;
                    v.dy[step][i] = m.dy;
                }
            }
        }
        v
    }
    #[inline(always)]
    fn integrate(&mut self, step: usize) {
        for i in 0..N {
            self.x[i] = self.x[i].wrapping_add(self.dx[step][i]);
            self.y[i] = self.y[i].wrapping_add(self.dy[step][i]);
        }
    }
    #[inline(always)]
    fn cell(&self, i: usize) -> usize {
        (self.x[i] as usize >> 3) | ((self.y[i] as usize & 0xf8) << 2)
    }
}

pub fn run(seed: u32, ticks: u32) -> Value {
    let mut units = Columns::<ACTORS>::new(seed, 0);
    let mut particles = Columns::<EFFECTS>::new(seed, ACTORS);
    let base: [u16; ACTORS] = std::array::from_fn(|i| 60 + (i % 31) as u16);
    let mut hp = base;
    let (mut h, mut hits, mut loot) = (seed as u64, 0_u64, 0_u64);
    let mut bins = [0_u32; 32 * 32];
    for t in 1..=ticks {
        bins.fill(0);
        particles.integrate((t % 5 == 0) as usize);
        units.integrate(0);
        let triples = EFFECTS / 3 * 3;
        for i in (0..triples).step_by(3) {
            bins[particles.cell(i)] += (2 << 16) + 1;
            bins[particles.cell(i + 1)] += (3 << 16) + 1;
            bins[particles.cell(i + 2)] += (4 << 16) + 1;
        }
        for i in triples..EFFECTS {
            bins[particles.cell(i)] += ((2 + (i % 3) as u32) << 16) + 1;
        }
        for i in 0..ACTORS {
            let cell = units.cell(i);
            let contact = bins[cell];
            hits += u64::from(contact as u16);
            let damage = (contact >> 16) as u16;
            let fell = hp[i] <= damage;
            loot += fell as u64;
            hp[i] = if fell { base[i] } else { hp[i] - damage };
            h = h.wrapping_mul(REDUCE) ^ ((cell as u64) << 32 | (i as u64) << 16 | hp[i] as u64);
        }
        h ^= 31 * hits + loot;
    }
    json!({"ticks":ticks,"updates":ticks*(ACTORS+EFFECTS) as u32,"hits":hits,"loot":loot,"hash":format!("{h:016x}")})
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn compare_pairwise_contacts() {
        for seed in [0, 1, 89911, u32::MAX] {
            let mut all: Vec<_> = (0..ACTORS + EFFECTS)
                .map(|i| Motion::new(seed, i))
                .collect();
            let mut life: Vec<_> = (0..ACTORS).map(|i| 60 + i % 31).collect();
            let (mut h, mut hits, mut drops) = (seed as u64, 0u64, 0u64);
            for tick in 1..=71 {
                let mut cells = vec![];
                for (i, v) in all.iter_mut().enumerate() {
                    if i >= ACTORS && (i - ACTORS) % 3 == 1 {
                        (v.dx, v.dy) = if tick % 5 == 0 { (2, 1) } else { (0, 0) };
                    }
                    cells.push(v.advance());
                }
                for i in 0..ACTORS {
                    let mut damage = 0;
                    for j in 0..EFFECTS {
                        if cells[i] == cells[j + ACTORS] {
                            hits += 1;
                            damage += 2 + j % 3;
                        }
                    }
                    if damage >= life[i] {
                        drops += 1;
                        life[i] = 60 + i % 31;
                    } else {
                        life[i] -= damage;
                    }
                    h = h.wrapping_mul(REDUCE)
                        ^ ((cells[i] as u64) << 32 | (i as u64) << 16 | life[i] as u64);
                }
                h ^= 31 * hits + drops;
                if [1, 4, 5, 13, 71].contains(&tick) {
                    let result = run(seed, tick);
                    assert_eq!(result["hits"], hits);
                    assert_eq!(result["loot"], drops);
                    assert_eq!(result["hash"], format!("{h:016x}"));
                }
            }
        }
    }
}
