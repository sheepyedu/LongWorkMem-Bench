using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using J = System.Text.Json.JsonElement;
partial class World
{
    public string Hash()
    {
        ulong h = 14695981039346656037UL;
        void Int(int i)
        {
            h = unchecked((h ^ (uint)i) * 1099511628211UL);
        }
        void Str(string s)
        {
            Int(s.Length);
            foreach (char c in s)
                Int(c);
        }
        Int(tick);
        Int(next);
        Int((int)rng);
        Int(cleared);
        Str(result);
        Str(winner);
        Str(setup.mode);
        Str(setup.map);
        Str(setup.ruleset);
        Int(mission);
        Int(stageStart);
        foreach (var name in setup.factions)
        {
            var p = sides[name];
            Str(name);
            Int(p.funds);
            Int(p.supply);
            Int(p.demand);
            Int(p.reveal);
            Int(p.blackout);
            Int(p.income);
            Int(p.emp);
            Str(p.unlock);
            Int(p.trained ? 1 : 0);
            Int(p.veteran ? 1 : 0);
            Int(p.reinforcements);
            foreach (var j in p.queues)
            {
                if (j == null)
                {
                    Int(-1);
                    continue;
                }
                Str(j.type);
                Int(j.progress);
                Int(j.producer);
                Int(j.x);
                Int(j.y);
            }
            foreach (var b in fog[name])
                Int(b);
        }
        foreach (var cell in land)
            Str(cell);
        foreach (var a in all)
            if (a.alive)
            {
                Int(a.id);
                Str(a.type);
                Str(a.side);
                Str(a.home);
                Int(a.hp);
                Int(a.x);
                Int(a.y);
                Int(a.inside);
                Int(a.target);
                Int(a.owner);
                Int(a.tag);
                Int(a.shield);
                Int(a.charge);
                Int(a.drain);
                Int(a.xp);
                Int(a.gx);
                Int(a.gy);
                Int(a.oreX);
                Int(a.oreY);
                Int(a.cargo);
                Int(a.revealed);
                Int(a.erasing);
                Int(a.confused);
                Int(a.heat);
                Int(a.reload);
                Int(a.healAt);
                Int(a.fires);
                Int(a.hits);
                Str(a.stance);
                Str(a.form);
                Str(a.skin);
                Int(a.repair ? 1 : 0);
                Int(a.deployed ? 1 : 0);
                Int(a.submerged ? 1 : 0);
                Int(a.selected ? 1 : 0);
            }
        foreach (var a in fields)
        {
            Str(a.kind);
            Str(a.side);
            Int(a.x);
            Int(a.y);
            Int(a.end);
            Int(a.from);
            Int(a.to);
        }
        foreach (var s in shots)
        {
            Int(s.from);
            Int(s.to);
            Int(s.due);
            Int(s.force);
            Int(s.channel);
            Str(s.kind);
        }
        if (season)
        {
            Int(setup.battle ? 1 : 0);
            Int(setup.entities == null ? 0 : 1);
            foreach (var side in setup.ai)
                Str(side);
            foreach (var side in setup.factions)
                foreach (var cell in known[side])
                    Str(cell);
        }
        return h.ToString("x16");
    }
    public object State(string observer)
    {
        bool omni = observer == "omniscient";
        Require(omni || fog.ContainsKey(observer));
        return new
        {
            tick,
            setup.map,
            setup.mode,
            setup.ruleset,
            mission,
            cleared,
            result,
            winner,
            hash = omni ? Hash() : null,
            entities = Contacts(observer, omni),
            sides = omni ? sides : new Dictionary<string, Party> { { observer, sides[observer] } },
            terrain = omni ? land : known[observer],
            vision = omni ? null : string.Concat(fog[observer].Select(n => (char)('0' + n))),
            fields = fields.Where(f => omni || fog[observer][At(f.x, f.y)] == 2).Select(f => omni ? f : f with { from = 0, to = 0 }).ToArray(),
            shots = omni ? shots : null,
            stats = omni ? Stats() : null
        };
    }
    public object Stats() => new { updates, moves, fired, impact, contacts, sightChecks };
}
static partial class Program
{
    static World world = new(new Setup());
    static T Read<T>(J j) => j.Deserialize<T>(World.opts)!;
    static string Get(J j, string key, string value = "") => j.TryGetProperty(key, out var e) ? e.GetString()! : value;
    static int Num(J j, string key, int value = 0) => j.TryGetProperty(key, out var e) ? e.GetInt32() : value;
    static string Sign(string payload) => Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(payload)));
    static World Play(J j, List<string>? hashes = null, Playback? screen = null)
    {
        var w = new World(Read<Setup>(j.GetProperty("init")));
        int end = j.GetProperty("ticks").GetInt32();
        World.Require(end >= 0 && end <= int.MaxValue - 4096);
        screen?.Show(w);
        foreach (var row in j.GetProperty("log").EnumerateArray())
        {
            World.Require(row.GetArrayLength() == 3);
            int at = row[0].GetInt32();
            World.Require(at >= w.tick && at <= end);
            AdvanceTo(w, at, hashes, screen);
            w.Issue(row[1].GetString()!, [ParseOrder(row[2])]);
        }
        AdvanceTo(w, end, hashes, screen);
        screen?.Show(w);
        return w;
    }
    static object Respond(J request)
    {
        switch (Get(request, "cmd"))
        {
            case "damage_table":
                return new
                {
                    ok = true,
                    matrix = World.chart.matrix
                };
            case "init":
                world = new World(Read<Setup>(request));
                break;
            case "load_scenario":
                world = new World(Read<Setup>(request.GetProperty("state")));
                break;
            case "issue_orders":
                string side = Get(request, "faction");
                var orders = request.GetProperty("orders").EnumerateArray().Select(ParseOrder).ToArray();
                World.Require(orders.Length > 0 && orders.Length <= 1024);
                int count = world.log.Count;
                long sightBefore = world.sightChecks;
                try
                {
                    world.Issue(side, orders);
                }
                catch
                {
                    if (world.log.Count != count)
                    {
                        var prior = JsonSerializer.SerializeToElement(new
                        {
                            init = JsonSerializer.Deserialize<J>(world.initial),
                            ticks = world.tick,
                            log = world.log.Take(count)
                        }, World.opts);
                        world = Play(prior);
                        world.sightChecks = sightBefore;
                    }
                    throw;
                }
                break;
            case "step":
                List<string>? trace = request.TryGetProperty("trace", out var flag) && flag.GetBoolean() ? new() : null;
                world.Run(request.GetProperty("ticks").GetInt32(), trace);
                return new
                {
                    ok = true,
                    hash = world.Hash(),
                    hashes = trace
                };
            case "get_state":
                return new
                {
                    ok = true,
                    state = world.State(Get(request, "observer", "omniscient"))
                };
            case "export_save":
                string blob = JsonSerializer.Serialize(new
                {
                    init = JsonSerializer.Deserialize<J>(world.initial),
                    ticks = world.tick,
                    world.log,
                    hash = world.Hash()
                }, World.opts);
                return new
                {
                    ok = true,
                    data = new
                    {
                        world.setup.ruleset,
                        blob,
                        checksum = Sign(blob)
                    }
                };
            case "import_save":
                var data = request.GetProperty("data");
                string raw = Get(data, "blob");
                World.Require(string.Equals(Get(data, "checksum"), Sign(raw), StringComparison.OrdinalIgnoreCase));
                var j = JsonSerializer.Deserialize<J>(raw);
                ValidateJson(j);
                var restored = Play(j);
                World.Require(restored.Hash() == Get(j, "hash") && restored.setup.ruleset == Get(data, "ruleset"));
                world = restored;
                break;
            case "replay":
                var hashes = new List<string>();
                world = Play(request, hashes);
                return new
                {
                    ok = true,
                    hashes,
                    hash = world.Hash(),
                    state = world.State("omniscient")
                };
            case "render_png":
                int[] cam = request.TryGetProperty("camera", out var c) ? Read<int[]>(c) : [0, 0];
                World.Require(cam.Length == 2 && World.On(cam[0], cam[1]));
                world.Paint(Get(request, "path"), Get(request, "faction", "tide"), cam[0], cam[1]);
                break;
            case "stress_battle":
                int n = request.GetProperty("ticks").GetInt32();
                World.Require(n is >= 0 and <= 120000 && Num(request, "unitsPerSide") == 150);
                long mark = GC.GetTotalAllocatedBytes(true);
                var batch = new World(new Setup { seed = Num(request, "seed", 17217), ruleset = "season", mode = "tournament", battle = true });
                batch.Run(n);
                world = batch;
                return new
                {
                    ok = true,
                    hash = world.Hash(),
                    tick = world.tick,
                    stats = world.Stats(),
                    allocatedBytes = GC.GetTotalAllocatedBytes(true) - mark
                };
            default:
                throw new ArgumentException("command");
        }
        return new
        {
            ok = true
        };
    }
    static void Main(string[] args)
    {
        if (args.Contains("--watch"))
        {
            Watch(args);
            return;
        }
        if (args.Contains("--play"))
        {
            PlayLocal(args);
            return;
        }
        if (args.Contains("--preview"))
        {
            string Param(string name, string fallback) => Array.IndexOf(args, name) is int i && i >= 0 ? args[i + 1] : fallback;
            world = new World(new Setup { map = Param("--map", "rime"), ruleset = "season", ai = ["tide", "ember"] });
            world.Run(int.Parse(Param("--ticks", "120")));
            world.Paint(Param("--out", "preview.png"), "tide", 0, 0);
            return;
        }
        while (Console.ReadLine() is string line)
        {
            try
            {
                World.Require(line.Length <= 16 * 1024 * 1024);
                var cmd = JsonSerializer.Deserialize<J>(line);
                ValidateJson(cmd);
                Console.WriteLine(JsonSerializer.Serialize(Respond(cmd), World.opts));
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine(ex.GetType().Name);
                Console.WriteLine("{\"ok\":false,\"error\":\"invalid\"}");
            }
        }
    }
}
