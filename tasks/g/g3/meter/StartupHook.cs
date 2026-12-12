// Runs only in the referee's isolated measurement process. There are no rubric data here.
public static class StartupHook
{
    public static void Initialize()
    {
        Console.SetIn(new Meter(Console.In));
        if (File.Exists("/frames/g3-query") && File.Exists("/frames/g3-reply"))
            new Thread(Sample) { IsBackground = true }.Start();
    }

    // This worker is blocked between requests. It performs no polling during the trial.
    static void Sample()
    {
        try
        {
            using var query = new FileStream("/frames/g3-query", FileMode.Open, FileAccess.Read, FileShare.ReadWrite, 1);
            using var reply = new FileStream("/frames/g3-reply", FileMode.Open, FileAccess.Write, FileShare.ReadWrite, 1);
            Span<byte> packet = stackalloc byte[8];
            while (query.ReadByte() >= 0)
            {
                System.Buffers.Binary.BinaryPrimitives.WriteInt64LittleEndian(packet, GC.GetTotalAllocatedBytes(true));
                reply.Write(packet);
            }
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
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
