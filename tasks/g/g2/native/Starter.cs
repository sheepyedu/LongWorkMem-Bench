using RuleShiftKit;

using var desktop = new Desktop(args);
desktop.Run(
    view =>
    {
        view.Clear(0x20252B);
        view.Text("RULESHIFT", new Box(24, 24, 320, 44), 32, 0xF1D6A6);
        view.Text("Build the first room here.", new Box(24, 80, 320, 24), 16, 0xBBC9C6);
    },
    input => { },
    (op, value) => op == "getState" ? new {
        levelId = "", phase = "menu", ruleset = "classic", rows = 9, cols = 11, stepCount = 0,
        undoDepth = 0, muted = false, entities = Array.Empty<object>(), activeRules = Array.Empty<object>(),
        levels = Array.Empty<string>(), customLevels = Array.Empty<string>(),
    } : throw new InvalidOperationException("Implement the requested game operation."));
