using RuleShift;
using RuleShiftKit;

sealed partial class Garden
{
    private static uint Mix(uint a, uint b, int n, int steps)
    {
        uint Channel(int bit) => (uint)((((int)(a >> bit) & 255) * (steps - n) +
            ((int)(b >> bit) & 255) * n) / steps) << bit;
        return Channel(0) | Channel(8) | Channel(16);
    }
    private static Box Inset(Box b, int n) => new(b.X+n, b.Y+n, b.W-n*2, b.H-n*2);
    private static Box Square(Box b)
    {
        int s = Math.Min(b.W, b.H);
        return new(b.X + (b.W-s)/2, b.Y + (b.H-s)/2, s, s);
    }

    private void Round(Box b, uint color, int radius = 6)
    {
        int r = Math.Min(radius, Math.Min(b.W, b.H) / 2);
        if (r <= 1) { d.Fill(b, color); return; }
        d.Fill(new(b.X, b.Y+r, b.W, b.H-2*r), color);
        for (int y = 0; y < r; y++)
        {
            int dx = r - (int)Math.Sqrt(r*r - (r-y-.5)*(r-y-.5));
            d.Fill(new(b.X+dx, b.Y+y, b.W-2*dx, 1), color);
            d.Fill(new(b.X+dx, b.Y+b.H-1-y, b.W-2*dx, 1), color);
        }
    }

    private void Panel(Box b, uint fill, uint rim, int r = 12)
    {
        Round(b, rim, r);
        Round(Inset(b, 1), fill, r-1);
    }

    private static uint Dye(string word) => word switch
    {
        "you" => 0xFFAD9D, "win" => 0xFFDB62,
        "hot" or "melt" or "defeat" or "sink" or "stop" or "shut" or "not" => 0xFFA18F,
        "is" or "has" or "make" or "and" or "on" => 0xC7B5FF,
        "float" or "tele" or "swap" or "move" => 0x89D7FF,
        "push" or "open" => 0xFFE092, _ => Mint,
    };

    private void Shine(int x, int y, int radius, uint color)
    {
        d.Fill(new(x-radius, y, 2*radius+1, 1), color);
        d.Fill(new(x, y-radius, 1, 2*radius+1), color);
        if (radius > 2) d.Fill(new(x-1, y-1, 3, 3), color);
    }

    private void Pond(Box b, int row, int col)
    {
        int x = b.X, y = b.Y, s = b.W;
        int seed = (313 * col + 149 * row + 53 * row * col + 37 * col * col + 41) % 1009;
        if (seed % 4 == 1) new Sprite(d, Inset(b, s/10), seed % 7 == 1).Lily(seed % 3 == 1);
        if (seed % 3 != 1)
        {
            int fx = x + s / 5 + seed % (s/2), fy = y + s/7 + seed % (s*2/3);
            d.Fill(new(fx, fy, 2+s/7, 2), 0x20506B);
            d.Fill(new(fx-s/10, fy+4, s/8, 1), 0x1B6270);
        }
        if (seed % 8 <= 1) Shine(x + s*3/4, y + s/5, s/18, seed % 3 == 1 ? 0xD4CA8Du : 0x4FA3A8u);
        else if (seed % 5 == 4) d.Fill(new(x + s/3, y + s/5, 2, 2), 0x5F97AB);
    }

    private void Floor(Box b, int row, int col, bool player)
    {
        bool light = ((row + col) & 1) == 0;
        var tile = Inset(b, 1);
        uint fill = player ? 0x347B79u : light ? 0x344E6Fu : 0x2D4667u;
        Round(tile, 0x172D49, 5);
        Round(tile with { H = tile.H - 3 }, player ? 0x70C8ABu : 0x476687u, 5);
        Round(tile with { Y = tile.Y+2, H = tile.H-5 }, fill, 5);
        if ((row*13+col*3) % 4 == 0)
        {
            d.Fill(new(b.X+b.W/4, b.Y+b.H/4, 3, 2), 0x4B6787);
            d.Fill(new(b.X+b.W/4+5, b.Y+b.H/4-4, 2, 2), 0x445E7F);
        }
        if (player)
        {
            int x = tile.X+2, y = tile.Y+2, s = tile.W-6, n = s/6;
            foreach (int a in new[] {0,1})
                foreach (int z in new[] {0,1})
                {
                    d.Fill(new(x+a*(s-n+2), y+z*(s-2), n, 2), Mint);
                    d.Fill(new(x+a*s, y+z*(s-n), 2, n), Mint);
                }
        }
    }

    private void Board(Box board, Effects view, HashSet<(int, int)> lit)
    {
        int size = board.W / 11;
        Panel(Inset(board, -11), 0x142841, 0x42617C, 14);
        Round(Inset(board, -6), 0x08192D, 10);
        uint water = Room.Ruleset == "season" ? 0x202748u : 0x112D49u;
        Round(Inset(board, -3), water, 9);
        for (int i = 0; i < 52; i++)
        {
            int t = i * board.H / 52;
            uint shade = Mix(water, Room.Ruleset == "season" ? 0x172D4Cu : 0x0C3646u, i, 52);
            d.Fill(new(board.X,board.Y+t,board.W,(i+1)*board.H/52-t),shade);
        }
        d.Mark("board", board);
        for (int row = 0; row < 9; row++)
            for (int col = 0; col < 11; col++)
            {
                var b = new Box(board.X+col*size, board.Y+row*size, size, size);
                int r = row, c = col;
                string name = $"cell:{row}:{col}";
                d.Mark(name, b);
                if (editing) commands.Add(name, () => Paint(r,c));
                var occupants = view.At.GetValueOrDefault((row,col));
                if (!Room.Walkable(row,col)) Pond(b,row,col);
                else Floor(b,row,col, occupants?.Any(p => view.Has(p,"you")) ?? false);
                if (occupants != null) Stack(b, occupants, view);
                if (lit.Contains((row,col)))
                {
                    d.Stroke(b, Sun);
                    d.Stroke(Inset(b,1), Sun);
                    d.Stroke(Inset(b,2), Cream);
                    d.Mark($"highlight:{row}:{col}", b);
                }
                if (Phase == "won" && occupants?.Any(p => view.Has(p, "you")) == true)
                {
                    d.Stroke(Inset(b,2),Sun);
                    Shine(b.X+5,b.Y+6,4,Sun);
                    Shine(b.X+size-7,b.Y+size-7,4,Sun);
                }
                if (editing && Over(b))
                {
                    d.Stroke(b, Mint); d.Stroke(Inset(b,1), Mint);
                }
            }
    }

    private void Stack(Box b, Piece[] pieces, Effects view)
    {
        var cell = Inset(b, b.W < 54 ? 2 : 4);
        if (pieces.Length == 1) { DrawPiece(cell, pieces[0], view); return; }
        // Reserve full width strips for lettering. Spread other residents on
        // a separate grid. The footer lists the complete stack on pointer-over.
        var words = pieces.Where(p => p.IsText).ToArray();
        var actors = pieces.Where(p => !p.IsText).OrderByDescending(view.Layer).ToArray();
        int cols = Math.Max(1, (int)Math.Ceiling(Math.Sqrt(actors.Length)));
        int rows = (actors.Length+cols-1) / cols;
        int h = Math.Max(1, cell.H / (words.Length+rows));
        for (int i = 0; i < words.Length; i++)
            DrawPiece(new(cell.X, cell.Y + Math.Min(i*h, cell.H-1), cell.W, h), words[i],view);
        if (actors.Length == 0) return;
        int baseY = cell.Y + Math.Min(words.Length*h, cell.H-1);
        int stride = Math.Max(1, (cell.Y+cell.H-baseY)/rows);
        for (int i = 0; i < actors.Length; i++)
        {
            int n = Math.Min(cols, actors.Length-(i/cols)*cols);
            var region = new Box(cell.X+(i%cols)*cell.W/n, baseY+(i/cols)*stride, cell.W/n, stride);
            DrawPiece(region, actors[i],view);
        }
    }

    private void DrawPiece(Box region, Piece p, Effects view)
    {
        if (p.IsText)
        {
            string word = p.Kind.ToUpperInvariant();
            uint color = Dye(p.Kind);
            int bevel = Math.Min(region.H/6, region.W < 45 ? 3 : 5);
            var face = region with { H = region.H-bevel };
            Round(region, Mix(color, Ink, 5, 10), 6);
            Round(face, color, 6);
            if (face.H > 13) d.Fill(new(face.X+5, face.Y+1, face.W-10, 2), Mix(color, 0xFFFFFF, 1, 2));
            int pad = region.W >= 50 ? 4 : 2;
            int font = Math.Clamp(face.W * 2 / 5, 10, 22);
            var ink = d.Text(word, new(face.X+pad,face.Y,face.W-2*pad,face.H), font, Ink, true, narrow:true);
            d.Mark("entity:"+p.Id, region, word, ink);
        }
        else
        {
            var art = Square(region);
            int size = art.W;
            if (size >= 18)
            {
                Round(new(art.X+size/7, art.Y+size*4/5, size*5/7, size/6), 0x172B45, 6);
                if (view.Layer(p) == 1)
                {
                    art = art with { H = size-3 };
                    d.Fill(new(art.X+size/4, art.Y+size-2, size/2, 2), 0x74DFF4);
                }
            }
            new Sprite(d, art, p.Dir == "left" && p.Kind == "momo").Draw(p.Kind);
            if (size >= 28 && (view.Has(p,"move") || (editing && tool == "turn")))
            {
                string arrow = p.Dir switch { "left" => "←", "right" => "→", "up" => "↑", _ => "↓" };
                int dim = size/3+4;
                var badge = new Box(art.X+size-dim,art.Y,dim,dim);
                Round(badge, Ink, 6);
                d.Text(arrow,badge,dim-2,Sun,true);
            }
            d.Mark("entity:"+p.Id, region, p.Kind);
        }
    }
}
