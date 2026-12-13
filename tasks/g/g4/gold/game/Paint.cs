using static Canvas;

partial class World
{
    public void Paint(string path, string side, int ox, int oy)
    {
        Require(side == "omniscient" || fog.ContainsKey(side));
        Require(On(ox, oy) && !string.IsNullOrWhiteSpace(path));
        new Scene(this, side, ox, oy).Render(path);
    }

    sealed partial class Scene
    {
        readonly Canvas c = new();
        readonly World world;
        readonly string side;
        readonly bool omni;
        readonly int ox, oy;
        readonly bool[] busy = new bool[N];
        readonly int[] population = new int[N], drawn = new int[N];
        readonly List<Piece> visible = [];
        readonly List<Piece> trees = [];
        readonly Party team;
        readonly string crew;

        public Scene(World world, string side, int ox, int oy)
        {
            this.world = world;
            this.side = side;
            this.ox = ox;
            this.oy = oy;
            omni = side == "omniscient";
            crew = omni ? world.setup.factions[0] : side;
            team = world.sides[crew];
            foreach (var a in world.all)
            {
                if (!a.free)
                    continue;
                if (Contact(a))
                {
                    visible.Add(a);
                    population[At(a.x, a.y)]++;
                }
                else if (a.cloak && Seen(a.x, a.y))
                    trees.Add(a);
                else
                    continue;
                busy[At(a.x, a.y)] = true;
            }
        }
        int X(int i) => (i - ox) * 20 + 10;
        int Y(int i) => (i - oy) * 20 + 10;
        bool Seen(int x, int y) => On(x, y) && (omni || world.fog[side][At(x, y)] == 2);
        bool Contact(Piece a) => a.free && world.Visible(a, side);
        static int Ink(string s) => s switch
        {
            "tide" => 0x44efff,
            "ember" => 0xff674b,
            "choir" => 0xcf89ff,
            _ => 0xf1ce80
        };

        public void Render(string path)
        {
            Landscape();
            Pads();
            Underlay();
            foreach (var p in trees)
                Shrub(X(p.x), Y(p.y), false);
            // On crowded maps beams run underneath hulls so silhouettes stay legible.
            bool crowded = visible.Count > 140;
            if (crowded)
                Trails();
            foreach (var p in visible)
            {
                int cell = At(p.x, p.y), x = X(p.x), y = Y(p.y);
                if (population[cell] > 1)
                    StackIcon(p, x, y, drawn[cell]++, population[cell]);
                else if (p.site)
                    Structure(p, x, y, Ink(p.side));
                else
                    Mobile(p, x, y, Ink(p.side));
            }
            if (!crowded)
                Trails();
            foreach (var p in visible)
                Mark(p);
            c.Clip = 960;
            Instruments();
            c.Save(path);
        }

        // Service pads join friendly structures, giving a readable footprint to a dense base.
        void Pads()
        {
            foreach (var a in visible)
                if (a.site && a.side != "neutral" && a.type != "bridge")
                {
                    int x = X(a.x), y = Y(a.y);
                    foreach (var b in visible)
                    {
                        if (!b.site || a.id >= b.id || a.side != b.side || a.Dist(b) > 3)
                            continue;
                        if (a.y == b.y)
                        {
                            int left = Math.Min(x, X(b.x)), length = Math.Abs(X(b.x) - x);
                            c.Box(left, y - 3, length, 7, 0x243440, 192);
                            c.Line(left, y, left + length, y, Sun, 112, 4);
                        }
                        else if (a.x == b.x)
                        {
                            int top = Math.Min(y, Y(b.y)), length = Math.Abs(Y(b.y) - y);
                            c.Box(x - 3, top, 7, length, 0x243440, 192);
                            c.Line(x, top, x, top + length, Sun, 112, 4);
                        }
                    }
                    c.Box(x - 10, y - 9, 20, 20, 0x242f3b, 124);
                    c.Frame(x - 10, y - 9, 20, 20, 0x18262a, 111);
                }
        }

        void Underlay()
        {
            foreach (var f in world.fields)
            {
                if (!Seen(f.x, f.y))
                    continue;
                int x = X(f.x), y = Y(f.y);
                if (f.kind == "fallout")
                {
                    int power = 64 + Math.Clamp(f.end - world.tick, 0, 1800) * 80 / 1800;
                    for (int j = -3; j <= 3; j++)
                        for (int i = -3; i <= 3; i++)
                        {
                            if (!Seen(f.x + i, f.y + j))
                                continue;
                            c.Box(x + 20 * i - 10, y + 20 * j - 10, 20, 20, 0xc5fb40, power / 3);
                            int k = Noise(f.x + i, f.y + j);
                            c.Glow(x + 20 * i + k % 9 - 4, y + 20 * j + k / 11 % 9 - 4, 23, 0xc0ff56, power);
                            c.Box(x + 20 * i - 2, y + 20 * j, 3, 1, 0xeaff7e);
                        }
                    c.Frame(x - 69, y - 69, 139, 139, 0xeff794, 112);
                }
                if (f.kind == "comet" || f.kind == "storm")
                {
                    int hue = f.kind == "comet" ? 0xff8144 : 0x9cefff;
                    c.Glow(x, y, 72, hue, 80);
                    c.Ring(x, y, 58, hue, 143);
                    c.Ring(x, y, 63, Coal, 124);
                    if (f.kind == "comet")
                    {
                        c.Line(x - 14, y, x + 14, y, hue);
                        c.Line(x, y - 14, x, y + 14, hue);
                        c.Ring(x, y, 25, hue, 237);
                    }
                }
                if (f.kind == "pulse")
                {
                    c.Glow(x, y, 47, Sun, 191);
                    c.Ring(x, y, 42, White, 193);
                }
            }
            foreach (var p in visible)
            {
                int x = X(p.x), y = Y(p.y);
                if (p.shield > 0)
                {
                    c.Glow(x, y, 17, 0xff2448, 222);
                    c.Ring(x, y, 11, 0x260c22, 236, 100, 3);
                    c.Ring(x, y, 11, 0xff3554, 256, 100, 1);
                }
                if (p.selected && (omni || p.side == side) && p.gx >= 0)
                {
                    int u = X(p.gx), v = Y(p.gy);
                    c.Line(x, y, u, v, White, 175, 5);
                    c.Ring(u, v, 6, White);
                    c.Disc(u, v, 1, Sun);
                }
            }
        }
        void Link(int x, int y, int u, int v, int col, bool pulse)
        {
            int n = Math.Max(1, Math.Max(Math.Abs(x - u), Math.Abs(y - v)) / 10);
            int xx = x, yy = y;
            for (int k = 1; k <= n; k++)
            {
                int i = x + (u - x) * k / n, j = y + (v - y) * k / n;
                if (pulse && k < n)
                {
                    i += Noise(k, u, 7) % 7 - 3;
                    j += Noise(k, v, 13) % 7 - 3;
                }
                c.Line(xx, yy - 2, i, j - 2, col, 65);
                c.Line(xx, yy + 2, i, j + 2, col, 65);
                c.Line(xx, yy - 1, i, j - 1, col, 202);
                c.Line(xx, yy + 1, i, j + 1, col, 198);
                c.Line(xx, yy, i, j, White, 235);
                xx = i;
                yy = j;
            }
            c.Glow(u, v, 9, col, 209);
        }
        void Trails()
        {
            foreach (var p in visible)
            {
                int x = X(p.x), y = Y(p.y);
                foreach (int id in new[] { p.owner, p.drain, p.charge })
                {
                    if (id == 0 || world.Get(id) is not Piece a || !Contact(a))
                        continue;
                    int tint = id == p.charge ? Sun : id == p.drain ? 0xadff5a : 0xf395ff;
                    Link(x, y - 2, X(a.x), Y(a.y) - 4, tint, id != p.owner);
                }
            }
            foreach (var f in world.fields)
            {
                if (!Seen(f.x, f.y))
                    continue;
                int x = X(f.x), y = Y(f.y);
                if (f.kind == "beam" && world.Get(f.from) is Piece a && Contact(a))
                {
                    int u = world.Get(f.to) is Piece b && Contact(b) ? X(b.x) : x;
                    int v = world.Get(f.to) is Piece q && Contact(q) ? Y(q.y) : y;
                    Link(X(a.x), Y(a.y) - 3, u, v - 3, 0x69fbff, false);
                }
                if (f.kind == "storm")
                {
                    for (int i = -1; i <= 1; i++)
                        Link(x + 35 * i - 17, y - 70 + Math.Abs(i) * 18, x + 34 * i, y + 7 * i, 0x81c7ff, true);
                }
            }
            foreach (var shot in world.shots)
            {
                var a = world.Get(shot.from);
                var b = world.Get(shot.to);
                if (a == null || b == null || !Contact(a) || !Contact(b))
                    continue;
                int n = 12 - (shot.due - world.tick);
                int Arc(int t) => Y(a.y) + (Y(b.y) - Y(a.y)) * t / 12 - t * (12 - t);
                int U(int t) => X(a.x) + (X(b.x) - X(a.x)) * t / 12;
                for (int t = 1; t <= n; t++)
                    c.Line(U(t - 1), Arc(t - 1), U(t), Arc(t), Chrome, 30 + t * 10);
                c.Glow(U(n), Arc(n), 6, Sun, 164);
                c.Disc(U(n), Arc(n), 2, Sun);
                c.Dot(U(n), Arc(n), White);
            }
        }

        void Mark(Piece a)
        {
            int x = X(a.x), y = Y(a.y), hue = Ink(a.side);
            bool selected = a.selected && (omni || a.side == side);
            if (selected)
            {
                foreach (int i in new[] { -1, 1 })
                    foreach (int j in new[] { -1, 1 })
                    {
                        c.Line(x + 9 * i, y + 9 * j, x + 5 * i, y + 9 * j, White);
                        c.Line(x + 9 * i, y + 9 * j, x + 9 * i, y + 5 * j, White);
                    }
            }
            if (selected || a.hp < a.spec.hp && (a.site || visible.Count < 100))
            {
                int w = Math.Clamp(a.hp * 14 / a.spec.hp, 1, 14);
                c.Box(x - 8, y - 12, 16, 4, Coal);
                c.Box(x - 7, y - 11, w, 2, w < 5 ? 0xff5645 : w < 9 ? Sun : 0x8dee83);
            }
            if (a.rank > 0)
            {
                int n = a.rank == 1 ? 1 : 3;
                for (int i = 0; i < n; i++)
                {
                    int u = x - 4 + i * 4;
                    c.Diamond(u, y + 6, 3, 3, Coal);
                    c.Diamond(u, y + 6, 2, 2, Sun);
                    c.Dot(u, y + 6, White);
                }
            }
            if (a.type == "house" && (omni || a.side == side))
            {
                int seats = world.all.Count(p => p.inside == a.id && p.alive);
                for (int i = 0; i < seats; i++)
                    c.Box(x - 7 + i * 3, y + 4, 2, 2, Sun);
            }
            if (a.tag > 0)
            {
                c.Disc(x + 6, y - 5, 3, Coal);
                c.Disc(x + 6, y - 5, 2, 0xff4642);
            }
            if (a.erasing > 0 || a.confused > 0)
                c.Ring(x, y, 9, 0xd553fa, 240, 100, 2);
            if (a.revealed > 0 && a.type == "veil")
                c.Diamond(x, y - 7, 3, 3, Sun);
            if (a.shield > 0)
                c.Ring(x, y, 10, 0xff536d, 186);
        }
    }
}
