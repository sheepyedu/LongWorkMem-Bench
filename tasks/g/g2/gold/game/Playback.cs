using System.Text.Json;
using RuleShift;
using RuleShiftKit;

sealed partial class Garden
{
    // A recording carries only initial rooms and input strings. Seeking backwards
    // replays a prefix so that even undo and restart commands remain reversible.
    private Album? film;
    private int reel, frame, rate = 1;
    private long nextStep;
    private bool running;
    private static readonly int[] Pace = [1000, 500, 250, 125];
    private static readonly string[] Labels = ["½×", "1×", "2×", "4×"];

    private static Album ReadAlbum(string text)
    {
        var pack = JsonSerializer.Deserialize<Album>(text, Desktop.Json);
        if (pack is not { Version: 1, Replays.Length: > 0 }) throw new ArgumentException("Invalid recording");
        foreach (var item in pack.Replays)
        {
            if (item is null) throw new ArgumentException("Missing recording");
            Engine.Validate(item.Level);
            Engine.CheckActions(item.Actions);
        }
        return pack;
    }

    private void PlayAlbum()
    {
        var pack = ReadAlbum(line.Value);
        var scratch = new Engine();
        foreach (var item in pack.Replays)
        {
            scratch.Load(item.Level);
            foreach (var action in item.Actions) scratch.Step(action);
        }
        game = scratch;
        suspended = null;
        ResetUi();
        notice = $"Played {pack.Replays.Length} recorded room(s)";
    }

    private void Watch(string text)
    {
        var pack = ReadAlbum(text);
        ResetUi();
        suspended = null;
        film = pack;
        Seek(0,0);
        Toggle();
    }

    private void Seek(int chapter, int through)
    {
        var item = film!.Replays[chapter];
        game.Load(item.Level);
        reel = chapter;
        for (frame = 0; frame < through; frame++) game.Step(item.Actions[frame]);
        page = 0;
        running = false;
    }

    private bool AtEnd => reel == film!.Replays.Length-1 && frame == film.Replays[reel].Actions.Length;

    private void Toggle()
    {
        if (AtEnd) Seek(0,0);
        running = !running;
        nextStep = Environment.TickCount64 + Pace[rate];
    }

    private void Advance()
    {
        var clip = film!.Replays[reel];
        if (frame < clip.Actions.Length)
        {
            game.Step(clip.Actions[frame++]);
            if (!muted) d.Tone(Phase == "won" ? 880 : 392);
        }
        else if (!AtEnd)
        {
            bool continuous = running;
            Seek(reel+1,0);
            running = continuous;
        }
        if (AtEnd) running = false;
        nextStep = Environment.TickCount64 + Pace[rate] * (Phase == "won" ? 3 : 1);
    }

    private void Rewind()
    {
        if (frame > 0) Seek(reel,frame-1);
        else if (reel > 0) Seek(reel-1,film!.Replays[reel-1].Actions.Length);
        else running = false;
    }

    public bool Update()
    {
        if (film == null || !running || Environment.TickCount64 < nextStep) return false;
        Advance();
        return true;
    }

    private void TakeOver()
    {
        ResetUi();
        notice = "You have control";
    }

    private void FilmKey(string key)
    {
        switch (key)
        {
            case "left": Rewind(); break;
            case "right": running = false; Advance(); break;
            case "up": Seek(Math.Max(0,reel-1),0); break;
            case "down": Seek(Math.Min(film!.Replays.Length-1,reel+1),0); break;
            case "space": Toggle(); break;
            case "escape": case "return": TakeOver(); break;
        }
    }

    private void FilmPanel(Box b)
    {
        var item = film!.Replays[reel];
        int x = b.X, y = b.Y, w = b.W;
        string title = $"REEL    {reel+1:00} / {film.Replays.Length:00}";
        d.Text(title,new(x,y,w/2,25),Compact ? 12 : 15,Cream);
        string next = frame == item.Actions.Length ? "End" : "Next   " + item.Actions[frame].ToUpperInvariant();
        d.Text(next,new(x+w/2,y,w/2,25),Compact ? 12 : 15,Sky,true);
        int end = item.Actions.Length;
        var track = new Box(x,y+31,w,5);
        Round(track,Rim);
        if (frame != 0) Round(track with { W = Math.Max(4,w*frame/end) },Sun);
        var row = new Box(x,y+45,w,b.H-46);
        Button("film:previous","I‹",Slice(row,0,4),() => Seek(Math.Max(0,reel-1),0));
        Button("film:pause",running ? "Pause" : AtEnd ? "Replay" : "Play", Slice(row,1,4),Toggle,true,Sun);
        Button("film:speed",Labels[rate],Slice(row,2,4),() => rate=(rate+1)%Pace.Length);
        Button("film:next","›I",Slice(row,3,4),() => Seek(Math.Min(film.Replays.Length-1,reel+1),0));
    }
}
