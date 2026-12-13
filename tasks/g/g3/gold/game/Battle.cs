sealed partial class Canvas
{
    void BeamArt(Beam a, int tick)
    {
        bool guide = a.state == "warning";
        int n = Math.Clamp((int)Math.Max(Math.Abs(a.x2 - a.x1), Math.Abs(a.y2 - a.y1)), 1, 4096);
        for (int layer = guide ? 1 : 3; layer >= 0; layer--)
            for (int i = 0; i <= n; i++)
            {
                if (guide && (i + tick / 2) % 18 >= 10) continue;
                int x = (int)(a.x1 + (a.x2 - a.x1) * i / n), y = (int)(a.y1 + (a.y2 - a.y1) * i / n);
                if (guide)
                {
                    if (layer == 1) Box(x - 1, y - 1, 3, 3, 0xd6681f);
                    else Dot(x, y, 0xfff284);
                }
                else if (layer == 3) { if (i % 7 == 0) Glow(x, y, 19, 0xf8185c, 66); }
                else if (layer == 2) Disc(x, y, 5, 0xc81162);
                else if (layer == 1) Disc(x, y, 3, 0xff4563);
                else Disc(x, y, 1, White);
            }
    }
    void Shot(Unit u)
    {
        int x = (int)u.x, y = (int)u.y;
        int c = u.kind switch { "missile" => Amber, "prism" => 0x8af5ff, _ => Livery[Model(u.kind)] };
        if (u.relay) Disc(x, y, 7, White, 6);
        if (u.rank > 0) { Glow(x, y, 12 + 3 * u.rank, c); Disc(x, y, 3 + u.rank, c); }
        switch (u.kind)
        {
            case "missile":
                Line(x, y, x - (int)u.vx * 4, y + 18, 0x865436, 2);
                Box(x - 2, y - 5, 5, 10, 0xc28266);
                Box(x - 1, y - 6, 3, 7, White);
                Box(x - 1, y + 5, 3, 5, Amber);
                break;
            case "kite":
            case "echo":
                Disc(x, y, 6, c, 4); Disc(x, y, 3, White, 2);
                break;
            case "spark":
                Line(x, y - 8, x + 3, y + 1, c, 3);
                Line(x + 3, y, x - 2, y + 3, White, 2);
                Line(x - 2, y + 3, x + 1, y + 12, c, 3);
                break;
            case "ember":
                Tri(x - 5, y, x, y + 15, x + 5, y, c);
                Disc(x, y, 5, 0xff6738); Disc(x, y, 3, 0xffd692); break;
            default:
                int h = u.kind == "pierce" ? 19 : 8;
                Line(x, y - h, x - (int)u.vx, y + h, Blend(c, 0x0c2d58, 85), 4);
                Line(x, y - h, x, y + 2, c, 3);
                Line(x, y - h, x, y, White);
                break;
        }
    }
    void Hostile(Unit u)
    {
        int x = (int)u.x, y = (int)u.y;
        switch (u.kind)
        {
            case "sniper":
                Glow(x, y, 8, 0xff9934, 100);
                Box(x - 2, y - 11, 5, 19, 0x71352e); Box(x - 1, y - 11, 3, 19, 0xffc321);
                Box(x, y - 5, 1, 11, White); break;
            case "homing":
                Glow(x, y, 10, 0x79ff23, 74);
                Tri(x - 8, y - 5, x, y + 5, x + 8, y - 5, 0x143a30);
                Tri(x - 7, y - 4, x, y + 4, x + 7, y - 4, 0x9bff32);
                Line(x - 4, y - 3, x, y, White); Line(x + 4, y - 3, x, y, White);
                break;
            case "fragment":
                Glow(x, y, 10, 0xff7454, 73);
                Tri(x - 4, y, x, y - 6, x + 4, y, 0xff9a31);
                Tri(x - 4, y, x, y + 6, x + 4, y, 0xff682f);
                Box(x - 1, y - 2, 3, 5, 0xffffb1);
                break;
            default:
                Glow(x, y, 10, 0xff1563, 111);
                Disc(x, y, 5, 0x670d44); Disc(x, y, 4, 0xff225d); Disc(x, y, 2, 0xffcae1);
                Box(x - 1, y - 2, 2, 2, White);
                break;
        }
    }
    void Cockpit(World w)
    {
        var p = w.player;
        int x = (int)p.x, y = (int)p.y;
        bool boost = p.overdriveMs > 0;
        if (boost)
        {
            Glow(x, y, 40, 0xff8b23, 75);
            Disc(x, y, 32, 0xc0582e, 31);
            for (int i = 0; i < 32; i++)
            {
                double a = i * Math.Tau / 32 + w.frame * .03;
                Line(x + (int)(Math.Cos(a) * 29), y + (int)(Math.Sin(a) * 29),
                     x + (int)(Math.Cos(a) * 34), y + (int)(Math.Sin(a) * 34), Amber, 2);
            }
        }
        if (p.shield > 0)
        {
            Disc(x, y, 25, 0x1468df, 23);
            Disc(x, y, 25, Cyan, 24);
        }
        if (p.invincibleMs > 0 && w.frame % 8 < 4) Disc(x, y, 27, White, 26);
        foreach (var e in w.wingmen)
        {
            int u = (int)e.x, v = (int)e.y;
            int c = e.cooldownMs > 0 ? 0x4a6b89 : p.loadout.wingman == "prism" ? 0xda96ff : Mint;
            Glow(u, v, 13, c, 83);
            Tri(u, v - 11, u - 8, v + 6, u + 8, v + 6, Ink);
            Tri(u, v - 9, u - 6, v + 4, u + 6, v + 4, c);
            Box(u - 2, v - 2, 5, 9, 0x24357e); Box(u - 1, v - 4, 3, 6, White); Box(u - 1, v + 7, 3, 4, c);
        }
        Fighter(x, y, Model(p.loadout.fighter), w.frame);
    }
    public void Paint(World w)
    {
        Sky(w.stage, w.frame);
        if (w.boss != null) Sentinel(w.boss, w.frame);
        foreach (var d in w.drops)
        {
            int x = (int)d.x, y = (int)d.y, c = d.kind == "cache" ? Amber : Mint;
            Glow(x, y, 15, c, 105);
            for (int i = -9; i <= 9; i++) Box(x - 9 + Math.Abs(i), y + i, 19 - 2 * Math.Abs(i), 1, c);
            Disc(x, y, 5, 0x12405a);
            Box(x - 3, y - 1, 7, 3, c); Box(x - 1, y - 3, 3, 7, c);
        }
        foreach (var e in w.enemies) Enemy(e);
        foreach (var u in w.playerBullets) Shot(u);
        foreach (var a in w.lasers) BeamArt(a, w.frame);
        Cockpit(w);
        foreach (var u in w.enemyBullets) Hostile(u);
        if (w.focus)
        {
            int x = (int)w.player.x, y = (int)w.player.y;
            Disc(x, y, 14, 0x4eb1f9, 13);
            Disc(x, y, 6, Ink);
            Disc(x, y, 4, Rose); Disc(x, y, 3, White);
        }
        Instruments(w);
    }
}
