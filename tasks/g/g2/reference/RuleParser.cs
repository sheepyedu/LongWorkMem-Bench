using System.Text.Json;
using RuleShiftKit;

namespace RuleShift;

sealed class RuleParser
{
    private static readonly int[][][] Strips = Enumerable.Range(0, 9)
        .Select(r => Enumerable.Range(0, 11).Select(c => new[] { r, c }).ToArray())
        .Concat(Enumerable.Range(0, 11)
        .Select(c => Enumerable.Range(0, 9).Select(r => new[] { r, c }).ToArray())).ToArray();
    private string? last;
    private Law[] cached = [];
    public bool AllWords { get; set; } = true;
    private record Phrase(int Start, int End, string[] Subjects, string[]? Conditions, string Verb, string[] Targets);

    public Law[] Parse(IEnumerable<Piece> pieces)
    {
        var words = pieces.Where(p => p.IsText).ToArray();
        var stamp = string.Join('|', words.Select(w => $"{w.Row}:{w.Col}:{w.Kind}").Order(StringComparer.Ordinal));
        if (last == stamp) return cached;
        var tiles = new Dictionary<(int, int), HashSet<string>>();
        foreach (var piece in words)
        {
            if (!tiles.TryGetValue(piece.Cell, out var group)) tiles.Add(piece.Cell, group = new());
            if (AllWords || group.Count == 0) group.Add(piece.Kind);
        }
        var result = new Dictionary<string, Law>();
        foreach (var cells in Strips)
        {
            IEnumerable<string> Tokens(int i, string[] accepted) =>
                i < cells.Length && tiles.TryGetValue((cells[i][0], cells[i][1]), out var group)
                ? group.Where(accepted.Contains).Order(StringComparer.Ordinal) : [];

            bool Contains(int i, string token) =>
                i < cells.Length && tiles.TryGetValue((cells[i][0], cells[i][1]), out var group) && group.Contains(token);

            IEnumerable<(string Term, int End)> Term(int i, string[] accepted)
            {
                foreach (var word in Tokens(i, accepted)) yield return (word, i + 1);
                if (Contains(i, "not"))
                    foreach (var word in Tokens(i + 1, accepted)) yield return ("not " + word, i + 2);
            }

            IEnumerable<(string[] Terms, int End)> List(int i, string[] accepted)
            {
                foreach (var (word, end) in Term(i, accepted))
                {
                    yield return ([word], end);
                    if (Contains(end, "and"))
                        foreach (var (more, lastIndex) in List(end + 1, accepted))
                            yield return ([word, .. more], lastIndex);
                }
            }

            var phrases = new List<Phrase>();
            void Finish(int start, string[] subjects, string[]? conditions, int at)
            {
                foreach (string verb in Tokens(at, Engine.Verbs))
                    foreach (var (targets, end) in List(at + 1, verb == "is" ? Engine.IsTargets : Engine.Nouns))
                        phrases.Add(new(start, end, subjects, conditions, verb, targets));
            }
            for (int start = 0; start < cells.Length; start++)
            {
                foreach (var (members, end) in List(start, Engine.Subjects))
                {
                    Finish(start, members, null, end);
                    if (Contains(end, "on"))
                        foreach (var (conditions, verb) in List(end + 1, Engine.Subjects))
                            Finish(start, members, conditions, verb);
                }
            }
            foreach (var phrase in phrases)
            {
                if (phrases.Any(other => other.Start <= phrase.Start && other.End >= phrase.End &&
                                         (other.Start != phrase.Start || other.End != phrase.End))) continue;
                foreach (string subject in phrase.Subjects)
                    foreach (string raw in phrase.Targets)
                    {
                        bool negated = raw.StartsWith("not ");
                        var law = new Law(subject, phrase.Conditions, phrase.Verb, negated ? raw[4..] : raw,
                                          negated, cells[phrase.Start..phrase.End]);
                        result.TryAdd(JsonSerializer.Serialize(law, Desktop.Json), law);
                    }
            }
        }
        last = stamp;
        cached = result.Values.ToArray();
        return cached;
    }
}
