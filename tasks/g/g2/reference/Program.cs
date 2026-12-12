using System.Text.Json;
using RuleShift;
using RuleShiftKit;

using var desktop = new Desktop(args, "RuleShift");
var game = new RoomDesk(desktop);
desktop.Run(game.Draw, game.Handle, game.Debug);

record Settings(bool Editor = true, bool Modes = true, bool AllWords = true, Policy? Season = null,
                bool FitWords = true, bool Overlap = false);
record Recording(Level Level, string[] Actions);
record RecordingPack(int Version, Recording[] Replays);

sealed class RoomDesk
{
    private const uint Ink = 0xE5F1DF, Dim = 0xA4B9AB, Ground = 0x111D20, Panel = 0x1A2C2D,
                       Accent = 0xA9E0AE, Gold = 0xF5D590;
    private readonly Desktop desk;
    private readonly Engine engine = new();
    private readonly Dictionary<string, Level> levels = new();
    private readonly Dictionary<string, Action> buttons = new();
    private readonly Settings settings;
    private readonly string prefs;
    private readonly List<string> custom = new();
    private bool menu = true, editing, testing, editorErase, history, textActive, muted;
    private string mode = "classic", brush = "momo", inputText = "", message = "Move words to change the room.";
    private bool brushText;
    private Level? draft;
    private int draftId;

    private static readonly Dictionary<string, uint> Colors = new() {
        ["momo"] = 0x9CDE78, ["stone"] = 0xAFB4C5, ["wall"] = 0x739087, ["banner"] = 0xF5BE7C,
        ["pool"] = 0x60CBDD, ["ember"] = 0xF5895E, ["gate"] = 0xBA9ED5, ["key"] = 0xF2D354,
    };
    private static readonly Dictionary<string, string> Keys = new() {
        ["up"] = "up", ["w"] = "up", ["down"] = "down", ["s"] = "down", ["left"] = "left",
        ["a"] = "left", ["right"] = "right", ["d"] = "right", ["space"] = "wait", ["z"] = "undo", ["r"] = "restart",
    };

    public RoomDesk(Desktop desk)
    {
        this.desk = desk;
        settings = File.Exists("ruleshift.settings.json")
            ? JsonSerializer.Deserialize<Settings>(File.ReadAllText("ruleshift.settings.json"), Desktop.Json) ?? new()
            : new();
        engine.AllWords = settings.AllWords;
        engine.SeasonPolicy = settings.Season ?? Policy.Classic;
        foreach (var file in Directory.EnumerateFiles("levels", "*.json").Order(StringComparer.Ordinal))
        {
            var map = Engine.Validate(JsonSerializer.Deserialize<Level>(File.ReadAllText(file), Desktop.Json)!);
            levels.Add(map.Id, map);
        }
        engine.Load(levels.ContainsKey("lesson-1") ? levels["lesson-1"] : levels.Values.First());
        string home = Environment.GetEnvironmentVariable("XDG_DATA_HOME") ??
                      Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        prefs = Path.Combine(home, "ruleshift", "muted");
        muted = File.Exists(prefs) && File.ReadAllText(prefs) == "true";
    }

    private string Phase => editing ? "editor" : menu ? "menu" : engine.Current.Phase;
    private Level CurrentLevel => editing ? draft! : engine.Level;

    private object State()
    {
        var level = CurrentLevel;
        var pieces = editing ? level.Entities : engine.Current.Pieces;
        var view = editing ? new Effects(new RuleParser(), pieces) : engine.View;
        return new {
            levelId = level.Id, phase = Phase, ruleset = level.Ruleset, rows = 9, cols = 11,
            stepCount = editing ? 0 : engine.StepCount, undoDepth = editing ? 0 : engine.StepCount, muted,
            entities = engine.EntityView(pieces, view), activeRules = view.Laws,
            levels = levels.Keys, customLevels = custom,
        };
    }

    public object? Debug(string op, JsonElement value)
    {
        switch (op)
        {
            case "getState": return State();
            case "loadLevel": Open(Engine.Read<Level>(value)); break;
            case "stepInput": Act(value.GetString() ?? ""); break;
            case "runReplay":
                var hashes = new List<string>();
                foreach (string step in Engine.Read<string[]>(value))
                {
                    Act(step);
                    hashes.Add(engine.Hash());
                }
                return new { hashes, state = State() };
            case "exportState": return engine.Export();
            case "importState": Restore(value); break;
            default: throw new ArgumentException("Unknown desktop operation " + op);
        }
        return State();
    }

    private void Restore(JsonElement value)
    {
        engine.Restore(value);
        menu = editing = history = testing = textActive = false;
        message = "Position restored.";
    }

    private void Open(Level level)
    {
        engine.Load(level);
        menu = editing = history = testing = textActive = false;
        message = "Room ready.";
    }

    private void Select(string id) => Open(levels[id] with { Ruleset = custom.Contains(id) ? levels[id].Ruleset : mode });

    private void Act(string action)
    {
        if (editing) return;
        menu = false;
        engine.Step(action);
        if (!muted && action != "undo") desk.Tone(engine.Current.Phase == "won" ? 650 : 260);
    }

    private void ToggleEditor()
    {
        if (editing) { editing = textActive = false; return; }
        if (!testing)
            draft = engine.Level with { Id = "editor-draft", Entities = engine.Current.Pieces.ToArray() };
        editing = true;
        menu = history = textActive = false;
        draftId = 0;
        inputText = JsonSerializer.Serialize(draft, Desktop.Json);
        message = "Pick a tile, then paint on the board.";
    }

    private void EditCell(int row, int col)
    {
        if (!editing || !draft!.Walkable(row, col)) return;
        var pieces = draft.Entities.ToList();
        if (editorErase) pieces.RemoveAll(p => p.Row == row && p.Col == col);
        else if (pieces.Count < Engine.MaxPieces)
        {
            while (pieces.Any(p => p.Id == $"draft-{draftId}")) draftId++;
            pieces.Add(new($"draft-{draftId++}", brush, brushText, row, col));
        }
        draft = draft with { Entities = pieces.ToArray() };
        inputText = JsonSerializer.Serialize(draft, Desktop.Json);
    }

    private void TryUi(Action action)
    {
        try { action(); }
        catch (Exception error) { message = error.Message; }
    }

    private void ReplayRecording()
    {
        var pack = JsonSerializer.Deserialize<RecordingPack>(inputText, Desktop.Json);
        if (pack is null || pack.Version != 1 || pack.Replays is null || pack.Replays.Length == 0 ||
            pack.Replays.Any(item => item.Actions is null || item.Actions.Any(move =>
                !Engine.Directions.ContainsKey(move) && move is not ("wait" or "undo" or "restart"))))
            throw new ArgumentException("Invalid recording bundle");
        foreach (var item in pack.Replays) Engine.Validate(item.Level);
        foreach (var item in pack.Replays)
        {
            levels[item.Level.Id] = item.Level;
            if (!custom.Contains(item.Level.Id)) custom.Add(item.Level.Id);
            Open(item.Level);
            foreach (var key in item.Actions) Act(key);
        }
    }

    private void Import()
    {
        if (!editing)
        {
            history = !history;
            textActive = history;
            return;
        }
        var map = Engine.Validate(JsonSerializer.Deserialize<Level>(inputText, Desktop.Json)!);
        draft = map;
        message = "Draft imported.";
    }

    private void Export()
    {
        inputText = editing ? JsonSerializer.Serialize(draft, Desktop.Json) : JsonSerializer.Serialize(engine.Export(), Desktop.Json);
        Desktop.Clipboard(inputText);
        history = !editing;
        message = "JSON copied to the clipboard.";
    }

    public void Handle(Input input)
    {
        if (input.Type == "click")
        {
            var hit = desk.Parts.LastOrDefault(part => buttons.ContainsKey(part.Id) && BoxOf(part).Contains(input.X, input.Y));
            textActive = false;
            if (hit is not null) TryUi(buttons[hit.Id]);
            return;
        }
        if (input.Type == "text" && textActive) { inputText += input.Text; return; }
        if (input.Type != "key" || input.Repeat) return;
        if (textActive)
        {
            if (input.Ctrl && input.Key == "a") inputText = "";
            if (input.Ctrl && input.Key == "v") inputText = Desktop.Clipboard();
            if (input.Key == "backspace" && inputText.Length > 0) inputText = inputText[..^1];
            if (input.Key == "escape") textActive = false;
            return;
        }
        if (!input.Ctrl && Keys.TryGetValue(input.Key, out var action)) TryUi(() => Act(action));
    }

    private static Box BoxOf(Part part) => new(part.Box[0], part.Box[1], part.Box[2], part.Box[3]);

    private void Button(string id, string label, Box box, Action action, bool selected = false)
    {
        uint bg = selected ? 0x426553u : box.Contains(desk.MouseX, desk.MouseY) ? 0x36504Au : 0x223837u;
        desk.Fill(box, bg);
        desk.Stroke(box, selected ? Accent : 0x3D5650);
        desk.Text(label, new(box.X + 3, box.Y, box.W - 6, box.H), 13, Ink, center: true);
        desk.Mark(id, box, label);
        buttons[id] = action;
    }

    private void Label(string text, Box box, int size, uint color) => desk.Text(text, box, size, color);
    private static string LawText(Law law) =>
        string.Join(' ', new[] {law.Subject}.Concat(law.Cond is null ? [] : ["on", string.Join(" and ", law.Cond)])
          .Concat([law.Verb, law.Negated ? "not " + law.Target : law.Target])).ToUpperInvariant();

    public void Draw(Desktop view)
    {
        buttons.Clear();
        int width = view.Width, height = view.Height;
        desk.Clear(Ground);
        Label("RULESHIFT", new(20, 10, 240, 30), 25, Gold);
        Label(CurrentLevel.Title, new(230, 12, Math.Max(80, width - 545), 25), 19, Ink);
        if (settings.Modes)
        {
            Button("mode:classic", "Classic", new(width - 192, 10, 80, 28), () => mode = "classic", mode == "classic");
            Button("mode:season", "Season", new(width - 104, 10, 84, 28), () => mode = "season", mode == "season");
        }
        var available = levels.Keys.Where(id => !custom.Contains(id)).Concat(custom.TakeLast(3)).ToArray();
        int tab = Math.Min(113, (width - 40) / Math.Max(1, available.Length));
        for (int i = 0; i < available.Length; i++)
        {
            string id = available[i];
            Button("level:" + id, id.Replace('-', ' '), new(20 + i * tab, 48, tab - 4, 24),
                   () => Select(id), CurrentLevel.Id == id);
        }

        int cell = Math.Min((width - 252 - 48) / 11, (height - 153) / 9);
        var board = new Box(20, 85, cell * 11, cell * 9);
        var side = new Box(board.X + board.W + 18, 85, width - board.W - 58, height - 159);
        if (settings.Overlap) side = side with { X = board.X + 10 };
        var layout = CurrentLevel;
        var pieces = editing ? layout.Entities : engine.Current.Pieces;
        var rules = editing ? new Effects(new RuleParser(), pieces) : engine.View;
        int rowHeight = 24;
        int hover = side.Contains(desk.MouseX, desk.MouseY) ? (desk.MouseY - side.Y - 36) / rowHeight : -1;
        if (desk.MouseY < side.Y + 36 || hover >= rules.Laws.Length || editing || history) hover = -1;
        var highlighted = hover >= 0 ? rules.Laws[hover].Cells.Select(p => (p[0], p[1])).ToHashSet() : [];
        desk.Mark("board", board);
        for (int row = 0; row < 9; row++)
            for (int col = 0; col < 11; col++)
            {
                var box = new Box(board.X + col * cell, board.Y + row * cell, cell, cell);
                string id = $"cell:{row}:{col}";
                desk.Mark(id, box);
                if (editing)
                {
                    int r = row, c = col;
                    buttons[id] = () => EditCell(r, c);
                }
                bool wall = layout.Grid[row][col] == '#';
                desk.Fill(box, wall ? 0x324446u : (row + col) % 2 == 0 ? 0x203536u : 0x233B3Au);
                desk.Stroke(box, highlighted.Contains((row, col)) ? Gold : 0x385250);
                if (highlighted.Contains((row, col))) desk.Mark($"highlight:{row}:{col}", box);
                if (!rules.At.TryGetValue((row, col), out var stack)) continue;
                PaintStack(box, stack, rules);
            }
        desk.Fill(side, Panel);
        if (editing) EditorPanel(side);
        else if (history) HistoryPanel(side);
        else
        {
            desk.Mark("rules-hud", side);
            Label("LIVE RULES", new(side.X + 8, side.Y + 5, side.W - 16, 27), 15, Gold);
            for (int i = 0; i < rules.Laws.Length && side.Y + 60 + i * rowHeight <= side.Y + side.H; i++)
            {
                var box = new Box(side.X + 8, side.Y + 36 + i * rowHeight, side.W - 16, rowHeight - 2);
                string text = LawText(rules.Laws[i]);
                desk.Fill(box, hover == i ? 0x415B4Au : 0x223736u);
                Label(text, new(box.X + 5, box.Y, box.W - 10, box.H), 13, Ink);
                desk.Mark($"active-rule:{i}", box, text);
            }
        }
        Footer(width, height);
    }

    private void PaintStack(Box cell, Piece[] pieces, Effects rules)
    {
        var visible = pieces.OrderBy(p => p.IsText).ThenBy(p => rules.Layer(p)).ThenBy(p => p.Id).ToArray();
        int columns = visible.Length > 1 ? (int)Math.Ceiling(Math.Sqrt(visible.Length)) : 1;
        int unit = Math.Max(1, (cell.W - 4) / columns);
        for (int index = 0; index < visible.Length; index++)
        {
            var p = visible[index];
            var box = new Box(cell.X + 2 + (index % columns) * unit, cell.Y + 2 + (index / columns) * unit, unit - 2, unit - 2);
            if (box.W < 2) continue;
            if (p.IsText)
            {
                desk.Fill(box, Engine.Nouns.Contains(p.Kind) ? 0xE5BB83u : 0xF3DBA1u);
                desk.Line(box.X, box.Y + box.H - 1, box.X + box.W - 1, box.Y + box.H - 1, 0xAE8D59);
                string text = p.Kind.ToUpperInvariant();
                var inner = new Box(box.X + 2, box.Y + 1, Math.Max(1, box.W - 4), Math.Max(1, box.H - 2));
                var ink = desk.Text(text, inner, Math.Clamp(unit / 4, 8, 18), 0x20292A, center: true, fit: settings.FitWords);
                desk.Mark("entity:" + p.Id, box, text, ink);
            }
            else
            {
                int center = box.X + box.W / 2, middle = box.Y + box.H / 2;
                int radius = Math.Max(1, (box.W - 4) / 2);
                desk.Circle(center, middle, radius, Colors[p.Kind]);
                if (p.Kind == "momo")
                {
                    desk.Circle(center - radius / 3, middle - radius / 4, Math.Max(1, radius / 8), Ground);
                    desk.Circle(center + radius / 3, middle - radius / 4, Math.Max(1, radius / 8), Ground);
                    desk.Line(center - radius / 3, middle + radius / 3, center + radius / 3, middle + radius / 3, Ground);
                }
                else desk.Text(p.Kind[..1].ToUpperInvariant(), box, Math.Clamp(unit / 2, 8, 22), Ground, center: true);
                desk.Mark("entity:" + p.Id, box, p.Kind);
            }
        }
    }

    private void WriteField(string id, Box box)
    {
        desk.Fill(box, 0x101E20);
        desk.Stroke(box, textActive ? Accent : 0x41675C);
        string label = inputText.Length == 0 ? "Paste JSON with Ctrl+V" : inputText[..Math.Min(85, inputText.Length)];
        Label(label.Replace('\n', ' '), new(box.X + 5, box.Y, box.W - 12, box.H), 12, Ink);
        desk.Mark(id, box, inputText);
        buttons[id] = () => textActive = true;
    }

    private void EditorPanel(Box side)
    {
        desk.Mark("palette", side);
        Label("ROOM EDITOR", new(side.X + 8, side.Y + 5, side.W - 16, 26), 15, Gold);
        int gap = 3, columns = side.W < 265 ? 5 : 7;
        int w = (side.W - 16) / columns, i = 0;
        foreach (var (kind, isText) in Engine.Nouns.Select(x => (x, false)).Concat(Engine.Words.Select(x => (x, true))))
        {
            var box = new Box(side.X + 8 + (i % columns) * w, side.Y + 38 + (i / columns) * 22, w - gap, 19);
            Button($"palette:{kind}:{(isText ? "text" : "object")}", isText ? kind.ToUpperInvariant() : kind,
                   box, () => { brush = kind; brushText = isText; editorErase = false; }, brush == kind && brushText == isText && !editorErase);
            i++;
        }
        int row = side.Y + 46 + ((i + columns - 1) / columns) * 22;
        Button("editor:erase", "Erase", new(side.X + 8, row, 69, 26), () => editorErase = true, editorErase);
        Button("editor:playtest", "Play draft", new(side.X + 82, row, 96, 26), () => {
            Open(draft!); testing = true;
        });
        WriteField("field:level-json", new(side.X + 8, row + 35, side.W - 16, 40));
    }

    private void HistoryPanel(Box side)
    {
        Label("SAVE OR RECORDING", new(side.X + 8, side.Y + 6, side.W - 16, 27), 15, Gold);
        WriteField("field:save-json", new(side.X + 8, side.Y + 42, side.W - 16, 52));
        Button("history:save", "Open save", new(side.X + 8, side.Y + 100, 91, 29),
               () => Restore(JsonDocument.Parse(inputText).RootElement));
        Button("history:replay", "Play recording", new(side.X + 104, side.Y + 100, 115, 29), ReplayRecording);
    }

    private void Footer(int width, int height)
    {
        var bar = new Box(20, height - 62, width - 40, 48);
        desk.Fill(bar, Panel);
        desk.Mark("controls", bar);
        var items = new List<(string Id, string Label, Action Action)> {
            ("start", "Start", () => Select("lesson-1")), ("undo", "Undo [Z]", () => Act("undo")),
            ("restart", "Restart [R]", () => Act("restart")), ("wait", "Wait [Space]", () => Act("wait")),
            ("mute", muted ? "Sound off" : "Sound on", () => {
                muted = !muted;
                Directory.CreateDirectory(Path.GetDirectoryName(prefs)!);
                File.WriteAllText(prefs, muted ? "true" : "false");
            }),
        };
        if (settings.Editor) items.Add(("editor", editing ? "Leave editor" : "Editor", ToggleEditor));
        items.Add(("export", "Export", Export));
        items.Add(("import", "Import", Import));
        int w = Math.Min(100, (bar.W - 12) / items.Count);
        for (int i = 0; i < items.Count; i++)
        {
            var item = items[i];
            Button(item.Id, item.Label, new(bar.X + 7 + i * w, bar.Y + 9, w - 4, 29), item.Action);
        }
        var status = new Box(bar.X, height - 84, bar.W, 18);
        string result = $"{Phase.ToUpperInvariant()}   ·   {engine.Level.Ruleset.ToUpperInvariant()}   ·   {engine.StepCount} inputs   ·   {message}";
        Label(result, status, 13, Phase == "won" ? Accent : Dim);
        desk.Mark("result", status, result);
    }
}
