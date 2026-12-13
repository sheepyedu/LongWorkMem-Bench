partial class World
{
    void Transform(Piece p, string type)
    {
        int hp = p.hp, max = p.spec.hp;
        p.type = type;
        p.hp = (int)Math.Clamp((long)hp * p.spec.hp / max, 1, 10_000_000);
        p.gx = -1;
        Invalidate();
    }
    void Kill(Piece p, Piece? source = null)
    {
        p.hp = 0;
        casualties = true;
        Invalidate();
        if (source != null && source.alive && source.side != p.side && p.side != "neutral" && (!season || p.type != "bridge"))
            source.xp++;
        foreach (var e in all)
            if (e.alive)
            {
                if (e.inside == p.id)
                {
                    if (e.type == "mite")
                    {
                        e.inside = 0;
                        continue;
                    }
                    if (p.type == "house")
                    {
                        e.inside = 0;
                        e.hp = Math.Max(1, e.hp / 2);
                    }
                    else
                        Kill(e);
                }
                if (e.owner == p.id)
                {
                    e.owner = 0;
                    Faction(e, e.home);
                }
                if (e.charge == p.id)
                    e.charge = 0;
                if (e.drain == p.id)
                    e.drain = 0;
            }
        if (p.type != "bridge")
            return;
        land[At(p.x, p.y)] = "water";
        ResetPaths();
        foreach (var e in all)
            if (e.free && e.Dist(p) == 0 && !e.air)
            {
                if (e.spec.domain is "sea" or "amphib")
                    e.submerged = true;
                else
                    Kill(e);
            }
    }
    void Damage(Piece? from, Piece b, int power, int channel = -1)
    {
        if (!b.alive || b.shield > 0)
            return;
        int loss = channel < 0 ? power : Math.Max(1, power * chart.matrix[b.spec.armor][channel] / 100);
        b.hp -= loss;
        b.healAt = tick + 90;
        impact++;
        if (from != null)
            from.hits++;
        if (b.hp <= 0)
            Kill(b, from);
    }
    void Burst(Piece p)
    {
        var core = Get(p.inside) ?? p;
        foreach (var q in all)
            if (q.free && q.Dist(core) <= 2)
                Damage(null, q, 200);
        fields.Add(new("pulse", p.side, core.x, core.y, tick + 15));
    }
    // A controller may itself be borrowed. Never allow a cycle in that chain.
    void ValidateLink(Piece child, Piece parent)
    {
        int budget = all.Count;
        for (Piece? node = parent; node != null; node = Get(node.owner))
            Require(node != child && --budget >= 0);
    }
    void Bind(Piece a, Piece b)
    {
        Require(!b.site && b.free && b.side != a.side && b.shield == 0 && a.owner != b.id);
        ValidateLink(b, a);
        foreach (var p in all)
            if (p.owner == a.id)
            {
                Faction(p, p.home);
                p.owner = 0;
            }
        Faction(b, a.side);
        b.owner = a.id;
        b.target = 0;
        b.gx = -1;
        b.charge = 0;
    }
    void Load(Piece a, Piece b)
    {
        int capacity = b.type switch
        {
            "socket" => 1,
            "house" => 5,
            "ferry" => 6,
            "shuttle" => 4,
            "bio" => 4,
            _ => 0
        };
        Require(b.free && a.foot && a.Dist(b) <= 2 && (a.side == b.side || b.side == "neutral")
                && all.Count(p => p.alive && p.inside == b.id) < capacity);
        if (b.side == "neutral")
            Faction(b, a.side);
        a.inside = b.id;
        if (season)
        {
            a.x = b.x;
            a.y = b.y;
        }
        a.gx = -1;
        a.target = 0;
        a.charge = 0;
        if (b.type == "socket")
            b.form = a.type switch
            {
                "mason" => "repair",
                "archer" => "sky",
                "ranger" => "focus",
                "tagger" or "sliptag" => "burst",
                "scribe" => "erase",
                _ => "rapid"
            };
    }
    void Infiltrate(Piece a, Piece b)
    {
        Require(a.type == "mask" && b.site && b.side != "neutral" && a.side != b.side && a.Dist(b) <= 2 && !Sensor(a, b.side));
        var spy = Team(a);
        var victim = Team(b);
        switch (b.type)
        {
            case "plant":
            case "bio":
                victim.blackout = 1800;
                break;
            case "refinery":
                int amount = victim.funds / 2;
                victim.funds -= amount;
                spy.funds += amount;
                break;
            case "barracks":
                spy.trained = true;
                break;
            case "works":
                spy.veteran = true;
                break;
            case "lab":
                bool tournament = setup.mode == "tournament";
                if (tournament)
                {
                    int take = Math.Min(2000, victim.funds);
                    victim.funds -= take;
                    spy.funds += take;
                    spy.reveal = 900;
                }
                else
                    spy.unlock = b.side == "ember" ? "sliptag" : "slipguard";
                break;
            default:
                throw new ArgumentException();
        }
        Kill(a);
    }
    void Shift(Piece p, int x, int y)
    {
        if (p.foot || !On(x, y))
        {
            Kill(p);
            return;
        }
        p.x = x;
        p.y = y;
        p.gx = -1;
        p.target = 0;
        if (p.owner > 0)
        {
            Faction(p, p.home);
            p.owner = 0;
        }
        if (season)
        {
            foreach (var passenger in all)
                if (passenger.inside == p.id)
                {
                    passenger.x = x;
                    passenger.y = y;
                }
            p.submerged = false;
        }
        if (land[At(x, y)] == "water")
        {
            if (p.spec.domain is "wheel")
                Kill(p);
            else
                p.submerged = true;
        }
    }
    void Cast(Piece a, TaskOrder o)
    {
        Require(a.special && a.reload == 0 && !Team(a).low && Get(a.drain) == null);
        a.reload = 900;
        if (season)
            dirtyPower = dirtySight = true;
        if (a.type == "ash")
        {
            fields.Add(new("comet", a.side, o.x, o.y, tick + 30, a.id));
            return;
        }
        if (a.type == "storm")
        {
            fields.Add(new("storm", a.side, o.x, o.y, tick + 150, a.id));
            foreach (var side in setup.factions)
                if (side != a.side)
                    sides[side].emp = 150;
            return;
        }
        foreach (var p in all)
            if (p.free && !p.site && p.Dist(o.x, o.y) <= 1)
            {
                switch (a.type)
                {
                    case "aegis":
                        if (p.foot)
                            Kill(p);
                        else
                            p.shield = 1350;
                        break;
                    case "gate":
                        Shift(p, p.x + o.dx - o.x, p.y + o.dy - o.y);
                        break;
                    case "bloom":
                        if (p.foot)
                        {
                            Transform(p, "spinner");
                            Faction(p, a.side);
                            p.home = a.side;
                            p.owner = 0;
                        }
                        break;
                    case "bell":
                        if (p.shield == 0)
                        {
                            Faction(p, a.side);
                            p.home = a.side;
                            p.owner = p.target = 0;
                        }
                        break;
                }
            }
    }
    void Clean(Piece b)
    {
        foreach (var p in all)
            if (p.inside == b.id && p.type == "mite" && p.alive)
                Kill(p);
        b.hp = Math.Min(b.spec.hp, b.hp + 20);
    }
    void Order(string side, TaskOrder o)
    {
        var a = Get(o.id) ?? throw new ArgumentException();
        var b = Get(o.target);
        Require(a.side == side && side != "neutral" && a.free && On(o.x, o.y) && On(o.dx, o.dy));
        bool adjacent = b != null && b.free && b.Dist(a) <= 2;
        switch (o.op)
        {
            case "advance":
                Require(setup.mode == "campaign" && result == "victory" && mission < 6 && side == "tide" && a.id == 1);
                Require(mission != 5 || sides.ContainsKey("choir"));
                mission++;
                stageStart = tick;
                result = "playing";
                winner = "";
                next = 1;
                all.Clear();
                byId.Clear();
                shots.Clear();
                fields.Clear();
                ResetPaths();
                foreach (var s in setup.factions)
                {
                    Array.Clear(fog[s]);
                    Array.Fill(known[s], "unknown");
                    if (season)
                        sides[s] = new Party { funds = sides[s].funds };
                    else
                        Array.Clear(sides[s].queues);
                }
                if (season)
                    Terrain();
                casualties = false;
                Invalidate();
                Mission();
                break;
            case "move":
                Require(!a.site && !a.deployed);
                if (a.type is "scribe" or "slipguard" or "sliptag")
                    Require(a.reload == 0);
                if (a.type == "siphon")
                    foreach (var q in all)
                        if (q.drain == a.id)
                            q.drain = 0;
                a.target = a.charge = 0;
                if (season)
                    a.oreX = -1;
                if (a.type is "scribe" or "slipguard" or "sliptag")
                {
                    a.reload = a.Dist(o.x, o.y) * 4;
                    a.x = o.x;
                    a.y = o.y;
                }
                else
                {
                    a.gx = o.x;
                    a.gy = o.y;
                }
                break;
            case "attack":
                Require(b != null && b.free && b.side != side && (Visible(b, side) || b.side == "neutral"));
                Require(!season || Accepts(a, b!));
                a.target = b!.id;
                break;
            case "select":
                a.selected = !a.selected;
                break;
            case "stop":
                if (a.type == "siphon")
                    foreach (var site in all)
                        if (site.drain == a.id)
                            site.drain = 0;
                a.target = a.charge = 0;
                a.gx = a.oreX = -1;
                break;
            case "deploy":
                if (a.type == "rig")
                {
                    Require(land[At(a.x, a.y)] is "plain" or "high");
                    Transform(a, "hub");
                }
                else if (a.type == "hub")
                    Transform(a, "rig");
                else
                {
                    Require(a.type is "guard" or "scout");
                    a.deployed = !a.deployed;
                }
                break;
            case "harvest":
                Require(a.type is "mule" or "hauler" && land[At(o.x, o.y)] is "ore" or "gem");
                a.oreX = o.x;
                a.oreY = o.y;
                break;
            case "build":
                Queue(a, o.type, o.x, o.y);
                break;
            case "sell":
                Require(a.site && a.spec.price > 0);
                Team(a).funds += a.spec.price / 2;
                Kill(a);
                Spawn("guard", side, a.x, a.y);
                break;
            case "repair":
                if (b == null)
                {
                    Require(a.site && o.target == 0);
                    a.repair = !a.repair;
                }
                else
                {
                    Require(adjacent && b.side == side && (a.type == "garage" || a.type == "socket" && a.form == "repair"));
                    Clean(b);
                }
                break;
            case "board":
                Load(a, b!);
                break;
            case "unload":
                Require(a.type is "socket" or "shuttle" or "ferry" or "house" or "bio");
                foreach (var p in all)
                    if (p.inside == a.id && p.type != "mite")
                    {
                        p.inside = 0;
                        p.x = a.x;
                        p.y = a.y;
                    }
                a.form = "";
                break;
            case "claim":
                Require(a.type == "mason" && adjacent && b!.site && b.type != "bridge");
                Faction(b!, side);
                b!.home = side;
                Kill(a);
                break;
            case "restore":
                Require(a.type == "mason" && a.Dist(o.x, o.y) <= 2 && land[At(o.x, o.y)] == "water");
                Spawn("bridge", "neutral", o.x, o.y);
                ResetPaths();
                Kill(a);
                break;
            case "clear":
                Require(b?.type == "house" && a.Dist(b) <= 5 && a.type is "kite" or "skiff");
                foreach (var p in all)
                    if (p.inside == b!.id && p.alive)
                        Kill(p, a);
                break;
            case "charge":
                Require(a.type == "spark" && b?.type == "coil" && a.side == b.side && a.Dist(b) <= 3);
                a.charge = b!.id;
                break;
            case "affix":
                Require(a.type is "tagger" or "sliptag" && adjacent);
                b!.tag = 90;
                break;
            case "defuse":
                Require(a.type == "mason" && adjacent);
                b!.tag = 0;
                break;
            case "infest":
                Require(a.type == "mite" && adjacent && b!.spec.domain == "wheel" && a.side != b.side);
                if (b!.shield == 0)
                    a.inside = b.id;
                else if (ranked)
                    Kill(a);
                break;
            case "mimic":
                Require(a.type == "mask" && b!.foot && b.side != side);
                a.skin = b!.type;
                break;
            case "enter":
                Infiltrate(a, b!);
                break;
            case "cast":
                Cast(a, o);
                break;
            case "bind":
                Require(a.type == "binder" && b!.Dist(a) <= 6);
                Bind(a, b!);
                break;
            case "riot":
                Require(a.type == "riot" && a.Dist(o.x, o.y) <= 5);
                foreach (var p in all)
                    if (p.free && p.side != side && p.Dist(o.x, o.y) <= 2)
                        p.confused = 120;
                break;
            case "lift":
                Require(a.type == "lifter" && b!.side != side && b.free && b.spec.domain == "wheel" && a.Dist(b) <= 7 && b.shield == 0);
                Shift(b!, o.x, o.y);
                Damage(a, b!, 100);
                break;
            case "drain":
                Require(a.type == "siphon" && b!.site && a.Dist(b) <= 4 && b.side != side);
                foreach (var p in all)
                    if (p.drain == a.id)
                        p.drain = 0;
                b!.drain = a.id;
                break;
            case "stance":
                Require(a.type is "spinner" or "vortex" && o.type is "air" or "ground");
                a.stance = o.type;
                a.heat = 0;
                break;
            default:
                throw new ArgumentException("unknown order");
        }
    }
    // Dead objects stay valid until an iteration boundary. IDs are never recycled inside a chapter.
    void Retire()
    {
        if (!casualties)
            return;
        foreach (var p in all)
            if (!p.alive)
                byId.Remove(p.id);
        all.RemoveAll(static p => !p.alive);
        casualties = false;
    }

    public void Issue(string side, TaskOrder[] orders)
    {
        foreach (var o in orders)
        {
            Order(side, o);
            log.Add([tick, side, o]);
            Invalidate();
            Retire();
            Power();
            Vision();
        }
    }
}
