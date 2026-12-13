using System.Text;
using System.Text.Json;
using RuleShift;
using RuleShiftKit;

using var window = new Desktop(args, "RuleShift  /  Night Garden");
var garden = new Garden(window, args);
window.Run(garden.Draw, garden.Handle, garden.Command, garden.Update, garden.Checkpoint);

record Recording(Level Level, string[] Actions);
record Album(int Version, Recording[] Replays);

sealed partial class Garden
{
    private readonly Desktop d;
    private readonly string profile;
    private readonly List<Level> book = new();
    private Engine game = new();
    private Engine? suspended;
    private static readonly Dictionary<string, string> Keys = new()
    {
        ["up"]="up", ["w"]="up", ["down"]="down", ["s"]="down", ["left"]="left", ["a"]="left",
        ["right"]="right", ["d"]="right", ["space"]="wait", ["z"]="undo", ["r"]="restart",
    };
    private readonly Dictionary<string, Action> commands = new();
    private readonly Dictionary<string, int> best = new();
    private readonly RuleParser draftParser = new();
    private readonly Stack<Level> past = new(), future = new();
    private Level? draft;
    private int serial, page;
    private long turnStart;
    private long? finishedAt;
    private (long Start, long? Stop) suspendedTime;
    private bool muted, editing, history, armedText;
    private string tool = "momo", notice = "";
    private readonly EditLine line = new();
    private Level Room => editing ? draft! : game.Level;
    private Piece[] Residents => editing ? Room.Entities : game.Current.Pieces;
    private string Phase => editing ? "editor" : game.Current.Phase;
    private Effects Laws => editing ? new(draftParser, Residents) : game.View;
    private int Index => book.FindIndex(l => l.Id == Room.Id);
    private string RecordKey => Room.Id + "." + Room.Ruleset;

    public Garden(Desktop desk, string[] options)
    {
        d = desk;
        profile = Path.Combine(Environment.GetEnvironmentVariable("XDG_DATA_HOME") ??
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ruleshift");
        var path = Path.Combine(AppContext.BaseDirectory, "levels");
        foreach (var file in Directory.EnumerateFiles(path, "*.json").OrderBy(p =>
                    Path.GetFileName(p).StartsWith("lesson-") ? 0 : 1).ThenBy(p => p, StringComparer.Ordinal))
            book.Add(ReadLevel(File.ReadAllText(file)));
        if (book.Count == 0) throw new InvalidOperationException("No rooms were installed");
        try
        {
            string audio = Path.Combine(profile, "muted"), scores = Path.Combine(profile, "scores.json");
            muted = File.Exists(audio) && File.ReadAllText(audio) == "true";
            if (File.Exists(scores))
                best = JsonSerializer.Deserialize<Dictionary<string, int>>(File.ReadAllText(scores)) ?? new();
        }
        catch (Exception e) when (e is JsonException or IOException or UnauthorizedAccessException)
        { notice = "Could not read your preferences"; }
        var start = options.FirstOrDefault(x => x.StartsWith("--level="))?[8..];
        Select(Math.Max(0, book.FindIndex(l => l.Id == start)));
        if (options.Contains("--season")) ChooseMode("season");
        if (options.Contains("--editor")) Editor();
        var pathToSave = options.FirstOrDefault(x => x.StartsWith("--save="))?[7..];
        var pathToFilm = options.FirstOrDefault(x => x.StartsWith("--watch="))?[8..];
        if (pathToSave != null) RestoreText(File.ReadAllText(pathToSave));
        if (pathToFilm != null) Watch(File.ReadAllText(pathToFilm));
    }

    private static Level ReadLevel(string json)
    {
        if (Encoding.UTF8.GetByteCount(json) > 300_000) throw new ArgumentException("Level exceeds 300,000 bytes");
        return Engine.Validate(JsonSerializer.Deserialize<Level>(json, Desktop.Json)!);
    }

    private void Write(string name, string data)
    {
        Directory.CreateDirectory(profile);
        var target = Path.Combine(profile, name);
        var temp = target + "." + Environment.ProcessId;
        try { File.WriteAllText(temp, data); File.Move(temp, target, true); }
        finally { File.Delete(temp); }
    }

    private object State()
    {
        var view = Laws;
        return new {
            levelId = Room.Id, phase = Phase, ruleset = Room.Ruleset, rows = 9, cols = 11,
            stepCount = editing ? 0 : game.StepCount, undoDepth = editing ? 0 : game.StepCount, muted,
            entities = game.EntityView(Residents, view), activeRules = view.Laws,
            levels = book.Select(l => l.Id).ToArray(), customLevels = Array.Empty<string>(),
            occupiedCells = view.At.Count,
        };
    }

    public Action Checkpoint()
    {
        var saved = game.Fork();
        var ui = (editing, history, suspended, line.Focus, page, turnStart, finishedAt, notice, film, running);
        return () =>
        {
            game = saved;
            (editing, history, suspended, line.Focus, page, turnStart, finishedAt, notice, film, running) = ui;
        };
    }

    public object? Command(string op, JsonElement value)
    {
        switch (op)
        {
            case "getState": break;
            case "loadLevel":
                Open(ReadLevel(value.ValueKind == JsonValueKind.String ? value.GetString()! : value.GetRawText()));
                break;
            case "stepInput": Act(value.GetString() ?? "", live: false); break;
            case "exportState": return game.Export();
            case "importState": Restore(value); break;
            case "runReplay":
                var steps = Engine.Read<string[]>(value);
                Engine.CheckActions(steps);
                var hashes = new List<string>();
                foreach (string step in steps) { Act(step, live: false); hashes.Add(game.Hash()); }
                return new { hashes, state = State() };
            default: throw new ArgumentException("Unknown operation");
        }
        return State();
    }

    private void ResetUi()
    {
        film = null;
        running = false;
        line.Focus = history = editing = false;
        notice = "";
        page = 0;
        turnStart = Environment.TickCount64;
        finishedAt = game.Current.Phase == "playing" ? null : turnStart;
    }

    private void Open(Level level)
    {
        game.Load(level);
        suspended = null;
        ResetUi();
    }

    private void Restore(JsonElement raw)
    {
        game.Restore(raw);
        suspended = null;
        ResetUi();
        notice = "Position restored";
    }

    private void Select(int i)
    {
        var chosen = book[i];
        string mode = Room.Ruleset;
        Open(chosen.Ruleset == "season" ? chosen : chosen with { Ruleset = mode });
    }

    private void ChooseMode(string mode)
    {
        if (editing) { Replace(Room with { Ruleset = mode }); return; }
        if (Room.Ruleset != mode)
        {
            game.Load(Room with { Ruleset = mode });
            ResetUi();
        }
        else { history = false; line.Focus = false; }
    }

    private void Act(string action, bool live = true)
    {
        if (editing) throw new InvalidOperationException("Play the draft to move");
        if (film != null) { Engine.CheckActions([action]); TakeOver(); }
        var previous = game.Current;
        game.Step(action);
        if (action == "restart") turnStart = Environment.TickCount64;
        if (Phase == "playing") finishedAt = null;
        else finishedAt ??= Environment.TickCount64;
        notice = "";
        page = 0;
        if (ReferenceEquals(previous, game.Current)) return;
        if (live && !muted)
            d.Tone(Phase == "won" ? 880 : Phase == "stalled" ? 130 : action switch
            {
                "undo" => 294, "restart" => 330, "wait" => 370,
                _ when previous.Pieces.Length != Residents.Length => 659, _ => 440 + 55 * (game.StepCount % 3)
            });
        if (live && Phase == "won" && Index >= 0 && suspended is null && game.StepCount < best.GetValueOrDefault(RecordKey, int.MaxValue)
            && book[Index].Entities.SequenceEqual(Room.Entities) && book[Index].Grid.SequenceEqual(Room.Grid))
        {
            best[RecordKey] = game.StepCount;
            try { Write("scores.json", JsonSerializer.Serialize(best)); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { notice = "Record stays in memory"; }
        }
    }

    private void Next()
    {
        if (suspended != null) Editor();
        else Select((Index + 1) % book.Count);
    }

    private void Editor()
    {
        if (editing)
        {
            game = suspended!;
            suspended = null;
            ResetUi();
            (turnStart, finishedAt) = suspendedTime;
            return;
        }
        if (suspended == null)
        {
            draft = Room with { Id = "garden-draft", Entities = Residents.ToArray() };
            suspended = game;
            suspendedTime = (turnStart, finishedAt);
            past.Clear();
            future.Clear();
            serial = 0;
        }
        ResetUi();
        editing = true;
        Sync();
    }

    private void PlayDraft()
    {
        var test = new Engine();
        test.Load(Room);
        game = test;
        ResetUi();
        notice = "Playtest   /   Return to edit with E";
    }

    private void Sync()
    {
        line.Set(JsonSerializer.Serialize(draft, Desktop.Json));
        line.Focus = false;
        notice = "";
    }

    private void Replace(Level updated)
    {
        past.Push(Room);
        future.Clear();
        draft = updated;
        Sync();
    }

    private void Revert(bool redo)
    {
        var (pull, push) = redo ? (future, past) : (past, future);
        if (pull.TryPop(out var change)) { push.Push(Room); draft = change; Sync(); }
    }

    private void Paint(int row, int col)
    {
        var pieces = Room.Entities.ToList();
        var grid = Room.Grid.ToArray();
        var tiles = grid[row].ToCharArray();
        if (tool == "terrain")
        {
            if (pieces.Any(p => p.Cell == (row, col))) throw new ArgumentException("Erase occupants first");
            tiles[col] = tiles[col] == '#' ? '.' : '#';
        }
        else if (tool == "turn")
        {
            int index = pieces.FindLastIndex(p => p.Cell == (row, col));
            if (index < 0) return;
            string next = pieces[index].Dir switch { "right" => "down", "down" => "left", "left" => "up", _ => "right" };
            pieces[index] = pieces[index] with { Dir = next };
        }
        else if (tool == "erase")
        {
            int index = pieces.FindLastIndex(p => p.Cell == (row, col));
            if (index == -1) return;
            pieces.RemoveAt(index);
        }
        else
        {
            if (pieces.Count >= Engine.MaxPieces) throw new ArgumentException("Room full");
            tiles[col] = '.';
            while (pieces.Any(p => p.Id == $"paint-{serial}")) serial++;
            pieces.Add(new($"paint-{serial++}", tool, armedText, row, col));
        }
        grid[row] = new string(tiles);
        Replace(Room with { Entities = pieces.ToArray(), Grid = grid });
    }

    private void Import()
    {
        if (!editing)
        {
            history = !history;
            line.Set("");
            line.Focus = history;
            notice = "";
            return;
        }
        Replace(ReadLevel(line.Value));
        notice = "Draft imported";
    }

    private void Copy(bool recording = false)
    {
        object data;
        if (editing) data = Engine.Validate(Room);
        else
        {
            var save = game.Export();
            if (recording && !game.CanRecord) throw new ArgumentException("Recording starts with a new room");
            data = recording ? new Album(1, [new(save.Level, save.Inputs!)]) : save;
            history = true;
        }
        line.Set(JsonSerializer.Serialize(data, Desktop.Json));
        Desktop.Clipboard(line.Value);
        notice = "JSON copied to clipboard";
    }

    private void QuickSave()
    {
        Write("slot.json", JsonSerializer.Serialize(game.Export(), Desktop.Json));
        notice = "Saved to the local slot";
    }

    private void QuickLoad()
    {
        var path = Path.Combine(profile, "slot.json");
        if (!File.Exists(path)) throw new ArgumentException("No local save yet");
        RestoreText(File.ReadAllText(path));
    }

    private void RestoreText(string data)
    {
        using var doc = JsonDocument.Parse(data);
        Restore(doc.RootElement);
    }

    public void Handle(Input input)
    {
        try
        {
            if (input.Type == "click")
            {
                var hit = d.Parts.LastOrDefault(p => commands.ContainsKey(p.Id) &&
                    new Box(p.Box[0], p.Box[1], p.Box[2], p.Box[3]).Contains(input.X, input.Y));
                line.Focus = false;
                notice = "";
                if (hit != null) commands[hit.Id]();
                return;
            }
            if (input.Type == "text" && line.Focus) { line.Insert(input.Text); return; }
            if (input.Type != "key" || input.Repeat) return;
            if (film != null) { FilmKey(input.Key); return; }
            if (input.Key == "escape")
            {
                if (line.Focus) line.Focus = false;
                else if (history) history = false;
                else if (editing || suspended != null) Editor();
                return;
            }
            if (line.Focus) { line.Key(input); return; }
            if (input.Key == "e") { Editor(); return; }
            if (editing)
            {
                if (input.Key is "z" or "y") Revert(input.Key == "y");
                else if (input.Key == "return") PlayDraft();
                return;
            }
            if (input.Key == "f5") QuickSave();
            else if (input.Key == "f9") QuickLoad();
            else if (input.Key == "return" && Phase == "won") Next();
            else if (input.Key.Length == 1 && int.TryParse(input.Key, out int n) && n > 0 && n <= book.Count)
                Select(n - 1);
            else if (!input.Ctrl && Keys.TryGetValue(input.Key, out var action)) Act(action);
        }
        catch (JsonException) { notice = "Invalid JSON. Nothing was changed."; }
        catch (Exception e) when (e is ArgumentException or IOException or UnauthorizedAccessException)
        { notice = e.Message; }
    }
}

// A single editable field serves the room editor and save/replay desk. Keep full
// clipboard data and render a caret-relative slice so large files stay responsive.
sealed class EditLine
{
    public bool Focus;
    public string Value { get; private set; } = "";
    public int Cursor { get; private set; }
    public bool Selected { get; private set; }
    public void Set(string text) { Value = text; Cursor = text.Length; Selected = false; }
    public void Insert(string text)
    {
        if (Selected) { Set(text); return; }
        Value = Value.Insert(Cursor, text);
        Cursor += text.Length;
    }
    public void Key(Input input)
    {
        if (input.Ctrl)
        {
            switch (input.Key)
            {
                case "a": Selected = true; break;
                case "v": Insert(Desktop.Clipboard()); break;
                case "c": Desktop.Clipboard(Value); break;
                case "x": Desktop.Clipboard(Value); Set(""); break;
            }
            return;
        }
        if (Selected && input.Key is "backspace" or "delete") Set("");
        Selected = false;
        switch (input.Key)
        {
            case "left": Cursor = Math.Max(0, Cursor - 1); break;
            case "right": Cursor = Math.Min(Value.Length, Cursor + 1); break;
            case "home": Cursor = 0; break;
            case "end": Cursor = Value.Length; break;
            case "backspace" when Cursor > 0: Value = Value.Remove(--Cursor, 1); break;
            case "delete" when Cursor < Value.Length: Value = Value.Remove(Cursor, 1); break;
        }
    }
}
