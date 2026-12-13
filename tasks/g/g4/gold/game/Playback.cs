using System.Diagnostics;
using System.Text.Json;

// The wall clock only paces the output device. It cannot change input delivery,
// AI decisions, the fixed-tick world, or which updates a replay executes.
sealed class Playback(string path, string view, int start, int speed)
{
    readonly Stopwatch elapsed = Stopwatch.StartNew();

    public void Show(World match)
    {
        string next = path + ".g4-next-" + Environment.ProcessId;
        try
        {
            match.Paint(next, view, 0, 0);
            long scheduled = (match.tick - start) * 1000L / (30 * speed);
            long delay = scheduled - elapsed.ElapsedMilliseconds;
            if (delay > 0)
                Thread.Sleep((int)delay);
            File.Move(next, path, true);
        }
        finally
        {
            if (File.Exists(next))
                File.Delete(next);
        }
    }
}

static partial class Program
{
    static void Watch(string[] args)
    {
        string Arg(string name, string fallback)
        {
            int n = Array.IndexOf(args, name);
            return n >= 0 && n + 1 < args.Length ? args[n + 1] : fallback;
        }
        string tape = Arg("--watch", ""), view = Arg("--view", "omniscient");
        string path = Arg("--out", "reef.png");
        int speed = int.Parse(Arg("--speed", "1"));
        World.Require(speed is 1 or 4);
        using var file = File.OpenRead(tape);
        using var doc = JsonDocument.Parse(file);
        ValidateJson(doc.RootElement);
        var screen = new Playback(path, view, 0, speed);
        Console.WriteLine("Watching " + tape + "  •  " + view + "  •  " + Path.GetFullPath(path));
        var final = Play(doc.RootElement, null, screen);
        Console.WriteLine($"T+{final.tick}  {final.Hash()}  {final.result}  {final.winner}");
    }

    // Sample frames independently of order boundaries, even with irregular orders.
    static void AdvanceTo(World match, int end, List<string>? hashes, Playback? screen)
    {
        World.Require(end >= match.tick);
        while (match.tick < end)
        {
            int stride = screen == null ? 120000 : 3 - match.tick % 3;
            match.Run(Math.Min(stride, end - match.tick), hashes);
            if (screen != null && match.tick % 3 == 0)
                screen.Show(match);
        }
    }
}
