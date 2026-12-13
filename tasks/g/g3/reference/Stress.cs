using System.Runtime.InteropServices;

sealed class Grid(int size)
{
    const int Stride = 122;
    readonly int[] heads = new int[Stride * 162];
    readonly int[] next = new int[size];
    public void Clear() => Array.Fill(heads, -1);
    public static int Cell(int x, int y) => (1 + y / 4) * Stride + 1 + x / 4;
    public void Add(int cell, int id) { next[id] = heads[cell]; heads[cell] = id; }
    public int Head(int cell) => heads[cell];
    public int Next(int id) => next[id];
    public static readonly int[] Around = [-123, -122, -121, -1, 0, 1, 121, 122, 123];
}
struct Bullet(int x, int y, int vx, int vy)
{
    public int X = x, Y = y, VX = vx, VY = vy;
    public void Advance() { X += VX; Y += VY; if (X >= 480) X -= 480; if (Y >= 640) Y -= 640; }
    public readonly bool Touch(Bullet other)
    {
        int dx = X - other.X, dy = Y - other.Y;
        return dx * dx + dy * dy <= 16;
    }
}
static class Stress
{
    public static object Run(int bullets, int frames, int seed)
    {
        if (bullets is < 1 or > 5000 || frames is < 1 or > 36000 || seed < 0) throw new ArgumentException();
        var grid = new Grid(bullets);
        var pool = new Bullet[bullets];
#if CEILING
        var cells=new int[62*82];
        var links=new int[bullets+1];
        var coords=new (int x,int y)[bullets+1];
        [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.AggressiveInlining)]
        int Visit(int key,Bullet b){
            int count=0;
            for(int j=cells[key];j!=0;j=links[j]){
                int dx=b.X-coords[j].x,dy=b.Y-coords[j].y;
                if(dx*dx+dy*dy<=16)count++;
            }
            return count;
        }
#endif
        for (int i = 0; i < bullets; i++) pool[i] = new((int)((37L * i + seed) % 480), (97 * i + seed / 13) % 640, 1 + i % 7, 1 + i / 7 % 9);
        long pairs = 0, laserHits = 0, pierceHits = 0, updates = 0;
        ulong h = 0;
        long before = GC.GetTotalAllocatedBytes(true);
        for (int t = 1; t <= frames; t++)
        {
            int p = 0, l = 0, r = 0;
            long sum = 0;
#if NAIVE
            var list=new List<Bullet>(pool);
            Span<Bullet> points=CollectionsMarshal.AsSpan(list);
#else
            Span<Bullet> points = pool;
#if CEILING
            Array.Clear(cells);
#else
            grid.Clear();
#endif
#endif
            for (int i = 0; i < points.Length; i++)
            {
                ref var b = ref points[i];
                b.Advance(); updates++;
                sum += (i + 1L) * (b.X + 480 * b.Y + 1);
                if (Math.Abs(b.X - 3 * t % 480) <= 2) l++;
                if (Math.Abs(b.Y - 5 * t % 640) <= 3) r++;
#if NAIVE
                for(int j=0;j<i;j++) if(b.Touch(points[j]))p++;
                pool[i]=b;
#elif CEILING
                // A radius-four query visits four 8x8 cells, plus a one-cell halo.
                int left=((b.Y+4)>>3)*62+((b.X+4)>>3);
                p+=Visit(left,b)+Visit(left+1,b)+Visit(left+62,b)+Visit(left+63,b);
                int index=(1+(b.Y>>3))*62+1+(b.X>>3);
                links[i+1]=cells[index];
                cells[index]=i+1;
                coords[i+1]=(b.X,b.Y);
#else
                int cell = Grid.Cell(b.X, b.Y);
                foreach (int offset in Grid.Around)
                {
                    for (int j = grid.Head(cell + offset); j >= 0; j = grid.Next(j))
                        if (b.Touch(points[j])) p++;
                }
                grid.Add(cell, i);
#endif
            }
            pairs += p; laserHits += l; pierceHits += r;
            h = unchecked(h * 1000003UL + (ulong)(sum + 17 * p + 31 * l + 43 * r));
        }
        long allocatedBytes = GC.GetTotalAllocatedBytes(true) - before;
        return new { ok = true, bullets, frames, updates, pairs, laserHits, pierceHits, hash = h.ToString("x16"), allocatedBytes };
    }
}
