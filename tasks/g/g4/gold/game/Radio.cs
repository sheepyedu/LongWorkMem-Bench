using System.Text.Json;
using J = System.Text.Json.JsonElement;

partial class World
{
    // Do not leak orders, targets, or passenger links through a visible enemy.
    // Fog and map painting use the same visibility predicate.
    Piece[] Contacts(string side, bool omni)
    {
        var list = all.Where(p => p.alive && Visible(p, side)).ToArray();
        if (omni)
            return list;
        var ids = list.Select(a => a.id).ToHashSet();
        for (int i = 0; i < list.Length; i++)
        {
            var a = list[i] = list[i].Copy();
            if (a.side != side)
            {
                a.gx = a.oreX = -1;
                a.gy = a.oreY = a.target = a.cargo = 0;
                a.skin = "";
                a.home = a.side;
                a.selected = false;
                a.repair = false;
            }
            if (!ids.Contains(a.target))
                a.target = 0;
            if (!ids.Contains(a.inside))
                a.inside = 0;
            if (!ids.Contains(a.owner))
                a.owner = 0;
            if (!ids.Contains(a.drain))
                a.drain = 0;
            if (!ids.Contains(a.charge))
                a.charge = 0;
        }
        return list;
    }
}

static partial class Program
{
    static void ValidateJson(J e)
    {
        if (e.ValueKind == JsonValueKind.Object)
        {
            var keys = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (var pair in e.EnumerateObject())
            {
                World.Require(keys.Add(pair.Name));
                ValidateJson(pair.Value);
            }
        }
        else if (e.ValueKind == JsonValueKind.Array)
            foreach (var child in e.EnumerateArray())
                ValidateJson(child);
    }

    // A serialized historical order includes zero-valued unused fields,
    // whereas a hand-authored one can omit them. Never infer a missing tile.
    static TaskOrder ParseOrder(J json)
    {
        var row = Read<TaskOrder>(json);
        World.Require(row.id > 0 && row.target >= 0 && row.type != null);
        bool target = row.op is "board" or "claim" or "attack" or "clear" or "defuse" or "charge"
            or "affix" or "infest" or "mimic" or "enter" or "bind" or "lift" or "drain";
        bool tile = row.op is "build" or "move" or "harvest" or "restore" or "cast" or "lift" or "riot";
        bool design = row.op is "build" or "stance";
        World.Require(row.op == "repair" || (row.target > 0) == target);
        if (tile)
            World.Require(json.TryGetProperty("x", out _) && json.TryGetProperty("y", out _));
        else
            World.Require(row.x == 0 && row.y == 0);
        if (row.op != "cast")
            World.Require(row.dx == 0 && row.dy == 0);
        else
            World.Require(json.TryGetProperty("dx", out _) == json.TryGetProperty("dy", out _));
        World.Require(design == !string.IsNullOrEmpty(row.type));
        foreach (var pair in json.EnumerateObject())
            World.Require(pair.Name is "op" or "type" or "id" or "target" or "x" or "y" or "dx" or "dy");
        return row;
    }
}
