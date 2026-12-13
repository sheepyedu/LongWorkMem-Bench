using System.Buffers.Binary;
using System.IO.Compression;
using System.Text;

// All gameplay, PNG and window pixels come from this CPU surface. Colors are
// 0xRRGGBB with implicit opaque alpha. Never feed presentation RNG into Game.
sealed partial class Canvas
{
    public const int W = 480, H = 640;
    public readonly int[] Pixels = new int[W * H];
    const int White = 0xf4ffff, Ink = 0x060b1b, Cyan = 0x5ff6ff, Amber = 0xffc451,
              Rose = 0xff5265, Muted = 0x91a7c5, Ice = 0xb5e5ff, Mint = 0x6affe0;

    void Dot(int x, int y, int c)
    {
        if ((uint)x < W && (uint)y < H) Pixels[y * W + x] = c;
    }
    void Box(int x, int y, int w, int h, int c)
    {
        int lo = Math.Max(0, x), hi = Math.Min(W, x + w);
        if (lo >= hi) return;
        for (int j = Math.Max(0, y); j < Math.Min(y + h, H); j++)
            Array.Fill(Pixels, c, j * W + lo, hi - lo);
    }
    void Frame(int x, int y, int w, int h, int c)
    {
        Box(x, y, w, 1, c); Box(x, y + h - 1, w, 1, c);
        Box(x, y, 1, h, c); Box(x + w - 1, y, 1, h, c);
    }
    static int Blend(int a, int b, int m)
    {
        int t = 256 - Math.Clamp(m, 0, 256);
        return ((((a & 0xff00ff) * t + (b & 0xff00ff) * (256 - t)) >> 8) & 0xff00ff)
             | ((((a & 0xff00) * t + (b & 0xff00) * (256 - t)) >> 8) & 0xff00);
    }
    void Glow(int x, int y, int r, int c, int power = 128)
    {
        int rr = r * r;
        for (int j = Math.Max(0, y - r); j < Math.Min(y + r, H); j++)
            for (int i = Math.Max(0, x - r); i < Math.Min(x + r, W); i++)
            {
                int d = rr - (i - x) * (i - x) - (j - y) * (j - y);
                if (d <= 0) continue;
                int m = power * d / rr;
                ref int px = ref Pixels[j * W + i];
                px = Blend(px, c, m * d / rr);
            }
    }
    void Disc(int x, int y, int r, int c, int hole = 0)
    {
        for (int j = -r; j <= r; j++)
            for (int i = -r; i <= r; i++)
            {
                int d = i * i + j * j;
                if (d <= r * r && d >= hole * hole) Dot(x + i, y + j, c);
            }
    }
    void Line(int x, int y, int x2, int y2, int c, int size = 1)
    {
        int dx = Math.Abs(x2 - x), dy = -Math.Abs(y2 - y), e = dx + dy;
        int sx = x < x2 ? 1 : -1, sy = y < y2 ? 1 : -1;
        while (true)
        {
            if (size == 1) Dot(x, y, c); else Box(x - size / 2, y - size / 2, size, size, c);
            if (x == x2 && y == y2) break;
            int e2 = 2 * e;
            if (e2 >= dy) { e += dy; x += sx; }
            if (e2 <= dx) { e += dx; y += sy; }
        }
    }
    void Tri(int x, int y, int u, int v, int a, int b, int c)
    {
        if (v < y) { (x, u) = (u, x); (y, v) = (v, y); }
        if (b < v) { (u, a) = (a, u); (v, b) = (b, v); }
        if (v < y) { (x, u) = (u, x); (y, v) = (v, y); }
        for (int t = y; t <= b; t++)
        {
            int left = b == y ? x : x + (a - x) * (t - y) / (b - y);
            int right = t < v ? x + (u - x) * (t - y) / (v - y) : b == v ? u : u + (a - u) * (t - v) / (b - v);
            Box(Math.Min(left, right), t, Math.Abs(right - left) + 1, 1, c);
        }
    }
    // Seven 5-bit rows per glyph, encoded from the top down.
    const string Alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-+./:<>![]%?";
    static readonly string[] Glyphs = {
        "EHHHVHH","UHHUHHU","FHHGGHF","UHHHHHU","VGGUGGV","VGGUGGG","FHGJHHF",
        "HHHVHHH","E44444E","72222IC","HIKOKIH","GGGGGGV","HRLLHHH","HPPLJJH",
        "EHHHHHE","UHHUGGG","EHHHLID","UHHUKIH","FGGE11U","V444444","HHHHHHE",
        "HHHHHA4","HHHLLLA","HHA4AHH","HHA4444","V1248GV",
        "EHHHHHE","4C4444E","EH1248V","U11E11U","26AIV22","VGGU11U","EGGUHHE",
        "V124488","EHHEHHE","EHHF11E","000V000","044V440","0000044","112448G",
        "0440440","248G842","8421248","4444404","E88888E","E22222E","PH248HJ","EH12404"
    };
    void Text(int x, int y, string text, int color, int scale = 1)
    {
        foreach (char ch in text)
        {
            int id = Alphabet.IndexOf(char.ToUpperInvariant(ch));
            if (id >= 0)
            {
                string glyph = Glyphs[id];
                for (int j = 0; j < 7; j++)
                {
                    int bits = glyph[j] <= '9' ? glyph[j] - '0' : glyph[j] - 'A' + 10;
                    for (int i = 0; i < 5; i++)
                        if ((bits & (16 >> i)) != 0) Box(x + i * scale, y + j * scale, scale, scale, color);
                }
            }
            x += 6 * scale;
        }
    }
    void Center(int x, int y, string s, int color, int scale = 1) =>
        Text(x - (s.Length * 6 - 1) * scale / 2, y, s, color, scale);

    public void Draw(World w, string path)
    {
        Paint(w);
        Save(path);
    }
    public void Save(string path)
    {
        using var file = File.Create(path);
        file.Write(new byte[] { 137, 80, 78, 71, 13, 10, 26, 10 });
        static byte[] Word(uint value)
        {
            byte[] buf = new byte[4];
            BinaryPrimitives.WriteUInt32BigEndian(buf, value);
            return buf;
        }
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
        var line = new byte[W * 4 + 1];
        using (var z = new ZLibStream(encoded, CompressionLevel.Fastest, true))
        {
            for (int y = 0; y < H; y++)
            {
                for (int x = 0; x < W; x++)
                    BinaryPrimitives.WriteUInt32BigEndian(line.AsSpan(x * 4 + 1), (uint)(Pixels[y * W + x] << 8) | 255);
                z.Write(line);
            }
        }
        Chunk("IDAT", encoded.ToArray());
        Chunk("IEND", []);
    }
}
