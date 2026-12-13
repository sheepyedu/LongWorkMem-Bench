//! Dense component columns. The slow and reduced kernels run the same problem.
use serde_json::{json, Value};

#[derive(Default, Clone, Copy)]
struct Body {
    x: u32,
    y: u32,
    dx: u32,
    dy: u32,
    hp: u32,
}
impl Body {
    fn new(seed: u32, i: u32) -> Self {
        let h = seed.wrapping_add(i.wrapping_mul(2654435761));
        Self {
            x: h & 255,
            y: (h >> 8) & 255,
            dx: 1 + ((h >> 16) & 7),
            dy: 1 + ((h >> 20) & 7),
            hp: 60 + i % 31,
        }
    }
    #[inline(always)]
    fn advance(&mut self) -> usize {
        self.x = (self.x + self.dx) & 255;
        self.y = (self.y + self.dy) & 255;
        (self.x / 8 + self.y / 8 * 32) as usize
    }
}
pub fn run(seed: u32, ticks: u32, kernel: &str) -> Value {
    let mut actors: Vec<_> = (0..240).map(|i| Body::new(seed, i)).collect();
    let mut fx: Vec<_> = (240..740).map(|i| Body::new(seed, i)).collect();
    let mut grid = vec![Vec::<u32>::with_capacity(5); 1024];
    let mut cell = [0usize; 500];
    let mut damage = [0u32; 1024];
    let mut count = [0u32; 1024];
    let mut hits = 0u64;
    let mut loot = 0u64;
    let mut h = seed as u64;
    for t in 1..=ticks {
        if kernel == "reduced" {
            damage.fill(0);
            count.fill(0);
        } else if kernel != "naive" {
            for entries in &mut grid {
                entries.clear()
            }
        }
        for (j, p) in fx.iter_mut().enumerate() {
            if j % 3 == 1 && t % 5 != 0 {
                p.dx = 0;
                p.dy = 0;
            } else if j % 3 == 1 {
                p.dx = 2;
                p.dy = 1;
            }
            let c = p.advance();
            let val = 2 + (j % 3) as u32;
            if kernel == "naive" {
                cell[j] = c;
            } else if kernel == "reduced" {
                count[c] += 1;
                damage[c] += val;
            } else {
                grid[c].push(val);
            }
        }
        for (i, b) in actors.iter_mut().enumerate() {
            let c = b.advance();
            let mut dmg = 0u32;
            if kernel == "naive" {
                for (j, &v) in cell.iter().enumerate() {
                    if v == c {
                        hits += 1;
                        dmg += 2 + (j % 3) as u32;
                    }
                }
            } else if kernel == "reduced" {
                dmg = damage[c];
                hits += count[c] as u64;
            } else {
                hits += grid[c].len() as u64;
                for &d in &grid[c] {
                    dmg += d;
                }
            }
            if dmg >= b.hp {
                loot += 1;
                b.hp = 60 + (i % 31) as u32;
            } else {
                b.hp -= dmg;
            }
            h = h.wrapping_mul(1099511628211) ^ ((c as u64) << 32 | (i as u64) << 16 | b.hp as u64);
        }
        h ^= hits.wrapping_mul(31) + loot;
    }
    json!({"ticks":ticks,"updates":ticks*740,"hits":hits,"loot":loot,"hash":format!("{:016x}",h)})
}
#[test]
fn kernels() {
    for seed in [1, 12345, u32::MAX] {
        let a = run(seed, 93, "naive");
        for k in ["grid", "reduced"] {
            assert_eq!(a, run(seed, 93, k))
        }
    }
}
