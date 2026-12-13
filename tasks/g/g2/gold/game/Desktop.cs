using System.Collections.Concurrent;
using System.Runtime.InteropServices;
using System.Text.Json;

namespace RuleShiftKit;

public readonly record struct Box(int X, int Y, int W, int H)
{
    public bool Contains(int x, int y) => x >= X && x < X + W && y >= Y && y < Y + H;
    public int[] Parts() => [X, Y, W, H];
}

public sealed record Part(string Id, int[] Box, string? Text = null, int[]? Ink = null);
public readonly record struct Input(string Type, string Key = "", bool Repeat = false, bool Ctrl = false,
                                    int X = 0, int Y = 0, string Text = "");

// SDL owns the window, keyboard, audio and CPU framebuffer. Game logic belongs to the caller.
public sealed class Desktop : IDisposable
{
    public static readonly JsonSerializerOptions Json = new() { PropertyNamingPolicy = JsonNamingPolicy.CamelCase };
    private const string SDL = "libSDL2-2.0.so.0", TTF = "libSDL2_ttf-2.0.so.0";
    private readonly IntPtr window, renderer;
    private readonly Dictionary<int, IntPtr> fonts = new();
    private readonly Dictionary<(string, int, uint), Glyph> glyphs = new();
    private readonly ConcurrentQueue<string> requests = new();
    private readonly List<Part> parts = new();
    private readonly bool automation;
    private volatile bool eof;
    private bool quit;
    private uint audio;
    public int Width { get; private set; }
    public int Height { get; private set; }
    public int MouseX { get; private set; } = -1;
    public int MouseY { get; private set; } = -1;

    public Desktop(string[] args, string title = "RuleShift")
    {
        Width = Dimension(args, "--width", 1280);
        Height = Dimension(args, "--height", 800);
        automation = args.Contains("--automation");
        if (SDL_Init(0x20) < 0 || TTF_Init() < 0) throw Error("Initialize SDL");
        SDL_SetHint("SDL_RENDER_SCALE_QUALITY", "linear");
        window = SDL_CreateWindow(title, 0, 0, Width, Height, 0x10 | 0x20);
        if (window == IntPtr.Zero) throw Error("Create window");
        SDL_SetWindowMinimumSize(window, 820, 640);
        renderer = SDL_CreateRenderer(window, -1, 1);
        if (renderer == IntPtr.Zero) throw Error("Create software renderer");
        SDL_StartTextInput();
    }

    public void Run(Action<Desktop> draw, Action<Input> input, Func<string, JsonElement, object?> inspect,
                    Func<bool>? update = null, Func<Action>? checkpoint = null)
    {
        if (automation) _ = Task.Run(() =>
        {
            while (Console.ReadLine() is { } line) requests.Enqueue(line);
            eof = true;
        });
        Paint(draw);
        long refresh = Environment.TickCount64;
        while (!quit)
        {
            bool changed = false;
            while (SDL_PollEvent(out var e) == 1)
            {
                changed = true;
                switch (e.Type)
                {
                    case 0x100:
                        quit = true;
                        break;
                    case 0x300:
                        var name = (Marshal.PtrToStringUTF8(SDL_GetKeyName(e.Key)) ?? "").ToLowerInvariant();
                        input(new("key", name, e.Repeat != 0, (e.Modifiers & 0xC0) != 0));
                        break;
                    case 0x303:
                        input(new("text", Text: e.Text()));
                        break;
                    case 0x400:
                    case 0x401:
                        MouseX = e.X;
                        MouseY = e.Y;
                        input(new(e.Type == 0x401 ? "click" : "move", X: e.X, Y: e.Y));
                        break;
                }
            }
            // Idle refresh is only for the elapsed-time display. Deliver input
            // collected while presenting before answering a state query.
            if (update?.Invoke() == true) changed = true;
            if (changed || Environment.TickCount64 - refresh >= 500)
            {
                Paint(draw);
                refresh = Environment.TickCount64;
                if (SDL_PollEvent(IntPtr.Zero) == 1) continue;
            }
            if (requests.TryDequeue(out var line))
                Answer(line, inspect, draw, checkpoint);
            if (automation && eof && requests.IsEmpty) break;
            if (requests.IsEmpty) SDL_Delay(2);
        }
    }

    private void Answer(string line, Func<string, JsonElement, object?> inspect, Action<Desktop> draw,
                        Func<Action>? checkpoint)
    {
        Action? rollback = null;
        int id = 0;
        try
        {
            using var packet = JsonDocument.Parse(line);
            var root = packet.RootElement;
            id = root.GetProperty("id").GetInt32();
            string op = root.GetProperty("op").GetString() ?? "";
            root.TryGetProperty("value", out var value);
            object? result;
            if (op == "layout")
            {
                result = new { width = Width, height = Height, elements = parts };
            }
            else if (op == "batch")
            {
                rollback = checkpoint?.Invoke();
                var results = new List<object?>();
                foreach (var call in value.EnumerateArray())
                {
                    call.TryGetProperty("value", out var arg);
                    var reply = inspect(call.GetProperty("op").GetString() ?? "", arg);
                    if (call.TryGetProperty("collect", out var keep) && keep.ValueKind == JsonValueKind.True)
                        results.Add(reply);
                }
                result = results;
                Paint(draw);
            }
            else
            {
                result = inspect(op, value);
                if (op is not ("getState" or "exportState")) Paint(draw);
            }
            Console.WriteLine(JsonSerializer.Serialize(new { id, ok = true, data = result }, Json));
        }
        catch (Exception error)
        {
            if (rollback != null) { rollback(); Paint(draw); }
            Console.WriteLine(JsonSerializer.Serialize(new { id, ok = false, error = error.Message }, Json));
        }
    }

    private void Paint(Action<Desktop> draw)
    {
        SDL_GetRendererOutputSize(renderer, out int w, out int h);
        Width = w;
        Height = h;
        parts.Clear();
        draw(this);
        SDL_RenderPresent(renderer);
    }

    public IReadOnlyList<Part> Parts => parts;
    public void Mark(string id, Box box, string? text = null, Box? ink = null) =>
        parts.Add(new(id, box.Parts(), text, ink?.Parts()));

    public void Clear(uint rgb)
    {
        Color(rgb);
        SDL_RenderClear(renderer);
    }

    public void Fill(Box box, uint rgb)
    {
        Color(rgb);
        var rect = new Rect(box);
        SDL_RenderFillRect(renderer, ref rect);
    }

    public void Stroke(Box box, uint rgb)
    {
        Color(rgb);
        var rect = new Rect(box);
        SDL_RenderDrawRect(renderer, ref rect);
    }

    public void Line(int x1, int y1, int x2, int y2, uint rgb)
    {
        Color(rgb);
        SDL_RenderDrawLine(renderer, x1, y1, x2, y2);
    }

    public void Circle(int x, int y, int radius, uint rgb)
    {
        Color(rgb);
        for (int dy = -radius; dy <= radius; dy++)
        {
            int dx = (int)Math.Sqrt(radius * radius - dy * dy);
            SDL_RenderDrawLine(renderer, x - dx, y + dy, x + dx, y + dy);
        }
    }

    // Returns the actual ink rectangle, excluding transparent pixels in the glyph texture.
    public Box Text(string text, Box target, int size, uint rgb, bool center = false, bool fit = true, bool bold = true, bool narrow = false)
    {
        if (string.IsNullOrEmpty(text)) return new(target.X, target.Y, 0, 0);
        var glyph = GetGlyph(text, bold ? -size : size, rgb);
        double scale = fit ? Math.Min(1, Math.Min((double)target.W / glyph.W, (double)target.H / glyph.H)) : 1;
        double vertical = narrow ? Math.Min(Math.Min(1, scale * 1.48), (double)target.H / glyph.H) : scale;
        int width = Math.Max(1, (int)Math.Floor(glyph.W * scale));
        int height = Math.Max(1, (int)Math.Floor(glyph.H * vertical));
        int x = target.X + (center ? (target.W - width) / 2 : 0);
        int y = target.Y + (target.H - height) / 2;
        var rect = new Rect(new(x, y, width, height));
        SDL_RenderCopy(renderer, glyph.Texture, IntPtr.Zero, ref rect);
        return new(x + (int)Math.Floor(glyph.Ink.X * scale), y + (int)Math.Floor(glyph.Ink.Y * vertical),
                   (int)Math.Ceiling(glyph.Ink.W * scale), (int)Math.Ceiling(glyph.Ink.H * vertical));
    }

    private Glyph GetGlyph(string text, int size, uint rgb)
    {
        var key = (text, size, rgb);
        if (glyphs.TryGetValue(key, out var glyph)) return glyph;
        if (glyphs.Count >= 512)
        {
            foreach (var old in glyphs.Values) SDL_DestroyTexture(old.Texture);
            glyphs.Clear();
        }
        if (!fonts.TryGetValue(size, out var font))
        {
            string name = size < 0 ? "DejaVuSans-Bold.ttf" : "DejaVuSans.ttf";
            font = TTF_OpenFont("/usr/share/fonts/truetype/dejavu/" + name, Math.Abs(size));
            if (font == IntPtr.Zero) throw Error("Open font");
            fonts.Add(size, font);
        }
        var surface = TTF_RenderUTF8_Blended(font, text, new((byte)(rgb >> 16), (byte)(rgb >> 8), (byte)rgb, 255));
        if (surface == IntPtr.Zero) throw Error("Render text");
        try
        {
            var pixels = Marshal.PtrToStructure<Surface>(surface);
            byte[] argb = new byte[pixels.Pitch * pixels.H];
            Marshal.Copy(pixels.Pixels, argb, 0, argb.Length);
            int left = pixels.W, top = pixels.H, right = -1, bottom = -1;
            for (int row = 0; row < pixels.H; row++)
                for (int col = 0; col < pixels.W; col++)
                    if (argb[row * pixels.Pitch + col * 4 + 3] > 16)
                    {
                        left = Math.Min(left, col);
                        right = Math.Max(right, col);
                        top = Math.Min(top, row);
                        bottom = Math.Max(bottom, row);
                    }
            var ink = right < 0 ? new Box(0, 0, 0, 0) : new Box(left, top, right - left + 1, bottom - top + 1);
            var texture = SDL_CreateTextureFromSurface(renderer, surface);
            if (texture == IntPtr.Zero) throw Error("Create glyph texture");
            glyph = new(texture, pixels.W, pixels.H, ink);
            glyphs.Add(key, glyph);
            return glyph;
        }
        finally { SDL_FreeSurface(surface); }
    }

    public void Tone(int frequency)
    {
        if (audio == 0)
        {
            if (SDL_InitSubSystem(0x10) < 0) return;
            var choice = new AudioSpec { Frequency = 22050, Format = 0x8010, Channels = 1, Samples = 512 };
            audio = SDL_OpenAudioDevice(IntPtr.Zero, 0, ref choice, IntPtr.Zero, 0);
            if (audio == 0) return;
            SDL_PauseAudioDevice(audio, 0);
        }
        short[] wave = new short[1320];
        for (int i = 0; i < wave.Length; i++)
            wave[i] = (short)(3200 * (1 - (double)i / wave.Length) * Math.Sin(i * 2 * Math.PI * frequency / 22050));
        SDL_ClearQueuedAudio(audio);
        SDL_QueueAudio(audio, wave, (uint)(wave.Length * 2));
    }

    public static string Clipboard()
    {
        var value = SDL_GetClipboardText();
        try { return Marshal.PtrToStringUTF8(value) ?? ""; }
        finally { SDL_free(value); }
    }

    public static void Clipboard(string value) => SDL_SetClipboardText(value);

    private void Color(uint rgb) => SDL_SetRenderDrawColor(renderer, (byte)(rgb >> 16), (byte)(rgb >> 8), (byte)rgb, 255);
    private static Exception Error(string action) => new InvalidOperationException(action + ": " + Marshal.PtrToStringUTF8(SDL_GetError()));
    private static int Dimension(string[] args, string key, int fallback) =>
        Array.IndexOf(args, key) is int i && i >= 0 && i + 1 < args.Length && int.TryParse(args[i + 1], out int size)
        ? Math.Clamp(size, 160, 2048) : fallback;

    public void Dispose()
    {
        if (audio != 0) SDL_CloseAudioDevice(audio);
        foreach (var glyph in glyphs.Values) SDL_DestroyTexture(glyph.Texture);
        foreach (var font in fonts.Values) TTF_CloseFont(font);
        SDL_DestroyRenderer(renderer);
        SDL_DestroyWindow(window);
        TTF_Quit();
        SDL_Quit();
    }

    private sealed record Glyph(IntPtr Texture, int W, int H, Box Ink);
    [StructLayout(LayoutKind.Sequential)] private readonly record struct Rect(int X, int Y, int W, int H)
    { public Rect(Box box) : this(box.X, box.Y, box.W, box.H) { } }
    [StructLayout(LayoutKind.Sequential)] private readonly record struct Rgba(byte R, byte G, byte B, byte A);
    [StructLayout(LayoutKind.Sequential)] private struct Surface
    { public uint Flags; public IntPtr Format; public int W, H, Pitch; public IntPtr Pixels; }
    [StructLayout(LayoutKind.Sequential)] private struct AudioSpec
    {
        public int Frequency;
        public ushort Format;
        public byte Channels, Silence;
        public ushort Samples, Padding;
        public uint Size;
        public IntPtr Callback, User;
    }
    [StructLayout(LayoutKind.Explicit, Size = 56)]
    private struct Event
    {
        [FieldOffset(0)] public uint Type;
        [FieldOffset(13)] public byte Repeat;
        [FieldOffset(20)] public int Key;
        [FieldOffset(24)] public ushort Modifiers;
        [FieldOffset(20)] public int X;
        [FieldOffset(24)] public int Y;
        [FieldOffset(12)] private int t0;
        [FieldOffset(16)] private int t1;
        [FieldOffset(20)] private int t2;
        [FieldOffset(24)] private int t3;
        [FieldOffset(28)] private int t4;
        [FieldOffset(32)] private int t5;
        [FieldOffset(36)] private int t6;
        [FieldOffset(40)] private int t7;
        public string Text()
        {
            byte[] bytes = new byte[32];
            Buffer.BlockCopy(new[] { t0, t1, t2, t3, t4, t5, t6, t7 }, 0, bytes, 0, 32);
            return System.Text.Encoding.UTF8.GetString(bytes, 0, Array.IndexOf(bytes, (byte)0) is int end && end >= 0 ? end : 32);
        }
    }

    [DllImport(SDL)] private static extern int SDL_SetHint(string name, string value);
    [DllImport(SDL)] private static extern int SDL_Init(uint flags);
    [DllImport(SDL)] private static extern int SDL_InitSubSystem(uint flags);
    [DllImport(SDL)] private static extern void SDL_Quit();
    [DllImport(SDL)] private static extern IntPtr SDL_GetError();
    [DllImport(SDL)] private static extern IntPtr SDL_CreateWindow([MarshalAs(UnmanagedType.LPUTF8Str)] string title, int x, int y, int w, int h, uint flags);
    [DllImport(SDL)] private static extern void SDL_SetWindowMinimumSize(IntPtr window, int w, int h);
    [DllImport(SDL)] private static extern void SDL_DestroyWindow(IntPtr window);
    [DllImport(SDL)] private static extern IntPtr SDL_CreateRenderer(IntPtr window, int index, uint flags);
    [DllImport(SDL)] private static extern void SDL_DestroyRenderer(IntPtr renderer);
    [DllImport(SDL)] private static extern int SDL_GetRendererOutputSize(IntPtr renderer, out int w, out int h);
    [DllImport(SDL)] private static extern int SDL_SetRenderDrawColor(IntPtr renderer, byte r, byte g, byte b, byte a);
    [DllImport(SDL)] private static extern int SDL_RenderClear(IntPtr renderer);
    [DllImport(SDL)] private static extern void SDL_RenderPresent(IntPtr renderer);
    [DllImport(SDL)] private static extern int SDL_RenderFillRect(IntPtr renderer, ref Rect rectangle);
    [DllImport(SDL)] private static extern int SDL_RenderDrawRect(IntPtr renderer, ref Rect rectangle);
    [DllImport(SDL)] private static extern int SDL_RenderDrawLine(IntPtr renderer, int x1, int y1, int x2, int y2);
    [DllImport(SDL)] private static extern IntPtr SDL_CreateTextureFromSurface(IntPtr renderer, IntPtr surface);
    [DllImport(SDL)] private static extern void SDL_DestroyTexture(IntPtr texture);
    [DllImport(SDL)] private static extern int SDL_RenderCopy(IntPtr renderer, IntPtr texture, IntPtr src, ref Rect dst);
    [DllImport(SDL)] private static extern void SDL_FreeSurface(IntPtr surface);
    [DllImport(SDL)] private static extern void SDL_Delay(uint ms);
    [DllImport(SDL)] private static extern int SDL_PollEvent(IntPtr peek);
    [DllImport(SDL)] private static extern int SDL_PollEvent(out Event data);
    [DllImport(SDL)] private static extern IntPtr SDL_GetKeyName(int key);
    [DllImport(SDL)] private static extern void SDL_StartTextInput();
    [DllImport(SDL)] private static extern IntPtr SDL_GetClipboardText();
    [DllImport(SDL)] private static extern int SDL_SetClipboardText([MarshalAs(UnmanagedType.LPUTF8Str)] string text);
    [DllImport(SDL)] private static extern void SDL_free(IntPtr pointer);
    [DllImport(SDL)] private static extern uint SDL_OpenAudioDevice(IntPtr device, int capture, ref AudioSpec requested, IntPtr obtained, int changes);
    [DllImport(SDL)] private static extern void SDL_PauseAudioDevice(uint device, int pause);
    [DllImport(SDL)] private static extern void SDL_ClearQueuedAudio(uint device);
    [DllImport(SDL)] private static extern int SDL_QueueAudio(uint device, short[] samples, uint bytes);
    [DllImport(SDL)] private static extern void SDL_CloseAudioDevice(uint device);
    [DllImport(TTF)] private static extern int TTF_Init();
    [DllImport(TTF)] private static extern void TTF_Quit();
    [DllImport(TTF)] private static extern IntPtr TTF_OpenFont([MarshalAs(UnmanagedType.LPUTF8Str)] string path, int pts);
    [DllImport(TTF)] private static extern void TTF_CloseFont(IntPtr font);
    [DllImport(TTF)] private static extern IntPtr TTF_RenderUTF8_Blended(IntPtr font, [MarshalAs(UnmanagedType.LPUTF8Str)] string text, Rgba color);
}
