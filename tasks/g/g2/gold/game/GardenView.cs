using System.Text.Json;
using RuleShift;
using RuleShiftKit;

sealed partial class Garden
{
    private const uint Ink = 0x0E1C32, Cream = 0xFFF3D7, Muted = 0xA3B9CF, Mint = 0x88EAC9, Sun = 0xFFDB7D,
        Coral = 0xFF9E88, Rim = 0x304665, Night = 0x142640, Sky = 0x9FD4F5;
    private bool Compact => d.Width < 1080 || d.Height < 720;
    private bool Over(Box b) => b.Contains(d.MouseX, d.MouseY);
    private static Box Slice(Box b, int i, int count, int gap = 6)
    {
        int x = i*(b.W+gap)/count;
        return new(b.X+x, b.Y, (i+1)*(b.W+gap)/count-x-gap, b.H);
    }

    private void Button(string id, string label, Box b, Action action,
                        bool selected = false, uint accent = Mint, int size = 14)
    {
        bool hover = Over(b);
        uint bg = selected ? accent : hover ? 0x324D6Au : 0x1A304Cu;
        Panel(b, bg, selected ? accent : hover ? Mint : Rim, Math.Min(9, b.H/4));
        var ink = d.Text(label, Inset(b, 3), Compact ? Math.Min(size, 12) : size, selected ? Ink : Cream, true);
        d.Mark(id, b, label, ink);
        commands[id] = action;
    }

    public void Draw(Desktop desk)
    {
        commands.Clear();
        int w = d.Width, h = d.Height;
        int edge = Compact ? 20 : 35, gap = Compact ? 26 : 40;
        int top = Compact ? 82 : 99, bottom = h-(Compact ? 78 : 91);
        int size = Math.Min((bottom-top)/9, (w-2*edge-gap-(Compact ? 245 : 342))/11);
        int room = Math.Min(w-edge*2, 11*size+gap+480);
        int x = (w-room)/2;
        var board = new Box(x, top+(bottom-top-9*size)/2, 11*size, 9*size);
        int sideX = x+board.W+gap;
        var side = new Box(sideX, top-10, x+room-sideX, bottom-top+20);
        var bar = new Box(x, bottom+29, room, h-bottom-47);
        d.Clear(0x0C182D);
        for (int i = 0; i < 40; i++)
            d.Fill(new(0, h*i/40, w, h/40+1), Mix(0x101D36,0x091527,i,40));
        Header(new(x-8,0,room+8,top-20));
        var view = Laws;
        var lit = new HashSet<(int, int)>();
        if (editing) Palette(side);
        else if (history) Archive(side);
        else RoomPanel(side, view, lit);
        Board(board, view, lit);
        Footer(bar, board, side, view);
    }

    private void Header(Box b)
    {
        int s = Compact ? 47 : 58;
        var logo = new Box(b.X,b.Y+(b.H-s)/2,s,s);
        new Sprite(d,logo).Draw("momo");
        int tx = b.X+s+(Compact ? 5 : 9), brandW = Compact ? 138 : 185;
        var title = new Box(tx, b.Y+b.H/2-(Compact ? 22 : 30), brandW, Compact ? 30 : 40);
        d.Text("RuleShift", title, Compact ? 24 : 34, Cream);
        d.Text("N I G H T    G A R D E N", new(tx+2,title.Y+title.H,brandW,Compact ? 13 : 17),Compact ? 10 : 12, Mint);
        d.Mark("start", new(b.X,b.Y,s+brandW,b.H), "RuleShift");
        commands["start"] = () => Select(0);
        int bw = Compact ? 74 : 106, bh = Compact ? 33 : 39, y = (b.H-bh)/2;
        var right = new Box(b.X+b.W-4*bw-18,y,4*bw+18,bh);
        if (film != null)
        {
            d.Text("PLAYBACK   /   " + Room.Ruleset.ToUpperInvariant(),
                new(tx+brandW+10,y,right.X-tx-brandW-20,bh),15,Mint,true);
            Button("film:exit","Take control",Slice(right,0,2),TakeOver,true,Mint);
            Button("film:sound",muted ? "Sound off" : "Sound on",Slice(right,1,2),Sound);
            return;
        }
        Button("editor",editing ? "Done" : suspended != null ? "Back to edit" : "Editor",Slice(right,0,4),Editor,editing);
        Button("import", history ? "Close" : "Import", Slice(right,1,4),Import,history);
        Button("export", "Export", Slice(right,2,4),() => Copy());
        Button("mute", muted ? "Sound off" : "Sound on", Slice(right,3,4), Sound);
        int mw = Math.Min(2*bw+6, right.X-tx-brandW-16);
        var split = new Box((tx+brandW+right.X-mw)/2,y,mw,bh);
        Button("mode:classic","Classic",Slice(split,0,2),() => ChooseMode("classic"), Room.Ruleset=="classic",Mint);
        Button("mode:season","Season",Slice(split,1,2),() => ChooseMode("season"),Room.Ruleset=="season",Sun);
        d.Fill(new(b.X+8,b.H,b.W-8,1),0x263957);
    }

    private void Sound()
    {
        Write("muted",(!muted).ToString().ToLowerInvariant());
        muted = !muted;
        if (!muted) d.Tone(523);
    }

    private static string TextOf(JsonElement? meta, string field, string fallback)
    {
        string source = meta is { ValueKind: JsonValueKind.Object } data &&
            data.TryGetProperty(field, out var text) && text.ValueKind == JsonValueKind.String
            ? text.GetString() ?? "" : "";
        var line = new string(source.Take(220).Select(c => char.IsControl(c) ? ' ' : c).ToArray()).Trim();
        return line.Length == 0 ? fallback : line;
    }

    private void Lines(string copy, Box bounds, int maxLines, int size, uint color)
    {
        int columns = Math.Max(16, (int)(bounds.W / (.56*size)));
        int stride = bounds.H / maxLines;
        for (int i = 0; i < maxLines && copy.Length > 0; i++)
        {
            int end = copy.Length;
            if (end > columns && i+1 < maxLines)
            {
                end = copy.LastIndexOf(' ',columns);
                if (end < 1) end = columns;
            }
            d.Text(copy[..end], new(bounds.X,bounds.Y+i*stride,bounds.W,stride), size, color, bold:false);
            copy = copy[end..].TrimStart();
        }
    }

    // A tiny landscape drawn behind the chapter title. Its horizon is
    // continuous at any window width. Change the sky as the player advances.
    private void Landscape(Box b)
    {
        int x = b.X, y = b.Y, w = b.W, h = b.H;
        uint twilight = Room.Ruleset == "season" ? 0x88456Au : Index is 3 or 4 ? 0x176181u : 0x335877u;
        for (int i = 0; i < h; i++)
            d.Fill(new(x,y+i,w,1), Mix(0x1C3055,twilight,i,h));
        int r = h*16/100, mx = x+w-h*56/100, my = y+h*35/100;
        for (int i = 1; i < w/6; i++)
        {
            int sx = x+7+(157*i+i*i)%(w-15), sy = y+5+(83*i+11*i*i)%(h*6/10);
            if (sx < x + w*68/100 && sy > y+h/6) continue;
            if (i % 11 == 0) Shine(sx,sy,3,0xF9DBA3);
            else d.Fill(new(sx,sy,i%3==1 ? 2 : 1, 1),0x98ACCD);
        }
        d.Circle(mx,my,r+4,0x72658A); d.Circle(mx,my,r+1,0xD59086); d.Circle(mx,my,r,Sun);
        d.Circle(mx-r/4,my-r/5,r*3/4,0xFFE8A2);
        for (int layer = 0; layer < 3; layer++)
        {
            uint c = layer switch { 0 => 0x3B517A, 1 => 0x263D64, _ => 0x182C49 };
            for (int i = 0; i < w; i += 3)
            {
                double ridge = Math.Abs(Math.Sin(i*0.022+layer*4) + .42*Math.Sin(i*.064-layer));
                int rise = (int)(h * (.22-.049*layer + ridge*.13));
                if (i < w*55/100) rise = Math.Min(rise,h/6);
                d.Fill(new(x+i,y+h-rise,Math.Min(w-i,3),rise),c);
            }
        }
        for (int i = 0; i < 20; i++)
        {
            int u = x+w-4-(i*29)%(w/3), ht = h*(14+(i*151)%40)/100;
            if (Math.Abs(u-mx)<r) ht/=2;
            uint tree = i%2==0 ? 0x0E273Fu : 0x132C47u;
            for (int z = 0; z < 3; z++)
                for (int j = 0; j < ht*4/10; j+=2)
                {
                    int dx = j/3+1;
                    d.Fill(new(u-dx,y+h-ht+z*ht/4+j,Math.Min(2*dx+1,x+w-u+dx),2),tree);
                }
        }
        for (int i = 0; i < w*72/100; i+=2)
        {
            int cover = i < w*.40 ? h : (int)((w*.72-i)*h/(.32*w));
            d.Fill(new(x+i,y+h-cover,2,cover),Mix(0x1C3055,0x243E61,i,w));
        }
        for (int i = 1; i < 7; i++) d.Fill(new(x+i*w/14,y+h-4-i%3*2,2,2), 0x7084A1);
    }

    private void RoomPanel(Box b, Effects view, HashSet<(int,int)> lit)
    {
        bool tight = Compact || b.W < 320;
        int pad = tight ? 11 : 17, x = b.X+pad, w = b.W-pad*2;
        int hero = tight ? 79 : 108;
        Panel(b,Night,Rim,13);
        var art = new Box(b.X+4,b.Y+5,b.W-8,hero);
        Landscape(art);
        string chapter = Index switch { -1 => "WORKSHOP", <=2 => "LESSON", <=4 => "LAB", _ => "CHALLENGE" };
        string caption = Index < 0 ? chapter : $"{chapter}   /   {Index+1:00}";
        d.Text(caption, new(x,b.Y+hero/5,w*2/3,19),tight ? 11 : 13,Sun);
        var title = new Box(x, b.Y+hero*43/100,w*68/100,hero*38/100);
        d.Text(TextOf(Room.Meta,"title",Room.Id), title, tight ? 21 : 28, Cream);

        var tabs = new Box(x,b.Y+hero+16,w,tight ? 28 : 35);
        for (int i = 0; film == null && i < book.Count; i++)
        {
            int n = i;
            var a = Slice(tabs,i,book.Count,tight ? 4 : 7);
            Button("level:"+book[i].Id,$"{i+1:00}",a,() => Select(n),i==Index,
                book[i].Ruleset == "season" ? Sun : Mint);
            string mode = book[i].Ruleset=="season" ? "season" : Room.Ruleset;
            if (i != Index && best.ContainsKey(book[i].Id+"."+mode))
                d.Fill(new(a.X+a.W/2-5,a.Y+a.H-4,10,2),Mint);
        }
        int y = tabs.Y+tabs.H+(tight ? 7 : 12);
        var hint = new Box(x,y,w,tight ? 52 : 58);
        string help = TextOf(Room.Meta,"hint","Read the rules. Push letters into line to change what happens on the next turn.");
        if (film != null) FilmPanel(new(x,tabs.Y,w,hint.Y+hint.H-tabs.Y));
        else if (Phase == "won" || Phase == "stalled")
        {
            bool won = Phase == "won";
            Button("advance", won ? suspended != null ? "Solved!    Back to edit" : Index == book.Count-1 ?
                "Garden complete    /    Play again" : "Solved!    Next room   →" : "No YOU left    /    Undo [Z]",
                Inset(hint,4),() => { if (won) Next(); else Act("undo"); },true,won ? Sun : Coral,17);
        }
        else
        {
            var hover = Enumerable.Range(0,book.Count).FirstOrDefault(i => Over(Slice(tabs,i,book.Count,tight ? 4 : 7)),-1);
            if (hover >= 0 && hover != Index) help = $"Room {hover+1}   •   {book[hover].Title}     /     {book[hover].Ruleset.ToUpperInvariant()}";
            Lines(help,hint,3,tight ? 13 : 16,0xCCDBE6);
        }
        int start = hint.Y+hint.H+(tight ? 5 : 10);
        var hud = new Box(x,start,w,b.Y+b.H-start-pad);
        d.Mark("rules-hud",hud);
        d.Fill(new(x,start,w,1),Rim);
        int nLaws = view.Laws.Length, lineHeight = tight ? 25 : 32;
        int header = tight ? 33 : 42;
        int perPage = Math.Max(1, (hud.H-header)/lineHeight);
        int pages = Math.Max(1,(nLaws+perPage-1)/perPage);
        page = Math.Clamp(page,0,pages-1);
        d.Text($"LIVE RULES    /    {nLaws:00}",new(x+1,start,w*2/3,header),tight ? 11 : 13,Mint);
        if (pages > 1)
        {
            var scroll = new Box(x+w-71,start+4,71,header-8);
            Button("rules:prev","‹",Slice(scroll,0,2),() => page=(page+pages-1)%pages);
            Button("rules:next","›",Slice(scroll,1,2),() => page=(page+1)%pages);
        }
        else if (!tight) d.Text("Hover to trace",new(x+w-107,start,107,header),13,Muted,bold:false);
        int step = Math.Min(tight ? 37 : 47,(hud.H-header)/Math.Max(1,nLaws));
        step = Math.Max(lineHeight, step);
        if (nLaws == 0) d.Text("No complete phrases",new(x,start+header,w,step),14,Muted);
        for (int i = page*perPage; i < Math.Min(nLaws,(page+1)*perPage); i++)
        {
            var law = view.Laws[i];
            string cond = law.Cond == null ? "" : " on " + string.Join(" and ",law.Cond);
            string text = $"{law.Subject}{cond} {law.Verb} {(law.Negated ? "not " : "")}{law.Target}".ToUpperInvariant();
            var slot = new Box(x,start+header+(i%perPage)*step,w,step-3);
            bool focus = Over(slot);
            if (focus) foreach (var at in law.Cells) lit.Add((at[0],at[1]));
            Round(slot,focus ? 0x345572u : i%2==0 ? 0x1B314Fu : 0x192E49u,6);
            int s = Math.Min(slot.H,33);
            var icon = new Box(x+5,slot.Y+(slot.H-s)/2,s,s);
            if (law.Subject == "text") d.Text("T",icon,15,Mint,true);
            else new Sprite(d,icon).Draw(law.Subject.Replace("not ",""));
            d.Text(text,new(x+s+11,slot.Y,w-s-25,slot.H),tight ? 12 : 15,focus ? Cream : Dye(law.Target));
            d.Mark($"active-rule:{i}",slot,text);
            Round(new(x+w-10,slot.Y+slot.H/2-3,5,6),focus ? Sun : Dye(law.Target),2);
        }
        if (pages == 1 && hud.H-header-step*nLaws > 48)
        {
            int yy = b.Y+b.H-pad-30;
            d.Fill(new(x,yy-9,w,1),Rim);
            d.Text($"{view.At.Count} occupied cells",new(x,yy,w/2,30),tight ? 11 : 14,Muted,bold:false);
            string record = best.TryGetValue(RecordKey, out int score) ? $"Best   {score} moves" : "No record yet";
            d.Text(record,new(x+w*56/100,yy,w*44/100,30),tight ? 11 : 14,Sun,true);
        }
    }

    private void Footer(Box b, Box board, Box side, Effects view)
    {
        d.Mark("controls", b);
        var row = new Box(side.X,b.Y,side.W,b.H);
        if (film != null)
        {
            Button("film:back","← Back",Slice(row,0,3),Rewind);
            Button("film:forward","Step →",Slice(row,1,3),() => { running = false; Advance(); });
            Button("film:reset","Rewind",Slice(row,2,3),() => Seek(reel,0));
        }
        else if (editing)
        {
            Button("edit:undo","Undo   Z",Slice(row,0,3),() => Revert(false));
            Button("edit:redo","Redo   Y",Slice(row,1,3),() => Revert(true));
            Button("editor:playtest","Play draft",Slice(row,2,3),PlayDraft,true,Sun);
        }
        else
        {
            Button("undo","Undo   Z",Slice(row,0,3),() => Act("undo"));
            Button("wait","Wait   Space",Slice(row,1,3),() => Act("wait"));
            Button("restart","Restart   R",Slice(row,2,3),() => Act("restart"));
        }
        var result = new Box(b.X,b.Y,Compact ? 85 : 112,b.H);
        uint status = Phase switch { "won" => Sun, "stalled" => Coral, "editor" => Sky, _ => Mint };
        Panel(result,0x172D43,0x365369,8);
        string name = Phase.ToUpperInvariant();
        d.Text(name,result,Compact ? 12 : 14,status,true);
        d.Mark("result",result,name);
        int xx = result.X+result.W+15;
        string tally = editing ? $"{Residents.Length} pieces" : $"{game.StepCount:00} moves";
        d.Text(tally,new(xx,b.Y,Compact ? 80 : 118,b.H),Compact ? 14 : 18,Cream);
        xx += Compact ? 94 : 130;
        string info = editing ? "Click to paint   /   E to return" : "Arrows or WASD to move   •   E to edit";
        if (board.Contains(d.MouseX,d.MouseY))
        {
            var at = ((d.MouseY-board.Y)/(board.H/9),(d.MouseX-board.X)/(board.W/11));
            if (view.At.TryGetValue(at, out var stack))
                info = string.Join("   +   ", stack.Take(8).Select(p =>
                    (p.IsText ? "“"+p.Kind.ToUpperInvariant()+"”" : p.Kind) + (view.Layer(p)==1 ? " ↑" : ""))) +
                    (stack.Length > 8 ? $"  +{stack.Length-8}" : "");
        }
        if (film != null)
        {
            var actions = film.Replays[reel].Actions;
            string command = frame == 0 ? "Ready" : actions[frame-1].ToUpperInvariant();
            info = $"{frame:00} / {actions.Length:00}     {command}    •    Space to {(running ? "pause" : "play")}";
        }
        if (!string.IsNullOrEmpty(notice)) info = notice;
        d.Fill(new(xx-9,b.Y+6,1,b.H-12),Rim);
        int spare = editing || film != null ? 0 : Compact ? 61 : 83;
        d.Text(info,new(xx+4,b.Y,b.X+board.W-xx-4-spare,b.H),Compact ? 13 : 16,notice.Length>0 ? Sun : Muted,bold:false);
        if (spare > 0)
        {
            long t = ((finishedAt ?? Environment.TickCount64)-turnStart)/1000;
            var clock = new Box(b.X+board.W-spare+6,b.Y,spare-6,b.H);
            d.Text($"{t/60:00}∶{t%60:00}",clock,Compact ? 13 : 16,Sky,true);
        }
    }
}
