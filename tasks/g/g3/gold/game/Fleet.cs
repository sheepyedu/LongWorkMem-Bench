using System.Reflection;

sealed class Plane
{
    public string fighter = "nova", path = "none";
    public int heat, reload, mastery = 1, xp, weaponLv = 1, kills, charge, lockout;
}
sealed class Squadron
{
    public int active, tagCd, previous, level = 1, xp, reserve, sync, jam, relayCd, tags, link, salvage;
    public string last = "", doctrine = "none";
    public Plane[] slots = [];
    [System.Text.Json.Serialization.JsonIgnore]
    public Plane Lead => slots[active];
    public static string[] Names = "nova pierce kite frost echo spark ember viper".Split();
    public static string[] Monsters = "scout elite bulwark shade brood mimic nurse siphon hunter hive".Split();
    public static Squadron New(string[] list)
    {
        if (list.Length != 4 || list.Distinct().Count() != 4 || list.Any(x => !Names.Contains(x)))
            throw new ArgumentException();
        return new() { slots = list.Select(x => new Plane { fighter = x }).ToArray() };
    }
}

sealed partial class Game
{
    public static readonly int Ports = Assembly.GetExecutingAssembly().GetManifestResourceNames()
        .Count(x => x.StartsWith("route", StringComparison.Ordinal) && x.EndsWith(".csv", StringComparison.Ordinal));
    static readonly Dictionary<int, int[][]> maps = [];
    static int[][] Map(int port)
    {
        if (maps.TryGetValue(port, out var rows)) return rows;
        using var input = Assembly.GetExecutingAssembly().GetManifestResourceStream($"route{port}.csv")!;
        using var reader = new StreamReader(input);
        return maps[port] = reader.ReadToEnd().Split('\n', StringSplitOptions.RemoveEmptyEntries)
            .Select(line => line.Split(',').Select(int.Parse).ToArray()).ToArray();
    }
    Squadron f => w.fleet!;
    Plane lead => f.Lead;
    public void Bind()
    {
        if (w.route is < 0 or > 7 || w.port < 0 || w.port > Ports || (w.port != 0 && w.fleet == null)
            || w.threat is not ("standard" or "siege" or "rush" or "swarm" or "mirror" or "bounty")) throw new ArgumentException();
        if (w.fleet == null) return;
        var names = f.slots.Select(x => x.fighter).ToArray();
        if (names.Length != 4 || names.Distinct().Count() != 4 ||
            names.Any(x => !Squadron.Names.Contains(x)) || f.active is < 0 or > 3 ||
            f.slots.Any(x => x.mastery is < 1 or > 6 || x.heat is < 0 or > 100 ||
                       x.weaponLv is < 1 or > 4 || x.path is not ("none" or "red" or "blue")))
            throw new ArgumentException();
        p.loadout = gear with { fighter = lead.fighter };
        p.weaponLv = lead.weaponLv;
    }
    void Select(int mask)
    {
        int press = mask & ~f.previous;
        f.previous = mask;
        f.tagCd = Math.Max(0, f.tagCd - 1);
        f.jam = Math.Max(0, f.jam - 1);
        f.link = Math.Max(0, f.link - 1);
        f.relayCd = Math.Max(0, f.relayCd - 1);
        foreach (Plane a in f.slots)
        {
            bool bench = a != lead;
            a.heat = Math.Max(0, a.heat - (bench ? 3 : 1));
            a.reload = Math.Max(0, a.reload - 1);
            a.lockout = Math.Max(0, a.lockout - 1);
        }
        int dir = (mask & 192) switch { 64 => 1, 128 => -1, _ => 0 };
        if (dir != 0 && (press & 192) != 0 && f.tagCd == 0 && f.jam == 0)
        {
            for (int j = 1; j < 4; j++)
            {
                int next = (f.active + j * dir + 4) % 4;
                if (f.slots[next].lockout != 0) continue;
                lead.charge = 0;
                f.last = lead.fighter;
                f.active = next;
                f.tagCd = lead.path == "blue" ? 9 : 15;
                f.link = 12;
                f.tags++;
                p.loadout = gear with { fighter = lead.fighter };
                p.weaponLv = lead.weaponLv;
                break;
            }
        }
        if ((press & 3072) is 1024 or 2048 && (mask & 3072) != 3072)
        {
            if (w.focus)
            {
                if (f.level >= 4 && f.doctrine == "none") f.doctrine = (mask & 1024) != 0 ? "storm" : "harbor";
            }
            else if (lead.mastery >= 3 && lead.path == "none") lead.path = (mask & 1024) != 0 ? "red" : "blue";
        }
        if ((press & 8192) != 0 && f.reserve >= 8 && lead.heat > 0)
        {
            f.reserve -= 8;
            lead.heat = Math.Max(0, lead.heat - 50);
        }
        if ((press & 4096) != 0 && f.sync >= 12 && f.relayCd == 0 && f.jam == 0)
        {
            var a = f.slots[(f.active + 3) % 4];
            if (a.lockout == 0 && a.heat <= 80)
            {
                f.sync -= 12; f.relayCd = 45; a.heat += 20;
                Volley(a, 1, true);
            }
        }
        if ((mask & 512) != 0) lead.charge = Math.Min(30, lead.charge + 1);
        else
        {
            int rank = lead.charge / 10;
            lead.charge = 0;
            if (rank > 0) Primary(rank);
            else if ((mask & 256) != 0 || !w.sandbox) Primary(0);
        }
    }
    void Primary(int rank)
    {
        if (lead.reload != 0 || lead.lockout > 0) return;
        int cost = 8 + 6 * rank + (lead.path == "red" ? 4 : 0);
        if (w.ruleset == "season" && f.doctrine == "storm" && f.link > 0) cost += 3;
        if (lead.heat + cost > 100) { lead.lockout = 24; return; }
        lead.heat += cost;
        lead.reload = Math.Max(2, (p.overdriveMs > 0 ? 4 : 8) + rank * 2 - (lead.path == "blue" ? 2 : 0));
        Volley(lead, rank, false);
    }
    void Volley(Plane a, int rank, bool relay)
    {
        int power = (12 + 4 * a.weaponLv + 3 * a.mastery + f.level + (a.path == "red" ? 9 : 0)) * (1 + rank);
        if (f.link > 0 && f.last != a.fighter && f.last != "") power += 7;
        if (w.ruleset == "season" && f.doctrine == "storm" && f.link > 0 && !relay) power += 10;
        void Emit(int dx, int dy, int offset = 0)
        {
            Unit u = Add(w.playerBullets, a.fighter, p.x + offset, p.y - 14, dx, dy, power);
            u.owner = a.fighter; u.rank = rank; u.relay = relay;
        }
        switch (a.fighter)
        {
            case "nova": Emit(-2, -14); Emit(0, -14); Emit(2, -14); break;
            case "pierce": Emit(0, -23); break;
            case "kite": Emit(-7, -11); Emit(7, -11); break;
            case "frost": Emit(0, -10, -6); Emit(0, -10, 6); break;
            case "echo": Emit(0, -12); break;
            case "spark": Emit(0, -18); break;
            case "ember": Emit(0, -9); break;
            case "viper": Emit(-1, -13); Emit(1, -13); break;
        }
    }
    void Credit(Plane a, int points)
    {
        a.xp += points;
        while (a.mastery < 6 && a.xp >= 6 + 4 * a.mastery)
        {
            a.xp -= 6 + 4 * a.mastery;
            a.mastery++;
        }
        if (a.mastery == 6)
        {
            f.reserve = Math.Min(60, f.reserve + a.xp); a.xp = 0;
        }
    }
    void Award(Unit e)
    {
        if (e.reward <= 0 || e.kind == "drone" || e.owner == "") return;
        var a = f.slots.FirstOrDefault(x => x.fighter == e.owner);
        if (a == null) return;
        int value = e.reward + (e.elite ? 4 : 0);
        if (w.ruleset == "season" && w.mode == "endless" && e.elite)
        {
            int gain = Math.Min(4, 4 - f.salvage);
            value = e.reward + gain;
            f.salvage += gain;
        }
        if (w.threat == "bounty" && e.elite && a != lead) value *= 2;
        f.xp += value;
        while (f.level < 10 && f.xp >= 12 * f.level)
        {
            f.xp -= 12 * f.level;
            f.level++;
            f.sync = Math.Min(30, f.sync + 3);
        }
        if (f.level == 10) f.xp = 0;
        a.kills++;
        Credit(a, value);
        if (a != lead)
        {
            Credit(lead, value / (w.ruleset == "season" && f.doctrine == "harbor" && w.mode == "campaign" ? 2 : 4));
            f.sync = Math.Min(30, f.sync + 2);
        }
    }
    void SpawnRoute(int k)
    {
        if (w.port == 0 || k < 1 || k > 97) return;
        int row = (((w.stage - 1) * 8 + w.route) * 16 + (w.wave - 1) % 16) * 2;
        for (int side = 0; side < 2; side++)
        {
            int[] r = Map(w.port)[row + side];
            if (r[3] != k) continue;
            var e = Add(w.enemies, Squadron.Monsters[r[0]], r[1], r[2], 0, 0, 1, 12, r[4]);
            e.routeRow = row + side; e.reward = r[5]; e.affinity = r[9]; e.elite = w.wave % 4 == 0;
            if (w.threat == "mirror") { e.x = 479 - e.x; e.affinity = (e.affinity + 1) % 3; }
            if (w.threat == "siege") { e.hp += 12 * w.stage; e.elite = true; }
            if (w.threat == "swarm")
            {
                foreach (int dx in new int[] { -16, 16 })
                    Add(w.enemies, "drone", e.x + dx, e.y, 0, 3, 1, 6, 12);
            }
        }
    }
    void Patrol(Unit e)
    {
        e.age++;
        if (e.routeRow >= 0)
        {
            var r = Map(w.port)[e.routeRow];
            int i = 11 + 2 * Math.Min(3, (e.age - 1) / r[10]);
            e.vx = e.age > 4 * r[10] ? 0 : r[i];
            e.vy = e.age > 4 * r[10] ? 4 : r[i + 1];
            if (w.threat == "mirror") e.vx = -e.vx;
            if (w.threat == "rush") e.vy *= 2;
            if (!w.sandbox && e.age % (w.threat == "rush" ? r[7] / 2 : r[7]) == 0)
            {
                int n = r[6] == 1 ? 3 : 1;
                for (int j = 0; j < n; j++)
                    Add(w.enemyBullets, r[6] switch { 2 => "sniper", 3 => "homing", _ => "normal" }, e.x, e.y,
                        r[6] == 0 ? Math.Clamp((p.x - e.x) / 50, -4, 4) : (j - n / 2) * 2, r[8]);
            }
        }
        if (e.kind == "hunter") e.vx = Math.Clamp(p.x - e.x, -3, 3);
        if (e.kind == "siphon" && e.age % 20 == 0 && Sq(p.x - e.x) + Sq(p.y - e.y) <= 14400)
        {
            f.jam = 12;
            f.sync = Math.Max(0, f.sync - 3);
        }
        if (e.kind == "nurse" && e.age % 15 == 0)
        {
            var a = Near(e, 90);
            if (a != null) a.hp += 6;
        }
        if (e.kind == "hive" && e.age % 30 == 0 && e.age <= 90)
            offspring.Add((e.x, e.y, 0));
        if (e.slow > 0) { e.vx = e.vy = 0; e.slow--; }
        else if (e.routeRow < 0 && (e.savedX != 0 || e.savedY != 0))
        {
            e.vx = e.savedX; e.vy = e.savedY; e.savedX = e.savedY = 0;
        }
        if (e.burn > 0)
        {
            e.burn--;
            if (e.burn % 4 == 0) Hurt(e, 5, e.source);
        }
    }
    Unit? Near(Unit origin, int range)
    {
        Unit? best = null;
        double limit = (double)range * range;
        foreach (var other in w.enemies)
        {
            if (other == origin || other.hp <= 0) continue;
            double d = Sq(other.x - origin.x) + Sq(other.y - origin.y);
            if (d > limit || (d == limit && best != null && string.CompareOrdinal(other.id, best.id) >= 0)) continue;
            best = other;
            limit = d;
        }
        return best;
    }
    void Hurt(Unit e, double amount, string owner)
    {
        if (e.hp <= 0) return;
        e.hp -= amount;
        if (e.hp <= 0)
        {
            e.owner = owner;
            if (e.kind == "brood")
                foreach (int dx in new[] { -2, 2 }) offspring.Add((e.x, e.y, dx));
        }
    }
    readonly List<(double x, double y, int dx)> offspring = [];
    void Impact(Unit u, Unit e)
    {
        string owner = u.owner == "" ? lead.fighter : u.owner;
        if (e.kind == "shade" && !w.focus && u.rank == 0) return;
        if (e.kind == "mimic" && u.rank == 0 && e.guard == 0)
        {
            e.guard = 1;
            Add(w.enemyBullets, "fragment", e.x, e.y, 0, 3);
            return;
        }
        double d = u.damage;
        if (e.kind == "bulwark" && u.kind != "pierce" && u.rank == 0) d *= .25;
        if (e.affinity >= 0)
        {
            int color = Array.IndexOf(Squadron.Names, owner) % 3;
            d *= color == e.affinity ? .5 : (color + 1) % 3 == e.affinity ? 1.5 : 1;
        }
        if (e.mark != "" && e.mark != owner) { d += 12; e.mark = ""; }
        if (u.kind == "viper") e.mark = owner;
        if (u.kind == "ember") { e.burn = 12; e.source = owner; }
        if (u.kind == "frost")
        {
            if (e.slow == 0 && e.savedX == 0 && e.savedY == 0) { e.savedX = e.vx; e.savedY = e.vy; }
            e.slow = 6;
        }
        Hurt(e, d, owner);
        if (u.kind == "spark" && Near(e, 80) is { } next) Hurt(next, d / 2, owner);
    }
    void Guide(Unit u)
    {
        u.age++;
        if (u.kind == "echo" && u.age == 19) { u.vy = 12; ReleaseHits(u); }
        if (u.kind == "kite" && (u.x + u.vx < 0 || u.x + u.vx > 479) && u.guard == 0)
        {
            u.vx = -u.vx; u.guard = 1;
        }
        if (u.kind == "viper" && Near(u, int.MaxValue) is { } a)
        {
            u.vx = Math.Clamp(a.x - u.x, -4, 4);
        }
    }
}
