using System.Buffers.Binary;
using System.IO.Compression;
using System.Text;
sealed class Canvas
{
    public const int W = 960, H = 640;
    readonly byte[] rgb = new byte[(3 * W + 1) * H];
    public void Dot(int x, int y, int c)
    {
        if (x < 0 || x >= W || y < 0 || y >= H) return;
        int i = y * (3 * W + 1) + 1 + x * 3;
        rgb[i] = (byte)(c >> 16); rgb[i + 1] = (byte)(c >> 8); rgb[i + 2] = (byte)c;
    }
    public void Box(int x, int y, int w, int h, int c)
    {
        for (int j = y; j < y + h; j++) for (int i = x; i < x + w; i++) Dot(i, j, c);
    }
    public void Line(int x, int y, int x2, int y2, int c)
    {
        int n = Math.Max(1, Math.Max(Math.Abs(x2 - x), Math.Abs(y2 - y)));
        for (int i = 0; i <= n; i++) Dot(x + (x2 - x) * i / n, y + (y2 - y) * i / n, c);
    }
    public void Disc(int x, int y, int r, int c, int pct = 100)
    {
        for (int j = -r; j <= r; j++) for (int i = -r; i <= r; i++)
                if (i * i + j * j <= r * r && (pct == 100 || (Math.Atan2(i, -j) / Math.Tau + 1) % 1 * 100 < pct)) Dot(i + x, j + y, c);
    }
    const string Alphabet = "0123456789ABCDEFGHIKLMNOPRSTUVWXY- ";
    static int[] glyph = [0x7b6f,0x2492,0x73e7,0x73cf,0x5bc9,0x79cf,0x79ef,0x7249,0x7bef,0x7bcf,
        0x2bed,0x6bae,0x7927,0x6b6e,0x79e7,0x79e4,0x796f,0x5bed,0x7497,0x5bad,0x4927,0x5fed,
        0x5ffd,0x7b6f,0x7be4,0x6bad,0x79cf,0x7492,0x5b6f,0x5b6a,0x5bfd,0x5aad,0x5a92,0x1c0,0];
    public void Text(int x, int y, string s, int c = 0xf2eee1, int scale = 2)
    {
        foreach (var ch in s)
        {
            int k = Alphabet.IndexOf(ch);
            if (k >= 0) for (int i = 0; i < 15; i++) if ((glyph[k] & (1 << (14 - i))) != 0)
                        Box(x + i % 3 * scale, y + i / 3 * scale, scale, scale, c);
            x += 4 * scale;
        }
    }
    public void Save(string path)
    {
        using var f = File.Create(path); f.Write(new byte[] { 137, 80, 78, 71, 13, 10, 26, 10 });
        void U32(uint n) { Span<byte> b = stackalloc byte[4]; BinaryPrimitives.WriteUInt32BigEndian(b, n); f.Write(b); }
        void Chunk(string name, byte[] data)
        {
            U32((uint)data.Length); uint crc = uint.MaxValue;
            foreach (byte v in Encoding.ASCII.GetBytes(name).Concat(data))
            {
                f.WriteByte(v); crc ^= v;
                for (int j = 0; j < 8; j++) crc = (crc >> 1) ^ ((crc & 1) > 0 ? 0xedb88320u : 0u);
            }
            U32(~crc);
        }
        Chunk("IHDR", [0, 0, 3, 192, 0, 0, 2, 128, 8, 2, 0, 0, 0]);
        using var buf = new MemoryStream();
        using (var z = new ZLibStream(buf, CompressionLevel.Fastest, true)) z.Write(rgb);
        Chunk("IDAT", buf.ToArray()); Chunk("IEND", []);
    }
}
partial class World
{
    static int Color(string s) => s switch { "tide" => 0x66ddfa, "ember" => 0xff8761, "choir" => 0xd79fff, _ => 0xe0d5ad };
    public void Paint(string path, string side, int ox, int oy)
    {
        var c = new Canvas(); bool omni = side == "omniscient"; var team = sides[omni ? setup.factions[0] : side];
        int X(int x) => (x - ox) * 20 + 10;
        int Y(int y) => (y - oy) * 20 + 10;
        bool Seen(int x, int y) => omni || fog[side][At(x, y)] == 2;
        c.Box(0, 0, 960, 640, 0x101d25);
        c.Box(760, 0, 200, 640, 0x152433); c.Box(760, 0, 3, 640, 0xf4bd63);
        c.Text(781, 21, "REDCHRONO", 0xeab978, 3); c.Text(921, 24, "30", 0x66ddfa);
        c.Box(778, 56, 168, 144, 0x080f1b);
        for (int y = 0; y < H; y++) for (int x = 0; x < W; x++)
            {
                int i = At(x, y), px = X(x), py = Y(y);
                int tint = land[i] switch
                {
                    "water" => 0x2d6f95,
                    "deck" => 0xb09468,
                    "high" => 0x86997e,
                    "cliff" => 0x61606a,
                    "gem" => 0xc086a8,
                    "ore" => 0xceac6e,
                    _ => setup.map == "rime" ? 0x769690 : 0x547760
                };
                if (!Seen(x, y)) tint = fog[side][i] == 0 ? 0x101d25 : (tint >> 1) & 0x7f7f7f;
                if (px >= 0 && px < 760)
                {
                    c.Box(px - 10, py - 10, 20, 20, tint);
                    if (Seen(x, y))
                    {
                        int shade = tint + ((x * 19 + y * 13) % 7) * 0x010101;
                        c.Box(px - 9, py - 9, 19, 19, shade);
                        c.Line(px - 6, py + (x % 7) - 5, px - 3, py + (x % 7) - 6, tint - 0x090907);
                        if (land[i] is "ore" or "gem") c.Disc(px, py, 4, 0xffedb5);
                    }
                }
                if (team.radar || omni) c.Box(786 + 4 * x, 64 + 4 * y, 4, 4, tint);
            }
        foreach (var f in fields) if (Seen(f.x, f.y))
            {
                if (f.kind == "fallout") for (int i = 0; i < 180; i++)
                    {
                        int px = X(f.x) + (i * 41 % 127) - 63;
                        if (px < 760) c.Box(px, Y(f.y) + (i * 59 % 113) - 57, 2, 3, 0x91dc55);
                    }
                if (f.kind == "beam" && Get(f.from) is Piece src && Visible(src, side))
                    c.Line(X(src.x), Y(src.y), X(f.x), Y(f.y), 0xf7e5ff);
            }
        foreach (var p in all) if (p.free && Seen(p.x, p.y))
            {
                int x = X(p.x), y = Y(p.y); if (x < 0 || x >= 760) continue;
                if (!Visible(p, side))
                {
                    if (p.cloak) { c.Box(x - 1, y, 3, 7, 0x714d32); c.Disc(x, y - 2, 6, 0x274d43); c.Disc(x - 1, y - 4, 4, 0x4d7b4a); }
                    continue;
                }
                int ink = Color(p.side);
                if (team.radar || omni) c.Box(786 + p.x * 4, 64 + p.y * 4, 4, 4, ink);
                if (p.shield > 0) { c.Disc(x, y, 10, 0xff3651); c.Disc(x, y, 8, 0x39142c); }
                if (Get(p.owner) is Piece master && Visible(master, side)) c.Line(x, y, X(master.x), Y(master.y), 0xe4b5fa);
                if (p.cloak) ink = 0x749c90;
                if (p.site)
                {
                    c.Box(x - 8, y - 6, 17, 15, 0x162834); c.Box(x - 8, y - 8, 16, 12, ink); c.Box(x - 6, y - 6, 12, 8, 0x263d50);
                    c.Text(x - 2, y - 5, p.type[..1].ToUpperInvariant(), ink, 1);
                    int n = 0; foreach (var q in all) if (q.alive && q.inside == p.id) c.Box(x - 7 + 3 * n++, y + 5, 2, 2, 0xffcd70);
                }
                else if (p.air)
                {
                    for (int j = 0; j < 8; j++) c.Box(x - j, y + j - 4, 2 * j + 1, 1, ink);
                }
                else if (p.foot)
                {
                    c.Disc(x, y + 2, 5, 0x152838); c.Disc(x, y - 2, 4, ink);
                }
                else
                {
                    c.Box(x - 7, y - 5, 14, 11, 0x172c34); c.Box(x - 5, y - 6, 10, 10, ink);
                    c.Disc(x, y, 3, 0x304555); c.Line(x, y, x + 7, y - 4, 0xf3deaf);
                }
                if (p.selected || p.hp < p.spec.hp) { c.Box(x - 8, y - 10, 16, 2, 0x15191d); c.Box(x - 8, y - 10, Math.Min(16, 16 * p.hp / p.spec.hp), 2, 0x75f2a3); }
                for (int j = 0; j < p.rank; j++) c.Disc(x - 6 + j * 4, y + 7, 2, 0xffdd63);
            }
        c.Text(781, 219, "VAULT", 0x93b2c4); c.Text(849, 215, team.funds.ToString(), 0xffdd93, 3);
        c.Box(782, 254, 12, 108, 0x0a151b); int amount = Math.Clamp(108 * team.supply / Math.Max(1, team.demand), 0, 108);
        c.Box(782, 362 - amount, 12, amount, team.low ? 0xe0584a : team.supply < team.demand + 30 ? 0xfcb95b : 0x60daa1);
        c.Text(808, 258, "GRID " + team.supply + "-" + team.demand);
        for (int k = 0; k < 4; k++)
        {
            int x = 821 + 32 * k; c.Disc(x, 309, 14, 0x324459);
            c.Disc(x, 309, 13, 0xd7b16b, (team.queues[k]?.progress ?? 0) * 100 / 480);
            c.Text(x - 3, 304, (k + 1).ToString()); c.Text(x - 3, 340, "ABCD"[k].ToString(), 0x93b2c4);
        }
        c.Text(782, 385, "ORBITAL CLOCKS", 0xd1b086);
        int row = 0;
        foreach (var p in all) if (p.alive && p.special && (omni || Visible(p, side)) && row < 7)
            {
                int y = 413 + row++ * 24; c.Text(783, y, p.type.ToUpperInvariant(), Color(p.side));
                c.Text(883, y, (Team(p).low ? "HOLD" : ((p.reload + 29) / 30).ToString()));
            }
        c.Box(780, 596, 160, 1, 0x567489); c.Text(782, 610, "TICK " + tick, 0x98b4c7);
        c.Save(path);
    }
}
