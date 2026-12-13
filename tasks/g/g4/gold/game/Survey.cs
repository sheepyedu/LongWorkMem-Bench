// Text companion to the framebuffer. There is no privileged observer switch here.
partial class World
{
    public void Survey(string viewer)
    {
        char[] cells = new char[N];
        for (int i = 0; i < cells.Length; i++)
        {
            cells[i] = known[viewer][i] switch
            {
                "unknown" => ' ',
                "gem" => '*',
                "ore" => 'o',
                "high" => '^',
                "water" => '~',
                "cliff" => '#',
                "deck" => '=',
                _ => fog[viewer][i] == 1 ? ',' : '.'
            };
        }
        foreach (var a in all)
        {
            if (!a.free || !Visible(a, viewer))
                continue;
            int tile = At(a.x, a.y);
            char flag = a.side[0];
            cells[tile] = a.site ? char.ToUpperInvariant(flag) : flag;
        }
        Console.WriteLine("    00000000001111111111222222222233333333");
        Console.WriteLine("    01234567890123456789012345678901234567");
        for (int y = 0; y < H; y++)
            Console.WriteLine($"{y:00}  " + new string(cells, y * W, W));
        Console.WriteLine("T E C N = sites   t e c = crew   * gem   o ore   = deck   # cliff   ~ water   , last seen");
        foreach (var job in sides[viewer].queues)
            if (job != null)
                Console.WriteLine($"  {job.type,-12} ({job.x},{job.y}) {Math.Min(job.progress * 100 / 480, 100)}%");
    }

    public void Inspect(string viewer, int id)
    {
        var a = Get(id);
        if (a == null || !Visible(a, viewer))
        {
            Console.WriteLine("No contact.");
            return;
        }
        Console.WriteLine($"#{id}  {a.side}  {a.type}  HP {a.hp}/{a.spec.hp}  grid ({a.x},{a.y})  {a.form}");
        if (a.side != viewer)
            return;
        Console.WriteLine($"Base reach {a.spec.reach}  reload {a.reload}  XP {a.xp}  cargo {a.cargo}  shield {a.shield}  stance {a.stance}");
        if (a.gx >= 0)
            Console.WriteLine($"Destination ({a.gx},{a.gy})");
        foreach (var member in all)
            if (member.alive && member.side == viewer && member.inside == id)
                Console.WriteLine($"On board   #{member.id} {member.type}");
    }
}
