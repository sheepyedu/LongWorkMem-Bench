using RuleShiftKit;

// Every sprite is drawn in a local 32 × 32 coordinate system, including the
// small copies in the legend and editor. Nothing here loads a bitmap or font.
readonly struct Sprite(Desktop d, Box area, bool mirror = false)
{
    private int X(int n) => area.X + ((mirror ? 32 - n : n) * area.W + 16) / 32;
    private int Y(int n) => area.Y + (n * area.H + 16) / 32;
    private void P(int x, int y, int w, int h, uint c)
    {
        int left = X(x), right = X(x + w);
        d.Fill(new(Math.Min(left, right), Y(y), Math.Max(1, Math.Abs(right - left)), Math.Max(1, Y(y+h)-Y(y))), c);
    }
    private void Pill(int x, int y, int w, int h, int r, uint c)
    {
        P(x+r, y, w-r*2, h, c);
        P(x, y+r, w, h-r*2, c);
        if (r > 1) P(x+1, y+1, w-2, h-2, c);
        if (r > 3) P(x+2, y, w-4, h, c);
    }

    private const uint Edge = 0x091830, Frost = 0xFFFADE, White = 0xFFFFFF;
    public void Draw(string kind)
    {
        switch (kind)
        {
            case "momo": Momo(); break;
            case "stone": Stone(); break;
            case "wall": Bricks(); break;
            case "banner": Flag(); break;
            case "key": Key(); break;
            case "pool": Pool(); break;
            case "ember": Ember(); break;
            case "gate": Gate(); break;
        }
    }

    private void Momo()
    {
        // Sprout, cream down, apricot scarf and two little boots.
        P(14, 4, 4, 8, Edge);
        P(6, 1, 7, 5, Edge); P(9, 3, 7, 5, Edge);
        P(7, 2, 5, 2, 0xDBFF94); P(10, 4, 5, 2, 0x6ECF83);
        P(17, 3, 8, 5, Edge); P(20, 1, 6, 5, Edge);
        P(20, 2, 5, 3, 0xA0F879); P(17, 5, 6, 2, 0x4CC788);
        P(15, 6, 2, 4, 0x8BE581);
        P(1, 22, 10, 4, Edge); P(3, 20, 7, 4, 0xFC694D);
        P(2, 22, 5, 2, 0xFFD056);
        Pill(6, 26, 9, 5, 1, Edge); Pill(18, 26, 9, 5, 1, Edge);
        P(8, 28, 5, 2, 0xFFA459); P(20, 28, 5, 2, 0xFFA459);
        Pill(5, 18, 23, 11, 3, Edge);
        Pill(7, 19, 19, 9, 2, 0x92C6D5);
        P(12, 23, 11, 4, Frost); P(12, 25, 4, 2, 0xFFD687);
        Pill(3, 8, 26, 16, 3, Edge);
        P(6, 7, 20, 15, Edge); P(8, 6, 5, 3, Edge); P(22, 6, 5, 5, Edge);
        Pill(5, 10, 22, 12, 3, 0xBEDDE2);
        Pill(6, 9, 21, 11, 2, Frost);
        P(8, 8, 3, 2, Frost); P(23, 8, 2, 3, Frost);
        P(8, 11, 5, 2, White); P(9, 14, 2, 4, 0xFFD7AB);
        P(12, 13, 3, 5, Edge); P(22, 13, 3, 5, Edge);
        P(12, 13, 1, 1, White); P(22, 13, 1, 1, White);
        P(9, 18, 4, 2, 0xFF967C); P(23, 18, 3, 2, 0xFF967C);
        P(17, 16, 3, 2, 0xE99146); P(18, 18, 1, 1, 0xCD6339);
        P(8, 22, 17, 2, 0xFF7353); P(10, 22, 5, 1, 0xFFDD64);
        P(6, 24, 4, 3, 0xFF8255);
    }

    private void Stone()
    {
        Pill(3, 12, 26, 17, 3, Edge); Pill(7, 7, 18, 19, 3, Edge);
        P(10, 5, 11, 6, Edge); P(25, 15, 5, 10, Edge);
        Pill(5, 13, 22, 14, 2, 0x52669B); P(8, 10, 17, 12, 0x839AD0);
        P(10, 8, 11, 10, 0xABC0E7); P(12, 7, 7, 2, 0xD7E9FF);
        P(7, 12, 6, 8, 0xBBD6F7); P(10, 10, 5, 2, 0xE3F3FF);
        P(5, 16, 4, 6, 0x93A9DC); P(12, 16, 11, 7, 0x8092C6);
        P(19, 12, 2, 5, 0x5369A6); P(16, 15, 4, 2, 0x5369A6);
        P(16, 17, 2, 3, 0x5369A6); P(22, 20, 3, 4, 0x435181);
        P(14, 24, 10, 2, 0x444F7A); P(17, 26, 7, 1, 0x354472);
        P(7, 22, 4, 2, 0x90A9DB); P(22, 10, 2, 2, 0xD3DFFF);
    }

    private void Bricks()
    {
        Pill(2, 5, 28, 25, 2, Edge);
        for (int row = 0; row < 3; row++)
        {
            int y = 6 + row * 8, split = row == 1 ? 20 : 12;
            Brick(4, y, split - 4); Brick(split + 1, y, 27 - split);
        }
        P(4, 4, 22, 3, 0x35957F); P(6, 3, 11, 3, 0x65CE86);
        P(9, 2, 4, 2, 0xB8EC83); P(18, 4, 7, 2, 0x9CE290);
        P(6, 6, 3, 4, 0x60CD85); P(9, 6, 3, 2, 0x339B7F);
        P(22, 5, 3, 6, 0x428F6D); P(22, 7, 2, 2, 0x97E598);
        P(19, 4, 2, 2, 0xFFE58D);
    }
    private void Brick(int x, int y, int w)
    {
        P(x, y, w, 7, 0x334969); P(x, y, w-1, 5, 0x527291);
        P(x+1, y, w-2, 1, 0x88A6B6); P(x+2, y+3, 2, 1, 0x7998AC);
    }

    private void Flag()
    {
        Pill(4, 25, 17, 5, 1, Edge); P(6, 26, 12, 2, 0xD68847);
        P(9, 3, 4, 24, Edge); P(10, 5, 2, 21, 0xFFE584);
        P(8, 2, 6, 5, Edge); P(9, 3, 4, 3, 0xFFBC32); P(10, 3, 2, 1, Frost);
        P(12, 6, 10, 13, Edge); P(19, 8, 11, 13, Edge);
        P(13, 7, 8, 11, 0xFFB626); P(20, 9, 9, 11, 0xFF8B35);
        P(22, 10, 7, 7, 0xFFD543); P(13, 7, 7, 2, 0xFFFFA5);
        P(13, 9, 6, 6, 0xFFDA35); P(17, 10, 1, 5, White); P(15, 12, 5, 1, White);
        P(24, 4, 1, 3, 0xFFF19D); P(23, 5, 3, 1, 0xFFF19D);
        P(3, 15, 1, 5, 0xFFE460); P(1, 17, 5, 1, 0xFFE460);
        P(23, 24, 3, 3, 0xFFFFA5);
    }

    private void Key()
    {
        Pill(2, 5, 16, 16, 3, Edge); P(13, 13, 9, 9, Edge);
        P(17, 17, 9, 9, Edge); P(21, 21, 9, 8, Edge);
        Pill(4, 7, 12, 12, 3, 0xF1A03B);
        P(6, 7, 8, 9, 0xFFDA62); P(4, 10, 12, 4, 0xFFDA62);
        P(7, 10, 6, 6, Edge); P(8, 11, 4, 4, 0x355078);
        P(6, 8, 5, 2, 0xFFF8CF);
        for (int k = 0; k < 4; k++)
        {
            P(13+k*3, 15+k*3, 5, 4, 0xE38B2A);
            P(14+k*3, 14+k*3, 5, 4, 0xFFDA56);
            P(15+k*3, 14+k*3, 3, 1, Frost);
        }
        P(19, 15, 5, 5, 0xFFDA56); P(24, 19, 4, 5, 0xFFDA56);
        P(20, 4, 1, 5, Frost); P(18, 6, 5, 1, Frost);
    }

    private void Gate()
    {
        Pill(4, 6, 24, 24, 3, Edge); Pill(8, 3, 16, 12, 3, Edge);
        Pill(6, 8, 20, 20, 2, 0x705091); Pill(9, 5, 14, 13, 2, 0xAE80D2);
        P(11, 5, 10, 2, 0xEAC0ED); P(6, 9, 20, 2, 0xC297E0);
        P(10, 10, 12, 18, 0x423868); P(12, 9, 8, 16, 0x604980);
        for (int x = 12; x <= 20; x += 4) P(x, 11, 1, 16, 0x372950);
        P(5, 14, 22, 2, 0x4B3969); P(5, 23, 22, 2, 0x4B3969);
        Pill(10, 12, 12, 12, 2, Edge); Pill(11, 13, 10, 10, 2, 0xFFAC47);
        P(12, 14, 8, 6, 0xFFE078); P(14, 15, 4, 4, 0x493356); P(15, 18, 2, 3, 0x493356);
    }

    private void Ember()
    {
        Pill(4, 14, 24, 16, 3, Edge); P(10, 8, 13, 12, Edge);
        P(11, 2, 5, 8, 0xF35455); P(14, 5, 5, 6, 0xFD6041);
        P(9, 10, 12, 8, 0xFF6B39); Pill(6, 15, 20, 13, 3, 0xE9434E);
        P(6, 11, 2, 6, 0xFD553D); P(22, 10, 4, 9, 0xFD7145);
        Pill(9, 16, 14, 11, 3, 0xFF9A2E); P(12, 11, 4, 9, 0xFFAD36);
        P(18, 15, 4, 7, 0xFFA82C); P(11, 22, 10, 4, 0xFFE057);
        P(13, 18, 4, 8, 0xFFF58E); P(18, 22, 2, 4, Frost);
        P(22, 3, 2, 3, 0xFFD953); P(4, 6, 2, 2, 0xFFCC66);
    }

    private void Pool()
    {
        Pill(1, 10, 30, 17, 4, Edge); Pill(3, 8, 26, 17, 4, 0x21B6D9);
        P(8, 7, 16, 2, 0x82F9E0); P(7, 23, 18, 2, 0x5499EE);
        Pill(5, 10, 22, 12, 3, 0x1862A2); P(8, 12, 14, 2, 0x67F6F7);
        P(6, 14, 4, 3, 0x63FDE2); P(9, 17, 14, 2, 0x59CDEE);
        P(15, 15, 6, 2, 0x92F8EE); P(22, 15, 3, 3, 0x1CBED9);
        P(22, 20, 5, 2, 0x7EFDEE); P(4, 18, 4, 3, 0xAFFCFF);
        P(8, 3, 2, 3, 0x5DF2FF); P(22, 2, 3, 3, 0xAFFEFF);
    }

    public void Lily(bool bloom)
    {
        Pill(3, 14, 18, 9, 3, 0x0B2038);
        Pill(3, 13, 18, 8, 3, 0x146065); P(6, 13, 11, 2, 0x237870);
        P(13, 17, 8, 2, 0x0D3148); P(16, 19, 7, 2, 0x0D3148);
        P(22, 10, 5, 4, 0x205B60); P(22, 10, 4, 2, 0x2A7571);
        if (!bloom) return;
        P(8, 12, 7, 5, 0xB75E8A); P(7, 10, 3, 4, 0xEB93A6); P(13, 10, 3, 4, 0xF995A4);
        P(10, 8, 3, 6, 0xFFC6B7); P(10, 13, 3, 2, 0xFFDF78);
    }
}
