using static Canvas;
partial class World
{
    sealed partial class Scene
    {
        const int Muted = 0x88a4b1, Edge = 0x324b5c, Band = 0x142737, Green = 0xa8ee85, Danger = 0xff7658;
        static string Time(int n) => $"{n / 1800:00}:{n / 30 % 60:00}";
        void Instruments()
        {
            int ink = Ink(crew);
            c.Box(760, 0, 200, 640, 0x0a1825);
            c.Box(760, 0, 3, 640, 0x050c14);
            c.Box(763, 0, 1, 640, 0x4b6471);
            c.Box(764, 0, 196, 3, ink);
            c.Box(764, 3, 196, 39, Band);
            c.Diamond(784, 22, 12, 13, ink);
            c.Diamond(784, 22, 8, 9, Coal);
            c.Diamond(784, 22, 4, 5, ink);
            c.Line(777, 28, 791, 16, White);
            c.Text(804, 10, "REDCHRONO", White, 2, 1);
            c.Text(805, 29, "MERIDIAN REEF", Muted, 1, 2);
            c.Box(940, 12, 4, 4, ink);
            c.Box(940, 20, 4, 4, Edge);
            c.Box(940, 28, 4, 4, Edge);
            c.Text(777, 46, world.setup.map, ink, 1, 1);
            c.Right(946, 46, omni ? "ALL CREWS" : crew, White);
            Chart(ink);
            c.Box(773, 205, 178, 36, Band);
            c.Box(774, 205, 2, 36, Sun);
            c.Diamond(789, 222, 7, 8, Sun);
            c.Diamond(789, 222, 4, 5, Panel);
            c.Text(803, 211, "CREDITS", Muted);
            c.Text(803, 225, "+" + (team.income < 1000000 ? team.income.ToString() : team.income / 1000 + "K"), Green);
            string money = team.funds.ToString();
            c.Right(941, 216, money, White, money.Length <= 6 ? 2 : 1);
            GridMeter();
            Workbench(ink);
            Orbits(ink);
            Footer(ink);
        }
        void Chart(int ink)
        {
            c.Frame(776, 55, 172, 146, Edge);
            c.Box(778, 56, 168, 144, Coal);
            if (omni || team.radar)
            {
                for (int y = 0; y < H; y++)
                    for (int x = 0; x < W; x++)
                    {
                        int col = Soil(Ground(x, y));
                        if (!omni && world.fog[side][At(x, y)] == 1)
                            col = Mix(col, Coal, 115);
                        c.Box(786 + 4 * x, 64 + 4 * y, 4, 4, Mix(col, Coal, 64));
                    }
                foreach (var p in visible)
                {
                    int x = 788 + 4 * p.x, y = 66 + 4 * p.y;
                    int a = p.site ? 5 : 3;
                    c.Box(x - a / 2 - 1, y - a / 2 - 1, a + 2, a + 2, Coal, 189);
                    c.Box(x - a / 2, y - a / 2, a, a, Ink(p.side));
                    if (p.selected && (omni || p.side == side))
                        c.Dot(x, y, White);
                }
                c.Frame(785 + ox * 4, 63 + oy * 4, 154 - ox * 4, 130 - oy * 4, White, 152);
            }
            else
            {
                for (int i = 1; i <= 4; i++)
                    c.Ring(862, 128, 14 * i, 0x193648);
                c.Line(801, 128, 923, 128, 0x254356);
                c.Line(862, 67, 862, 189, 0x254356);
                c.Box(803, 112, 118, 31, 0x0c1a25);
                c.Frame(803, 112, 118, 31, Edge);
                c.Text(826, 118, "CHART PAUSED", team.low ? Danger : ink);
                c.Text(823, 131, team.low ? "NO GRID POWER" : "RADAR OFFLINE", Muted);
            }
            foreach (int x in new[] { 776, 941 })
                foreach (int y in new[] { 55, 199 })
                    c.Box(x, y, 7, 2, ink);
        }
        void GridMeter()
        {
            int supply = team.supply, demand = team.demand, top = Math.Max(100, Math.Max(supply, demand) + 20);
            int color = team.low ? Danger : supply - demand < 30 ? Sun : Green;
            c.Box(780, 251, 16, 114, Band);
            c.Frame(780, 251, 16, 114, Edge);
            for (int j = 0; j < 27; j++)
                c.Box(783, 358 - 4 * j, 10, 3, j * top < 27 * supply ? color : 0x2a3b48);
            int y = 360 - 106 * demand / top;
            c.Box(778, y - 1, 20, 3, Coal);
            c.Box(778, y, 20, 1, White);
            c.Text(805, 251, "GRID", color);
            c.Right(946, 251, $"{demand} / {supply} MW", White);
            c.Text(805, 266, "FABRICATION", Muted, 1, 1);
            c.Right(945, 266, team.low ? "SLOW" : "LIVE", color);
        }
        void Workbench(int ink)
        {
            string[] tags = ["BASE", "WALL", "CREW", "HULL"];
            for (int i = 0; i < 4; i++)
            {
                int x = 804 + i % 2 * 74, y = 279 + i / 2 * 43;
                var job = team.queues[i];
                int progress = job == null ? 0 : Math.Clamp(job.progress * 100 / 480, 0, 100);
                int hue = job == null ? Muted : team.low ? Sun : ink;
                c.Box(x, y, 70, 39, Band);
                c.Frame(x, y, 70, 39, job == null ? 0x213747 : Edge);
                c.Ring(x + 14, y + 14, 9, Edge, 245, 100, 3);
                c.Ring(x + 14, y + 14, 9, hue, 256, progress, 3);
                c.Text(x + 12, y + 11, (i + 1).ToString(), hue);
                c.Text(x + 29, y + 6, tags[i], hue);
                c.Text(x + 29, y + 17, job == null ? "IDLE" : progress + "%", job == null ? Muted : White);
                c.Text(x + 6, y + 28, job == null ? "-" : job.type, hue);
            }
            int count = visible.Count(p => (omni || p.side == crew) && !p.site);
            c.Text(777, 372, (omni ? "TOTAL " : "FIELD ") + count, Muted);
            c.Right(947, 372, team.low ? "LOW SUPPLY" : world.setup.ruleset, team.low ? Danger : ink);
        }

        void Orbits(int ink)
        {
            c.Box(773, 389, 178, 1, Edge);
            c.Text(777, 397, "ORBITAL ARRAY", White, 1, 1);
            c.Box(927, 399, 20, 2, ink);
            string[] names = ["storm", "gate", "ash", "aegis", "bloom", "bell"];
            for (int i = 0; i < names.Length; i++)
            {
                int y = 412 + i * 26;
                var p = visible.Where(a => a.type == names[i]).OrderBy(a => a.reload).ThenBy(a => a.id).FirstOrDefault();
                int color = p == null ? Edge : Ink(p.side);
                c.Box(775, y, 174, 23, i % 2 == 0 ? 0x152839 : 0x102130);
                c.Diamond(787, y + 10, 6, 6, color);
                c.Diamond(787, y + 10, 3, 3, Coal);
                c.Text(801, y + 7, names[i], p == null ? Muted : White);
                string time = p == null ? "--:--" : p.team.low || p.drain != 0 ? "HOLD" : p.reload == 0 ? "READY" : Time(p.reload + 29);
                c.Right(942, y + 7, time, p == null ? Muted : time == "HOLD" ? Danger : color);
                if (p != null)
                    c.Box(801, y + 19, 142 * Math.Clamp(900 - p.reload, 0, 900) / 900, 2, color);
            }
        }
        void Footer(int color)
        {
            int t = world.tick;
            c.Box(764, 573, 196, 67, Band);
            c.Box(764, 573, 196, 1, color);
            c.Text(777, 583, Time(t), White, t < 180000 ? 2 : 1);
            c.Right(945, 583, world.setup.mode, color);
            c.Right(945, 595, "T+" + t, Muted);
            string subtitle = world.setup.mode switch
            {
                "campaign" => world.mission switch
                {
                    1 => "01   HOLD THE QUAY",
                    2 => "02   BREAK THE CLOCK",
                    3 => "03   ESCORT THE RIG",
                    4 => "04   RECLAIM THE INN",
                    5 => "05   BLACKOUT",
                    _ => "06   THREE FLAGS"
                },
                "puzzle" => "CLAIM THE WELL",
                _ => omni ? "SPECTATOR" : "COMMAND DECK"
            };
            if (world.result != "playing")
                subtitle = (world.winner + " " + world.result).Trim();
            c.Box(776, 609, 171, 21, Coal);
            c.Box(776, 609, 3, 21, world.result == "defeat" ? Danger : color);
            c.Text(787, 616, subtitle, White, 1, 1);
        }
    }
}
