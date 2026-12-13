// League captains use the same production queues, income, cooldowns and
// contact lists as a human. A strategic destination is a known starting port.
// Actual targets must come from a current sighting.
partial class World
{
    static readonly string[] CoastPlan = ["plant", "refinery", "barracks", "works", "lab", "plant", "radar", "plant", "relay", "storm", "plant", "gate"];
    static readonly string[] ForgePlan = ["plant", "refinery", "barracks", "works", "lab", "plant", "coil", "plant", "radar", "ash", "plant", "aegis"];
    static readonly string[] ChoirPlan = ["bio", "refinery", "barracks", "works", "bio", "lab", "bio", "vortex", "bio", "bell", "bio", "bloom"];
    static readonly string[] CoastWing = ["glider", "prism", "lancer", "veil", "prism"];
    static readonly string[] ForgeWing = ["bastion", "shuttle", "atlas", "kite", "bastion"];
    static readonly string[] ChoirWing = ["spinner", "riot", "siphon", "lifter", "spinner"];

    bool SiteFor(Piece port, string kind, out int x, out int y)
    {
        int direction = port.x > W / 2 ? -1 : 1, bank = port.y > H / 2 ? 1 : -1;
        // Keep the collector alley down the middle open.
        for (int ring = 1; ring <= 4; ring++)
            for (int j = 1; j <= 9; j++)
            {
                x = port.x + direction * (j <= 4 ? j : 4 - j);
                y = port.y + bank * ring;
                if (x > 0 && y > 0 && x < W - 1 && y < H - 1 && Space(port, kind, x, y))
                    return true;
                y = port.y - bank * ring;
                if (ring >= 2 && x > 0 && y > 0 && x < W - 1 && y < H - 1 && Space(port, kind, x, y))
                    return true;
            }
        x = y = 0;
        return false;
    }

    int Count(string side, string type)
    {
        int n = 0;
        foreach (var p in all)
            if (p.side == side && p.alive && p.type == type)
                n++;
        return n;
    }

    void Commission(Piece port, string kind)
    {
        var data = chart.types[kind];
        var bank = port.team;
        if (bank.funds < data.price || bank.queues[Lane(kind)] != null || !Has(port.side, data.parent))
            return;
        if (data.domain == "site")
        {
            if (SiteFor(port, kind, out int x, out int y))
                Queue(port, kind, x, y);
            return;
        }
        int freeX = -1, freeY = 0;
        foreach (var (dx, dy) in Dirs)
        {
            int x = port.x + dx, y = port.y + dy;
            if (!On(x, y) || !Space(port, kind, x, y))
                continue;
            if (all.Exists(b => b.free && b.x == x && b.y == y))
                continue;
            freeX = x;
            freeY = y;
            break;
        }
        if (freeX >= 0)
            Queue(port, kind, freeX, freeY);
    }

    void Helm(string side)
    {
        if (tick % 30 != 1 || result != "playing")
            return;
        var port = all.Find(b => b.side == side && b.free && b.type is "rig" or "hub");
        if (port == null)
            return;
        if (port.type == "rig")
            Transform(port, "hub");
        var bank = sides[side];
        int wave = tick / 60;
        var plan = side switch
        {
            "tide" => CoastPlan,
            "ember" => ForgePlan,
            _ => ChoirPlan
        };
        var wing = side switch
        {
            "tide" => CoastWing,
            "ember" => ForgeWing,
            _ => ChoirWing
        };
        int plants = 0;
        foreach (var type in plan)
        {
            if (type is "bio" or "plant")
                plants++;
            if (Count(side, type) >= (type is "plant" or "bio" ? plants : 1))
                continue;
            Commission(port, type);
            break;
        }
        int strength = 0;
        foreach (var a in all)
            if (a.free && a.side == side && !a.site)
                strength++;
        if (strength < 42)
        {
            bool advanced = Has(side, "lab");
            string mix = wing[wave % wing.Length];
            if (setup.map is "isles" or "delta" && advanced && wave % 2 == 0)
                mix = side switch
                {
                    "ember" => "kite",
                    "choir" => "siphon",
                    _ => "glider"
                };
            if (!advanced && chart.types[mix].parent == "lab")
                mix = side switch
                {
                    "tide" => "lancer",
                    "choir" => "spinner",
                    _ => "bastion"
                };
            string worker = side == "tide" ? "mule" : "hauler";
            if (Count(side, worker) == 0)
                Commission(port, worker);
            else
                Commission(port, mix);
            if (strength < 14 && bank.funds >= 350)
                Commission(port, side switch
                {
                    "tide" => wave % 3 == 1 ? "ranger" : "scout",
                    "choir" => "binder",
                    _ => wave % 2 == 0 ? "guard" : "archer"
                });
        }
        int homeIndex = Array.IndexOf(setup.factions, side);
        int raidIndex = (homeIndex + 1 + tick / 900 % (setup.factions.Length - 1)) % setup.factions.Length;
        int goX = raidIndex == 0 ? 3 : 34, goY = raidIndex == 1 ? 27 : 4;
        foreach (var a in all)
        {
            if (!a.free || a.side != side)
                continue;
            if (a.site && !a.special)
            {
                if (a.hp < a.spec.hp / 2 && bank.funds > 400)
                    a.repair = true;
                continue;
            }
            if (a.type is "mule" or "hauler")
            {
                a.oreX = port.x < W / 2 ? 6 : 31;
                a.oreY = port.y > H / 2 ? 28 : 5;
                continue;
            }
            Piece? contact = null;
            int best = int.MaxValue;
            foreach (var b in all)
            {
                if (!b.free || b.side == side || b.side == "neutral" || !Visible(b, side))
                    continue;
                int priority = a.Dist(b) * 5 + (b.type == "hub" ? -14 : b.site ? 3 : 0);
                if (priority < best)
                {
                    best = priority;
                    contact = b;
                }
            }
            if (a.special)
            {
                if (contact == null || bank.low || a.reload != 0 || !Operational(a))
                    continue;
                if (a.type == "aegis")
                    Cast(a, new("cast", a.id, x: port.x + 1, y: port.y));
                else if (a.type == "gate")
                    Cast(a, new("cast", a.id, x: port.x + 1, y: port.y, dx: contact.x, dy: contact.y));
                else
                    Cast(a, new("cast", a.id, x: contact.x, y: contact.y));
                continue;
            }
            if (a.type == "binder")
            {
                var victim = all.Find(e => e.free && !e.site && e.type != "binder" && e.side != side && e.side != "neutral"
                    && e.shield == 0 && e.owner == 0 && a.Dist(e) <= 6 && Visible(e, side));
                if (victim != null)
                {
                    Bind(a, victim);
                    continue;
                }
            }
            if (a.type == "siphon" && contact is { site: true } && a.Dist(contact) <= 4)
            {
                if (contact.drain == 0)
                {
                    foreach (var site in all)
                        if (site.drain == a.id)
                            site.drain = 0;
                    contact.drain = a.id;
                    dirtyPower = true;
                }
                a.target = 0;
                a.gx = -1;
                continue;
            }
            if (contact != null)
            {
                a.target = contact.id;
                if (a.Dist(contact) <= a.spec.reach)
                    a.gx = -1;
                else
                {
                    a.gx = contact.x;
                    a.gy = contact.y;
                }
            }
            else
            {
                a.target = 0;
                a.gx = goX;
                a.gy = goY;
            }
        }
    }
}
