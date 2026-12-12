sealed partial class Canvas
{
    public static readonly int[] Livery =
        [0x28dcff, 0x93ff7e, 0xffbc35, 0x77a3ff, 0xdd83ff, 0xffed4a, 0xff7048, 0x23eeaa];
    static int Model(string fighter) => Math.Max(0, Array.IndexOf(Squadron.Names, fighter));

    // Profile of each wing. Root, tip, trailing point, engine separation.
    static readonly (int root, int span, int tip, int tail, int nacelle)[] Wings =
        [(-7,22,10,15,7), (-4,15,-8,15,8), (-5,25,5,10,5), (-12,19,-13,16,10),
         (-9,21,-4,17,6), (-2,23,15,10,9), (-10,19,1,17,7), (-8,22,-11,13,8)];
    void Fighter(int x, int y, int model, int tick, int scale = 1)
    {
        var (root, span, tip, tail, nacelle) = Wings[model];
        int paint = Livery[model], shade = Blend(paint, 0x11244b, 156);
        int X(int u) => x + u * scale;
        int Y(int v) => y + v * scale;
        void T(int u, int v, int a, int b, int s, int t, int c) => Tri(X(u), Y(v), X(a), Y(b), X(s), Y(t), c);
        void B(int u, int v, int a, int b, int c) => Box(X(u), Y(v), a * scale, b * scale, c);
        void L(int u, int v, int a, int b, int c) => Line(X(u), Y(v), X(a), Y(b), c, scale);
        for (int s = -1; s <= 1; s += 2)
        {
            int e = nacelle * s, wing = s * span;
            int jet = 23 + (tick / 2 + model + s + 2) % 5;
            Glow(X(e), Y(16), 10 * scale, paint, 119);
            T(e - 3, 12, e + 3, 12, e, jet, paint);
            T(e - 1, 12, e + 1, 12, e, jet - 4, White);
            T(s * 2, root - 3, wing + s, tip, e, tail + 2, Ink);
            T(s * 2, root, wing, tip, e, tail, shade);
            T(s * 2, root, wing, tip, e, 7, paint);
            L(s * 3, root - 1, wing, tip, Ice);
            T(e, 5, wing - s * 3, tip, e, 10, 0x263057);
            L(e, 8, wing - s * 6, tip, White);
            L(wing, tip - 3, wing, tip + 1, paint);
            if (model is 1 or 3 or 7)
            {
                B(wing - 1, tip - 6, 3, 10, shade);
                B(wing, tip - 8, 1, 9, White);
            }
            if (model is 4 or 5 or 6)
                T(e, 6, s * (span - 4), tail + 1, s * (span - 7), 2, paint);
            B(e - 3, -3, 7, 17, Ink);
            B(e - 2, -4, 5, 14, s == 1 ? 0x6686a3 : 0xc6dbeb);
            T(e - 2, -4, e, -11 + (model % 3) * 3, e + 2, -4, White);
            B(e - 2, 0, 5, 5, shade);
            B(e, -5, 1, 11, paint);
            B(e - 2, 11, 5, 2, paint);
        }
        int nose = model == 1 ? -26 : model == 2 ? -17 : -22;
        T(0, nose - 1, -7, 11, 7, 11, Ink);
        T(0, nose, -6, 9, 0, 13, White);
        T(0, nose, 6, 9, 0, 13, 0x87a4c6);
        T(0, nose, 0, 5, -3, -3, paint);
        T(0, nose, 0, 5, 3, -3, shade);
        T(0, -12, -3, 3, 3, 3, 0x0a1834);
        B(-2, -5, 5, 5, 0x0c274a);
        B(-1, -7, 2, 5, paint);
        B(-1, -6, 1, 3, White);
        B(-2, 6, 5, 4, shade);
        B(-1, 10, 3, 5, paint);
    }

    void Enemy(Unit e)
    {
        int x = (int)e.x, y = (int)e.y, type = Array.IndexOf(Squadron.Monsters, e.kind);
        if (type < 0)
        {
            Disc(x, y, 6, Ink);
            Disc(x, y, 5, 0xd54c5c, 3);
            Dot(x, y, White);
            Line(x - 4, y, x - 7, y - 5, Amber, 2);
            Line(x + 4, y, x + 7, y - 5, Amber, 2);
            return;
        }
        int armor = type switch
        {
            1 => 0xeb82ff,
            2 => 0xff9f40,
            3 => 0x926eff,
            4 => 0xbacc44,
            5 => 0xfd6bc3,
            6 => 0x66efbb,
            7 => 0xd86afe,
            8 => 0xff572e,
            9 => 0xf8cc54,
            _ => 0xfe5361
        };
        int shadow = Blend(armor, 0x1d1638, 135);
        int span = type is 1 or 2 or 9 ? 21 : 14 + type % 4;
        int h = type % 3 * 3;
        Glow(x, y, 22, armor, 62);
        for (int s = -1; s <= 1; s += 2)
        {
            int u = x + span * s;
            Tri(x, y + 10, u + s * 2, y - 8 - h / 2, x + s * 6, y - 10, Ink);
            Tri(x + s * 3, y + 7, u, y - 7 - h / 2, x + s * 6, y - 8, shadow);
            Tri(x + s * 3, y + 5, u, y - 7 - h / 2, u - s * 5, y + 3, armor);
            Line(x + s * 6, y - 8, u, y - 8 - h / 2, Ice);
            Box(x + s * 8 - 2, y - 12 - h, 4, 6 + h, shadow);
            Box(x + s * 8 - 1, y - 14 - h, 2, 5, Amber);
            if (type is 1 or 4 or 5 or 8)
                Tri(u, y - 6, x + s * 11, y + 11, x + s * 9, y, armor);
            if (type is 2 or 9)
            {
                Box(u - 4, y - 8, 9, 14, shadow);
                Box(u - 3, y - 5, 7, 10, armor);
                Box(u - 2, y + 5, 5, 4, Ink);
                Box(u - 1, y + 6, 3, 4, Rose);
            }
        }
        Disc(x, y, 9, Ink); Disc(x, y, 7, armor); Disc(x, y, 5, 0x401f41);
        Disc(x, y, 3, Amber); Box(x - 1, y - 2, 3, 3, White);
        if (type == 6) { Box(x - 4, y - 1, 9, 3, White); Box(x - 1, y - 4, 3, 9, White); }
        if (type is 3 or 5 or 7) Disc(x, y, 12, armor, 11);
        if (e.affinity >= 0) Box(x - 4, y - 13, 9, 2, (e.affinity % 3) switch { 0 => Cyan, 1 => Mint, _ => Amber });
        if (e.elite) { Line(x - 5, y - 18, x, y - 15, Amber); Line(x + 5, y - 18, x, y - 15, Amber); }
        if (e.slow > 0) Disc(x, y, 19, Cyan, 18);
        if (e.burn > 0) for (int i = -8; i <= 8; i += 4)
                Tri(x + i - 2, y - 6, x + i + 2, y - 6, x + i, y - 12 - Noise(i, e.age) % 9, 0xff8124);
        if (e.mark != "") { Line(x - 6, y + 10, x, y + 14, Mint, 2); Line(x + 6, y + 10, x, y + 14, Mint, 2); }
    }

    void Sentinel(Warden b, int tick)
    {
        int x = (int)b.x, y = (int)b.y, accent = b.phaseIndex switch { 1 => 0xff8645, 2 => 0xdf54ff, _ => 0xff344f };
        Glow(x, y, 92, 0x731d76, 110);
        for (int s = -1; s <= 1; s += 2)
        {
            void T(int u, int v, int a, int d, int l, int r, int c) =>
                Tri(x + s * u, y + v, x + s * a, y + d, x + s * l, y + r, c);
            void L(int u, int v, int a, int d, int c, int z = 1) => Line(x + u * s, y + v, x + a * s, y + d, c, z);
            // Swept outer fins, recessed ribs, joint spars and edge lights.
            T(10, 5, 142, -41, 58, -34, 0x18112f);
            T(14, -5, 132, -38, 70, -38, 0x765096);
            T(75, -29, 134, -40, 108, -23, 0xdf9ce8);
            for (int i = 0; i < 4; i++)
            {
                int u = 108 + i * 9;
                L(u, -24 - i * 3, u + 2, -9 - i * 5, 0x22183b, 6);
                L(u + 1, -20 - i * 3, u + 2, -12 - i * 5, accent, 2);
            }
            T(95, 8, 152, -22, 127, 18, 0x211936);
            T(95, 6, 149, -19, 121, 12, 0x5e4f88);
            L(98, 4, 149, -20, 0xcdb8ef, 2);
            L(126, 2, 142, -10, accent, 2);
            T(28, -22, 122, 0, 32, 16, 0x0e122a);
            for (int i = 0; i < 8; i++)
            {
                int dx = 27 + i * 6;
                L(dx, -12, dx - 3, 12, 0x664b82, 4);
                L(dx, -12, dx - 3, 6, 0xa481b8);
                L(dx, 6, dx - 2, 11, accent, 2);
            }
            T(0, -13, 57, -53, 48, 14, 0x23183c);
            T(6, -16, 54, -48, 41, 3, 0xa783bc);
            T(20, -25, 49, -44, 42, -18, 0xdcc9e2);
            T(18, 21, 61, -8, 44, 31, 0x262143);
            T(25, 21, 60, -10, 48, 18, 0x9579a0);
            L(29, 22, 57, -4, 0xffc5c2, 2);
            L(46, 23, 53, 11, accent, 3);
            L(12, -32, 19, -56, 0x5b457e, 5);
            L(12, -32, 19, -56, 0xe4c4f4);
            L(32, -33, 36, -49, accent, 2);
        }
        Disc(x, y, 34, Ink); Disc(x, y, 32, 0x927da9); Disc(x, y, 29, 0x282340);
        Disc(x, y, 25, 0x100e24); Disc(x, y, 23, accent, 21);
        for (int i = 0; i < 24; i++)
        {
            double a = i * Math.PI / 12 + tick * .013;
            int dx = (int)(Math.Cos(a) * 27), dy = (int)(Math.Sin(a) * 27);
            Box(x + dx - 1, y + dy - 1, 3, 3, i % 3 == 0 ? White : accent);
        }
        bool lockout = b.invincibleMs > 0;
        int lens = lockout ? Cyan : accent;
        Glow(x, y, 30, lens, 140);
        for (int i = 0; i < 3; i++)
        {
            int r = 17 - i * 5;
            int c = i == 0 ? lens : i == 1 ? 0xffbfac : White;
            Tri(x - r, y, x, y - r - 2, x + r, y, c);
            Tri(x - r, y, x, y + r + 2, x + r, y, Blend(c, 0x530f4a, 65));
        }
        if (lockout) Disc(x, y, 37, Cyan, 36);
        foreach (var m in b.parts)
        {
            int u = (int)m.x, v = (int)m.y;
            Disc(u, v, 24, Ink);
            Disc(u, v, 22, 0x6d5884);
            if (m.destroyed)
            {
                Disc(u, v, 20, 0x291d3b);
                for (int i = 0; i < 26; i++)
                    Box(u + Noise(i, 7) % 26 - 13, v + Noise(i, 43) % 26 - 13, 3, 2, i % 5 == 0 ? 0xff7338 : 0x120f1f);
                continue;
            }
            for (int s = -1; s <= 1; s += 2)
            {
                Box(u + s * 9 - 4, v + 3, 9, 25, 0x180e2b);
                Box(u + s * 9 - 3, v + 8, 7, 18, 0xa680ad);
                Box(u + s * 9 - 1, v + 16, 3, 12, accent);
                Box(u + s * 18 - 3, v - 16, 7, 25, 0xccc0d3);
                Box(u + s * 18 - 2, v - 9, 5, 11, 0x8f6e95);
            }
            Disc(u, v, 17, 0xf7ae65); Disc(u, v, 15, 0x39283d);
            Disc(u, v, 12, 0x180d24); Disc(u, v, 9, 0xd63632);
            Glow(u, v, 17, 0xff8531, 200);
            Disc(u, v, 6, 0xffbb51); Disc(u, v, 3, White);
        }
    }
}
