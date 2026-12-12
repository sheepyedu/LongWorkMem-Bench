using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;
using RuleShiftKit;

namespace RuleShift;

record Piece(string Id, string Kind, [property: JsonRequired] bool IsText,
             [property: JsonRequired] int Row, [property: JsonRequired] int Col, string Dir = "right")
{
    [JsonIgnore] public string Subject => IsText ? "text" : Kind;
    [JsonIgnore] public (int, int) Cell => (Row, Col);
}
record Level(string Id, string[] Grid, Piece[] Entities, string Ruleset = "classic", JsonElement? Meta = null)
{
    public bool Walkable(int row, int col) => row >= 0 && row < 9 && col >= 0 && col < 11 && Grid[row][col] == '.';
    [JsonIgnore] public string Title => Meta is { ValueKind: JsonValueKind.Object } value && value.TryGetProperty("title", out var title)
                          && title.ValueKind == JsonValueKind.String ? title.GetString() ?? Id : Id;
}
record Law(string Subject, string[]? Cond, string Verb, string Target, bool Negated, int[][] Cells);
record Position(Piece[] Pieces, [property: JsonRequired] string Phase = "playing",
                [property: JsonRequired] int Next = 0);
record Save(int Version, Level Level, Position Current, Position[] History, string[]? Inputs = null);
record Policy(bool HeatCross, bool HazardsFirst, bool ConditionalNot, bool GateChain, bool StackSwap)
{
    public static readonly Policy Classic = new(false, false, false, true, false);
    public static readonly Policy Season = new(true, true, true, false, true);
}

sealed class Engine
{
    public const int MaxPieces = 192;
    public static readonly string[] Nouns = "momo stone wall banner pool ember gate key".Split();
    public static readonly string[] Properties = "you push stop win defeat sink float hot melt open shut tele swap move".Split();
    internal static readonly string[] Verbs = ["is", "has", "make"];
    internal static readonly string[] Subjects = [.. Nouns, "text"];
    internal static readonly string[] IsTargets = [.. Nouns, .. Properties];
    public static readonly string[] Words = [.. IsTargets, .. "is has make and on not text".Split()];
    public static readonly Dictionary<string, (int Dr, int Dc)> Directions =
        new() { ["up"] = (-1, 0), ["down"] = (1, 0), ["left"] = (0, -1), ["right"] = (0, 1) };
    private static readonly Dictionary<string, string> Reverse =
        new() { ["up"] = "down", ["down"] = "up", ["left"] = "right", ["right"] = "left" };
    private readonly List<Position> history = new();
    private readonly RuleParser parser = new();
    // A v1 save from an earlier build need not include an input journal.
    private List<string>? inputs = new();
    private Effects? effects;
    private Position? lastPosition;
    public bool CanRecord => inputs != null;
    public Level Level { get; private set; } = new("empty", Enumerable.Repeat("...........", 9).ToArray(), []);
    public Position Current { get; private set; } = new([]);
    public int StepCount => history.Count;
    public Effects View
    {
        get
        {
            if (!ReferenceEquals(Current, lastPosition))
            {
                effects = new(parser, Current.Pieces);
                lastPosition = Current;
            }
            return effects!;
        }
    }

    public static T Read<T>(JsonElement raw) => (raw.ValueKind == JsonValueKind.String
        ? JsonSerializer.Deserialize<T>(raw.GetString()!, Desktop.Json)
        : raw.Deserialize<T>(Desktop.Json)) ?? throw new ArgumentException("Empty JSON value");

    private static bool IdOk(string? id) => id is not null && Regex.IsMatch(id, @"\A[A-Za-z0-9_-]{1,64}\z");
    private static bool ValidPieces(Level level, Piece[]? pieces, bool allowEmpty)
    {
        return pieces is not null && (allowEmpty || pieces.Length != 0) && pieces.Length <= MaxPieces &&
               pieces.Select(p => p?.Id).Distinct().Count() == pieces.Length &&
               pieces.All(p => p is not null && IdOk(p.Id) && (p.IsText ? Words : Nouns).Contains(p.Kind) &&
                               p.Dir is not null && Directions.ContainsKey(p.Dir) && level.Walkable(p.Row, p.Col));
    }

    public static Level Validate(Level level)
    {
        if (level is null || !IdOk(level.Id) || level.Grid is null || level.Grid.Length != 9 ||
            level.Grid.Any(row => row is null || row.Length != 11 || row.Any(c => c is not ('.' or '#'))) ||
            level.Ruleset is not ("classic" or "season") || !ValidPieces(level, level.Entities, false))
            throw new ArgumentException("Invalid level layout or pieces");
        return level with { Entities = Sorted(level.Entities) };
    }

    private static Piece[] Sorted(IEnumerable<Piece> pieces) => pieces.OrderBy(p => p.Id, StringComparer.Ordinal).ToArray();

    public void Load(Level raw)
    {
        Level = Validate(raw);
        Current = new(Level.Entities);
        history.Clear();
        inputs = new();
    }

    // The pieces and positions are immutable during play. A batch needs only
    // separate list containers to roll back a rejected later command.
    public Engine Fork()
    {
        var copy = new Engine { Level = Level, Current = Current, inputs = inputs?.ToList() };
        copy.history.AddRange(history);
        return copy;
    }

    public Save Export() => new(1, Level, Current, history.ToArray(), inputs?.ToArray());

    public static void CheckActions(string[]? commands)
    {
        if (commands is null || commands.Any(key => key is null ||
                (!Directions.ContainsKey(key) && key is not ("undo" or "restart" or "wait"))))
            throw new ArgumentException("Unknown or missing command");
    }

    public void Restore(JsonElement raw)
    {
        var save = Read<Save>(raw);
        if (save.Version != 1 || save.History is null) throw new ArgumentException("Unsupported save");
        var level = Validate(save.Level);
        bool Valid(Position? board) => board is not null && board.Next is >= 0 and < int.MaxValue - 2 * MaxPieces &&
            board.Phase is "playing" or "won" or "stalled" && ValidPieces(level, board.Pieces, true);
        if (!Valid(save.Current) || !save.History.All(p => Valid(p) && p.Phase == "playing"))
            throw new ArgumentException("Invalid saved position");
        var origin = save.History.FirstOrDefault() ?? save.Current;
        if (origin.Next != 0 || origin.Phase != "playing" || !Sorted(origin.Pieces).SequenceEqual(level.Entities))
            throw new ArgumentException("Missing opening position");

        // Replay into a scratch engine to verify every undo boundary before committing.
        if (save.Inputs is { } journal)
        {
            CheckActions(journal);
            if (journal.Length != save.History.Length) throw new ArgumentException("Truncated journal");
            var scratch = new Engine();
            scratch.Load(level);
            for (int i = 0; i < journal.Length; i++)
            {
                scratch.Step(journal[i]);
                var expected = i + 1 < journal.Length ? save.History[i + 1] : save.Current;
                var actual = scratch.Current;
                if (scratch.StepCount != i + 1 || expected.Phase != actual.Phase ||
                    expected.Next != actual.Next || !Sorted(expected.Pieces).SequenceEqual(actual.Pieces))
                    throw new ArgumentException($"Bad turn {i + 1}");
            }
        }
        Level = level;
        Current = save.Current with { Pieces = Sorted(save.Current.Pieces) };
        history.Clear();
        history.AddRange(save.History.Select(p => p with { Pieces = Sorted(p.Pieces) }));
        inputs = save.Inputs?.ToList();
    }

    public void Step(string action)
    {
        if (action == "restart") { Load(Level); return; }
        if (action == "undo")
        {
            if (history.Count > 0)
            {
                Current = history[^1];
                history.RemoveAt(history.Count - 1);
                inputs?.RemoveAt(history.Count);
            }
            return;
        }
        if (action != "wait" && !Directions.ContainsKey(action)) throw new ArgumentException("Unknown action");
        if (Current.Phase != "playing") return;
        var policy = Level.Ruleset == "season" ? Policy.Season : Policy.Classic;
        var board = Current.Pieces.ToDictionary(p => p.Id);
        int next = Current.Next;
        void Create(Piece source, string kind)
        {
            if (board.Count >= MaxPieces) return;
            while (board.ContainsKey($"spawn-{next}")) next++;
            string id = $"spawn-{next++}";
            board.Add(id, source with { Id = id, Kind = kind, IsText = false });
        }

        Motion(board, action, policy);
        Teleport(board, policy);
        if (policy.HazardsFirst)
        {
            var eligible = board.Keys.ToHashSet();
            Consume(board, policy, Create);
            Produce(board, policy, Create, eligible);
        }
        else { Produce(board, policy, Create); Consume(board, policy, Create); }
        var pieces = Sorted(board.Values);
        var view = new Effects(parser, pieces);
        var players = pieces.Where(p => view.Has(p, "you")).ToArray();
        bool won = players.Any(p => view.At[p.Cell].Any(other => view.Has(other, "win") && view.Layer(other) == view.Layer(p)));
        history.Add(Current);
        inputs?.Add(action);
        Current = new(pieces, won ? "won" : players.Length > 0 ? "playing" : "stalled", next);
        effects = view;
        lastPosition = Current;
    }

    private void Motion(Dictionary<string, Piece> board, string action, Policy policy)
    {
        var view = View;
        if (Directions.TryGetValue(action, out var d))
        {
            var moved = new HashSet<string>();
            foreach (var piece in Current.Pieces.Where(p => view.Has(p, "you"))
                         .OrderByDescending(p => p.Row * d.Dr + p.Col * d.Dc).ThenBy(p => p.Id, StringComparer.Ordinal))
                if (!moved.Contains(piece.Id)) Move(board, view, piece.Id, action, policy, moved);
        }
        var automatic = new HashSet<string>();
        foreach (var piece in Sorted(Current.Pieces).Where(p => view.Has(p, "move")))
        {
            var live = board[piece.Id];
            if (!automatic.Contains(piece.Id) && !Move(board, view, piece.Id, live.Dir, policy, automatic))
            {
                board[piece.Id] = live with { Dir = Reverse[live.Dir] };
                automatic.Add(piece.Id);
            }
        }
    }

    private bool Move(Dictionary<string, Piece> board, Effects view, string id, string dir, Policy policy, HashSet<string> moved)
    {
        var (dr, dc) = Directions[dir];
        var proposed = new Dictionary<string, Piece>(board);
        var affected = new HashSet<string>();
        bool Walk(Piece piece, int depth)
        {
            int row = piece.Row + dr, col = piece.Col + dc;
            if (!Level.Walkable(row, col)) return false;
            var swaps = new List<Piece>();
            foreach (var other in Sorted(proposed.Values.Where(p => p.Row == row && p.Col == col)))
            {
                if (view.Has(piece, "open") && view.Has(other, "shut") && (depth < 2 || policy.GateChain)) continue;
                bool push = view.Has(other, "push");
                if (view.Has(other, "stop") && !push) return false;
                if (view.Has(piece, "swap") && view.Layer(other) == view.Layer(piece)) swaps.Add(other);
                else if (push && !Walk(other, depth + 1)) return false;
            }
            proposed[piece.Id] = piece with { Row = row, Col = col, Dir = dir };
            affected.Add(piece.Id);
            foreach (var other in swaps)
            {
                proposed[other.Id] = other with { Row = piece.Row, Col = piece.Col };
                affected.Add(other.Id);
            }
            return true;
        }
        if (!Walk(board[id], 0)) return false;
        foreach (string key in affected)
        {
            board[key] = proposed[key];
            moved.Add(key);
        }
        return true;
    }

    private void Teleport(Dictionary<string, Piece> board, Policy policy)
    {
        var view = new Effects(parser, board.Values);
        var moved = new HashSet<string>();
        var pads = board.Values.Where(p => !p.IsText && view.Has(p, "tele"))
                  .OrderBy(p => p.Row).ThenBy(p => p.Col).ThenBy(p => p.Id, StringComparer.Ordinal)
                  .GroupBy(p => p.Kind).Select(group => group.ToArray()).ToArray();
        foreach (var ring in pads)
        {
            if (ring.Length < 2) continue;
            for (int i = 0; i < ring.Length; i++)
            {
                var from = ring[i];
                var to = ring[(i + 1) % ring.Length];
                foreach (var rider in Sorted(view.At[from.Cell]))
                {
                    if (moved.Contains(rider.Id) || view.Has(rider, "tele") || view.Layer(rider) != view.Layer(from)) continue;
                    if (rider.IsText && policy.StackSwap && view.Has(to, "swap"))
                    {
                        var resident = Sorted(view.At[to.Cell]).FirstOrDefault(p => p.IsText && !moved.Contains(p.Id));
                        if (resident is not null)
                        {
                            board[resident.Id] = resident with { Row = from.Row, Col = from.Col };
                            moved.Add(resident.Id);
                        }
                    }
                    board[rider.Id] = rider with { Row = to.Row, Col = to.Col };
                    moved.Add(rider.Id);
                }
            }
        }
    }

    private void Produce(Dictionary<string, Piece> board, Policy policy, Action<Piece, string> create, HashSet<string>? eligible = null)
    {
        var view = new Effects(parser, board.Values);
        var sources = Sorted(board.Values.Where(p => eligible is null || eligible.Contains(p.Id)));
        foreach (var piece in sources.Where(p => !p.IsText))
        {
            var nouns = view.Applied[piece.Id].Where(law => law.Verb == "is" && Nouns.Contains(law.Target)).ToArray();
            var identities = nouns.Where(law => !law.Negated && law.Target == piece.Kind).ToArray();
            bool disputed = policy.ConditionalNot && identities.All(law => law.Cond is null) &&
                           nouns.Any(law => law.Cond is not null && (law.Negated || law.Subject.StartsWith("not ")));
            if (identities.Length > 0 && !disputed) continue;
            var kinds = view.Targets(piece, "is").Where(kind => Nouns.Contains(kind) && kind != piece.Kind)
                           .Order(StringComparer.Ordinal).ToArray();
            if (kinds.Length == 0) continue;
            board[piece.Id] = piece with { Kind = kinds[0] };
            foreach (var kind in kinds.Skip(1)) create(piece, kind);
        }
        foreach (var piece in sources)
            foreach (var kind in view.Targets(piece, "make").Order(StringComparer.Ordinal))
                if (!board.Values.Any(p => !p.IsText && p.Kind == kind && p.Cell == piece.Cell)) create(piece, kind);
    }

    private void Consume(Dictionary<string, Piece> board, Policy policy, Action<Piece, string> create)
    {
        var view = new Effects(parser, board.Values);
        var victims = new HashSet<string>();
        foreach (var group in view.At.Values)
            foreach (var a in group)
                foreach (var b in group)
                {
                    if (a.Id == b.Id) continue;
                    bool shared = view.Layer(a) == view.Layer(b);
                    if (shared && view.Has(a, "sink")) { victims.Add(a.Id); victims.Add(b.Id); }
                    if (shared && view.Has(a, "defeat") && view.Has(b, "you")) victims.Add(b.Id);
                    if ((shared || policy.HeatCross) && view.Has(a, "hot") && view.Has(b, "melt")) victims.Add(b.Id);
                    if (shared && view.Has(a, "open") && view.Has(b, "shut")) { victims.Add(a.Id); victims.Add(b.Id); }
                }
        var dead = victims.Order(StringComparer.Ordinal).Select(id => board[id]).ToArray();
        foreach (var piece in dead) board.Remove(piece.Id);
        foreach (var piece in dead)
            foreach (var kind in view.Targets(piece, "has").Order(StringComparer.Ordinal)) create(piece, kind);
    }

    public object[] EntityView(Piece[] pieces, Effects view) => Sorted(pieces)
        .Select(p => (object)new { p.Id, p.Kind, p.IsText, p.Row, p.Col, p.Dir, z = view.Layer(p) }).ToArray();

    public string Hash()
    {
        var view = View;
        var frame = new
        {
            entities = Sorted(Current.Pieces).Select(p => new
                { dir = p.Dir, id = p.Id, isText = p.IsText, kind = p.Kind, row = p.Row, col = p.Col, z = view.Layer(p) })
                .Select(p => new { p.col, p.dir, p.id, p.isText, p.kind, p.row, p.z }),
            levelId = Level.Id, phase = Current.Phase, ruleset = Level.Ruleset, stepCount = StepCount, undoDepth = StepCount,
        };
        return Convert.ToHexString(SHA256.HashData(JsonSerializer.SerializeToUtf8Bytes(frame, Desktop.Json))).ToLowerInvariant();
    }
}

sealed class Effects
{
    private readonly Dictionary<(string, string), HashSet<string>> targets = new();
    public Law[] Laws { get; }
    public Dictionary<(int, int), Piece[]> At { get; }
    public Dictionary<string, Law[]> Applied { get; } = new();

    public Effects(RuleParser parser, IEnumerable<Piece> source)
    {
        var pieces = source.ToArray();
        Laws = parser.Parse(pieces);
        At = pieces.GroupBy(p => p.Cell).ToDictionary(group => group.Key, group => group.ToArray());
        foreach (var piece in pieces)
        {
            var neighbors = At[piece.Cell].Where(p => p.Id != piece.Id).Select(p => p.Subject).ToHashSet();
            var active = Laws.Where(law =>
            {
                bool subject = law.Subject.StartsWith("not ") ? !piece.IsText && piece.Subject != law.Subject[4..]
                                                              : law.Subject == piece.Subject;
                return subject && (law.Cond is null || law.Cond.All(term =>
                    term.StartsWith("not ") ? !neighbors.Contains(term[4..]) : neighbors.Contains(term)));
            }).ToArray();
            Applied.Add(piece.Id, active);
            foreach (string verb in Engine.Verbs)
            {
                var allowed = active.Where(law => law.Verb == verb && !law.Negated).Select(law => law.Target).ToHashSet();
                if (piece.IsText && verb == "is") allowed.Add("push");
                foreach (var veto in active.Where(law => law.Verb == verb && law.Negated)) allowed.Remove(veto.Target);
                targets[(piece.Id, verb)] = allowed;
            }
        }
    }
    public IEnumerable<string> Targets(Piece piece, string verb) => targets[(piece.Id, verb)];
    public bool Has(Piece piece, string property) => targets[(piece.Id, "is")].Contains(property);
    public int Layer(Piece piece) => Has(piece, "float") ? 1 : 0;
}
