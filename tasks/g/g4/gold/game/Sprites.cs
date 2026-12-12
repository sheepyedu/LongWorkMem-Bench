using static Canvas;
partial class World
{
    sealed partial class Scene
    {
        const int Iron = 0x364b59, Deck = 0xa7babe, Chrome = 0xe6ecd7, Panel = 0x233645;
        void Structure(Piece p, int x, int y, int tint)
        {
            if (p.type == "bridge")
                return;
            int deep = Mix(tint, Coal, 136), hi = Mix(tint, White, 152);
            void Block(int i, int j, int w, int h, int roof)
            {
                c.Box(x + i - 1, y + j - 1, w + 2, h + 4, Coal);
                c.Box(x + i, y + j + 2, w, h, Iron);
                c.Box(x + i, y + j, w, h, roof);
                c.Box(x + i, y + j, w, 1, Mix(roof, White, 172));
                c.Box(x + i + w - 1, y + j, 1, h, 0x0c1c2c, 98);
            }
            c.Oval(x + 2, y + 5, 10, 5, Coal, 105);
            c.Box(x - 8, y - 6, 17, 15, Coal);
            c.Box(x - 7, y - 6, 15, 13, Iron);
            c.Box(x - 7, y + 6, 15, 2, Panel);
            c.Box(x - 6, y + 6, 4, 1, tint);
            c.Box(x + 3, y + 6, 4, 1, tint);
            switch (p.type)
            {
                case "hub":
                    Block(-8, -4, 5, 8, Deck);
                    Block(4, -4, 5, 8, Deck);
                    Block(-4, -7, 9, 10, deep);
                    c.Frame(x - 3, y - 6, 7, 7, tint);
                    c.Box(x - 2, y - 5, 5, 5, Panel);
                    c.Box(x - 1, y - 4, 3, 3, Chrome);
                    c.Box(x - 2, y + 3, 5, 2, Coal);
                    c.Box(x + 5, y - 10, 1, 7, Coal);
                    c.Box(x + 5, y - 10, 5, 3, tint);
                    break;
                case "plant":
                case "bio":
                    Block(-6, -4, 13, 9, deep);
                    for (int u = -4; u <= 4; u += 8)
                    {
                        c.Box(x + u - 3, y - 7, 6, 11, Coal);
                        c.Box(x + u - 2, y - 6, 4, 9, Deck);
                        c.Box(x + u - 2, y - 4, 4, 5, tint);
                        c.Box(x + u - 2, y - 4, 1, 4, White);
                        c.Box(x + u - 2, y + 1, 4, 2, deep);
                    }
                    c.Glow(x, y - 3, 10, tint, 104);
                    if (p.type == "bio")
                        c.Diamond(x, y - 2, 4, 6, 0xb7ff54);
                    break;
                case "refinery":
                case "depot":
                    Block(-7, -5, 6, 9, tint);
                    Block(0, -6, 7, 10, Iron);
                    c.Oval(x + 3, y - 4, 3, 2, Chrome);
                    c.Box(x + 1, y - 2, 5, 5, Sun);
                    c.Box(x - 5, y - 3, 2, 6, Coal);
                    c.Box(x - 7, y + 3, 6, 2, Sun);
                    break;
                case "barracks":
                case "works":
                case "garage":
                case "station":
                case "dock":
                    Block(-7, -5, 15, 9, Deck);
                    c.Box(x - 6, y - 4, 13, 3, tint);
                    c.Box(x - 5, y, 11, 6, Coal);
                    for (int i = -4; i < 5; i += 3)
                        c.Box(x + i, y + 1, 2, 3, Iron);
                    if (p.type == "barracks")
                    {
                        c.Box(x, y - 7, 1, 11, Chrome);
                        c.Box(x - 4, y - 7, 9, 4, deep);
                        c.Box(x - 3, y - 6, 7, 1, hi);
                    }
                    else if (p.type is "garage" or "station")
                    {
                        c.Box(x - 3, y - 4, 7, 7, 0xd04440);
                        c.Box(x - 2, y - 1, 5, 1, White);
                        c.Box(x, y - 3, 1, 5, White);
                    }
                    else if (p.type == "dock")
                        c.Box(x - 6, y + 3, 13, 2, 0x5acdda);
                    else
                    {
                        c.Box(x + 4, y - 9, 3, 8, Coal);
                        c.Box(x + 4, y - 8, 3, 2, Sun);
                    }
                    break;
                case "house":
                    Block(-6, -4, 13, 9, 0xe4c486);
                    for (int k = 0; k < 6; k++)
                        c.Box(x - 7 + k, y - 2 - k, 15 - 2 * k, 1, k == 5 ? Sun : 0xa95240);
                    for (int k = -4; k <= 4; k += 4)
                        c.Box(x + k - 1, y, 2, 3, p.side == "neutral" ? Iron : tint);
                    break;
                case "well":
                case "beacon":
                    c.Line(x - 5, y + 4, x, y - 8, Chrome);
                    c.Line(x + 5, y + 4, x, y - 8, Chrome);
                    for (int k = 0; k < 3; k++)
                        c.Box(x - k * 2, y - 6 + k * 4, 1 + k * 4, 2, tint);
                    c.Disc(x, y - 7, 2, Sun);
                    c.Glow(x, y - 6, 7, Sun, 92);
                    break;
                case "radar":
                case "lab":
                    Block(-6, -3, 13, 7, tint);
                    c.Box(x - 1, y - 5, 3, 7, Coal);
                    if (p.type == "lab")
                    {
                        c.Disc(x, y - 3, 6, Coal);
                        c.Disc(x, y - 3, 5, deep);
                        c.Disc(x - 1, y - 4, 4, tint);
                        c.Box(x - 3, y - 6, 3, 2, White);
                    }
                    else
                    {
                        c.Disc(x - 1, y - 5, 5, Chrome);
                        c.Oval(x - 2, y - 6, 4, 3, Iron);
                        c.Line(x - 1, y - 4, x + 4, y - 9, tint);
                        c.Disc(x + 4, y - 9, 1, White);
                    }
                    break;
                case "turret":
                case "flak":
                case "coil":
                case "relay":
                case "vortex":
                    c.Disc(x, y, 7, Coal);
                    c.Disc(x, y - 1, 6, deep);
                    c.Ring(x, y - 1, 6, tint);
                    if (p.type is "coil" or "relay")
                    {
                        c.Box(x - 2, y - 7, 5, 10, Chrome);
                        c.Box(x + 1, y - 5, 2, 8, Iron);
                        if (p.type == "coil")
                            for (int i = -5; i <= 2; i += 3)
                                c.Box(x - 4, y + i, 9, 1, tint);
                        c.Diamond(x, y - 6, 4, 5, Coal);
                        c.Diamond(x, y - 6, 3, 4, tint);
                        c.Diamond(x, y - 7, 1, 2, White);
                        c.Glow(x, y - 5, 10, tint, 110);
                    }
                    else
                    {
                        c.Box(x - 4, y - 4, 9, 6, tint);
                        for (int i = -2; i <= 2; i += 4)
                        {
                            c.Box(x + i - 1, y - 9, 3, 7, Coal);
                            c.Box(x + i, y - 8, 1, 5, Chrome);
                        }
                    }
                    break;
                default:
                    c.Disc(x, y, 8, Coal);
                    c.Disc(x, y, 7, deep);
                    c.Ring(x, y, 6, tint);
                    c.Box(x - 1, y - 8, 3, 16, Coal);
                    c.Box(x - 8, y - 1, 16, 3, Coal);
                    c.Diamond(x, y, 5, 6, Chrome);
                    c.Diamond(x, y, 4, 5, tint);
                    c.Diamond(x, y, 2, 3, Coal);
                    if (p.reload == 0)
                        c.Glow(x, y, 13, tint, 128);
                    break;
            }
            if (p.side != "neutral" && (p.team.low && p.spec.power < 0 || p.drain > 0))
            {
                c.Box(x + 3, y - 9, 6, 8, Coal);
                c.Line(x + 7, y - 8, x + 4, y - 5, Sun);
                c.Line(x + 7, y - 6, x + 4, y - 2, Sun);
            }
        }

        // The cell is shared by up to four symbols. Larger stacks get a count.
        // Only contacts visible to the observer contribute to these symbols.
        void StackIcon(Piece p, int x, int y, int slot, int total)
        {
            if (slot > 3)
                return;
            if (total > 4 && slot == 3)
            {
                string n = total > 99 ? "+" : total.ToString();
                c.Box(x - 3, y, 13, 9, Coal);
                c.Right(x + 9, y + 1, n, White);
                return;
            }
            int hue = Ink(p.side);
            x += (slot % 2) * 10 - 5;
            y += total == 2 ? (slot == 0 ? 2 : -2) : slot / 2 * 10 - 5;
            if (p.air)
            {
                c.Diamond(x, y, 5, 4, Coal);
                c.Diamond(x, y, 4, 3, hue);
                c.Line(x - 2, y, x + 2, y, White);
            }
            else if (p.foot)
            {
                c.Box(x - 2, y - 4, 5, 8, Coal);
                c.Box(x - 1, y - 3, 3, 2, hue);
                c.Box(x - 1, y, 3, 2, hue);
            }
            else
            {
                c.Box(x - 4, y - 4, 9, 8, Coal);
                c.Box(x - 3, y - 3, 7, 6, hue);
                c.Box(x - 2, y - 2, 5, 4, Iron);
                c.Box(x - 1, y - 1, 3, 2, White);
                if (p.site)
                    c.Box(x - 4, y - 5, 9, 2, Sun);
            }
            if (p.selected && (omni || side == p.side))
                c.Frame(x - 5, y - 5, 10, 10, White);
        }

        void Mobile(Piece p, int x, int y, int tint)
        {
            var kind = p.type;
            int hi = Mix(tint, White, 127), deep = Mix(tint, Coal, 120);
            int sign = p.side == "ember" ? -1 : 1;
            int dx = sign * 6, dy = -3;
            if (world.Get(p.target) is Piece enemy && Contact(enemy))
            {
                int d = Math.Max(1, p.Dist(enemy));
                dx = (enemy.x - p.x) * 7 / d;
                dy = (enemy.y - p.y) * 7 / d;
            }
            else if (p.gx >= 0 && (omni || p.side == side))
            {
                int d = Math.Max(1, p.Dist(p.gx, p.gy));
                dx = (p.gx - p.x) * 7 / d;
                dy = (p.gy - p.y) * 7 / d;
            }
            c.Oval(x + 2, y + (p.air ? 7 : 4), p.foot ? 5 : 8, p.air ? 4 : 3, Coal, 112);
            if (p.foot)
            {
                if (kind == "hound")
                {
                    c.Box(x - 5, y - 1, 10, 4, Coal);
                    c.Box(x - 4, y - 2, 7, 3, tint);
                    c.Box(x + sign * 3 - 2, y - 5, 4, 5, Coal);
                    c.Dot(x + sign * 4, y - 3, Sun);
                    c.Box(x - 3, y + 2, 2, 3, Coal);
                    c.Box(x + 2, y + 2, 2, 3, Coal);
                    return;
                }
                c.Box(x - 3, y + 2, 3, 5, Coal);
                c.Box(x + 1, y + 2, 3, 5, Coal);
                c.Box(x - 4, y - 2, 9, 6, Coal);
                c.Box(x - 3, y - 1, 7, 4, tint);
                c.Box(x - 3, y - 7, 7, 6, Coal);
                c.Box(x - 2, y - 6, 5, 4, deep);
                c.Box(x - 2, y - 6, 5, 2, hi);
                c.Box(x - 1, y - 4, 4, 1, Chrome);
                c.Box(x - 1, y, 2, 2, Iron);
                if (kind == "mason")
                {
                    c.Box(x - 3, y - 6, 7, 2, Sun);
                    c.Box(x - 5, y, 3, 4, Sun);
                }
                if (kind == "mask")
                    c.Box(x - 4, y - 7, 9, 2, Coal);
                if (kind is "binder" or "scribe" or "spark")
                {
                    c.Disc(x + 4, y - 2, 2, tint);
                    c.Disc(x + 4, y - 2, 1, White);
                    c.Glow(x + 4, y - 2, 8, tint, 135);
                }
                else if (p.spec.force > 0)
                {
                    c.Line(x + 1, y + 1, x + dx, y + dy + 1, Coal);
                    c.Line(x + 1, y, x + dx, y + dy, Iron);
                }
                if (p.deployed)
                {
                    c.Box(x - 6, y + 3, 13, 4, Coal);
                    for (int i = -6; i <= 3; i += 5)
                        c.Box(x + i, y + 3, 4, 3, 0xd4b371);
                }
                return;
            }
            if (p.air)
            {
                if (kind == "siphon")
                {
                    c.Oval(x, y, 9, 5, Coal);
                    c.Oval(x, y - 1, 8, 4, tint);
                    c.Oval(x, y, 7, 2, deep);
                    c.Disc(x, y - 3, 4, Coal);
                    c.Disc(x, y - 4, 3, hi);
                    c.Box(x - 2, y + 3, 5, 1, 0xc5ff76);
                }
                else if (kind == "kite")
                {
                    c.Box(x - 7, y - 6, 5, 13, Coal);
                    c.Box(x + 3, y - 6, 5, 13, Coal);
                    c.Oval(x, y - 2, 10, 6, Coal);
                    c.Oval(x, y - 3, 9, 5, deep);
                    c.Oval(x, y - 4, 8, 3, tint);
                    c.Box(x - 5, y - 6, 10, 1, Chrome);
                    c.Box(x - 2, y - 7, 2, 9, Iron);
                    c.Box(x - 2, y - 6, 1, 5, Chrome);
                    c.Box(x - 2, y + 3, 5, 3, Iron);
                }
                else
                {
                    for (int k = -7; k <= 7; k++)
                    {
                        c.Box(x + Math.Abs(k) - 5, y + k, 6, 1, Coal);
                        c.Box(x + Math.Abs(k) - 5, y + k, 4, 1, tint);
                    }
                    c.Diamond(x, y, 9, 3, Coal);
                    c.Box(x - 5, y - 1, 11, 2, Chrome);
                    c.Box(x + 2, y - 1, 3, 2, tint);
                }
                return;
            }
            if (p.spec.domain is "amphib" or "sea")
            {
                c.Oval(x, y + 4, 10, 4, 0xb6ffe8, 110);
                c.Diamond(x, y, 10, 8, Coal);
                c.Oval(x, y, 9, 5, Coal);
                c.Oval(x, y - 1, 8, 4, deep);
                c.Box(x - 6, y - 4, 12, 2, tint);
                c.Box(x - 4, y - 3, 9, 5, Iron);
                c.Box(x - 3, y - 3, 7, 2, Chrome);
                if (kind == "ferry")
                    c.Box(x - 5, y - 1, 10, 3, tint);
                if (kind == "roost")
                {
                    c.Box(x - 8, y - 4, 16, 8, Panel);
                    c.Box(x - 7, y, 14, 1, Sun);
                    c.Box(x - 5, y - 3, 3, 7, tint);
                }
                if (kind == "eel")
                    c.Oval(x, y, 8, 3, Coal, 136);
                return;
            }
            if (kind == "mite")
            {
                for (int i = -3; i <= 3; i += 3)
                    c.Line(x - 6, y + i, x + 6, y - i, Coal);
                c.Disc(x, y, 4, Coal);
                c.Disc(x, y - 1, 3, tint);
                c.Box(x - 1, y - 1, 3, 2, Sun);
                return;
            }
            // Crawler silhouette with twin track guards, cab and fitting.
            c.Box(x - 7, y - 6, 15, 13, Coal);
            for (int i = -5; i < 6; i += 9)
            {
                c.Box(x - 6, y + i, 13, 2, Iron);
                for (int k = -6; k < 7; k += 3)
                    c.Box(x + k, y + i, 1, 2, Deck);
            }
            c.Box(x - 6, y - 4, 13, 8, deep);
            c.Box(x - 6, y - 4, 13, 2, hi);
            c.Box(x - 6, y + 2, 13, 2, tint);
            if (kind is "rig" or "mule" or "hauler" or "shuttle")
            {
                c.Box(x - 6, y - 3, 8, 6, Coal);
                c.Box(x - 5, y - 3, 6, 5, Deck);
                for (int i = 0; i < 3; i++)
                    c.Box(x - 5 + i * 2, y - 2, 1, 4, p.cargo > (i * 30) ? Sun : Iron);
                c.Box(x + 3, y - 3, 3, 6, tint);
                c.Box(x + 4, y - 2, 2, 3, Coal);
                if (kind == "rig")
                    c.Box(x - 4, y - 4, 8, 2, Sun);
                return;
            }
            if (kind is "prism" or "veil" or "riot" or "lifter")
            {
                c.Diamond(x, y - 1, 6, 6, Coal);
                c.Diamond(x, y - 1, 5, 5, tint);
                c.Diamond(x, y - 2, 2, 3, White);
                if (kind == "prism")
                    c.Glow(x, y - 2, 9, 0xa6fcff, 96);
            }
            else
            {
                c.Box(x - 4, y - 4, 9, 7, Coal);
                c.Box(x - 3, y - 3, 7, 5, tint);
                c.Box(x - 3, y - 3, 6, 1, hi);
                c.Box(x - 2, y - 1, 3, 2, Panel);
                if (p.form == "repair")
                {
                    c.Box(x - 2, y - 1, 5, 1, White);
                    c.Box(x, y - 3, 1, 5, White);
                }
                else
                {
                    for (int i = 0; i < (kind == "atlas" ? 2 : 1); i++)
                    {
                        int u = x + (dy != 0 ? i * 2 : 0), v = y - 1 + (dx != 0 ? i * 2 : 0);
                        c.Line(u, v + 1, u + dx, v + dy + 1, Coal);
                        c.Line(u, v, u + dx, v + dy, Chrome);
                        c.Box(u + dx, v + dy, 2, 2, Coal);
                    }
                }
            }
            if (kind == "veil" && p.cloak)
                c.Box(x - 7, y - 6, 15, 13, 0xa0ffee, 87);
        }
    }
}
