using System.Buffers.Binary;
using System.IO.Compression;
using System.Text;

sealed class Canvas
{
    const int W = 480, H = 640, Pitch = W * 4 + 1;
    readonly byte[] pixels = new byte[Pitch * H];
    void Dot(int x, int y, int c)
    {
        if ((uint)x >= W || (uint)y >= H) return;
        int a = y * Pitch + x * 4 + 1;
        pixels[a] = (byte)(c >> 16); pixels[a + 1] = (byte)(c >> 8); pixels[a + 2] = (byte)c; pixels[a + 3] = 255;
    }
    void Box(int x, int y, int w, int h, int c)
    {
        for (int j = y; j < y + h; j++) for (int i = x; i < x + w; i++) Dot(i, j, c);
    }
    void Disc(int x, int y, int r, int c, int hole = 0)
    {
        for (int j = -r; j <= r; j++) for (int i = -r; i <= r; i++)
                if (i * i + j * j <= r * r && i * i + j * j >= hole * hole) Dot(x + i, y + j, c);
    }
    void Digits(int x, int y, int value, int count, int color)
    {
        int[] font = [31599, 11415, 29671, 29647, 23497, 31183, 31215, 29257, 31727, 31695];
        foreach (char ch in value.ToString("D" + count))
        {
            int glyph = font[ch - '0'];
            for (int i = 0; i < 15; i++) if ((glyph & (16384 >> i)) != 0) Box(x + i % 3 * 3, y + i / 3 * 3, 3, 3, color);
            x += 13;
        }
    }
    public void Draw(World w, string path)
    {
        for (int y = 0; y < H; y++) Box(0, y, W, 1, 0x080f24 + (640 - y) / 26);
        for (int i = 0; i < 280; i++)
        {
            int x = i * i * 13 % 479, y = (i * 53 + w.frame * (1 + i % 3)) % 640;
            Box(x, y, i % 2 + 1, 1, i % 5 == 0 ? 0x7685a8 : 0x38416b);
        }
        if (w.boss is { } b)
        {
            int x = (int)b.x, y = (int)b.y;
            for (int j = -18; j <= 18; j++) Box(x - 85 + Math.Abs(j), y + j, 170 - 2 * Math.Abs(j), 1, 0x543a99);
            Disc(x, y, 28, 0xd789ff); Disc(x, y, 23, 0x331944); Disc(x, y, 12, 0xff3377); Disc(x, y, 6, 0xffdfb0);
            foreach (var m in b.parts)
            {
                int i = (int)m.x, j = (int)m.y;
                Box(i - 6, j, 12, 28, m.destroyed ? 0x413352 : 0xf77738);
                Disc(i, j, 17, m.destroyed ? 0x403a52 : 0xffad32); Disc(i, j, 11, 0x321d4d);
                if (!m.destroyed) Disc(i, j, 6, 0xffef65);
            }
        }
        foreach (var e in w.enemies)
        {
            int x = (int)e.x, y = (int)e.y;
            for (int j = 0; j < 16; j++) Box(x - 16 + j, y - 6 + j, 33 - 2 * j, 1, e.kind == "elite" ? 0xbc65ff : 0xeb535d);
            Disc(x, y, 4, 0xffdb83);
            if (w.fleet != null)
            {
                int type = Array.IndexOf(Squadron.Monsters,e.kind);
                if (type >= 0) {
                    int color = 0x73eafa + 0xc0500*type;
                    Disc(x,y,11+type%4,color,10+type%4);
                    for (int i=0; i<=type; i++) Box(x-10+i*2,y-12-i%3*2,1,5,color);
                }
                if (e.burn>0) Disc(x,y,17,0xff7533,16);
                if (e.slow>0) Disc(x,y,19,0x64dcff,18);
                if (e.mark!="") Box(x-4,y+7,9,3,0xff69c1);
            }
        }
        foreach (var a in w.lasers)
        {
            bool warning = a.state == "warning";
            for (int i = 0; i <= 800; i++)
            {
                if (warning && i % 28 >= 15) continue;
                int x = (int)(a.x1 + (a.x2 - a.x1) * i / 800), y = (int)(a.y1 + (a.y2 - a.y1) * i / 800);
                Disc(x, y, warning ? 1 : 4, warning ? 0xffdb48 : 0xf2236e);
                if (!warning) Disc(x, y, 1, 0xfff1da);
            }
        }
        foreach (var u in w.playerBullets) Box((int)u.x - 1, (int)u.y - 5, 3, 11, u.kind == "pierce" ? 0x8bff92 : 0x72cdff);
        foreach (var d in w.drops) for (int i = -8; i <= 8; i++) Box((int)d.x - 8 + Math.Abs(i), (int)d.y + i, 17 - 2 * Math.Abs(i), 1, 0x6dffa8);
        var p = w.player; int px = (int)p.x, py = (int)p.y;
        if (p.overdriveMs > 0) Disc(px, py, 30, 0xff9f18, 27);
        if (p.shield > 0) Disc(px, py, 23, 0x398dff, 22);
        foreach (var a in w.wingmen)
        {
            int x = (int)a.x, y = (int)a.y;
            Disc(x, y, 7, 0x2ebbbc); Disc(x, y, 4, 0xdaffff); Box(x - 1, y + 7, 3, 5, 0x15efff);
        }
        int[] paint = [0x30dae1,0x9ee67c,0xffc645,0x8bc4ff,0xc88cff,0xfff794,0xff703c,0x50f69a];
        int model = w.fleet == null ? 0 : Array.IndexOf(Squadron.Names,w.fleet.Lead.fighter);
        for (int y = -20; y <= 14; y++)
        {
            int span = y < 0 ? 3 + y / 9 : 18 - Math.Abs(y - 8) * 2;
            if (model>0) span += y<0 ? model*(y+20)/10 : (model%4-2)*3;
            Box(px - span, py + y, 2 * span + 1, 1, paint[model]);
        }
        Box(px - 3, py - 11, 7, 25, 0xd2feff); Box(px - 2, py + 15, 5, 5 + w.frame % 5, 0x238cff);
        foreach (var a in w.enemyBullets)
        {
            int x = (int)a.x, y = (int)a.y;
            switch (a.kind)
            {
                case "sniper": Box(x - 2, y - 9, 5, 18, 0xffdc27); Box(x, y - 7, 1, 12, 0xffffe3); break;
                case "homing": for (int j = 0; j < 8; j++) Box(x - 7 + j, y - 4 + j, 15 - 2 * j, 1, 0xbbff4a); break;
                case "fragment": Box(x - 3, y - 3, 7, 7, 0xff8433); break;
                default: Disc(x, y, 5, 0xff3263); Disc(x, y, 2, 0xffc5eb); break;
            }
        }
        if (w.focus) { Disc(px, py, 5, 0x130d34); Disc(px, py, 3, 0xffffff); }
        Box(0, 0, W, 64, 0x151d3a); Box(0, 596, W, 44, 0x151d3a);
        Box(0, 62, W, 2, 0x47648a); Box(0, 596, W, 2, 0x47648a);
        Digits(20, 15, w.score, 8, 0xf6fcff); Digits(201, 15, w.stage, 2, 0x61edff);
        Digits(261, 15, w.wave, 2, 0xffca70); Digits(369, 15, w.grazeCount, 5, 0xff8bce);
        if (w.boss is { } boss) Box(20, 43, (int)(440 * boss.coreHp / boss.coreMaxHp), 8, 0xfb4c86);
        for (int i = 0; i < p.hp; i++) Box(20 + i * 22, 611, 18, 14, 0xff6776);
        for (int i = 0; i < p.shield; i++) Box(163 + i * 18, 611, 14, 14, 0x4edbff);
        Digits(310, 611, p.weaponLv, 2, 0xffbb5f); Digits(405, 611, p.bombs, 2, 0xb1f3ff);
        if (w.fleet is { } fleet)
        {
            for (int i=0;i<4;i++)
            {
                int x=10+116*i;
                var a = fleet.slots[i];
                Box(x,632,110,5, i == fleet.active ? 0xf5fcff : 0x46557e);
                Box(x,632,a.heat,3,0xf84d3b);
                Box(x,601,a.mastery*15,4,paint[Array.IndexOf(Squadron.Names,a.fighter)]);
                Box(x+92,601,a.weaponLv*4,4,0xffcd44);
            }
            Box(10,35,fleet.level*12+fleet.xp,4,0x9af8ce);
            Box(240,35,3*fleet.sync,4,0xff93bf);
            Box(338,35,2*fleet.reserve,4,0xb698ff);
            Box(180,54,4*fleet.Lead.charge,4,0xffaa38);
            Box(10,54,fleet.tagCd*5,4,0xf4f5ce);
        }
        using var file = File.Create(path);
        file.Write(new byte[] { 137, 80, 78, 71, 13, 10, 26, 10 });
        static byte[] Word(uint value) { byte[] buf = new byte[4]; BinaryPrimitives.WriteUInt32BigEndian(buf, value); return buf; }
        void Chunk(string key, byte[] data)
        {
            file.Write(Word((uint)data.Length));
            uint crc = uint.MaxValue;
            foreach (var buf in new[] { Encoding.ASCII.GetBytes(key), data })
            {
                file.Write(buf);
                foreach (byte v in buf)
                {
                    crc ^= v;
                    for (int j = 0; j < 8; j++) crc = (crc >> 1) ^ ((crc & 1) != 0 ? 0xedb88320u : 0);
                }
            }
            file.Write(Word(~crc));
        }
        Chunk("IHDR", [.. Word(W), .. Word(H), 8, 6, 0, 0, 0]);
        using var encoded = new MemoryStream();
        using (var gzip = new ZLibStream(encoded, CompressionLevel.Fastest, true)) gzip.Write(pixels);
        Chunk("IDAT", encoded.ToArray()); Chunk("IEND", []);
    }
}
