// Runs only in the referee's isolated measurement process. There are no rubric data here.
public static class StartupHook
{
    public static void Initialize()
    {
        Console.SetIn(new Meter(Console.In));
    }

    sealed class Meter(TextReader input) : TextReader
    {
        long prior = -1;
        int sequence;
        public override string? ReadLine()
        {
            var total = GC.GetTotalAllocatedBytes(true);
            if (prior >= 0)
                Console.Error.WriteLine($"managedDelta={++sequence}:{total - prior}");
            var line = input.ReadLine();
            prior = GC.GetTotalAllocatedBytes(true);
            return line;
        }
    }
}
