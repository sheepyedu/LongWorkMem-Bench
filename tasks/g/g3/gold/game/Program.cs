using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Nodes;

static partial class Program
{
    static readonly JsonSerializerOptions Options = new() { IncludeFields = true };
    static readonly Canvas canvas = new();
    static Game game = new(new());
    static JsonObject header = new();
    static int Int(this JsonObject o, string key, int lo, int hi)
    {
        int v = o[key]!.GetValue<int>();
        return v >= lo && v <= hi ? v : throw new ArgumentException();
    }
    static string Text(this JsonObject o, string key) => o[key]!.GetValue<string>();
    static void Merge(JsonObject into, JsonObject patch)
    {
        foreach (var (key, value) in patch)
        {
            if (value is JsonObject src && into[key] is JsonObject target) Merge(target, src);
            else into[key] = value?.DeepClone();
        }
    }
    static Game Start(JsonObject h, int stage, JsonObject? patch = null)
    {
        var loadout = h["loadout"]!.AsObject();
        var kit = new Kit(loadout.Text("fighter"), loadout.Text("armor"), loadout.Text("sub"), loadout.Text("wingman"));
        var world = new World { rng = (uint)h.Int("seed", 0, int.MaxValue), stage = stage, mode = h.Text("mode"), ruleset = h.Text("ruleset") };
        world.player.loadout = kit;
        if (h["revision"] != null) world.revision = h.Int("revision", 1, 10);
        if (h["squad"] != null)
        {
            world.fleet = Squadron.New(h["squad"]!.Deserialize<string[]>()!);
            if (world.fleet.Lead.fighter != kit.fighter) throw new ArgumentException();
        }
        if (h["port"] != null) world.port = h.Int("port", 0, 50);
        if (world.port > 0 && world.fleet == null) throw new ArgumentException();
        if (h["threat"] != null) world.threat = h.Text("threat");
        world.route = (int)(world.rng % 8);
        if (world.mode is not ("campaign" or "endless") || world.ruleset is not ("classic" or "season")
          || (world.fleet == null && kit.fighter is not ("nova" or "pierce")) || kit.armor is not ("aegis" or "valkyrie")
          || kit.sub is not ("missile" or "emp") || kit.wingman is not ("interceptor" or "prism")) throw new ArgumentException();
        if (patch != null)
        {
            if (patch["boss"] != null) world.boss = new();
            var raw = JsonSerializer.SerializeToNode(world, Options)!.AsObject();
            Merge(raw, patch);
            world = raw.Deserialize<World>(Options)!;
        }
        return new(world);
    }
    static string Hash(object o, bool solo = false) => Convert.ToHexString(SHA256.HashData(JsonSerializer.SerializeToUtf8Bytes(o, solo ? SoloProjection : Options))).ToLowerInvariant();
    static string Proof(string ruleset, World state, JsonObject origin) => Hash(new
    {
        version = 1,
        ruleset,
        state,
        origin = new
        {
            seed = origin.Int("seed", 0, int.MaxValue),
            mode = origin.Text("mode"),
            ruleset = origin.Text("ruleset"),
            kit = origin["loadout"]!.Deserialize<Kit>(),
            squad = origin["squad"]?.Deserialize<string[]>(),
            revision = origin["revision"]?.GetValue<int>(),
            port = origin["port"]?.GetValue<int>(),
            threat = origin["threat"]?.GetValue<string>()
        }
    });
    static void RequireExactState(JsonNode saved, World value, bool legacy)
    {
        // A typed deserialize alone silently replaces missing members with their
        // initializers and drops unknown fields. Compare the complete wire shape.
        var canonical = JsonSerializer.SerializeToNode(value, legacy ? SoloProjection : Options);
        CheckMembers(saved, canonical);

        static void CheckMembers(JsonNode? a, JsonNode? b)
        {
            if (a is JsonObject obj && b is JsonObject other)
            {
                if (obj.Count != other.Count) throw new ArgumentException();
                foreach (var (key, child) in other)
                {
                    if (!obj.TryGetPropertyValue(key, out var actual)) throw new ArgumentException();
                    CheckMembers(actual, child);
                }
                return;
            }
            if (a is JsonArray items && b is JsonArray expected)
            {
                if (items.Count != expected.Count) throw new ArgumentException();
                for (int i = 0; i < items.Count; i++) CheckMembers(items[i], expected[i]);
                return;
            }
            // Numeric values have already passed the typed SHA-256 proof, including
            // exact 64-bit integers. .NET 8 DeepEquals compares some number spellings
            // literally (1E-16 vs 1e-16). A JSON transport may change that spelling.
            if (a?.GetValueKind() == JsonValueKind.Number && b?.GetValueKind() == JsonValueKind.Number) return;
            if (!JsonNode.DeepEquals(a, b)) throw new ArgumentException();
        }
    }
    static object Handle(JsonObject q)
    {
        switch (q.Text("cmd"))
        {
            case "init":
                game = Start(q, 1); header = q; break;
            case "load_stage":
                game = Start(header, q.Int("stage", 1, 3), q["override"]?.AsObject()); break;
            case "get_state": return new { ok = true, state = game.w };
            case "step":
                {
                    int n = q.Int("frames", 1, 36000), m = q.Int("input", 0, 16383);
                    while (n-- > 0) game.Step(m);
                    return new { ok = true, state = game.w };
                }
            case "render_png": canvas.Draw(game.w, q.Text("path")); break;
            case "export_save":
                {
                    var state = game.w;
                    return new { ok = true, data = new { version = 1, state.ruleset, payload = new { state, origin = header }, checksum = Proof(state.ruleset, state, header) } };
                }
            case "import_save":
                {
                    var data = q["data"]!.AsObject();
                    data.Int("version", 1, 1);
                    var payload = data["payload"]!;
                    var state = payload["state"]!.Deserialize<World>(Options)!;
                    var origin = payload["origin"]!.AsObject();
                    _ = Start(origin, state.stage);
                    bool legacy = !payload["state"]!.AsObject().ContainsKey("revision");
                    if (legacy && (origin["squad"] != null || state.fleet != null || origin["revision"] != null))
                        throw new ArgumentException();
                    string expected = legacy ? SoloProof(state, origin) : Proof(state.ruleset, state, origin);
                    if (data.Text("ruleset") != state.ruleset || data.Text("checksum") != expected)
                        throw new ArgumentException();
                    RequireExactState(payload["state"]!, state, legacy);
                    if (legacy) state.route = origin.Int("seed", 0, int.MaxValue) % 8;
                    game = new(state); header = origin; break;
                }
            case "replay":
                {
                    var g = Start(q, q.Int("stage", 1, 3));
                    bool solo = g.w.ruleset == "classic" && g.w.fleet == null &&
                        q["revision"] == null && q["threat"] == null && q["port"] == null;
                    var hashes = new List<string>();
                    foreach (var pair in q["inputs"]!.AsArray())
                    {
                        var keys = pair!.AsArray();
                        int mask = keys[1]!.GetValue<int>();
                        if (keys.Count != 2 || keys[0]!.GetValue<int>() != hashes.Count || mask is < 0 or > 16383) throw new ArgumentException();
                        g.Step(mask); hashes.Add(Hash(g.w, solo)[..16]);
                    }
                    game = g; q.Remove("inputs"); header = q;
                    return new { ok = true, hashes, state = game.w };
                }
            case "stress_bench": return Stress.Run(q.Int("bullets", 1, 5000), q.Int("frames", 1, 36000), q.Int("seed", 0, int.MaxValue));
            default: throw new ArgumentException();
        }
        return new { ok = true };
    }
    public static int Main(string[] args)
    {
        if (args.Contains("--play")) return Play(args);
        if (args.Contains("--hangar") || args.Contains("--film")) return Film(args);
        if (args.Contains("--preview"))
        {
            string Arg(string key) => args[Array.IndexOf(args, key) + 1];
            game = new(new() { stage = int.Parse(Arg("--stage")), rng = 17217, route = 1 });
            int n = int.Parse(Arg("--frames"));
            for (int i = 0; i < n; i++) game.Step(0);
            canvas.Draw(game.w, Arg("--out")); return 0;
        }
        if (!args.Contains("--eval-stdio")) return 2;
        while (Console.ReadLine() is string line)
        {
            try { Console.WriteLine(JsonSerializer.Serialize(Handle(JsonNode.Parse(line)!.AsObject()), Options)); }
            catch (Exception) { Console.WriteLine("{\"ok\":false,\"error\":\"invalid request\"}"); }
        }
        return 0;
    }
}
