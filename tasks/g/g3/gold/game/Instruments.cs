sealed partial class Canvas
{
    void Gauge(int x, int y, int length, int value, int max, int c, int height = 3)
    {
        Box(x, y, length, height, 0x293855);
        int fill = (int)Math.Clamp((long)length * value / Math.Max(1, max), 0, length);
        Box(x, y, fill, height, c);
        if (fill > 0 && height >= 4) Box(x, y, fill, 1, Blend(c, White, 86));
    }
    void Pips(int x, int y, int count, int lit, int c, int step = 6, int h = 4)
    {
        for (int i = 0; i < count; i++) Box(x + i * step, y, step - 2, h, i < lit ? c : 0x303d5d);
    }
    static string Number(int n, int width) => Math.Min((long)Math.Pow(10, width) - 1, Math.Max(0, n)).ToString("D" + width);
    void Instruments(World w)
    {
        var p = w.player;
        var f = w.fleet;
        Box(0, 0, W, 64, Ink); Box(0, 596, W, 44, Ink);
        Box(0, 62, W, 2, 0x304975); Box(0, 596, W, 2, 0x304975);
        Box(0, 0, 4, 36, Cyan);
        Text(12, 6, "SCORE", Cyan);
        Text(12, 17, Number(w.score, 8), White, 2);
        Text(122, 6, w.mode == "campaign" ? "STAGE" : "WAVE", Muted);
        Text(122, 17, Number(w.mode == "campaign" ? w.stage : w.wave, 3), Ice, 2);
        Text(174, 6, "GRAZE", Muted);
        Text(174, 17, Number(w.grazeCount, 4), Amber, 2);
        Text(234, 6, "HULL", Rose);
        Text(234, 20, "WARD", Cyan);
        Pips(266, 6, 5, (int)p.hp, Rose, 11, 8);
        Pips(266, 20, 6, (int)p.shield, Cyan, 9, 8);
        Text(335, 6, "BOMB", Muted);
        Text(335, 17, Number(p.bombs, 2), White, 2);
        Text(376, 6, p.overdriveMs > 0 ? "OVERDRIVE" : "CHAIN", p.overdriveMs > 0 ? Amber : Muted);
        if (p.overdriveMs > 0)
        {
            Text(376, 17, (int)Math.Ceiling(p.overdriveMs / 1000) + "S", Amber);
            Gauge(397, 18, 69, (int)p.overdriveMs, 8000, Amber, 5);
        }
        else Text(376, 17, Number(w.combo, 4), Mint, 2);

        if (f != null)
        {
            Text(12, 36, "LV" + Number(f.level, 2), White);
            Text(45, 36, "XP", Muted);
            Gauge(61, 38, 51, f.xp, 12 * f.level, Mint, 4);
            Text(122, 36, "CHG", Muted);
            Gauge(144, 38, 35, f.Lead.charge, 30, Amber, 4);
            Text(190, 36, "SYNC", f.relayCd > 0 ? Rose : Muted);
            Gauge(219, 38, 46, f.sync, 30, Cyan, 4);
            Text(275, 36, "RES " + Number(f.reserve, 2), Ice);
            Text(323, 36, f.jam > 0 ? "JAM " + Number(f.jam, 2) : "TAG " + Number(f.tagCd, 2), f.jam > 0 ? Rose : Cyan);
            Text(375, 36, f.doctrine == "none" ? w.threat : f.doctrine, Amber);
            Text(446, 36, "P" + Number(w.port, 2), Ice);
        }
        else Text(12, 36, "SOLO / " + p.loadout.armor + " / " + p.loadout.wingman + " / " + p.loadout.sub, Ice);

        if (w.boss is { } b)
        {
            Text(12, 51, "WARDEN " + b.phaseIndex, b.invincibleMs > 0 ? Cyan : Rose);
            Gauge(72, 51, 350, (int)b.coreHp, (int)b.coreMaxHp, b.invincibleMs > 0 ? Cyan : Rose, 6);
            foreach (int i in new[] { 33, 66 }) Box(72 + i * 350 / 100, 50, 2, 8, White);
            Text(430, 51, b.invincibleMs > 0 ? "LOCK" : (int)Math.Ceiling(b.coreHp * 100 / b.coreMaxHp) + "%", White);
        }
        else
        {
            string sector = w.stage switch { 1 => "AZURE ORBIT", 2 => "MIST DOCKS", _ => "CINDER BELT" };
            Text(12, 51, sector, Cyan);
            Text(102, 51, w.mode, Ice);
            Gauge(167, 52, 212, w.waveTick, 180, Mint, 4);
            Text(392, 51, w.phase == "boss_intro" ? "INBOUND" : w.ruleset, Amber);
        }
        if (f == null)
        {
            Text(12, 605, p.loadout.fighter, White, 2);
            Text(12, 625, "WEAPON " + p.weaponLv, Amber);
            Text(116, 606, p.loadout.armor, Cyan);
            Pips(116, 622, 6, (int)p.shield, Cyan, 12);
            Text(212, 606, "ESCORT", Muted);
            Text(212, 622, p.loadout.wingman, White);
            Text(308, 606, "SUPPORT", Muted);
            Text(308, 622, p.loadout.sub, White);
            Text(399, 606, "BOMB " + Number(p.bombs, 2), Amber);
            Text(399, 622, "HP " + Number((int)p.hp, 2), Rose);
            return;
        }
        for (int i = 0; i < 4; i++)
        {
            int x = 4 + 119 * i;
            var a = f.slots[i];
            int c = Livery[Model(a.fighter)];
            bool current = i == f.active;
            Box(x, 599, 115, 38, current ? Blend(0x0a1026, c, 38) : 0x0d1429);
            Box(x, 598, 115, 2, current ? c : 0x213152);
            Text(x + 5, 605, (i + 1) + " " + a.fighter, current ? White : Ice);
            Text(x + 67, 605, a.lockout > 0 ? "HOT" : a.path == "none" ? "M" + a.mastery : a.path, a.lockout > 0 ? Rose : c);
            if (current) Text(x + 103, 605, "<", c);
            Text(x + 5, 617, "M", Muted); Pips(x + 14, 618, 6, a.mastery, c);
            Text(x + 58, 617, "W", Muted); Pips(x + 67, 618, 4, a.weaponLv, Amber, 8);
            Gauge(x + 5, 629, 104, a.heat, 100, a.heat > 80 ? Rose : c, 4);
        }
    }
}
