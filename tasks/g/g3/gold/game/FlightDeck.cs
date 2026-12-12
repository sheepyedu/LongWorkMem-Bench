using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json.Nodes;

// The display sink only presents the framebuffer and polls keys. Timers, controls,
// rendering and game state are shared by local play, recorded films and the pipe.
interface IDisplay : IDisposable
{
    void Poll(HashSet<char> keys);
    void Present(Canvas surface);
}

sealed class Window : IDisplay
{
    // SDL is an optional Linux window system adapter. No renderer or GPU context.
    const string Lib = "libSDL2-2.0.so.0";
    [DllImport(Lib)] static extern int SDL_Init(uint flags);
    [DllImport(Lib)] static extern IntPtr SDL_CreateWindow(string title, int x, int y, int w, int h, uint flags);
    [DllImport(Lib)] static extern IntPtr SDL_GetWindowSurface(IntPtr win);
    [DllImport(Lib)]
    static extern IntPtr SDL_CreateRGBSurfaceFrom(IntPtr data, int w, int h, int depth, int pitch,
        uint red, uint green, uint blue, uint alpha);
    [DllImport(Lib)] static extern int SDL_UpperBlit(IntPtr src, IntPtr srcRect, IntPtr dst, IntPtr dstRect);
    [DllImport(Lib)] static extern int SDL_UpdateWindowSurface(IntPtr win);
    [DllImport(Lib)] static extern int SDL_PollEvent(IntPtr ev);
    [DllImport(Lib)] static extern IntPtr SDL_GetKeyboardState(out int length);
    [DllImport(Lib)] static extern void SDL_FreeSurface(IntPtr surface);
    [DllImport(Lib)] static extern void SDL_DestroyWindow(IntPtr win);
    [DllImport(Lib)] static extern void SDL_Quit();
    readonly IntPtr win, buffer, ev;
    readonly GCHandle pixels;
    public Window(Canvas surface)
    {
        if (SDL_Init(32) != 0) throw new InvalidOperationException("Video unavailable. Use --tty in a terminal.");
        win = SDL_CreateWindow("ThunderWing", 0x2fff0000, 0x2fff0000, 480, 640, 4);
        if (win == 0) { SDL_Quit(); throw new InvalidOperationException("Cannot open display"); }
        pixels = GCHandle.Alloc(surface.Pixels, GCHandleType.Pinned);
        buffer = SDL_CreateRGBSurfaceFrom(pixels.AddrOfPinnedObject(), 480, 640, 32, 480 * 4, 0xff0000, 0xff00, 0xff, 0);
        ev = Marshal.AllocHGlobal(128);
        if (buffer == 0) { Dispose(); throw new InvalidOperationException("Cannot create surface"); }
    }
    public void Poll(HashSet<char> keys)
    {
        while (SDL_PollEvent(ev) != 0) if (Marshal.ReadInt32(ev) == 0x100) keys.Add('!');
        var key = SDL_GetKeyboardState(out int n);
        void Map(int i, char ch) { if (i < n && Marshal.ReadByte(key, i) != 0) keys.Add(ch); }
        for (int i = 0; i < 26; i++) Map(4 + i, (char)('a' + i));
        for (int i = 0; i < 4; i++) Map(30 + i, (char)('1' + i));
        Map(40, '\r'); Map(41, '\x1b'); Map(43, '\t'); Map(44, ' ');
        Map(79, '>'); Map(80, '<'); Map(81, '-'); Map(82, '+');
    }
    public void Present(Canvas surface)
    {
        var target = SDL_GetWindowSurface(win);
        if (target == 0 || SDL_UpperBlit(buffer, 0, target, 0) != 0 || SDL_UpdateWindowSurface(win) != 0)
            throw new InvalidOperationException("Window surface lost");
    }
    public void Dispose()
    {
        Marshal.FreeHGlobal(ev);
        SDL_FreeSurface(buffer);
        pixels.Free();
        SDL_DestroyWindow(win);
        SDL_Quit();
    }
}

sealed class Terminal : IDisplay
{
    readonly Dictionary<char, int> ticks = [];
    readonly StringBuilder screen = new(400000);
    int frame;
    public Terminal()
    {
        if (Console.IsInputRedirected) throw new InvalidOperationException("Use a real terminal with -it");
        Console.Write("\x1b[?1049h\x1b[?25l");
    }
    public void Poll(HashSet<char> keys)
    {
        frame++;
        while (Console.KeyAvailable)
        {
            var k = Console.ReadKey(true);
            char ch = k.Key switch
            {
                ConsoleKey.UpArrow => '+',
                ConsoleKey.DownArrow => '-',
                ConsoleKey.LeftArrow => '<',
                ConsoleKey.RightArrow => '>',
                _ => char.ToLowerInvariant(k.KeyChar)
            };
            ticks[ch] = frame + (ch is '+' or '-' or '<' or '>' or 'z' or ' ' ? 7 : 0);
        }
        foreach (var (ch, until) in ticks) if (until >= frame) keys.Add(ch);
    }
    public void Present(Canvas surface)
    {
        if (frame % 4 != 1) return;
        int cols = Math.Clamp(Math.Min(Console.WindowWidth - 1, (Console.WindowHeight - 1) * 3 / 2), 1, 480);
        int rows = Math.Max(1, cols * 2 / 3);
        screen.Clear().Append("\x1b[H");
        void Color(int code, int color)
        {
            screen.Append("\x1b[").Append(code).Append(";2;").Append(color >> 16).Append(';')
                .Append((color >> 8) & 255).Append(';').Append(color & 255).Append('m');
        }
        for (int j = 0; j < rows; j++)
        {
            for (int i = 0; i < cols; i++)
            {
                int x = i * 480 / cols;
                Color(38, surface.Pixels[(j * 640 / rows) * 480 + x]);
                Color(48, surface.Pixels[((j * 640 + 320) / rows) * 480 + x]);
                screen.Append('▀');
            }
            screen.Append("\x1b[0m\r\n");
        }
        Console.Write(screen.ToString());
    }
    public void Dispose() => Console.Write("\x1b[0m\x1b[?25h\x1b[?1049l");
}

static partial class Program
{
    static int Play(string[] args)
    {
        var hangar = new Hangar();
        bool ready = true, paused = false;
        using IDisplay display = args.Contains("--tty") ? new Terminal() : new Window(canvas);
        var clock = Stopwatch.StartNew();
        long tick = 0;
        int mask = 0;
        HashSet<char> previous = [], keys = [];
        const string controls = "+-<>zxeqg rfvb";
        while (true)
        {
            long elapsed = clock.ElapsedTicks * 60 / Stopwatch.Frequency;
            if (tick > elapsed) { Thread.Sleep(1); continue; }
            keys.Clear();
            display.Poll(keys);
            bool Press(char c) => keys.Contains(c) && !previous.Contains(c);
            if (keys.Contains('!') || ready && Press('\x1b')) break;
            if (ready)
            {
                foreach (char c in keys) if (Press(c)) hangar.Change(c);
                canvas.HangarView(hangar, (int)tick);
                if (Press('\r')) { game = new(hangar.Deploy()); ready = false; paused = false; }
            }
            else if (Press('\x1b')) ready = true;
            else if (game.w.phase is "won" or "lost")
            {
                canvas.Paint(game.w);
                canvas.Finish(game.w);
                if (Press('\r'))
                {
                    if (game.w.phase == "won" && hangar.Stage < 3)
                    {
                        hangar.Stage++;
                        game = new(hangar.Deploy());
                    }
                    else ready = true;
                }
            }
            else
            {
                if (Press('\t')) paused = !paused;
                if (paused) canvas.Academy(game.w);
                else
                {
                    mask = 0;
                    for (int i = 0; i < controls.Length; i++) if (keys.Contains(controls[i])) mask |= 1 << i;
                    game.Step(mask);
                    canvas.Paint(game.w);
                }
            }
            if (tick >= elapsed || ready || paused) display.Present(canvas);
            (keys, previous) = (previous, keys);
            tick++;
            // A stopped debugger or suspended window must not fast-forward a whole sortie.
            if (elapsed - tick > 15) tick = elapsed;
            if (args.Contains("--display-test") && tick > 20) break;
        }
        return 0;
    }

    static int Film(string[] args)
    {
        string Arg(string opt) => args[Array.IndexOf(args, opt) + 1];
        if (args.Contains("--hangar")) canvas.HangarView(new(), 0);
        else
        {
            var q = JsonNode.Parse(File.ReadAllText(Arg("--film")))!.AsObject();
            game = Start(q, q.Int("stage", 1, 3));
            var inputs = q["inputs"]!.AsArray();
            int ticks = args.Contains("--frames") ? int.Parse(Arg("--frames")) : inputs.Count;
            if (ticks < 0 || ticks > inputs.Count) throw new ArgumentException();
            for (int i = 0; i < ticks; i++)
            {
                var pair = inputs[i]!.AsArray();
                int m = pair[1]!.GetValue<int>();
                if (pair.Count != 2 || pair[0]!.GetValue<int>() != i || m is < 0 or > 16383)
                    throw new ArgumentException();
                game.Step(m);
            }
            if (args.Contains("--academy")) canvas.Academy(game.w);
            else
            {
                canvas.Paint(game.w);
                if (game.w.phase is "won" or "lost") canvas.Finish(game.w);
            }
        }
        canvas.Save(Arg("--out"));
        return 0;
    }
}
