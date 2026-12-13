using System.Text.Json;

// A paused, text-operated tactics desk. The CLI uses the same request path as
// stdio, so saves, the rules, the time base and the renderer are interchangeable.
static partial class Program
{
    static void PlayLocal(string[] args)
    {
        string Arg(string option, string fallback)
        {
            int i = Array.IndexOf(args, option);
            return i >= 0 && i + 1 < args.Length ? args[i + 1] : fallback;
        }
        string mode = Arg("--mode", "skirmish"), path = Arg("--out", "reef.png");
        string side = mode is "campaign" or "puzzle" ? "tide" : Arg("--side", "tide");
        string[] crews = [side, .. World.factions.Where(s => s != side)];
        world = new World(new Setup
        {
            ruleset = "season",
            mode = mode,
            factions = crews,
            ai = mode is "campaign" or "puzzle" ? [] : crews[1..],
            seed = int.Parse(Arg("--seed", "17217")),
            map = Arg("--map", "rime"),
            mission = int.Parse(Arg("--mission", "1"))
        });
        Console.WriteLine("REDCHRONO   /   MERIDIAN REEF    •    30 Hz\nYour live image: " + Path.GetFullPath(path));
        Console.WriteLine("Type help for controls. The clock waits for you. Start with list.");
        bool draw = true;
        while (true)
        {
            if (draw)
            {
                world.Paint(path, side, 0, 0);
                var s = world.sides[side];
                Console.WriteLine($"{side}  {world.setup.map}  {world.tick / 30:00}s  {s.funds} CR  {s.supply}/{s.demand} GRID  {world.result}  {world.winner}");
                if (world.result == "victory" && world.setup.mode == "campaign" && world.mission < 6)
                    Console.WriteLine("Lease secured. Use advance 1 for the next chapter.");
                else if (world.result == "playing")
                {
                    if (world.setup.mode == "campaign")
                    {
                        string objective = world.mission switch
                        {
                            1 => "Keep hub 1 alive for 450 ticks.",
                            2 => "Remove ash 3 before tick 360.",
                            3 => "Keep rig 3 alive and cross x=16.",
                            4 => "Use kite 5 to clear house 3.",
                            5 => "Slip mask 3 into plant 4.",
                            _ => "Remove both rival hubs, 3 and 4."
                        };
                        Console.WriteLine($"Chapter {world.mission}  T+{world.tick - world.stageStart}  {objective}");
                    }
                    else if (world.setup.mode == "puzzle")
                        Console.WriteLine("Use a mason to claim well 3 within 120 ticks.");
                }
                draw = false;
            }
            Console.Write("> ");
            string? line = Console.ReadLine();
            if (line == null)
                return;
            string[] p = line.Split(' ', StringSplitOptions.RemoveEmptyEntries);
            if (p.Length == 0)
                p = ["wait", "30"];
            int N(int i) => int.Parse(p[i]);
            try
            {
                switch (p[0])
                {
                    case "exit":
                    case "quit":
                        return;
                    case "help":
                        Console.WriteLine("""
                        Enter / wait TICKS   •   run TICKS   •   list [SIDE]   •   catalog   •   look X Y
                        deploy ID    harvest ID X Y   build ID DESIGN X Y    repair ID [TARGET]
                        move ID X Y    attack ID TARGET   select ID   stop ID   sell ID
                        board ID HOST   unload ID   claim ID TARGET   restore ID X Y
                        clear / defuse / charge / affix / infest / mimic / enter / bind / drain ID TARGET
                        cast ID X Y [DX DY]    riot ID X Y   lift ID TARGET X Y   stance ID air|ground
                        map    info ID    advance 1   save FILE   load FILE   record FILE   replay FILE   quit
                        """);
                        break;
                    case "catalog":
                        foreach (var (name, spec) in World.chart.types.OrderBy(t => t.Key, StringComparer.Ordinal))
                            if (name == world.sides[side].unlock || spec.sides.Contains(side[0]) && name is not ("sliptag" or "slipguard"))
                                Console.WriteLine($"{name,-12} {spec.domain,-7} {spec.price,4} CR   needs {spec.parent}");
                        break;
                    case "list":
                        foreach (var a in world.all)
                            if (world.CanSee(a, side) && (p.Length == 1 || a.side == p[1]))
                                Console.WriteLine($"#{a.id,-4} {a.side,-7} {a.type,-10} {a.x,2},{a.y,2}  HP {a.hp,5}  {a.form}");
                        break;
                    case "look":
                        World.Require(World.On(N(1), N(2)));
                        Console.WriteLine(world.known[side][World.At(N(1), N(2))]);
                        break;
                    case "map":
                        world.Survey(side);
                        break;
                    case "info":
                        world.Inspect(side, N(1));
                        break;
                    case "record":
                        var stream = new
                        {
                            init = JsonSerializer.Deserialize<JsonElement>(world.initial),
                            ticks = world.tick,
                            world.log
                        };
                        File.WriteAllText(p[1], JsonSerializer.Serialize(stream, World.opts));
                        break;
                    case "save":
                        var data = JsonSerializer.SerializeToElement(Respond(JsonSerializer.SerializeToElement(new
                        {
                            cmd = "export_save"
                        })), World.opts);
                        File.WriteAllText(p[1], data.GetProperty("data").GetRawText());
                        break;
                    case "load":
                        var save = JsonSerializer.Deserialize<JsonElement>(File.ReadAllText(p[1]));
                        Respond(JsonSerializer.SerializeToElement(new
                        {
                            cmd = "import_save",
                            data = save
                        }));
                        draw = true;
                        break;
                    case "replay":
                        var tape = JsonSerializer.Deserialize<JsonElement>(File.ReadAllText(p[1]));
                        ValidateJson(tape);
                        world = Play(tape);
                        draw = true;
                        break;
                    case "wait":
                        world.Run(N(1));
                        draw = true;
                        break;
                    case "run":
                        int n = N(1);
                        World.Require(n is >= 0 and <= 120000);
                        AdvanceTo(world, checked(world.tick + n), null, new Playback(path, side, world.tick, 1));
                        draw = true;
                        break;
                    default:
                        var op = p[0];
                        int id = N(1);
                        TaskOrder order = op switch
                        {
                            "move" or "restore" or "harvest" or "riot" => new(op, id, x: N(2), y: N(3)),
                            "build" => new(op, id, type: p[2], x: N(3), y: N(4)),
                            "cast" => new(op, id, x: N(2), y: N(3), dx: p.Length > 4 ? N(4) : 0, dy: p.Length > 4 ? N(5) : 0),
                            "lift" => new(op, id, N(2), N(3), N(4)),
                            "stance" => new(op, id, type: p[2]),
                            _ => new(op, id, p.Length > 2 ? N(2) : 0)
                        };
                        Respond(JsonSerializer.SerializeToElement(new
                        {
                            cmd = "issue_orders",
                            faction = side,
                            orders = new[] { order }
                        }, World.opts));
                        draw = true;
                        break;
                }
                if (!world.sides.ContainsKey(side))
                    side = world.setup.factions[0];
            }
            catch (Exception ex) { Console.WriteLine("Command rejected. " + ex.GetType().Name + ". Try help."); }
        }
    }
}
partial class World
{
    public bool CanSee(Piece p, string side) => Visible(p, side);
}
