using static Canvas;
partial class World
{
    sealed partial class Scene
    {
        // World-space hash for scenery only. Never advances the match's PRNG.
        static int Noise(int x, int y, int salt = 0)
        {
            uint z = unchecked((uint)(x * 374761393 + y * 668265263 + salt * 1274126177));
            z = (z ^ (z >> 13)) * 1274126177u;
            return (int)((z ^ (z >> 16)) & 0x7fffffff);
        }
        static int Patch(int x, int y, int scale, int salt)
        {
            int u = x / scale, v = y / scale, wx = x % scale, wy = y % scale;
            int P(int i, int j) => Noise(i, j, salt) & 255;
            int a = P(u, v) * (scale - wx) + P(u + 1, v) * wx;
            int b = P(u, v + 1) * (scale - wx) + P(u + 1, v + 1) * wx;
            return (a * (scale - wy) + b * wy) / (scale * scale);
        }
        int Soil(string kind)
        {
            if (kind == "water")
                return 0x146587;
            if (kind == "cliff")
                return 0x4b4851;
            if (kind == "ore")
                return 0xe49c47;
            if (kind == "gem")
                return 0xe472bd;
            if (kind == "deck")
                return 0x927c65;
            if (kind == "unknown")
                return 0x0a1926;
            if (kind == "high")
                return world.setup.map == "rime" ? 0xf2f5e9 : 0xc1b876;
            return world.setup.map switch
            {
                "rime" => 0x90c4c3,
                "wards" => 0x757d79,
                "mesa" => 0xb78c5a,
                "spiral" => 0x847878,
                "geode" => 0x384566,
                "delta" => 0x4f886d,
                "isles" => 0x549767,
                _ => 0x779854
            };
        }
        string Ground(int x, int y)
            => !On(x, y) ? "edge" : omni ? world.land[At(x, y)] : world.known[side][At(x, y)];

        // Bioluminescent reefs and deck lamps in the geode basin. Rasterize
        // light before hulls and status symbols. Hidden ports emit no light.
        void NightLights()
        {
            c.Box(0, 0, 760, 640, 0x121239, 104);
            for (int y = oy; y < H; y++)
                for (int x = ox; x < W; x++)
                {
                    if (!Seen(x, y))
                        continue;
                    int u = X(x), v = Y(y);
                    string k = Ground(x, y);
                    if (k == "gem" || k == "ore")
                    {
                        int tint = k == "gem" ? 0xfd49cc : Sun;
                        c.Glow(u, v, 33, tint, 65);
                        c.Glow(u, v, 10, tint, 119);
                        c.Box(u - 1, v - 5, 2, 2, White);
                    }
                    else if (k == "plain" && !busy[At(x, y)] && Noise(x, y) % 7 == 0)
                    {
                        int a = u - 5 + Noise(x, y) % 11, b = v - 5 + Noise(y, x) % 11;
                        c.Glow(a, b, 10, 0x5de7ff, 63);
                        c.Box(a, b, 2, 1, 0x87e7ff);
                    }
                }
            foreach (var p in visible)
            {
                if (p.site && p.side != "neutral" && world.Operational(p))
                    c.Glow(X(p.x), Y(p.y), 41, Ink(p.side), 64);
                else if (p.air)
                    c.Glow(X(p.x), Y(p.y), 17, Ink(p.side), 68);
            }
        }
        void Landscape()
        {
            bool city = world.setup.map == "wards", ice = world.setup.map == "rime";
            c.Box(0, 0, 760, 640, 0x091825);
            for (int y = oy; y < H; y++)
                for (int x = ox; x < W; x++)
                {
                    int px = X(x) - 10, py = Y(y) - 10;
                    var land = Ground(x, y);
                    int n = Noise(x, y);
                    if (land == "unknown")
                    {
                        c.Box(px, py, 20, 20, (x + y) % 2 == 0 ? 0x0c2030 : 0x0c1f2e);
                        if ((x | y) % 2 == 0)
                            c.Dot(px, py, 0x284054);
                        for (int d = 0; d < 20; d += 5)
                            c.Line(px + d, py, px, py + d, 0x20374a, 36);
                        continue;
                    }
                    bool water = land == "water";
                    string substrate = land is "ore" or "gem" ? "plain" : land;
                    int shade = Soil(substrate);
                    string north = Ground(x, y - 1), south = Ground(x, y + 1), west = Ground(x - 1, y), east = Ground(x + 1, y);
                    if (north == "edge")
                        north = land;
                    if (south == "edge")
                        south = land;
                    if (west == "edge")
                        west = land;
                    if (east == "edge")
                        east = land;
                    static bool Wet(string kind) => kind is "water" or "deck";
                    for (int j = 0; j < 20; j += 2)
                        for (int i = 0; i < 20; i += 2)
                        {
                            int gx = x * 20 + i, gy = y * 20 + j;
                            int granular = Noise(gx, gy, 2) & 31;
                            int mass = Patch(gx, gy, 57, 17);
                            int bands = Patch(gx, gy, 18, 3);
                            int value = (mass * 3 + bands) / 4;
                            int col = value < 127 ? Mix(shade, 0x133b42, (129 - value) / 12 * 8) : Mix(shade, 0xf7eaa6, (value - 127) / 14 * 10);
                            if (water)
                            {
                                int depth = Math.Min(Math.Min(Wet(north) ? 24 : j, Wet(south) ? 24 : 18 - j), Math.Min(Wet(west) ? 24 : i, Wet(east) ? 24 : 18 - i));
                                int wave = (bands / 50 + granular / 9) % 4;
                                col = Mix(0x123f68, 0x24b1ab, Math.Clamp((value + bands) / 2 - 44 + wave * 6, 10, 184));
                                if (depth < 10)
                                    col = Mix(col, 0x5cd7b1, (10 - depth) * 13);
                                if (depth <= 1 && granular > 8)
                                    col = 0xbce6c9;
                                if ((gy + bands / 35) % 13 == 0 && granular > 22)
                                    c.Box(px + i, py + j, 2, 1, 0xb4ecdd, 84);
                            }
                            else if (land != "cliff")
                            {
                                int beach = Math.Min(Math.Min(Wet(north) ? j : 32, Wet(south) ? 18 - j : 32), Math.Min(Wet(west) ? i : 32, Wet(east) ? 18 - i : 32));
                                if (beach < 4 + bands % 3)
                                    col = Mix(0xc49460, 0xffeca4, granular * 6);
                                if (ice && !water && value > 123)
                                    col = Mix(col, 0xe6f3df, 118);
                            }
                            c.Box(px + i, py + j, 2, 2, Mix(col, granular < 14 ? Coal : White, granular % 15));
                        }
                    if (water)
                    {
                        for (int k = 0; k < 4; k++)
                        {
                            int i = Noise(x, y, k + 15);
                            c.Box(px + i % 14, py + i / 77 % 19, 2 + i % 5, 1, k == 0 ? 0x0c385a : 0x9bf7de, 66 + (i % 55));
                        }
                    }
                    else if (land == "deck")
                    {
                        bool eastWest = Wet(north) || Wet(south);
                        for (int j = 0; j < 20; j += 4)
                        {
                            if (eastWest)
                                c.Box(px + j, py, 3, 20, 0xb79b75);
                            else
                                c.Box(px, py + j, 20, 3, 0xb79b75);
                        }
                        for (int j = 0; j <= 17; j += 17)
                        {
                            c.Box(px + (eastWest ? 0 : j), py + (eastWest ? j : 0), eastWest ? 20 : 3, eastWest ? 3 : 20, 0x3a3433);
                            c.Box(px + (eastWest ? 0 : j), py + (eastWest ? j : 0), eastWest ? 20 : 1, eastWest ? 1 : 20, Sun);
                        }
                    }
                    else if (land == "cliff")
                    {
                        c.Box(px, py + 13, 20, 7, 0x342f40);
                        for (int i = 0; i < 20; i += 4)
                        {
                            int k = Noise(x, y, i) % 5;
                            c.Box(px + i, py + 6 + k, 3, 11 - k, 0x625354);
                            c.Box(px + i, py + 7 + k, 2, 7 - k, 0xab7754);
                            c.Box(px + i, py + 4 + k, 4, 2, 0xe4b777);
                        }
                        c.Box(px, py, 20, 5, 0x9d785a);
                        c.Box(px, py, 20, 2, 0xe6bc7e);
                    }
                    else
                    {
                        if (city)
                        {
                            c.Frame(px, py, 20, 20, 0x383e45, 70);
                            if (y % 6 == 0 || x % 7 == 3)
                            {
                                c.Box(px, py, 20, 20, 0x48525b, 232);
                                if (y % 6 == 0)
                                    c.Box(px + 4, py + 9, 10, 1, 0xe8d19b);
                                if (x % 7 == 3)
                                    c.Box(px + 9, py + 4, 1, 10, 0xe8d19b);
                            }
                        }
                        else
                        {
                            for (int i = 0; i < 3; i++)
                            {
                                int p = Noise(x, y, i + 8), u = px + 3 + p % 14, v = py + 3 + p / 32 % 14;
                                c.Box(u, v, 2 + p % 2, 1, 0x223839, 67);
                                c.Box(u + 1, v - 1, 1, 1, 0xffefbd, 132);
                            }
                            if (land == "high" && south != "high")
                            {
                                c.Box(px, py + 16, 20, 4, 0x44434a, 118);
                                c.Box(px, py + 15, 20, 1, 0xffdf9b);
                            }
                            if (land == "plain" && n % 11 == 3 && !busy[At(x, y)] && !Wet(north) && !Wet(west))
                                Shrub(px + 8 + n % 6, py + 8 + n % 5, ice);
                        }
                        if (land is "gem" or "ore")
                            Crystal(px + 10, py + 10, land == "gem", n);
                    }
                    c.Dot(px, py, 0x112733, 82);
                    if (!omni && world.fog[side][At(x, y)] == 1)
                    {
                        c.Box(px, py, 20, 20, 0x0b1b33, 152);
                        for (int k = 0; k < 20; k += 3)
                            c.Box(px, py + k, 20, 1, 0x09182a, 65);
                    }
                }
            if (world.setup.map == "geode")
                NightLights();
            if (!omni)
            {
                for (int y = oy; y < H; y++)
                    for (int x = ox; x < W; x++)
                        if (Seen(x, y))
                        {
                            int u = X(x) - 10, v = Y(y) - 10;
                            for (int d = 0; d < 4; d++)
                            {
                                int fade = 77 - d * 16;
                                if (!Seen(x - 1, y))
                                    c.Box(u + d, v, 1, 20, Coal, fade);
                                if (!Seen(x + 1, y))
                                    c.Box(u + 19 - d, v, 1, 20, Coal, fade);
                                if (!Seen(x, y - 1))
                                    c.Box(u, v + d, 20, 1, Coal, fade);
                                if (!Seen(x, y + 1))
                                    c.Box(u, v + 19 - d, 20, 1, Coal, fade);
                            }
                        }
            }
        }

        void Shrub(int x, int y, bool frost)
        {
            c.Oval(x + 2, y + 4, 6, 3, 0x153c34, 112);
            c.Box(x - 1, y + 2, 2, 4, 0x593e31);
            c.Disc(x, y, 5, 0x163e39);
            c.Disc(x - 2, y - 1, 4, 0x265945);
            c.Disc(x + 2, y - 3, 3, frost ? 0x63918a : 0x468053);
            c.Box(x - 4, y - 4, 4, 2, frost ? 0xb7e4d8 : 0x70aa60);
            c.Box(x, y - 6, 3, 2, frost ? White : 0xb7c85a);
        }
        void Crystal(int x, int y, bool gem, int n)
        {
            int color = gem ? 0xff67df : 0xffbc32;
            c.Oval(x, y + 4, 9, 4, 0x342b31, 155);
            for (int i = 0; i < 3; i++)
            {
                int u = x - 5 + i * 5, v = y + (i == 1 ? -3 : 1) + (n >> i) % 3;
                c.Diamond(u, v, 4, 7, 0x463248);
                c.Diamond(u, v, 3, 5, color);
                c.Box(u - 1, v - 2, 2, 4, White);
                c.Box(u - 2, v, 1, 2, Sun);
            }
            c.Glow(x, y - 2, 11, color, 65);
        }
    }
}
