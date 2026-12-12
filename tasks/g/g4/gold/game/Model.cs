using System.Text.Json;
using System.Text.Json.Serialization;

record Spec(int week, string sides, string domain, string parent, int armor, int channel, int hp, int price, int power, int reach, int force, int period);
record Chart(Dictionary<string, Spec> types, int[][] matrix);
record Cell(int x, int y, string kind);
readonly record struct Field(string kind, string side, int x, int y, int end, int from = 0, int to = 0);
readonly record struct Shot(int from, int to, int channel, int force, int due, string kind);
record TaskOrder(string op, int id = 0, int target = 0, int x = 0, int y = 0, string type = "", int dx = 0, int dy = 0);
record Job(string type, int x, int y, int producer)
{
    public int progress;
}
sealed class Party
{
    public int funds = 5000, supply, demand, blackout, reveal, income, reinforcements, emp;
    public bool radar, low, trained, veteran;
    public string unlock = "";
    public Job?[] queues = new Job?[4];
}
sealed class Piece
{
    public int id, x, y, hp, inside, tag, shield, owner, drain, charge, reload, xp, revealed, cargo, oreX = -1, oreY,
        target, gx = -1, gy, erasing, confused, heat, healAt, fires, hits;
    public bool deployed, repair, submerged, selected;
    public string side = "", home = "", form = "", skin = "", stance = "auto";
    string design = "";
    public string type
    {
        get => design;
        set
        {
            spec = World.chart.types[value];
            design = value;
            special = World.powers.Contains(value);
            foot = spec.domain == "foot";
            site = spec.domain == "site";
            air = spec.domain == "air";
            interval = foot ? 5 : 3;
        }
    }
    [JsonIgnore] public Spec spec { get; private set; } = null!;
    [JsonIgnore]
    public bool special
    {
        get; private set;
    }
    [JsonIgnore]
    public bool foot
    {
        get; private set;
    }
    [JsonIgnore]
    public bool site
    {
        get; private set;
    }
    [JsonIgnore]
    public bool air
    {
        get; private set;
    }
    [JsonIgnore]
    public int interval
    {
        get; private set;
    }
    [JsonIgnore] public Party team = null!;
    [JsonIgnore] public bool computer;
    public Piece Copy() => (Piece)MemberwiseClone();
    [JsonIgnore] public bool alive => hp > 0;
    [JsonIgnore] public bool free => alive && inside == 0;
    [JsonIgnore] public bool cloak => type == "veil" && gx < 0 && revealed == 0;
    [JsonIgnore] public int rank => xp >= 6 ? 2 : xp >= 2 ? 1 : 0;
    [JsonIgnore] public int sight => type == "radar" ? 10 : 6;
    public int Dist(int a, int b) => Math.Max(Math.Abs(x - a), Math.Abs(y - b));
    public int Dist(Piece b) => Dist(b.x, b.y);
}
sealed class Setup
{
    public int seed = 17217, mission = 1;
    public string ruleset = "v05", mode = "skirmish", map = "rime";
    public string[] factions = ["tide", "ember"], ai = [];
    public Piece[]? entities = null;
    public Cell[] terrain = [];
    public Dictionary<string, int> funds = [];
    public bool battle;
}
partial class World
{
    public const int W = 38, H = 32, N = W * H;
    public static JsonSerializerOptions opts = new() { IncludeFields = true, PropertyNameCaseInsensitive = true };
    public static Chart chart = JsonSerializer.Deserialize<Chart>(File.ReadAllText(
        Path.Combine(AppContext.BaseDirectory, "catalog.json")), opts)!;
    public static readonly string[] powers = ["storm", "ash", "aegis", "gate", "bell", "bloom"];
    public static readonly string[] factions = ["tide", "ember", "choir"];
    public static readonly string[] maps = ["rime", "fork", "wards", "isles", "geode", "mesa", "spiral", "delta"];
    public static bool On(int x, int y) => x >= 0 && x < W && y >= 0 && y < H;
    public static int At(int x, int y) => y * W + x;
    public static void Require(bool ok)
    {
        if (!ok)
            throw new ArgumentException("invalid input");
    }
    public readonly string initial;
    public readonly Setup setup;
    public readonly List<object[]> log = [];
    public int tick, next = 1, mission, cleared, stageStart;
    public string result = "playing", winner = "";
    uint rng;
    int Rand(int bound)
    {
        rng = unchecked(1664525 * rng + 1013904223);
        return (int)((rng >> 8) % (uint)bound);
    }
    public Dictionary<string, Party> sides = [];
    public Dictionary<int, Piece> byId = [];
    public List<Piece> all = [];
    public List<Field> fields = new(256);
    public List<Shot> shots = new(512);
    public string[] land = new string[N];
    public Dictionary<string, byte[]> fog = [];
    public Dictionary<string, string[]> known = [];
    bool season => setup.ruleset == "season";
    // Geometric derived data is deliberately absent from the lockstep digest.
    bool dirtyPower = true, dirtySight = true, dirtyWalls = true;
    bool casualties;
    void Invalidate()
    {
        dirtyPower = dirtySight = dirtyWalls = true;
    }
    void Faction(Piece a, string side)
    {
        a.side = side;
        a.team = sides[side];
        a.computer = Array.IndexOf(setup.ai, side) >= 0;
        Invalidate();
    }
    int[] occupied = new int[N];
    public long moves, fired, impact, updates, contacts, sightChecks;
    bool modern => setup.ruleset is "season" or "v14";
    bool ranked => setup.mode == "tournament" && modern;
    Piece? Get(int id) => byId.GetValueOrDefault(id) is { alive: true } a ? a : null;
    Party Team(Piece p) => p.team;
    public World(Setup cfg)
    {
        initial = JsonSerializer.Serialize(cfg, opts);
        setup = cfg;
        mission = cfg.mission;
        Require(maps.Contains(cfg.map) && cfg.ruleset is "season" or "v05" or "v10" or "v14"
          && cfg.mode is "skirmish" or "tournament" or "campaign" or "puzzle" && mission >= 1 && mission <= 6);
        rng = (uint)cfg.seed;
        foreach (var side in cfg.factions)
        {
            Require(factions.Contains(side));
            sides.Add(side, new Party { funds = cfg.funds.GetValueOrDefault(side, 5000) });
            Require(sides[side].funds >= 0);
            fog[side] = new byte[N];
            known[side] = new string[N];
            Array.Fill(known[side], "unknown");
        }
        Require(sides.Count >= 2 && cfg.ai.All(sides.ContainsKey) && cfg.ai.Distinct().Count() == cfg.ai.Length);
        Require(cfg.funds.Keys.All(sides.ContainsKey));
        Require(cfg.entities == null || cfg.entities.Length <= 4096);
        Require(cfg.terrain.Length <= N * 4);
        sides["neutral"] = new Party { funds = 0 };
        Terrain();
        foreach (var c in cfg.terrain)
        {
            Require(On(c.x, c.y) && c.kind is "ore" or "gem" or "plain" or "high" or "water" or "cliff" or "deck");
            land[At(c.x, c.y)] = c.kind;
        }
        if (cfg.entities != null)
        {
            foreach (var entity in cfg.entities.OrderBy(e => e.id))
            {
                Require(entity.id > 0 && entity.id < 1000000000);
                Require(entity.type.Length != 0 && entity.hp >= 0 && entity.xp >= 0 && entity.cargo is >= 0 and <= 100);
                Require(entity.inside >= 0 && entity.tag >= 0 && entity.shield >= 0 && entity.reload >= 0 && entity.revealed >= 0);
                Require(entity.form != null && entity.skin != null && entity.stance != null && entity.home != null);
                Require(entity.gx == -1 || On(entity.gx, entity.gy));
                Require(entity.oreX == -1 || On(entity.oreX, entity.oreY));
                Add(entity);
            }
            foreach (var e in all)
            {
                Require(e.inside == 0 || (Get(e.inside) is { inside: 0 } shell && shell != e));
                Require(e.owner == 0 || Get(e.owner)?.type == "binder");
                Require(e.drain == 0 || Get(e.drain)?.type == "siphon");
                if (season && e.owner != 0)
                    Require(all.Count(p => p.owner == e.owner) == 1);
                Require(e.charge == 0 || Get(e.charge)?.type == "coil");
                if (e.owner != 0)
                    ValidateLink(e, Get(e.owner)!);
            }
        }
        else if (cfg.battle)
            Battle();
        else if (cfg.mode == "campaign")
        {
            Require(cfg.factions.Contains("tide") && cfg.factions.Contains("ember") && (mission != 6 || cfg.factions.Contains("choir")));
            Mission();
        }
        else if (cfg.mode == "puzzle")
            Puzzle();
        else
            Opening();
        Power();
        Vision();
    }
    Piece Spawn(string type, string side, int x, int y) => Add(new Piece { type = type, side = side, x = x, y = y });
    Piece Add(Piece p)
    {
        Require(On(p.x, p.y) && sides.ContainsKey(p.side) && p.id >= 0 && p.hp >= 0 && p.hp <= 10000000);
        if (p.id == 0)
            p.id = next;
        Faction(p, p.side);
        next = Math.Max(next, p.id + 1);
        if (p.hp == 0)
            p.hp = p.spec.hp;
        if (p.home == "")
            p.home = p.side;
        Require(sides.ContainsKey(p.home));
        if (p.special && p.reload == 0 && p.form != "ready")
            p.reload = 900;
        if (p.type == "bridge")
        {
            land[At(p.x, p.y)] = "deck";
            ResetPaths();
        }
        all.Add(p);
        byId.Add(p.id, p);
        return p;
    }
    void Terrain()
    {
        Array.Fill(land, "plain");
        for (int y = 0; y < H; y++)
            for (int x = 0; x < W; x++)
            {
                int d = Math.Max(Math.Abs(x - 19), Math.Abs(y - 16));
                land[At(x, y)] = setup.map switch
                {
                    "rime" when (y == 2 || y == 29) && x >= 10 && x < 28 => "high",
                    "fork" when x == 18 => season && y is 8 or 23 ? "deck" : "water",
                    "wards" when (x % 7 == 0 && y % 6 is 2 or 3) => "cliff",
                    "isles" when x is >= 14 and <= 23 || y is 15 or 16 => "water",
                    "geode" when d <= 3 => "gem",
                    "mesa" when d <= 6 => d == 6 && x != 19 && y != 16 ? "cliff" : "high",
                    "spiral" when (d == 4 && y != 12 || d == 9 && y != 25) => "cliff",
                    "delta" when x == y || 37 - x == y => "water",
                    _ => "plain"
                };
            }
        foreach (var (x, y) in new[] { (6, 4), (31, 27), (31, 4) })
        {
            land[At(x, y)] = "ore";
            land[At(x, y + 1)] = "gem";
        }
    }
    void Opening()
    {
        if (setup.ai.Length > 0)
        {
            for (int j = 0; j < 9; j++)
            {
                int x = 10 + Rand(18), y = 5 + Rand(22);
                if (land[At(x, y)] == "plain")
                    land[At(x, y)] = j % 3 == 0 ? "ore" : "high";
            }
        }
        // Fixed starting ports on the diagonal map and civic buildings on
        // ridges need dry access. Leave explicit scenario tiles untouched.
        void Lease(string type, int x, int y)
        {
            if (season)
            {
                int anchor = x;
                for (int radius = 0; radius < W; radius++)
                {
                    int offset = (radius + 1) / 2 * (radius % 2 == 0 ? 1 : -1);
                    int at = anchor + offset;
                    if (!On(at, y) || land[At(at, y)] is not ("plain" or "high"))
                        continue;
                    if (all.Exists(p => p.x == at && p.y == y))
                        continue;
                    x = at;
                    break;
                }
            }
            Spawn(type, "neutral", x, y);
        }
        for (int i = 0; i < setup.factions.Length; i++)
        {
            int x = i == 0 ? 3 : 34, y = i == 1 ? 27 : 4;
            if (season)
                for (int v = y; v <= y + 2; v++)
                    if (land[At(x, v)] is "water" or "cliff")
                        land[At(x, v)] = "plain";
            Spawn("rig", setup.factions[i], x, y);
            Spawn(setup.factions[i] == "tide" ? "mule" : "hauler", setup.factions[i], x, y + 1);
            Spawn(setup.factions[i] == "tide" ? "scout" : "guard", setup.factions[i], x, y + 2);
        }
        if (setup.map == "fork")
            foreach (int y in new[] { 8, 23 })
                Spawn("bridge", "neutral", 18, y);
        if (setup.map == "wards")
            for (int i = 0; i < 8; i++)
                Lease("house", 12 + i * 2, 13 + i % 3);
        if (setup.map != "rime")
        {
            Lease("well", 13, 11);
            Lease("beacon", 23, 10);
            Lease("station", 21, 20);
        }
    }
    void Puzzle()
    {
        Require(sides.ContainsKey("tide") && sides.ContainsKey("ember"));
        Spawn("mason", "tide", 12, 9);
        Spawn("socket", "tide", 11, 9);
        Spawn("well", "neutral", 14, 9);
        Spawn("mite", "ember", 15, 9);
    }
    void Mission()
    {
        Spawn("hub", "tide", 4, 8);
        Spawn("lancer", "tide", 7, 8);
        switch (mission)
        {
            case 1:
                Spawn("bastion", "ember", 13, 8).target = 1;
                break;
            case 2:
                Spawn("ash", "ember", 12, 8).hp = 275;
                break;
            case 3:
                Spawn("rig", "tide", 6, 9);
                Spawn("bastion", "ember", 20, 7).target = 3;
                break;
            case 4:
                Spawn("house", "ember", 12, 8);
                Spawn("guard", "ember", 12, 8).inside = 3;
                Spawn("kite", "tide", 10, 9);
                break;
            case 5:
                Spawn("mask", "tide", 10, 8);
                Spawn("plant", "ember", 12, 8);
                break;
            case 6:
                Spawn("hub", "ember", 12, 8).hp = 260;
                Spawn("hub", "choir", 12, 9).hp = 260;
                Spawn("prism", "tide", 7, 10);
                break;
        }
        // A pursuer starts with a copy of its last report. Tracking resumes
        // only after the pursuing crew regains sight of the convoy.
        if (season && mission is 1 or 3)
        {
            var pursuer = all[^1];
            Piece objective = byId[pursuer.target];
            pursuer.gx = objective.x;
            pursuer.gy = objective.y;
        }
    }
    void Objective()
    {
        if (setup.entities != null || setup.battle || result != "playing")
            return;
        if (setup.mode == "campaign")
        {
            if (Get(1) == null || mission == 3 && Get(3) == null || season && mission == 2 && tick - stageStart >= 360)
            {
                result = "defeat";
                return;
            }
            bool win = mission switch
            {
                1 => tick - stageStart >= 450,
                2 => Get(3) == null,
                3 => Get(3)!.x >= 16,
                4 => Get(4) == null,
                5 => sides["ember"].blackout > 0,
                _ => Get(3) == null && Get(4) == null
            };
            if (win)
            {
                cleared |= 1 << (mission - 1);
                winner = "tide";
                result = "victory";
            }
            else if (tick - stageStart >= (mission == 2 ? 360 : 900))
                result = "defeat";
        }
        else if (setup.mode == "puzzle")
        {
            if (Get(3)?.side == "tide")
            {
                result = "victory";
                winner = "tide";
            }
            else if (tick >= 120)
                result = "defeat";
        }
        else if (tick % 30 == 0)
        {
            var living = setup.factions.Where(s => all.Any(p => p.alive && p.side == s && p.type is "rig" or "hub")).ToList();
            if (living.Count == 1)
            {
                result = "victory";
                winner = living[0];
            }
            if (living.Count == 0)
                result = "draw";
        }
    }
    void Battle()
    {
        string[][] squads = [["prism", "lancer", "glider", "roost", "socket"], ["buoy", "atlas", "archer", "kite", "bastion"]];
        for (int i = 0; i < 300; i++)
        {
            int j = i % 150, side = i / 150, x = side == 0 ? j % 10 : 37 - j % 10, y = j / 10 * 2 + 1;
            string type = squads[side][j % 5];
            if (type is "roost" or "buoy")
                land[At(x, y)] = "water";
            var a = Spawn(type, setup.factions[side], x, y);
            a.hp = 50000 + Rand(2000);
            a.reload = Rand(7);
            if (a.spec.domain != "sea")
            {
                a.gx = side == 0 ? 25 : 12;
                a.gy = Rand(H);
            }
        }
    }
}
