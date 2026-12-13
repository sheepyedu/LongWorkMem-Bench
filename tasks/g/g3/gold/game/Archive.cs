using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.Json.Serialization.Metadata;

static partial class Program
{
    // Pre-convoy solo records used a shorter state layout. Keep the same physics
    // and omit the later fields only when generating that edition's digest.
    static readonly JsonSerializerOptions SoloProjection = Projection();
    static JsonSerializerOptions Projection()
    {
        var resolver = new DefaultJsonTypeInfoResolver();
        resolver.Modifiers.Add(t =>
        {
            for (int i = t.Properties.Count - 1; i >= 0; i--)
            {
                string name = t.Properties[i].Name;
                if (t.Type == typeof(World) && name is "revision" or "port" or "route" or "threat" or "fleet"
                    || t.Type == typeof(Unit) && name is not
                        ("id" or "kind" or "x" or "y" or "vx" or "vy" or "radius" or "damage" or "hp" or "grazed" or "hits"))
                    t.Properties.RemoveAt(i);
            }
        });
        return new() { IncludeFields = true, TypeInfoResolver = resolver };
    }
    static string SoloProof(World state, JsonObject origin) =>
        Hash(new
        {
            version = 1,
            state.ruleset,
            state,
            origin = new
            {
                seed = origin.Int("seed", 0, int.MaxValue),
                mode = origin.Text("mode"),
                ruleset = origin.Text("ruleset"),
                kit = origin["loadout"]!.Deserialize<Kit>()
            }
        }, true);
}

sealed partial class Game
{
    void Validate()
    {
        if (w.stage is < 1 or > 3 || w.revision is < 1 or > 10 || w.wave < 1 || w.frame < 0
            || w.mode is not ("campaign" or "endless") || w.ruleset is not ("classic" or "season")
            || w.phase is not ("playing" or "boss_intro" or "boss_fight" or "won" or "lost")
            || p.x is < 0 or > 479 || p.y is < 80 or > 580 || p.maxHp <= 0 || gear == null
            || gear.armor is not ("aegis" or "valkyrie") || gear.sub is not ("missile" or "emp")
            || gear.wingman is not ("interceptor" or "prism")
            || w.fleet == null && gear.fighter is not ("nova" or "pierce")
            || w.wingmen.Length != 2 || w.wingmen.Any(x => x == null)
            || w.lasers.Any(x => x == null || x.state is not ("warning" or "active"))
            || w.boss is { } b && (b.coreMaxHp <= 0 || b.phaseIndex is < 1 or > 3 || b.parts.Any(x => x == null)))
            throw new ArgumentException();
        foreach (var list in new[] { w.playerBullets, w.enemyBullets, w.drops, w.enemies })
            foreach (Unit u in list)
                if (u == null || u.kind == null || u.id == null || u.routeRow is < -1 or >= 768 ||
                    u.routeRow >= 0 && (w.port == 0 || u.age < 0 || u.age >= int.MaxValue - 36000))
                    throw new ArgumentException();
    }
}
