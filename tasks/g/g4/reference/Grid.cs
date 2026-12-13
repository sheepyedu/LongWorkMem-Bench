// Dynamic grid. Sector paths are cached independently of moving traffic.
partial class World
{
    static readonly (int dx, int dy)[] Dirs = [(1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (-1, 1), (-1, -1), (1, -1)];
    const int SW = 7, SH = 6;
    sealed record FieldMap(int[] tile, int[] rooms);
    readonly Dictionary<(string, int), FieldMap> flows = [];
    // Minimum distance to each sector is a lower bound at congested portals.
    // Keep the tile gradient exact, break equal costs using the sector potential.
    readonly int[] frontier = new int[N];
    readonly int[] walls = new int[N];
    readonly List<Piece>[] bins = Enumerable.Range(0, SW * SH).Select(_ => new List<Piece>(32)).ToArray();
    int sector(int x, int y) => x / 6 + (y / 6) * SW;
    void Index()
    {
        Array.Clear(occupied);
        foreach (var b in bins) b.Clear();
        bool dirty = false;
        foreach (var p in all) if (p.free)
            {
                int i = At(p.x, p.y);
                if (p.site && p.type != "bridge") occupied[i] = -1;
                else if (!p.air && !p.site && occupied[i] >= 0) occupied[i]++;
                bins[sector(p.x, p.y)].Add(p);
            }
        for (int i = 0; i < N; i++)
        {
            int v = occupied[i] < 0 ? 1 : 0;
            if (v != walls[i]) { dirty = true; walls[i] = v; }
        }
        if (dirty) flows.Clear();
    }
    bool Walkable(string domain, int i)
    {
        if (domain == "air") return true;
        if (land[i] == "cliff" || walls[i] != 0) return false;
        return domain == "amphib" || (domain == "sea") == (land[i] == "water");
    }
    FieldMap Flow(string domain, int goal)
    {
#if !NAIVE
        if (flows.TryGetValue((domain, goal), out var found)) return found;
#endif
        if (flows.Count >= 192) flows.Clear();
        var cost = new int[N];
        Array.Fill(cost, N + 1); cost[goal] = 0;
        int head = 0, tail = 1; frontier[0] = goal;
        while (head < tail)
        {
            int v = frontier[head++];
            foreach (var (dx, dy) in Dirs)
            {
                int x = v % W + dx, y = v / W + dy;
                if (!On(x, y)) continue;
                int a = At(x, y);
                if (cost[a] <= cost[v] + 1 || !Walkable(domain, a)) continue;
                cost[a] = cost[v] + 1; frontier[tail++] = a;
            }
        }
        var rooms = new int[SW * SH];
        Array.Fill(rooms, N + 1);
        for (int v = 0; v < N; v++)
        {
            int area = sector(v % W, v / W);
            rooms[area] = Math.Min(rooms[area], cost[v]);
        }
        return flows[(domain, goal)] = new FieldMap(cost, rooms);
    }
    int AStar(Piece p, int goal)
    {
        int start = At(p.x, p.y);
        var open = new PriorityQueue<int, (int, int)>();
        int[] via = new int[N], cost = new int[N];
        Array.Fill(cost, N * 3); cost[start] = 0;
        open.Enqueue(start, (0, start));
        while (open.TryDequeue(out int v, out _))
        {
            if (v == goal)
            {
                while (v != start && via[v] != start) v = via[v];
                return v;
            }
            foreach (var (dx, dy) in Dirs)
            {
                int x = v % W + dx, y = v / W + dy;
                if (!On(x, y)) continue;
                int n = At(x, y);
                if (n != goal && !Walkable(p.spec.domain, n)) continue;
                int g = cost[v] + 1 + (occupied[n] > 0 ? 2 : 0);
                if (cost[n] <= g) continue;
                cost[n] = g; via[n] = v;
                open.Enqueue(n, (g + Math.Max(Math.Abs(x - goal % W), Math.Abs(y - goal / W)), n));
            }
        }
        return start;
    }
    void Route(Piece p)
    {
        if (p.gx < 0 || p.site || p.deployed || p.erasing > 0 || tick % (p.foot ? 5 : 3) != p.id % (p.foot ? 5 : 3)) return;
        int origin = At(p.x, p.y), goal = At(p.gx, p.gy);
        if (origin == goal) { p.gx = -1; return; }
        int best = origin;
        if (!modern && !setup.battle) best = AStar(p, goal);
        else
        {
            var flow = Flow(p.spec.domain, goal);
            int score = flow.tile[origin] + 1, coarse = N + 1;
            for (int i = 0; i < 8; i++)
            {
                var (dx, dy) = Dirs[(i + p.id + tick / 3) % 8];
                int x = p.x + dx, y = p.y + dy;
                if (!On(x, y)) continue;
                int cell = At(x, y);
                if (!Walkable(p.spec.domain, cell)) continue;
                int value = flow.tile[cell] + (p.air ? 0 : occupied[cell] * 2);
                int region = flow.rooms[sector(x, y)];
                if (value < score || best != origin && value == score && region < coarse) { score = value; best = cell; coarse = region; }
            }
        }
        if (best == origin || !Walkable(p.spec.domain, best) || !p.air && occupied[best] > 0) return;
        if (!p.air) { occupied[origin]--; occupied[best]++; }
        p.x = best % W; p.y = best / W; p.submerged = land[best] == "water";
        if (best == goal) p.gx = -1;
        moves++;
    }
    void Vision()
    {
        foreach (var side in setup.factions)
        {
            var grid = fog[side];
            if (sides[side].reveal > 0) { Array.Fill(grid, (byte)2); continue; }
            for (int i = 0; i < N; i++) if (grid[i] == 2) grid[i] = 1;
            foreach (var p in all) if (p.side == side && p.free)
                {
                    int r = Sight(p);
                    for (int y = Math.Max(0, p.y - r); y <= Math.Min(H - 1, p.y + r); y++)
                    {
                        int left = Math.Max(0, p.x - r), w = Math.Min(W - 1, p.x + r) - left + 1;
                        grid.AsSpan(At(left, y), w).Fill(2);
                        sightChecks += w;
                    }
                }
        }
    }
    int Sight(Piece p) => p.sight + (land[At(p.x, p.y)] == "high" ? 3 : 0);
    bool Sensor(Piece p, string side)
    {
        foreach (var a in all)
            if (a.free && a.side == side && a.type is "hound" or "vortex" or "cutter" && a.Dist(p) <= 4) return true;
        return false;
    }
    bool Visible(Piece p, string side) => side == "omniscient" || p.side == side ||
        (p.inside == 0 && fog[side][At(p.x, p.y)] == 2 &&
        (!(p.cloak || p.type == "eel" || p.skin != "") || Sensor(p, side)));
    void Power()
    {
        foreach (var side in setup.factions)
        {
            var s = sides[side]; s.supply = s.demand = 0; s.radar = false;
            foreach (var p in all) if (p.alive && p.side == side)
                {
                    if (p.inside != 0 && Get(p.inside)?.type == "bio") s.supply += 40;
                    if (!p.site) continue;
                    if (p.spec.power > 0 && Get(p.drain) == null) s.supply += p.spec.power;
                    if (p.spec.power < 0) s.demand -= p.spec.power;
                    if (p.type == "radar") s.radar = true;
                }
            if (s.blackout > 0) s.supply = 0;
            s.low = s.supply < s.demand || s.blackout > 0;
            s.radar &= !s.low && s.emp == 0;
        }
    }
    void Harvest(Piece p)
    {
        if (p.oreX < 0) return;
        if (p.cargo < 100)
        {
            if (p.Dist(p.oreX, p.oreY) > 1) { p.gx = p.oreX; p.gy = p.oreY; return; }
            p.gx = -1;
            if (tick % 5 == 0) p.cargo += 20;
            if (p.cargo < 100) return;
        }
        foreach (var r in all) if (r.type == "refinery" && r.alive && r.side == p.side && Get(r.drain) == null)
            {
                if (p.type == "mule") { p.x = r.x; p.y = Math.Min(H - 1, r.y + 1); }
                if (p.Dist(r) > 1) { p.gx = r.x; p.gy = r.y; return; }
                int value = land[At(p.oreX, p.oreY)] == "gem" ? 300 : 150;
                Team(p).funds += value; Team(p).income += value; p.cargo = 0; p.gx = -1; return;
            }
    }
    bool Has(string side, string type) => all.Exists(p => p.free && p.side == side && p.type == type);
    static int Lane(string kind) => chart.types[kind].domain switch
    {
        "site" => kind is "turret" or "coil" or "flak" or "relay" or "vortex" ? 1 : 0,
        "foot" => 2,
        _ => 3
    };
    bool Space(Piece producer, string type, int x, int y)
    {
        var kind = chart.types[type];
        if (kind.domain != "site") return true;
        return type != "hub" && land[At(x, y)] == (type == "dock" ? "water" : "plain")
         && all.Exists(b => b.free && b.side == producer.side && b.site && b.Dist(x, y) <= 4)
         && !all.Exists(b => b.free && b.x == x && b.y == y);
    }
    void Queue(Piece p, string type, int x, int y)
    {
        var spec = chart.types[type]; var team = Team(p); int lane = Lane(type);
        Require(p.site && (spec.sides.Contains(p.side[0]) || team.unlock == type) &&
          (type is not ("sliptag" or "slipguard") || type == team.unlock) &&
          (type == "skiff" && p.side == "choir" ? Has(p.side, "works") : Has(p.side, spec.parent)) &&
          team.queues[lane] == null && team.funds >= spec.price && Space(p, type, x, y));
        team.funds -= spec.price; team.queues[lane] = new Job(type, x, y, p.id);
    }
    void Build(string side)
    {
        var s = sides[side];
        for (int i = 0; i < 4; i++)
        {
            if (s.queues[i] is not Job job) continue;
            var source = Get(job.producer);
            var spec = chart.types[job.type];
            if (source == null || source.side != side) { s.queues[i] = null; continue; }
            int factories = i >= 2 ? all.Count(p => p.free && p.side == side && p.type == (i == 2 ? "barracks" : "works")) : 1;
            job.progress += (s.low ? 1 : 2) * Math.Clamp(factories + 3, 4, 8);
            if (job.progress < 480 || !Space(source, job.type, job.x, job.y)) continue;
            var a = Spawn(job.type, side, job.x, job.y);
#if EXPLOIT
            if(a.special && all.Exists(old=>old.type==a.type && !old.alive))a.reload=0;
#endif
            if (i == 2 && s.trained || i == 3 && s.veteran) a.xp = 2;
            if (job.type == "refinery" && side == "choir")
            {
                for (int j = 0; j < 2; j++)
                {
                    var worker = Spawn("hauler", side, a.x, Math.Max(0, a.y - 1)); worker.form = "drudge";
                    worker.oreX = 31; worker.oreY = 5;
                }
            }
            s.queues[i] = null;
        }
    }
    void Strategy(string side)
    {
        if (tick % 60 != 1) return;
        var s = sides[side]; var home = all.Find(p => p.side == side && p.free && p.type is "rig" or "hub");
        if (home == null) return;
        if (home.type == "rig") Transform(home, "hub");
        int dir = home.x > 18 ? -1 : 1;
        string[] tech = [side == "choir" ? "bio" : "plant", "refinery", "barracks", "works", "lab"];
        foreach (var type in tech) if (!Has(side, type))
            {
                int k = Array.IndexOf(tech, type);
                int x = Math.Clamp(home.x + dir * (1 + k % 3), 0, W - 1), y = Math.Clamp(home.y + (k >= 3 ? -2 : -1), 0, H - 1);
                if (s.queues[0] == null && s.funds >= chart.types[type].price && Space(home, type, x, y)
                 && Has(side, chart.types[type].parent)) Queue(home, type, x, y);
                break;
            }
        string recruit = side switch
        {
            "choir" => Has(side, "works") ? "spinner" : "binder",
            "tide" => Has(side, "lab") ? "prism" : "scout",
            _ => Has(side, "works") ? "bastion" : "guard"
        };
        if (Has(side, chart.types[recruit].parent) && s.queues[Lane(recruit)] == null && s.funds >= chart.types[recruit].price)
            Queue(home, recruit, Math.Clamp(home.x + dir, 0, W - 1), home.y);
        foreach (var p in all) if (p.free && p.side == side && !p.site && p.type != "rig")
            {
                if (p.type is "mule" or "hauler") { p.oreX = p.x < 18 ? 6 : 31; p.oreY = home.y > 15 ? 28 : 5; continue; }
                var enemy = all.Find(e => e.free && e.side != side && e.side != "neutral" && e.type is "rig" or "hub");
                if (enemy == null) continue;
                if (p.type == "binder")
                {
                    var victim = all.Find(e => e.free && !e.site && e.side == enemy.side && e.Dist(p) <= 6);
                    if (victim != null) { Bind(p, victim); continue; }
                }
                p.target = enemy.id;
            }
    }
}
