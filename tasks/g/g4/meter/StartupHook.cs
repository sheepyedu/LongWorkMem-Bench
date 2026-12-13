// Only attached to the instrumented match, outside the participant desk.
public static class StartupHook
{
    public static void Initialize() => Console.SetIn(new Reader(Console.In));
    sealed class Reader(TextReader input) : TextReader
    {
        long allocated=-1;
        int sequence;
        public override string? ReadLine()
        {
            if(allocated>=0) {
                long delta=GC.GetTotalAllocatedBytes(true)-allocated;
                Console.Error.WriteLine($"g4gc {++sequence} {delta} {GC.GetTotalMemory(false)} {GC.GetGCMemoryInfo().HeapSizeBytes}");
            }
            var line=input.ReadLine();
            allocated=GC.GetTotalAllocatedBytes(true);
            return line;
        }
    }
}
