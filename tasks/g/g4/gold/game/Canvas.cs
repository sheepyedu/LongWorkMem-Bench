using System.Buffers.Binary;
using System.IO.Compression;
using System.Text;

// All painting is in physical pixels. No platform fonts, PNG plugins or system graphics.
sealed class Canvas
{
    public const int Width = 960, Height = 640;
    public int Clip = 760;
    readonly int[] pixels = new int[Width * Height];
    public const int Coal = 0x081624, White = 0xf1f5df, Sun = 0xffce64;
    public static int Mix(int a, int b, int k)
    {
        k = Math.Clamp(k, 0, 256);
        return (((((a & 0xff00ff) * (256 - k) + (b & 0xff00ff) * k) >> 8) & 0xff00ff)
                | ((((a & 0x00ff00) * (256 - k) + (b & 0x00ff00) * k) >> 8) & 0x00ff00));
    }

    public void Dot(int x, int y, int rgb, int alpha = 256)
    {
        if ((uint)x >= Clip || (uint)y >= Height)
            return;
        ref int cell = ref pixels[y * Width + x];
        cell = alpha >= 256 ? rgb : Mix(cell, rgb, alpha);
    }
    public void Box(int x, int y, int w, int h, int c, int a = 256)
    {
        int left = Math.Max(0, x), right = Math.Min(Clip, x + w);
        if (left >= right)
            return;
        for (int j = Math.Max(y, 0); j < Math.Min(y + h, Height); j++)
        {
            if (a >= 256)
                pixels.AsSpan(j * Width + left, right - left).Fill(c);
            else
                for (int i = left; i < right; i++)
                    Dot(i, j, c, a);
        }
    }
    public void Frame(int x, int y, int w, int h, int c, int a = 256)
    {
        Box(x, y, w, 1, c, a);
        Box(x, y + h - 1, w, 1, c, a);
        Box(x, y, 1, h, c, a);
        Box(x + w - 1, y, 1, h, c, a);
    }
    public void Line(int x, int y, int u, int v, int c, int a = 256, int dash = 0)
    {
        int dx = Math.Abs(u - x), sx = x < u ? 1 : -1, dy = -Math.Abs(v - y), sy = y < v ? 1 : -1, err = dx + dy, i = 0;
        while (true)
        {
            if (dash == 0 || i++ % (2 * dash) < dash)
                Dot(x, y, c, a);
            if (x == u && y == v)
                break;
            int e = err * 2;
            if (e >= dy)
            {
                err += dy;
                x += sx;
            }
            if (e <= dx)
            {
                err += dx;
                y += sy;
            }
        }
    }
    public void Oval(int x, int y, int rx, int ry, int c, int alpha = 256)
    {
        for (int j = -ry; j <= ry; j++)
        {
            int half = (int)(rx * Math.Sqrt(Math.Max(0, 1 - (double)(j * j) / Math.Max(1, ry * ry))));
            Box(x - half, y + j, half * 2 + 1, 1, c, alpha);
        }
    }
    public void Disc(int x, int y, int r, int c, int a = 256) => Oval(x, y, r, r, c, a);
    public void Ring(int x, int y, int r, int c, int a = 256, int fraction = 100, int width = 1)
    {
        int inner = (r - width) * (r - width);
        for (int j = -r; j <= r; j++)
            for (int i = -r; i <= r; i++)
            {
                int d = i * i + j * j;
                if (d >= inner && d <= r * r && (fraction >= 100 || (Math.Atan2(i, -j) / Math.Tau + 1) % 1 * 100 < fraction))
                    Dot(x + i, y + j, c, a);
            }
    }
    public void Glow(int x, int y, int r, int c, int a)
    {
        for (int j = -r; j <= r; j++)
            for (int i = -r; i <= r; i++)
            {
                int d = r * r - i * i - j * j;
                if (d <= 0)
                    continue;
                int b = a * d / (r * r);
                Dot(x + i, y + j, c, b * b / a);
            }
    }
    public void Diamond(int x, int y, int rx, int ry, int c, int a = 256)
    {
        for (int j = -ry; j <= ry; j++)
        {
            int h = rx * (ry - Math.Abs(j)) / ry;
            Box(x - h, y + j, 2 * h + 1, 1, c, a);
        }
    }

    // Five vertical bytes per glyph. Bit zero is the cap height.
    static readonly Dictionary<char, byte[]> Glyphs = new()
    {
        ['A'] = [126, 9, 9, 9, 126],
        ['B'] = [127, 73, 73, 73, 54],
        ['C'] = [62, 65, 65, 65, 34],
        ['D'] = [127, 65, 65, 65, 62],
        ['E'] = [127, 73, 73, 73, 65],
        ['F'] = [127, 9, 9, 9, 1],
        ['G'] = [62, 65, 73, 73, 122],
        ['H'] = [127, 8, 8, 8, 127],
        ['I'] = [65, 65, 127, 65, 65],
        ['J'] = [32, 64, 65, 63, 1],
        ['K'] = [127, 8, 20, 34, 65],
        ['L'] = [127, 64, 64, 64, 64],
        ['M'] = [127, 2, 12, 2, 127],
        ['N'] = [127, 4, 8, 16, 127],
        ['O'] = [62, 65, 65, 65, 62],
        ['P'] = [127, 9, 9, 9, 6],
        ['Q'] = [62, 65, 81, 33, 94],
        ['R'] = [127, 9, 25, 41, 70],
        ['S'] = [38, 73, 73, 73, 50],
        ['T'] = [1, 1, 127, 1, 1],
        ['U'] = [63, 64, 64, 64, 63],
        ['V'] = [31, 32, 64, 32, 31],
        ['W'] = [63, 64, 56, 64, 63],
        ['X'] = [99, 20, 8, 20, 99],
        ['Y'] = [7, 8, 112, 8, 7],
        ['Z'] = [97, 81, 73, 69, 67],
        ['0'] = [62, 81, 73, 69, 62],
        ['1'] = [0, 66, 127, 64, 0],
        ['2'] = [98, 81, 73, 73, 70],
        ['3'] = [34, 65, 73, 73, 54],
        ['4'] = [24, 20, 18, 127, 16],
        ['5'] = [39, 69, 69, 69, 57],
        ['6'] = [62, 73, 73, 73, 48],
        ['7'] = [1, 113, 9, 5, 3],
        ['8'] = [54, 73, 73, 73, 54],
        ['9'] = [6, 73, 73, 73, 62],
        [':'] = [0, 0, 54, 0, 0],
        ['/'] = [96, 16, 8, 4, 3],
        ['+'] = [8, 8, 62, 8, 8],
        ['-'] = [8, 8, 8, 8, 8],
        ['.'] = [0, 96, 96, 0, 0],
        ['%'] = [67, 35, 8, 98, 97],
        ['#'] = [20, 127, 20, 127, 20],
        ['>'] = [0, 65, 34, 20, 8],
        ['?'] = [2, 1, 81, 9, 6],
        ['!'] = [0, 0, 95, 0, 0]
    };
    public void Text(int x, int y, string s, int c = White, int scale = 1, int tracking = 0)
    {
        foreach (char letter in s)
        {
            if (Glyphs.TryGetValue(char.ToUpperInvariant(letter), out var cols))
                for (int i = 0; i < 5; i++)
                    for (int j = 0; j < 7; j++)
                        if ((cols[i] & (1 << j)) != 0)
                            Box(x + i * scale, y + j * scale, scale, scale, c);
            x += 6 * scale + tracking;
        }
    }
    public void Right(int x, int y, string text, int c = White, int scale = 1)
        => Text(x + scale - text.Length * scale * 6, y, text, c, scale);

    static uint[] CrcTable()
    {
        var table = new uint[256];
        for (uint i = 0; i < 256; i++)
        {
            uint v = i;
            for (int k = 0; k < 8; k++)
                v = (v >> 1) ^ ((v & 1) != 0 ? 0xedb88320u : 0u);
            table[i] = v;
        }
        return table;
    }
    static readonly uint[] CRC = CrcTable();
    public void Save(string path)
    {
        using var f = File.Create(path);
        f.Write([137, 80, 78, 71, 13, 10, 26, 10]);
        void Number(uint value)
        {
            Span<byte> word = stackalloc byte[4];
            BinaryPrimitives.WriteUInt32BigEndian(word, value);
            f.Write(word);
        }
        void Chunk(string kind, ReadOnlySpan<byte> data)
        {
            Number((uint)data.Length);
            uint crc = uint.MaxValue;
            var header = Encoding.ASCII.GetBytes(kind);
            foreach (var b in header)
                crc = CRC[(crc ^ b) & 255] ^ (crc >> 8);
            foreach (var b in data)
                crc = CRC[(crc ^ b) & 255] ^ (crc >> 8);
            f.Write(header);
            f.Write(data);
            Number(~crc);
        }
        Chunk("IHDR", [0, 0, 3, 192, 0, 0, 2, 128, 8, 2, 0, 0, 0]);
        using var stream = new MemoryStream();
        using (var packed = new ZLibStream(stream, CompressionLevel.SmallestSize, true))
        {
            var row = new byte[Width * 3 + 1];
            for (int y = 0; y < Height; y++)
            {
                int n = 1;
                for (int x = 0; x < Width; x++)
                {
                    int c = pixels[y * Width + x];
                    row[n++] = (byte)(c >> 16);
                    row[n++] = (byte)(c >> 8);
                    row[n++] = (byte)c;
                }
                packed.Write(row);
            }
        }
        Chunk("IDAT", stream.GetBuffer().AsSpan(0, (int)stream.Length));
        Chunk("IEND", []);
    }
}
