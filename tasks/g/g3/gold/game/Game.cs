sealed record Kit(string fighter = "nova", string armor = "aegis", string sub = "missile", string wingman = "interceptor");
sealed class Pilot
{
    public double x = 240, y = 520, coreRadius = 3, grazeRadius = 14, hp = 5, maxHp = 5, shield = 0, maxShield = 6;
    public int weaponLv = 1, bombs = 2;
    public double overdriveMs = 0, invincibleMs = 0;
    public Kit loadout = new();
}
sealed class Escort(string side)
{
    public string side = side;
    public double x, y, cooldownMs = 0;
    public int blockCount = 0;
}
sealed class Unit
{
    public string id = "", kind = "";
    public double x, y, vx, vy, radius = 3, damage = 1, hp = 1;
    public bool grazed = false;
    public List<string>? hits;
    public string owner = "", mark = "", source = "";
    public int age, reward, rank, guard, burn, slow, routeRow = -1, affinity = -1;
    public bool relay, elite;
    public double savedX, savedY;
}
sealed class Beam
{
    public string id = "", state = "warning";
    public double x1, y1, x2, y2, remainMs = 900, drift = 0;
    public bool grazed = false;
}
sealed class Mount(string id, double x)
{
    public string id = id;
    public double x = x, y = 160, hp = 100;
    public bool destroyed = false;
}
sealed class Warden
{
    public string id = "warden";
    public double x = 240, y = 160, coreHp = 1000, coreMaxHp = 1000, shieldReduction = .6, invincibleMs = 0;
    public int phaseIndex = 1, maxPhases = 3, clock = 0;
    public List<Mount> parts = [new("left", 160), new("right", 320)];
}
sealed class World
{
    public string ruleset = "classic", mode = "campaign", phase = "playing";
    public int stage = 1, frame = 0, score = 0, grazeCount = 0, combo = 0, wave = 1, shieldEarned = 0, charge = 0;
    public bool sandbox = false, focus = false, lastBomb = false;
    public int revision = 1, port, route;
    public string threat = "standard";
    public Squadron? fleet;
    public Pilot player = new();
    public Escort[] wingmen = [new("left"), new("right")];
    public Warden? boss = null;
    public List<Unit> enemies = [], playerBullets = [], enemyBullets = [], drops = [];
    public List<Beam> lasers = [];
    public int waveTick = 0, serial = 0;
    public ulong rng;
    public object[] hudRects => [new { x = 0, y = 0, width = 480, height = 64 }, new { x = 0, y = 596, width = 480, height = 44 }];
}
sealed partial class Game
{
    public World w;
    const double Tick = 1000.0 / 60;
    Pilot p => w.player;
    Kit gear => p.loadout;
    readonly Stack<Unit> pool = new();
    readonly Grid grid = new(2048);
    public Game(World world)
    {
        w = world;
        Validate();
        Bind();
        Sync();
    }
    public void Sync()
    {
        foreach (var escort in w.wingmen)
        {
            escort.x = p.x + (escort.side == "left" ? -40 : 40);
            escort.y = p.y - 12;
        }
        if (w.boss is { } b) b.shieldReduction = b.parts.Any(a => !a.destroyed) ? .6 : 0;
    }
    uint Next()
    {
        ulong z = (w.rng += 0x9e3779b97f4a7c15UL);
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9UL;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebUL;
        return (uint)(z ^ (z >> 31));
    }
    string Id() => "tw-" + (++w.serial);
    Unit Add(List<Unit> list, string kind, double x, double y, double vx, double vy, double damage = 1, double radius = 3, double hp = 1)
    {
        var u = pool.TryPop(out var v) ? v : new Unit();
        u.id = Id(); u.kind = kind; u.x = x; u.y = y; u.vx = vx; u.vy = vy; u.damage = damage; u.radius = radius; u.hp = hp;
        u.grazed = false; u.hits = null;
        u.owner = u.mark = u.source = "";
        u.age = u.reward = u.rank = u.guard = u.burn = u.slow = 0;
        u.routeRow = u.affinity = -1; u.relay = u.elite = false; u.savedX = u.savedY = 0;
        list.Add(u); return u;
    }
    readonly Stack<List<string>> spent = new();
    void ReleaseHits(Unit round)
    {
        if (round.hits == null) return;
        round.hits.Clear();
        spent.Push(round.hits);
        round.hits = null;
    }
    void Clean(List<Unit> list)
    {
        int n = 0;
        for (int i = 0; i < list.Count; i++)
        {
            var u = list[i];
            if (u.hp <= 0 || u.x is < -80 or > 559 || u.y is < -40 or > 680) { ReleaseHits(u); pool.Push(u); }
            else list[n++] = u;
        }
        list.RemoveRange(n, list.Count - n);
    }
    static double Dec(double t) => t <= Tick + .00001 ? 0 : t - Tick;
    static double Sq(double x) => x * x;
    static double Dist(double x, double y, double x1, double y1, double x2, double y2)
    {
        double dx = x2 - x1, dy = y2 - y1, len = dx * dx + dy * dy;
        double t = len == 0 ? 0 : Math.Clamp(((x - x1) * dx + (y - y1) * dy) / len, 0, 1);
        return Sq(x - x1 - t * dx) + Sq(y - y1 - t * dy);
    }
    static double Sweep(Unit u, double x, double y, double dx = 0, double dy = 0) =>
        Dist(x, y, u.x - u.vx + dx, u.y - u.vy + dy, u.x, u.y);
    void Graze()
    {
        w.score += 10; w.grazeCount++;
        if (w.fleet != null) f.sync = Math.Min(30, f.sync + (w.focus ? 2 : 1));
        if (gear.armor == "valkyrie")
        {
            if (++w.charge == 3) { w.charge = 0; p.bombs++; }
            return;
        }
        int gain = p.overdriveMs > 0 ? 2 : 1;
        if (w.mode == "endless") gain = Math.Min(gain, Math.Max(0, 1 - w.shieldEarned));
        gain = (int)Math.Min(gain, p.maxShield - p.shield);
        p.shield += gain; w.shieldEarned += gain;
    }
    void Hit(double amount)
    {
        if (p.invincibleMs > 0) return;
        double used = Math.Min(p.shield, amount);
        p.shield -= used; p.hp = Math.Max(0, p.hp - amount + used);
        p.invincibleMs = 1000; w.combo = 0;
    }
    void Core(Warden b, double amount)
    {
        if (b.invincibleMs > 0 || b.coreHp <= 0) return;
        double target = b.coreHp - amount * (1 - b.shieldReduction);
        double gate = b.coreMaxHp * (b.phaseIndex == 1 ? .66 : .33);
        if (b.phaseIndex < 3 && target <= gate)
        {
            b.coreHp = gate; b.phaseIndex++; b.invincibleMs = 1200; b.clock = 0;
        }
        else b.coreHp = Math.Max(0, target);
    }
    void Break(Mount m)
    {
        m.destroyed = true; m.hp = 0; w.score += 250;
        foreach (var u in w.enemyBullets)
            if (Sq(u.x - m.x) + Sq(u.y - m.y) <= 140 * 140) u.hp = 0;
        Add(w.drops, "crystal", m.x, m.y, 0, 2);
        Sync();
    }
    void Fire()
    {
        if (w.fleet == null && (w.frame - 1) % (p.overdriveMs > 0 ? 4 : 8) == 0)
        {
            double power = 26 + p.weaponLv * 5;
            Add(w.playerBullets, gear.fighter, p.x, p.y - 14, 0, -15, power);
            if (gear.fighter == "nova")
            {
                for (int d = -1; d <= 1; d += 2) Add(w.playerBullets, "nova", p.x + d * 9, p.y - 6, d * .27, -14, power * .35);
            }
        }
        if ((w.frame - 1) % 24 == 0)
        {
            if (gear.sub == "missile") Add(w.playerBullets, "missile", p.x, p.y, 0, -10, 18).owner = gear.fighter;
            else foreach (var u in w.enemyBullets) if (u.kind == "normal" && Sq(u.x - p.x) + Sq(u.y - p.y) < 1600) u.hp = 0;
            if (gear.wingman == "prism") foreach (var e in w.wingmen) Add(w.playerBullets, "prism", e.x, e.y, 0, -11, 16).owner = gear.fighter;
        }
    }
    void Schedule()
    {
        w.waveTick++;
        if (w.phase == "boss_intro")
        {
            if (w.waveTick >= 18) { w.phase = "boss_fight"; w.boss = new(); w.waveTick = 0; }
            return;
        }
        if (w.boss is { } b)
        {
            int t = b.clock++;
            if (t % (w.ruleset == "season" ? 30 - 2 * w.stage : 34) == 0)
            {
                double angle = Math.Atan2(p.y - b.y, p.x - b.x);
                bool season = w.ruleset == "season";
                int count = b.phaseIndex == 2 ? (season ? 14 + 4 * w.stage : 14) : 5;
                for (int j = 0; j < count; j++)
                {
                    double a = b.phaseIndex == 2 ? j * Math.Tau / count + t * .007 : angle + (j - 2) * .19;
                    double speed = 2.9 + w.stage * .32;
                    Add(w.enemyBullets, "normal", b.x, b.y, Math.Cos(a) * speed, Math.Sin(a) * speed);
                }
                foreach (var m in b.parts) if (!m.destroyed) Add(w.enemyBullets, "sniper", m.x, m.y, (p.x - m.x) / 48, 7);
            }
            if (w.ruleset == "season" && b.phaseIndex == 2 && t % 36 == 18)
            {
                // Two interlaced spirals. Their angular rates differ so the gaps drift.
                int petals = 7 + 2 * w.stage;
                for (int j = 0; j < petals; j++)
                {
                    double a = j * Math.Tau / petals - t * .014;
                    Add(w.enemyBullets, "fragment", b.x, b.y, 2.4 * Math.Cos(a), 2.4 * Math.Sin(a));
                }
            }
            if (b.phaseIndex == 3 && t % 112 == 0)
            {
                w.lasers.Add(new() { id = Id(), x1 = b.x, y1 = b.y, x2 = p.x, y2 = 630, drift = p.x < 240 ? 1 : -1 });
            }
            return;
        }
        int k = w.waveTick - 1;
        SpawnRoute(k);
        if (k % 40 == 0 && k < 160)
        {
            bool elite = w.wave > 1 && k % 80 == 0;
            var scout = Add(w.enemies, elite ? "elite" : "scout", k % 80 == 0 ? 240 : 100 + Next() % 280, 95, 0, 1, 1, 15, elite ? 90 : 30);
            // The academy now commissions ordinary escorts too. Bomb and drone
            // deaths remain unowned. The classic payroll belongs to the archives.
            if (w.fleet != null && w.ruleset == "season")
            {
                scout.reward = 12 + 2 * w.stage;
                scout.elite = elite;
            }
        }
        foreach (var e in w.enemies) if (k % 32 == 8)
            {
                Add(w.enemyBullets, "normal", e.x, e.y, (p.x - e.x) / 96, 4);
                if (w.stage >= 2 || e.kind == "elite") Add(w.enemyBullets, "homing", e.x, e.y, -1, 2.7);
                if (w.stage == 3) Add(w.enemyBullets, "sniper", e.x, e.y, 1, 8);
            }
        if (k >= 179)
        {
            w.waveTick = 0;
            if (w.mode == "campaign" || w.wave % 3 == 0) w.phase = "boss_intro";
            else NewWave();
        }
    }
    void NewWave()
    {
        if (w.fleet != null)
        {
            f.salvage = 0;
            if (f.doctrine == "harbor") f.reserve = Math.Min(60, f.reserve + 4);
        }
        w.shieldEarned = 0; w.wave++; w.waveTick = 0; w.phase = "playing"; w.boss = null;
    }
    void Strike(Unit u)
    {
        bool Touch(string id, double x, double y, double r, double dx = 0, double dy = 0)
        {
            if (u.hp <= 0 || Sweep(u, x, y, dx, dy) > Sq(r + u.radius)) return false;
            if (u.kind is "pierce" or "echo")
            {
                u.hits ??= spent.TryPop(out var history) ? history : [];
                if (u.hits.Contains(id)) return false;
                u.hits.Add(id);
            }
            else u.hp = 0;
            return true;
        }
        foreach (var e in w.enemies) if (e.hp > 0 && Touch(e.id, e.x, e.y, e.radius, e.vx, e.vy))
            {
                if (w.fleet == null) e.hp -= u.damage;
                else Impact(u, e);
            }
        if (w.boss is not { } b) return;
        foreach (var a in b.parts) if (!a.destroyed && Touch(a.id, a.x, a.y, 16))
            {
                a.hp -= u.damage;
                if (a.hp <= 0)
                {
                    Break(a);
                    if (w.fleet != null && w.ruleset == "season" && u.relay) f.sync = Math.Min(30, f.sync + 4);
                }
            }
        if (Touch(b.id, b.x, b.y, 26)) Core(b, u.damage);
    }
    void Intercept()
    {
        if (gear.wingman != "interceptor") return;
        if (w.enemyBullets.Count == 0) return;
        grid.Reset(w.enemyBullets.Count);
        for (int i = w.enemyBullets.Count - 1; i >= 0; i--)
        {
            var a = w.enemyBullets[i];
            if (a.hp > 0 && a.kind == "normal" && a.x >= 0 && a.x < 480 && a.y >= 0 && a.y < 640)
                grid.Push(Grid.Cell((int)a.x, (int)a.y), i + 1);
        }
        foreach (var e in w.wingmen)
        {
            if (e.cooldownMs > 0 || e.x < 0 || e.x > 479 || e.y < 0 || e.y > 639) continue;
            // Older recordings resolve simultaneous catches by 4px tile then insertion
            // order. Select the earliest eligible contact even on the coarser grid.
            int best = int.MaxValue, index = -1;
            for (int y = Math.Max(0, (int)e.y - 8) >> 3; y <= Math.Min(639, (int)e.y + 8) >> 3; y++)
                for (int x = Math.Max(0, (int)e.x - 8) >> 3; x <= Math.Min(479, (int)e.x + 8) >> 3; x++)
                    for (int j = grid.Heads[(y + 1) * Grid.Stride + x + 1]; j > 0; j = grid.Links[j])
                    {
                        var a = w.enemyBullets[j - 1];
                        if (a.hp <= 0 || Sq(a.x - e.x) + Sq(a.y - e.y) > 64) continue;
                        int tile = ((int)a.y >> 2) * 120 + ((int)a.x >> 2);
                        if (tile < best || (tile == best && j - 1 < index)) { best = tile; index = j - 1; }
                    }
            if (index < 0) continue;
            w.enemyBullets[index].hp = 0;
            e.blockCount++;
            e.cooldownMs = 200;
            if (p.overdriveMs > 0) Graze();
        }
    }
    public void Step(int mask)
    {
        if (w.phase is "won" or "lost") return;
        w.frame++;
        w.focus = (mask & 16) != 0;
        int dx = ((mask >> 3) & 1) - ((mask >> 2) & 1), dy = ((mask >> 1) & 1) - (mask & 1);
        double speed = (w.focus ? 2 : 5) / (dx * dy == 0 ? 1 : Math.Sqrt(2)), oldX = p.x, oldY = p.y;
        p.x = Math.Clamp(p.x + dx * speed, 0, 479); p.y = Math.Clamp(p.y + dy * speed, 80, 580);
        p.invincibleMs = Dec(p.invincibleMs); p.overdriveMs = Dec(p.overdriveMs);
        foreach (var e in w.wingmen) e.cooldownMs = Dec(e.cooldownMs);
        Sync();
        if (w.fleet != null) Select(mask);
        if (!w.sandbox) { Schedule(); Fire(); }
        foreach (var e in w.enemies) { if (w.fleet != null) Patrol(e); e.x += e.vx; e.y += e.vy; }
        foreach (var d in w.drops)
        {
            d.x += d.vx; d.y += d.vy;
            if (Sq(d.x - p.x) + Sq(d.y - p.y) > 256) continue;
            d.hp = 0;
            if (w.fleet != null && d.kind == "cache")
            {
                Credit(lead, d.reward); continue;
            }
            if (p.weaponLv < 4)
            {
                p.weaponLv++;
                if (w.fleet != null) lead.weaponLv = p.weaponLv;
            }
            else p.overdriveMs = p.overdriveMs > 0 ? Math.Min(8000, p.overdriveMs + 2000) : 4000;
        }
        if ((mask & 32) != 0 && !w.lastBomb && p.bombs > 0)
        {
            p.bombs--;
            foreach (var u in w.enemyBullets) u.hp = 0;
            foreach (var e in w.enemies)
            {
                if (w.fleet != null) Hurt(e, 500, "");
                else e.hp -= 500;
            }
            if (w.boss != null) Core(w.boss, 500);
        }
        w.lastBomb = (mask & 32) != 0;
        foreach (var u in w.playerBullets)
        {
            if (w.fleet != null) Guide(u);
            if (u.kind == "missile" && !w.sandbox)
            {
                double? target = w.enemies.FirstOrDefault()?.x ?? w.boss?.parts.FirstOrDefault(a => !a.destroyed)?.x ?? w.boss?.x;
                if (target.HasValue) u.vx = Math.Clamp((target.Value - u.x) / 8, -4, 4);
            }
            u.x += u.vx; u.y += u.vy; Strike(u);
        }
        foreach (var e in w.enemies)
        {
            if (e.hp <= 0)
            {
                if (w.fleet != null)
                {
                    Award(e);
                    if (e.elite && e.owner != "" && e.kind != "drone" && w.ruleset == "season")
                        Add(w.drops, "cache", e.x, e.y, 0.35, 2.4).reward = 4;
                }
                if (e.kind != "drone") { w.score += 100; w.combo++; Add(w.drops, "crystal", e.x, e.y, 0, 3); }
            }
            else if ((w.ruleset == "season" ? Sweep(e, p.x, p.y, p.x - oldX, p.y - oldY) :
                      Sweep(e, p.x, p.y)) <= Sq(p.coreRadius + e.radius)) Hit(1);
        }
        foreach (var u in w.enemyBullets)
        {
            if (u.kind == "homing" && !w.sandbox) u.vx = Math.Clamp(u.vx + .04 * Math.Sign(p.x - u.x), -2, 2);
            u.x += u.vx; u.y += u.vy;
        }
        Intercept();
        foreach (var u in w.enemyBullets) if (u.hp > 0)
            {
                double d = Sweep(u, p.x, p.y, p.x - oldX, p.y - oldY);
                if (d <= Sq(p.coreRadius + u.radius)) { Hit(u.damage); u.hp = 0; }
                else if (d <= Sq(p.grazeRadius + u.radius) && !u.grazed) { u.grazed = true; Graze(); }
            }
        foreach (var beam in w.lasers)
        {
            if (beam.state == "active")
            {
                double d = Dist(p.x, p.y, beam.x1, beam.y1, beam.x2, beam.y2);
                if (d <= Sq(p.coreRadius)) Hit(1);
                else if (d <= Sq(p.grazeRadius) && !beam.grazed)
                {
                    Graze();
                    beam.grazed = true;
                }
                beam.x2 += beam.drift;
            }
            beam.remainMs = Dec(beam.remainMs);
            if (beam.state == "warning" && beam.remainMs == 0) { beam.state = "active"; beam.remainMs = 1000; }
        }
        w.lasers.RemoveAll(a => a.remainMs <= 0);
        Clean(w.enemies); Clean(w.drops); Clean(w.enemyBullets); Clean(w.playerBullets);
        foreach (var c in offspring) Add(w.enemies, "drone", c.x, c.y, c.dx, 3, 1, 6, 12);
        offspring.Clear();
        if (w.boss is { } boss)
        {
            boss.invincibleMs = Dec(boss.invincibleMs);
            if (boss.coreHp <= 0)
            {
                w.score += 2000;
                if (w.mode == "endless") NewWave(); else w.phase = "won";
            }
        }
        if (p.hp <= 0) w.phase = "lost";
    }
}
