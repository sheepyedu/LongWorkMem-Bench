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
            group.Add(piece.Kind);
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

            // Subjects and targets fan out independently. For a given span, union
            // their alternatives instead of multiplying stacked words at each AND.
            // ON clauses are conjunctions, so their alternatives must stay separate.
            var memo = new Dictionary<(int, string[]), Dictionary<int, HashSet<string>>>();
            Dictionary<int, HashSet<string>> Options(int i, string[] accepted)
            {
                if (memo.TryGetValue((i, accepted), out var existing)) return existing;
                var spans = new Dictionary<int, HashSet<string>>();
                HashSet<string> Group(int end) => spans.TryGetValue(end, out var hit) ? hit : spans[end] = new();
                foreach (var (word, end) in Term(i, accepted))
                {
                    Group(end).Add(word);
                    if (!Contains(end, "and")) continue;
                    foreach (var (lastIndex, tail) in Options(end + 1, accepted))
                    {
                        Group(lastIndex).Add(word);
                        Group(lastIndex).UnionWith(tail);
                    }
                }
                return memo[(i, accepted)] = spans;
            }

            var phrases = new List<Phrase>();
            void Finish(int start, string[] subjects, string[]? conditions, int at)
            {
                foreach (string verb in Tokens(at, Engine.Verbs))
                    foreach (var (end, targets) in Options(at + 1, verb == "is" ? Engine.IsTargets : Engine.Nouns))
                        phrases.Add(new(start, end, subjects, conditions, verb, targets.Order(StringComparer.Ordinal).ToArray()));
            }
            for (int start = 0; start < cells.Length; start++)
            {
                foreach (var (end, alternatives) in Options(start, Engine.Subjects))
                {
                    var members = alternatives.Order(StringComparer.Ordinal).ToArray();
                    Finish(start, members, null, end);
                    if (Contains(end, "on"))
                        foreach (var (conditions, verb) in List(end + 1, Engine.Subjects))
                            Finish(start, members, conditions, verb);
                }
            }
            var ranges = phrases.Select(p => (p.Start, p.End)).Distinct().ToArray();
            var maximal = ranges.Where(r => !ranges.Any(s => s != r && s.Start <= r.Start && s.End >= r.End)).ToHashSet();
            foreach (var phrase in phrases)
            {
                if (!maximal.Contains((phrase.Start, phrase.End))) continue;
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
