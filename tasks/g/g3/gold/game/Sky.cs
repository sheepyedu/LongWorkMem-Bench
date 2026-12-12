sealed partial class Canvas
{
    readonly int[]?[] skies = new int[3][];
    static int Noise(int x, int y)
    {
        uint v = (uint)(x * 23797 + y * 98317 + 8273);
        v ^= v >> 15; v *= 0x7feb352d; v ^= v >> 15; v *= 0x846ca68b; v ^= v >> 16;
        return (byte)v;
    }
    static int Cloud(int x, int y, int scale)
    {
        x += 8192; y += 8192;
        int u = x / scale, v = y / scale, i = x % scale, j = y % scale;
        int a = Noise(u, v) * (scale - i) + Noise(u + 1, v) * i;
        int b = Noise(u, v + 1) * (scale - i) + Noise(u + 1, v + 1) * i;
        return (a * (scale - j) + b * j) / (scale * scale);
    }
    static int Mist(int x, int y) => (Cloud(x, y, 96) * 6 + Cloud(x, y, 44) * 4
        + Cloud(x, y, 19) * 3 + Cloud(x, y, 8) * 2 + Cloud(x, y, 3)) / 16;

    // Clouds are cooked once per sector. A separate star layer translates every tick.
    void Panorama(int stage)
    {
        bool dusk = stage == 3, fog = stage == 2;
        for (int y = 0; y < H; y++)
            for (int x = 0; x < W; x++)
            {
                int px = x + stage * 325;
                int n = Mist(px, y + x / 2), m = Mist(px + 817, y * 2 - x);
                int band = 220 - Math.Abs(y + x * 2 / 3 - 477 + n - 140);
                int density = Math.Max(0, n * 2 - 227 + band / 4);
                int c = Blend(0x04091c, dusk ? 0x5a183a : fog ? 0x193768 : 0x202467, density);
                c = Blend(c, dusk ? 0xc95636 : fog ? 0x74a8c3 : 0x1964ab,
                    Math.Max(0, m + n - 231) * Math.Max(0, band) / 240);
                if (fog) c = Blend(c, 0x6494ae, Math.Max(0, 130 - y / 4));
                Dot(x, y, c);
            }
        for (int i = 0; i < 1350; i++)
        {
            int x = (i * 347 + Noise(i, 23)) % W, y = (i * 193 + Noise(32, i)) % H;
            Dot(x, y, i % 4 == 0 ? 0x778ebe : 0x414e84);
        }
        if (fog)
        {
            Shipyard();
            return;
        }
        int cx = dusk ? 84 : 371, cy = dusk ? 279 : 256, r = dusk ? 163 : 126;
        for (int y = 0; y < H; y++)
            for (int x = 0; x < W; x++)
            {
                int dx = x - cx, dy = y - cy;
                double d = Math.Sqrt(dx * dx + dy * dy);
                double rim = (dx * (dusk ? .82 : -.82) - dy * .57) / r;
                int c = Pixels[y * W + x];
                int light = dusk ? 0xff9157 : 0x77e9ff;
                int tint = dusk ? 0xfc4e2c : 0x2084e9;
                int gas = Mist(x + 418, y * 2 + dx / 4);
                if (d < r)
                {
                    double z = Math.Sqrt(r * r - d * d) / r;
                    double sun = rim * .95 - z * (dusk ? .92 : .54);
                    int surface = (int)(dy + dx * .25 + z * 21);
                    int m = Cloud(x + 200, surface * 3, 9) / 4 + gas - 120;
                    c = Blend(0x080c26, dusk ? 0x541830 : 0x183872, 18 + m / 2 + (int)(sun * 100));
                    if (sun > -.14)
                    {
                        c = Blend(c, tint, (int)((sun + .14) * (110 + m)));
                        if (!dusk && gas + Cloud(x + 13, surface * 2, 18) > 286)
                            c = Blend(c, 0x98cbfa, (int)(sun * 95));
                    }
                    if (sun < -.2 && gas > 151 && Noise(x, y) > 243)
                        c = dusk ? 0x99332a : 0x4588be;
                    int edge = (int)(Math.Max(0, 1 - z * 2.8) * Math.Max(0, rim + .1) * 226);
                    c = Blend(c, light, edge);
                }
                else if (d - r < 60)
                {
                    double a = 1 - (d - r) / 60;
                    c = Blend(c, tint, (int)(a * a * a * (rim + .45) * (gas - 17)));
                    if (d - r < 2) c = Blend(c, light, (int)(135 * (rim + .42)));
                }
                if (!dusk)
                {
                    double u = dx * .91 - dy * .415, v = dy * .91 + dx * .415;
                    double ring = Math.Sqrt(u * u + 24 * v * v);
                    if ((d >= r || v > 0) && ring > 151 && ring < 256 && (ring < 217 || ring > 224))
                    {
                        int m = v < 0 ? 42 : 78;
                        int rings = Noise((int)ring, 1) / 3;
                        c = Blend(c, ring > 206 ? 0x7388dc : 0x82b9ff, m + rings - 42);
                        if ((int)ring is 153 or 212 or 230) c = 0x87b5e7;
                    }
                }
                Dot(x, y, c);
            }
        if (dusk)
        {
            for (int i = 0; i < 420; i++)
            {
                int x = (i * 71 + Noise(i, 4)) % 480;
                int y = (int)(x * .44) + 220 + (Noise(i, 3) - 128) / 2;
                Rock(x, y, i % 17 == 0 ? 9 : i % 4 + 1);
            }
        }
    }

    void Rock(int x, int y, int r)
    {
        Tri(x - r, y, x - r / 2, y - r, x + r, y - r / 2, 0x693341);
        Tri(x - r, y, x + r, y - r / 2, x, y + r, 0x110e22);
        Tri(x + r, y - r / 2, x, y + r, x + r, y + r / 2, 0x372238);
        Line(x - r, y, x - r / 2, y - r, 0xba5242);
    }
    void Shipyard()
    {
        for (int j = 0; j < 3; j++)
        {
            int baseY = j * 170 + 130;
            int ink = new[] { 0x263759, 0x172441, 0x10162f }[j];
            for (int i = -1; i < 34; i++)
            {
                int x = i * 16, ht = Noise(i, j) % 83;
                int y = baseY + Math.Min(x, W - x) / 5 - ht;
                Box(x, y, 15, 220, ink);
                Box(x, y, 4, 155, Blend(ink, 0x9dacda, 37));
                Line(x + 7, y, x + 7, y - ht / 3, ink);
                Dot(x + 7, y - ht / 3, 0xe19b85);
                for (int k = 2; k < 125; k += 5)
                    Box(x + 7, y + k, 5, 1, Noise(i + k, j) > 180 ? 0x83a4ab : 0x273345);
            }
            for (int side = 0; side < 2; side++)
            {
                int x = side == 0 ? 48 + j * 9 : 404 - j * 7;
                int y = baseY - 104;
                Box(x - 11, y + 24, 25, 165, ink);
                Box(x - 6, y + 2, 13, 157, ink);
                Box(x - 9, y + 28, 4, 46, 0x447996);
                for (int k = 0; k < 6; k++)
                {
                    Box(x - 16, y + 12 * k + 32, 35, 4, ink);
                    Line(x - 28, y + 12 * k + 32, x + 22, y + 12 * k + 32, 0x476584);
                }
                Line(x, y, x, y - 45, ink, 2);
                Glow(x, y - 45, 7, 0xff8446);
                Box(x - 1, y - 46, 3, 2, 0xffb584);
            }
            for (int y = Math.Max(0, baseY - 75); y < Math.Min(H, baseY + 240); y++)
                for (int x = 0; x < W; x++)
                {
                    int n = Mist(x + 700 * j, y * 3 + x / 4);
                    int amount = Math.Min(205, (y - baseY) * 2 + n - 30);
                    Dot(x, y, Blend(Pixels[y * W + x], j == 2 ? 0x334367 : 0x5486a1, amount));
                }
        }
    }
    void Sky(int stage, int tick)
    {
        if (skies[stage - 1] == null)
        {
            Panorama(stage);
            skies[stage - 1] = (int[])Pixels.Clone();
        }
        else Array.Copy(skies[stage - 1]!, Pixels, Pixels.Length);
        for (int i = 0; i < 220; i++)
        {
            int x = (i * 79 + Noise(i, 33)) % W, y = (i * 151 + Noise(34, i) + tick * (i % 4 + 1) / 3) % H;
            if (stage == 2)
            {
                Line(x, y, x - 1, y + 5, i % 3 == 0 ? 0x738fb1 : 0x3d5475);
                continue;
            }
            int c = stage == 1 ? 0x7bacea : 0xc97476;
            if (i % 19 == 0)
            {
                Glow(x, y, 9, c, 85);
                Line(x - 2, y, x + 2, y, c);
                Line(x, y - 3, x, y + 3, c);
                Dot(x, y, White);
            }
            else Box(x, y, 1, 1 + i % 3, c);
        }
    }
}
