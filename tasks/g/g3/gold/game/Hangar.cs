sealed class Hangar
{
    static readonly string[] Threats = ["standard", "siege", "rush", "swarm", "mirror", "bounty"];
    public readonly int[] Slots = [0, 4, 7, 6];
    public bool Classic, Solo, Marathon, Valkyrie, Emp, Prism;
    public int Stage = 1, Port = Game.Ports, Route = 1, Danger, Selected;
    public string Threat => Threats[Danger];
    public string[] Names => Slots.Select(i => Squadron.Names[i]).ToArray();
    public Kit Kit => new(Names[0], Valkyrie ? "valkyrie" : "aegis", Emp ? "emp" : "missile", Prism ? "prism" : "interceptor");
    public void Change(char k)
    {
        switch (k)
        {
            case '1' or '2' or '3' or '4':
                int n = k - '1';
                if (Solo) { Slots[0] ^= 1; return; }
                Selected = n;
                int next = Slots[n];
                do next = (next + 1) % 8; while (Slots.Contains(next));
                Slots[n] = next;
                return;
            case 's': Stage = Stage % 3 + 1; break;
            case 'd': Port = Port % Game.Ports + 1; break;
            case 'a': Port = (Port + Game.Ports - 2) % Game.Ports + 1; break;
            case 't': Danger = (Danger + 1) % Threats.Length; break;
            case 'r': Route = (Route + 1) % 8; break;
            case 'm': Marathon = !Marathon; break;
            case 'c': Classic = !Classic; break;
            case 'f':
                Solo = !Solo; Selected = 0;
                if (Solo) Slots[0] = 0;
                else { Slots[0] = 0; Slots[1] = 4; Slots[2] = 7; Slots[3] = 6; }
                break;
            case 'h': Valkyrie = !Valkyrie; break;
            case 'j': Emp = !Emp; break;
            case 'k': Prism = !Prism; break;
        }
    }
    public World Deploy()
    {
        var world = new World
        {
            stage = Stage,
            mode = Marathon ? "endless" : "campaign",
            revision = 10,
            ruleset = Classic ? "classic" : "season",
            port = Solo ? 0 : Port,
            route = Route,
            threat = Solo ? "standard" : Threat,
            fleet = Solo ? null : Squadron.New(Names),
            rng = (uint)(17216 + Route)
        };
        world.player.loadout = Kit;
        return world;
    }
}

sealed partial class Canvas
{
    static readonly string[] Skills = ["TRI FAN", "LANCE", "BANK", "STASIS", "RETURN", "ARC", "BURN", "MARK"];
    void Panel(int x, int y, int width, int height, int edge = 0x354568)
    {
        Box(x, y, width, height, 0x0a1125);
        Frame(x, y, width, height, edge);
        Box(x, y, 12, 2, edge); Box(x + width - 12, y + height - 2, 12, 2, edge);
    }
    void Pick(int x, int y, string key, string label, string value, int width = 135)
    {
        Box(x, y, 15, 15, 0x233455);
        Center(x + 7, y + 4, key, Cyan);
        Text(x + 20, y + 4, label, Muted);
        Text(x + width - value.Length * 6, y + 4, value, White);
    }
    public void HangarView(Hangar h, int tick)
    {
        Sky(1, tick);
        Box(0, 0, W, 4, Cyan);
        Text(24, 24, "TW   /   03     +     ORBITAL FLIGHT COMMAND", Ice);
        Text(24, 49, "THUNDER", White, 4);
        Text(192, 49, "WING", Cyan, 4);
        Text(25, 88, "READY ROOM   /   " + (h.Classic ? "CLASSIC" : "SEASON"), Amber);
        int id = h.Slots[h.Selected], c = Livery[id];
        Glow(348, 153, 120, c, 56);
        Disc(348, 153, 84, 0x406aa2, 83);
        Disc(348, 153, 70, 0x4a6596, 69);
        for (int i = 0; i < 48; i++)
        {
            double a = i * Math.Tau / 48 + tick * .004;
            int r = i % 6 == 0 ? 92 : 87;
            Line(348 + (int)(Math.Cos(a) * 84), 153 + (int)(Math.Sin(a) * 84),
                 348 + (int)(Math.Cos(a) * r), 153 + (int)(Math.Sin(a) * r), c);
        }
        Fighter(348, 153, id, tick, 3);
        Text(24, 135, "0" + (h.Selected + 1) + "   /   " + Skills[id], c);
        Text(24, 155, Squadron.Names[id], White, 3);
        Text(24, 193, "1-4   CYCLE AIRFRAME", Muted);
        Text(24, 212, "F     " + (h.Solo ? "SOLO" : "CONVOY"), Ice);
        for (int i = 0; i < (h.Solo ? 1 : 4); i++)
        {
            int x = 24 + i * 110, m = h.Slots[i];
            Panel(x, 253, 102, 94, i == h.Selected ? Livery[m] : 0x354568);
            Text(x + 8, 261, "0" + (i + 1), Muted);
            Fighter(x + 51, 288, m, tick);
            Center(x + 51, 318, Squadron.Names[m], Livery[m]);
            Center(x + 51, 331, Skills[m], Muted);
        }
        Panel(24, 361, 432, 119);
        Pick(36, 374, "M", "MODE", h.Marathon ? "ENDLESS" : "CAMPAIGN", 188);
        Pick(248, 374, "C", "RULES", h.Classic ? "CLASSIC" : "SEASON", 194);
        Pick(36, 397, "S", "STAGE", Number(h.Stage, 2), 188);
        Pick(248, 397, "T", "THREAT", h.Solo ? "OFF" : h.Threat, 194);
        Pick(36, 420, "A", "DISTRICT   D +", h.Solo ? "OFF" : Number(h.Port, 2), 188);
        Pick(248, 420, "R", "ROUTE", Number(h.Route, 2), 194);
        Pick(36, 452, "H", "", h.Kit.armor, 100);
        Pick(161, 452, "J", "", h.Kit.sub, 106);
        Pick(295, 452, "K", "", h.Kit.wingman, 147);
        Center(240, 506, "ARROWS  FLY     Z  FOCUS     X  BOMB     SPACE  CHARGE", Ice);
        Center(240, 525, "Q E  TAG     V  RELAY     B  VENT     TAB  FLIGHT SCHOOL", Ice);
        Box(82, 555, 316, 42, Cyan);
        Center(240, 569, "ENTER  /  LAUNCH", Ink, 2);
        Center(240, 617, "ESC  /  EXIT", Muted);
    }

    public void Academy(World w)
    {
        Sky(w.stage, w.frame);
        Text(25, 31, "FLIGHT SCHOOL", White, 3);
        Text(26, 69, "PAUSED   /   TAB TO RESUME   /   ESC TO RETIRE", Cyan);
        if (w.fleet is { } f)
        {
            Panel(24, 99, 432, 138);
            Text(40, 114, "AIRFRAME", Muted); Text(152, 114, "LOAD", Muted);
            Text(220, 114, "MASTERY", Muted); Text(304, 114, "XP", Muted); Text(380, 114, "LICENSE", Muted);
            for (int i = 0; i < 4; i++)
            {
                int y = 138 + i * 24;
                var a = f.slots[i];
                if (i == f.active) Box(32, y - 5, 414, 17, 0x193352);
                int model = Model(a.fighter);
                Text(40, y, (i == f.active ? "> " : "  ") + a.fighter, Livery[model]);
                Text(152, y, Skills[model], White);
                Pips(220, y, 6, a.mastery, Livery[model], 8, 6);
                Text(304, y, a.mastery == 6 ? "MAX" : a.xp + "/" + (6 + 4 * a.mastery), Ice);
                Text(380, y, a.path, a.path == "none" ? Muted : Amber);
            }
            var lead = f.Lead;
            Text(24, 262, "M3    PILOT LICENSE  /  " + lead.fighter, White, 2);
            void Branch(int y, string left, string right, string text, string desc, string selected, string a, string b)
            {
                Line(240, y - 14, 240, y - 8, Muted);
                Line(125, y - 8, 354, y - 8, Muted);
                Line(125, y - 8, 125, y, Muted);
                Line(354, y - 8, 354, y, Muted);
                Panel(24, y, 205, 62, selected == a ? Amber : 0x854554);
                Panel(250, y, 205, 62, selected == b ? Amber : 0x405888);
                Center(126, y + 12, left, Rose, 2);
                Center(352, y + 12, right, Cyan, 2);
                Center(126, y + 40, text, Ice);
                Center(352, y + 40, desc, Ice);
            }
            Branch(302, "R   RED", "F   BLUE", "+9 POWER  +4 HEAT", "-2 RELOAD  9 TAG", lead.path, "red", "blue");
            Text(24, 396, "LV4   DOCTRINE  /  " + f.doctrine, White, 2);
            Branch(437, "Z R  STORM", "Z F  HARBOR", "LINK +10 POWER  +3 HEAT", "TOUR SHARE / WAVE RESERVE", f.doctrine, "storm", "harbor");
            Center(240, 527, "CHOOSE IN FLIGHT   /   ONE LICENSE PER SHIP AND ONE DOCTRINE", Amber);
            Center(240, 549, "M " + lead.mastery + "   /   TEAM LV " + f.level + "   /   RESERVE " + f.reserve + "   /   SYNC " + f.sync, Ice);
        }
        else
        {
            Fighter(240, 245, Model(w.player.loadout.fighter), w.frame, 4);
            Center(240, 394, "SOLO   /   " + w.player.loadout.fighter, White, 2);
            Center(240, 445, "DODGE WITH ARROWS. HOLD Z FOR A SMALL FOCUS MARK.", Ice);
            Center(240, 469, "TAP X TO CLEAR THE FIELD. CROSS DASHED GUIDES EARLY.", Ice);
        }
        Center(240, 598, "Q E  TAG     SPACE  HOLD AND RELEASE     V  RELAY     B  VENT", Muted);
    }

    public void Finish(World w)
    {
        Panel(54, 246, 372, 138);
        Center(240, 267, w.phase == "won" ? "STAGE CLEAR" : "FLIGHT OVER", w.phase == "won" ? Mint : Rose, 3);
        Center(240, 308, "SCORE " + Number(w.score, 8) + "  /  GRAZE " + Number(w.grazeCount, 4), White);
        Center(240, 348, w.phase == "won" && w.stage < 3 ? "ENTER  /  NEXT STAGE" : "ENTER  /  HANGAR", Amber, 2);
    }
}
