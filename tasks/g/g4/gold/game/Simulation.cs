partial class World
{
    bool Charged(Piece p)
    {
        int n = 0;
        foreach (var q in all)
            if (q.charge == p.id && q.free && q.side == p.side && q.Dist(p) <= 3)
                n++;
        return n >= 2;
    }
    bool Operational(Piece a)
    {
        if (Get(a.drain) != null)
            return false;
        return !a.site || !Team(a).low || a.type == "turret" || a.type == "coil" && Charged(a);
    }
    static bool Accepts(Piece a, Piece b) => a.stance switch
    {
        "air" => b.air,
        "ground" => !b.air,
        _ => true
    };
    bool Legal(Piece a, Piece b, int reach)
    {
        contacts++;
        if (!b.free || a == b || (a.side == b.side && a.confused == 0) || b.side == "neutral" || a.Dist(b) > reach)
            return false;
        if (b.air && !(a.type is "archer" or "flak" or "glider" or "shuttle" or "socket" or "spinner" or "atlas" or "vortex" or "roost"))
            return false;
        if (!Accepts(a, b))
            return false;
        return (a.type == "cutter" && b.type == "eel") || Visible(b, a.side);
    }
    Piece? Focus(Piece a, int reach)
    {
        Piece? best = null;
        int distance = reach + 1;
        void Visit(Piece b)
        {
            if (!Legal(a, b, reach))
                return;
            int d = a.Dist(b);
            if (d < distance || d == distance && b.id < best!.id)
            {
                best = b;
                distance = d;
            }
        }
        for (int y = Math.Max(0, (a.y - reach) / 6); y <= Math.Min(SH - 1, (a.y + reach) / 6); y++)
            for (int x = Math.Max(0, (a.x - reach) / 6); x <= Math.Min(SW - 1, (a.x + reach) / 6); x++)
                foreach (var b in bins[y * SW + x])
                    Visit(b);
        return best;
    }
    void Act(Piece a)
    {
        bool room = a.inside != 0 && Get(a.inside)?.type == "house";
        if ((!room && !a.free) || a.charge != 0 || a.erasing > 0 || a.form == "repair" || a.spec.force == 0 || !Operational(a))
            return;
        int reach = a.spec.reach, damage = a.spec.force, period = a.spec.period;
        if (room || a.deployed)
            reach *= 2;
        if (a.form == "focus")
        {
            reach = 9;
            damage = 66;
        }
        if (a.form == "rapid")
        {
            period = 5;
            damage = 19;
        }
        if (a.form == "sky")
            damage *= 2;
        if (a.rank > 0)
            damage = damage * (4 + a.rank) / 4;
        if (a.rank == 2)
            period = Math.Max(2, period / 2);
        if (a.type == "coil" && Charged(a))
        {
            damage += 35;
            reach += 3;
        }
        Piece? target = Get(a.target);
        if (season && target != null && (!target.free || !Visible(target, a.side) ||
            !Accepts(a, target) || (a.side == target.side && a.confused == 0)))
        {
            // Finish moving toward the last sighting, never track through fog.
            if (target.side == a.side || !target.free || !Accepts(a, target))
                a.target = 0;
            target = null;
        }
        if (target != null && a.Dist(target) > reach && !a.site && !a.deployed)
        {
            a.gx = target.x;
            a.gy = target.y;
        }
        if (a.reload > 0)
            return;
        if (target == null || !target.free || a.Dist(target) > reach || !Visible(target, a.side))
        {
            if ((setup.battle || a.computer || a.confused > 0 || room || a.site || a.type == "hauler") && tick % 3 == a.id % 3)
                target = Focus(a, reach);
            else
                return;
        }
        if (target == null)
        {
            a.heat = 0;
            return;
        }
        if (a.target == target.id && a.gx == target.x && a.gy == target.y)
            a.gx = -1;
        if (a.type == "relay")
        {
            int n = 0;
            foreach (var q in all)
                if (q.free && q != a && q.type == "relay" && q.side == a.side && q.Dist(a) <= 5 && Operational(q) && n < 8)
                {
                    n++;
                    fields.Add(new("beam", a.side, a.x, a.y, tick + 8, q.id, a.id));
                }
            damage = damage * (2 + 3 * n) / 2;
        }
        if (a.type == "spinner" || a.type == "vortex")
        {
            int ramp = ranked ? 4 : 3;
            period /= 1 + Math.Min(2, a.heat / ramp);
            a.heat++;
        }
        if (a.type == "veil")
            a.revealed = 75;
        a.reload = period;
        a.fires++;
        fired++;
        if (a.form == "burst")
        {
            Burst(a);
            Kill(a);
            return;
        }
        if (a.type == "scribe" || a.form == "erase")
        {
            if (target.shield == 0 && ++target.erasing >= 3)
                Kill(target, a);
            return;
        }
        if (a.type is "buoy" or "roost" or "cutter")
        {
            shots.Add(new(a.id, target.id, a.spec.channel, damage, tick + 12, a.type));
            return;
        }
        Damage(a, target, damage, a.spec.channel);
        if (a.type == "atlas")
            Damage(a, target, damage, a.spec.channel);
        if (a.type == "prism")
        {
            int bounced = 0;
            fields.Add(new("beam", a.side, target.x, target.y, tick + 9, a.id, target.id));
            foreach (var p in all)
                if (p != target && p.free && p.side != a.side && p.side != "neutral" &&
                p.Dist(target) <= 3 && Visible(p, a.side))
                {
                    Damage(a, p, damage / 2, a.spec.channel);
                    fields.Add(new("beam", a.side, p.x, p.y, tick + 9, target.id, p.id));
                    if (++bounced == 5)
                        break;
                }
        }
    }
    void Effects()
    {
        if (shots.Count == 0 && fields.Count == 0)
            return;
        for (int i = shots.Count - 1; i >= 0; i--)
        {
            var s = shots[i];
            if (s.due > tick)
                continue;
            shots.RemoveAt(i);
            if (Get(s.to) is not Piece q)
                continue;
            bool stopped = false;
            if (s.kind != "cutter")
                foreach (var p in all)
                    if (p.free && p.side == q.side && p.type is "flak" or "archer" or "vortex" && p.Dist(q) <= 5 && Operational(p))
                    {
                        stopped = true;
                        p.fires++;
                        break;
                    }
            if (!stopped)
                Damage(Get(s.from), q, s.force, s.channel);
            else if (s.kind == "roost" && Get(s.from) is Piece carrier)
                carrier.reload += 20;
        }
        for (int i = fields.Count - 1; i >= 0; i--)
        {
            var f = fields[i];
            if (f.end <= tick)
            {
                fields.RemoveAt(i);
                if (f.kind == "comet")
                {
                    foreach (var q in all)
                        if (q.free && q.Dist(f.x, f.y) <= 3)
                            Damage(Get(f.from), q, 240);
                    fields.Add(new("fallout", f.side, f.x, f.y, tick + 1800, f.from));
                }
            }
            else if (f.kind == "storm" && tick % 10 == 0)
            {
                int x = f.x + Rand(5) - 2, y = f.y + Rand(5) - 2;
                foreach (var p in all)
                    if (p.free && p.Dist(x, y) <= 2)
                        Damage(Get(f.from), p, 35);
            }
        }
        if (tick % 30 == 0 && fields.Exists(static f => f.kind == "fallout"))
            foreach (var p in all)
                if (p.free)
                {
                    int dose = 0;
                    foreach (var f in fields)
                        if (f.kind == "fallout" && p.Dist(f.x, f.y) <= 3)
                            dose += 1 + (f.end - tick) / 180;
                    if (dose > 0)
                        Damage(null, p, ranked ? Math.Min(12, dose) : dose);
                }
    }
    void Status(Piece p)
    {
        if (p.shield > 0)
            p.shield--;
        if (season && p.drain > 0 && (Get(p.drain) is not Piece siphon ||
            !siphon.free || siphon.side == p.side || p.Dist(siphon) > 4))
        {
            p.drain = 0;
            dirtyPower = true;
        }
        if (p.revealed > 0)
            p.revealed--;
        if (p.confused > 0)
            p.confused--;
        if (p.reload > 0 && (!p.special || Operational(p)))
            p.reload--;
        if (p.tag > 0 && --p.tag == 0)
            Burst(p);
        if (!p.alive)
            return;
        if (Get(p.inside) is Piece parent)
        {
            p.x = parent.x;
            p.y = parent.y;
            if (p.type == "mite" && tick % 15 == 0)
                Damage(p, parent, 30);
            return;
        }
        if (p.repair && p.hp < p.spec.hp && Team(p).funds > 0)
        {
            p.hp++;
            Team(p).funds--;
        }
        if ((p.rank == 2 || p.type == "atlas") && tick >= p.healAt && tick % 15 == 0 && p.hp < p.spec.hp)
            p.hp++;
        if (p.type == "refinery" && Get(p.drain) is Piece leech && tick % 30 == 0)
        {
            int n = Math.Min(50, Team(p).funds);
            Team(p).funds -= n;
            Team(leech).funds += n;
        }
        if (p.type == "well" && p.side != "neutral" && tick % 30 == 0 && Get(p.drain) == null)
            Team(p).funds += 60;
        if (p.type == "beacon" && p.side != "neutral" && tick % 300 == 0 && Get(p.drain) == null)
            Team(p).reinforcements++;
        if (p.type is "garage" or "station" && tick % 15 == 0 && Get(p.drain) == null)
            foreach (var q in all)
                if (q.free && !q.site && !q.foot && q.side == p.side && p.Dist(q) <= 1)
                    Clean(q);
        Harvest(p);
        Route(p);
    }
    public void Run(int n, List<string>? hashes = null)
    {
        Require(n >= 0 && n <= 120000 && tick <= int.MaxValue - 4096 - n);
        for (int i = 0; i < n; i++)
        {
            tick++;
            foreach (var side in setup.factions)
            {
                var s = sides[side];
                if (s.blackout > 0 && --s.blackout == 0)
                    dirtyPower = true;
                if (s.reveal > 0 && --s.reveal == 0)
                    dirtySight = true;
                if (s.emp > 0 && --s.emp == 0)
                    dirtyPower = true;
                if (s.reinforcements > 0)
                {
                    Spawn(side == "tide" ? "scout" : "guard", side, 7, 7);
                    s.reinforcements--;
                }
            }
            foreach (var s in setup.ai)
                Strategy(s);
            Power();
            foreach (var side in setup.factions)
                Build(side);
            Traffic();
            foreach (var p in all)
                if (p.alive)
                {
                    updates++;
                    Status(p);
                }
            Reindex();
            Vision();
            Effects();
            foreach (var p in all)
                if (p.alive)
                    Act(p);
            Retire();
            Objective();
            Power();
            Vision();
            if (hashes != null)
                hashes.Add(Hash());
        }
        Power();
        Vision();
    }
}
