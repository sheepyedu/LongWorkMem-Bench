using RuleShift;
using RuleShiftKit;

sealed partial class Garden
{
    private void Field(string name, Box b)
    {
        Panel(b, line.Selected && line.Focus ? 0x395678u : 0x0B1C31u, line.Focus ? Mint : Rim, 6);
        int count = Math.Max(10, (b.W-20)/8), start = Math.Clamp(line.Cursor-count+2,0,Math.Max(0,line.Value.Length-count));
        if (!line.Focus) start = 0;
        int end = Math.Min(start+count,line.Value.Length);
        string shown = line.Value[start..end].Replace('\n',' ').Replace('\r',' ').Replace('\t',' ');
        if (!line.Focus && end < line.Value.Length) shown += "…";
        if (line.Focus && !line.Selected) shown = shown.Insert(Math.Clamp(line.Cursor-start,0,shown.Length),"│");
        if (shown.Length == 0) shown = "Paste JSON here";
        d.Text(shown, Inset(b,7),14,line.Focus ? Cream : Muted,bold:false);
        d.Mark(name,b,line.Value);
        commands[name] = () => line.Focus = true;
    }

    private void Archive(Box side)
    {
        Panel(side,Night,Rim,12);
        var b = Inset(side,Compact ? 13 : 21);
        int x = b.X, y = b.Y, w = b.W, t = Math.Min(52,b.H/11);
        d.Text("SAVE  /  REPLAY",new(x,y,w,t),20,Sun);
        Lines("Paste a saved position or a recording. The file carries its own ruleset.",new(x,y+t,w,t*2-6),3,
              Compact ? 13 : 16,Cream);
        Field("field:save-json", new(x,y+3*t,w,t));
        var pair = new Box(x,y+4*t+7,w,t-5);
        Button("history:import","Load save",Slice(pair,0,2),() => RestoreText(line.Value),true,Mint);
        Button("history:replay","Play recording",Slice(pair,1,2),PlayAlbum,true,Sun);
        Button("history:watch","Watch step by step",pair with { Y = y+5*t+7 },() => Watch(line.Value));
        var clips = pair with { Y = y+6*t+7 };
        Button("history:copy","Copy save",Slice(clips,0,2),() => Copy());
        Button("history:record","Copy recording",Slice(clips,1,2),() => Copy(true));
        d.Fill(new(x,y+7*t+6,w,1),Rim);
        d.Text("QUICK SLOT",new(x,y+7*t+7,w,t-1),15,Mint);
        var local = pair with { Y = y+8*t+6 };
        Button("history:save","Save   F5",Slice(local,0,2),QuickSave);
        Button("history:load","Load   F9",Slice(local,1,2),QuickLoad);
        Lines("One local slot. Saving again replaces it. Press Esc to leave the field or close this panel.",
              new(x,y+9*t+10,w,t*2-10),3,Compact ? 12 : 14,Muted);
    }

    private void Palette(Box side)
    {
        Panel(side,Night,Rim,12);
        var b = Inset(side,Compact ? 11 : 17);
        int x = b.X, y = b.Y, w = b.W;
        int columnCount = 5, wordRows = (Engine.Words.Length+columnCount-1)/columnCount;
        int step = (b.H-94)/(wordRows+5);
        d.Mark("palette",side);
        d.Text("ROOM EDITOR",new(x,y,w/2,24),Compact ? 12 : 16,Sun);
        string selection = tool.ToUpperInvariant() + (armedText ? "  /  WORD" : "");
        d.Text(selection,new(x+w/2,y,w/2,24),14,Mint,true);
        y += 31;
        for (int i = 0; i < Engine.Nouns.Length; i++)
        {
            string key = Engine.Nouns[i];
            var box = Slice(new(x,y+i/4*step,w,step-4),i%4,4,4);
            bool selected = tool == key && !armedText;
            Panel(box,selected ? 0x317477u : 0x203957u,Over(box)||selected ? Mint : Rim,5);
            new Sprite(d,Square(Inset(box,1))).Draw(key);
            string id = $"palette:{key}:object";
            d.Mark(id,box,key);
            commands[id] = () => { tool = key; armedText = false; };
        }
        y += step*2+7;
        d.Text("WORD TILES",new(x,y,w,20),12,Muted);
        y += 24;
        for (int i = 0; i < Engine.Words.Length; i++)
        {
            string key = Engine.Words[i];
            var box = Slice(new(x,y+i/columnCount*step,w,step-4),i%columnCount,columnCount,4);
            bool selected = tool == key && armedText;
            uint color = Dye(key);
            Panel(box,selected ? color : 0x1C324Eu,Over(box)||selected ? Cream : Rim,5);
            string id = $"palette:{key}:text", name = key.ToUpperInvariant();
            var ink = d.Text(name, Inset(box,3),Compact ? 11 : 13,selected ? Ink : color,true,narrow:true);
            d.Mark(id,box,name,ink);
            commands[id] = () => { tool = key; armedText = true; };
        }
        y += step*wordRows+7;
        var tools = new Box(x,y,w,step-3);
        Button("editor:erase","Erase",Slice(tools,0,4),() => { tool = "erase"; armedText = false; },tool=="erase",Coral);
        Button("editor:terrain","Terrain",Slice(tools,1,4),() => { tool = "terrain"; armedText = false; },tool=="terrain");
        Button("editor:turn","Turn",Slice(tools,2,4),() => { tool = "turn"; armedText = false; },tool=="turn");
        Button("editor:clear","New",Slice(tools,3,4),() => Replace(new("new-room",
            Enumerable.Repeat("...........",9).ToArray(),[], Room.Ruleset)));
        y += step+5;
        d.Text("LEVEL JSON",new(x,y,w,20),12,Muted);
        var field = new Box(x,y+22,w,step+3);
        Field("field:level-json",field);
        if (b.Y+b.H-field.Y-field.H >= 19)
            d.Text("Select all   Ctrl+A     /     Paste   Ctrl+V",new(x,field.Y+field.H+3,w,19),13,Muted,bold:false);
    }
}
