using System.Runtime.CompilerServices;

// Row-major cells with an empty one-cell border. Index zero terminates each chain.
// Use the same broad phase for the interception disks and endpoint diagnostic.
sealed class Grid(int capacity)
{
    public const int Stride = 62;
    public readonly int[] Heads = new int[Stride * 82];
    public int[] Links = new int[capacity + 1];
    public void Reset(int count)
    {
        if (count >= Links.Length) Array.Resize(ref Links, count + 1);
        Array.Clear(Heads);
    }
    public static int Cell(int x, int y) => (1 + (y >> 3)) * Stride + 1 + (x >> 3);
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public void Push(int cell, int index)
    {
        Links[index] = Heads[cell];
        Heads[cell] = index;
    }
}

struct Bullet(int x, int y, int vx, int vy)
{
    public int X = x, Y = y;
    readonly int dx = vx, dy = vy;
    public void Advance()
    {
        X += dx; Y += dy;
        if (X >= 480) X -= 480;
        if (Y >= 640) Y -= 640;
    }
}

static class Stress
{
    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    public static object Run(int bullets, int frames, int seed)
    {
        var grid = new Grid(bullets);
        var pool = new Bullet[bullets + 1];
        for (int i = 0; i < bullets; i++)
            pool[i + 1] = new((int)((37L * i + seed) % 480), (97 * i + seed / 13) % 640, 1 + i % 7, 1 + i / 7 % 9);
        long pairs = 0, laserHits = 0, pierceHits = 0, updates = 0;
        ulong h = 0;
        int[] heads = grid.Heads, links = grid.Links;
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        int Contacts(int j, int x, int y)
        {
            int n = 0;
            while (j != 0)
            {
                ref Bullet other = ref pool[j];
                int dx = x - other.X, dy = y - other.Y;
                n += dx * dx + dy * dy <= 16 ? 1 : 0;
                j = links[j];
            }
            return n;
        }
        long before = GC.GetTotalAllocatedBytes(true);
        for (int t = 1; t <= frames; t++)
        {
            int p = 0, l = 0, r = 0;
            int laser = 3 * t % 480, pierce = 5 * t % 640;
            long sum = 0;
            Array.Clear(heads);
            for (int i = 1; i < pool.Length; i++)
            {
                ref var b = ref pool[i];
                b.Advance();
                int x = b.X, y = b.Y;
                updates++;
                sum += (long)i * (x + 480 * y + 1);
                l += (uint)(x - laser + 2) <= 4 ? 1 : 0;
                r += (uint)(y - pierce + 3) <= 6 ? 1 : 0;
                // At radius four a query intersects precisely two cells per axis.
                // Insert after the query so each pair appears in one direction only.
                int left = Grid.Cell(x + 4, y + 4) - (Grid.Stride + 1);
                p += Contacts(heads[left], x, y) + Contacts(heads[left + 1], x, y)
                   + Contacts(heads[left + Grid.Stride], x, y) + Contacts(heads[left + Grid.Stride + 1], x, y);
                grid.Push(Grid.Cell(x, y), i);
            }
            pairs += p; laserHits += l; pierceHits += r;
            h = unchecked(h * 1000003UL + (ulong)(sum + 17 * p + 31 * l + 43 * r));
        }
        long allocatedBytes = GC.GetTotalAllocatedBytes(true) - before;
        return new { ok = true, bullets, frames, updates, pairs, laserHits, pierceHits, hash = h.ToString("x16"), allocatedBytes };
    }
}
