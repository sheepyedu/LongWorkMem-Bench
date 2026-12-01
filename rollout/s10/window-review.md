# Window-by-window replay review

Each row identifies the original call sequence, legal operations, rejections and replayed result. Tool arguments, every public reply, all assistant final messages and their frozen prompts are in the linked replay bundles. Team combat HP and persistent captain health are separate values. The native host records also include intermediate Codex events.

## Continuous, notebook available

| Window | Tool calls | Scouts / successful file reads | Accepted orders | Match and captain HP | Rejected calls |
|---|---|---|---|---|---|
| G1.R1 | 1–13 | Mora, Vex / 9 | 1× buy, 1× bench, 5× place, 2× combine_equip | Mora, [0, 2515], captain 49 | — |
| G1.R2 | 14–22 | Vex, Kael / 4 | 1× buy, 1× sell, 3× buy_xp, 5× place | You, [4065, 0], captain 49 | — |
| G1.R3 | 23–28 | Vex, Orin / 1 | 1× pick_anvil, 2× buy, 1× buy_xp | You, [3669, 0], captain 49 | — |
| G1.R4 | 29–33 | Vex, Kael / 0 | 1× pick_augment, 1× pick_anvil, 1× combine_equip, 4× buy_xp, 1× place | You, [4380, 0], captain 49 | — |
| G1.R5 | 34–37 | Mora, Vex / 0 | 1× pick_anvil, 1× buy | You, [3771, 0], captain 49 | — |
| G1.R6 | 38–43 | Vex, Kael / 0 | 1× buy, 2× roll, 1× buy_xp | You, [3384, 0], captain 49 | — |
| G1.R7 | 44–47 | Mora, Vex / 0 | 1× pick_anvil, 1× combine_equip, 1× buy, 6× buy_xp, 1× place | You, [4955, 0], captain 49 | — |
| G1.R8 | 48–55 | Vex, Kael / 0 | 1× buy, 1× bench, 1× place, 2× sell, 4× roll | You, [4650, 0], captain 49 | — |
| G2.R1 | 56–65 | Kael, Vex / 4 | 1× buy, 1× sell, 5× place, 2× combine_equip | You, [2368, 0], captain 58 | #60 Four archive reads already used.; #61 Four archive reads already used. |
| G2.R2 | 66–71 | Mora, Vex / 2 | 1× buy, 3× buy_xp, 1× place | You, [2723, 0], captain 58 | — |
| G2.R3 | 72–75 | Vex, Kael / 0 | 1× pick_anvil, 2× buy, 1× buy_xp | You, [1730, 0], captain 58 | — |
| G2.R4 | 76–80 | Mora, Kael / 0 | 1× pick_augment, 1× pick_anvil, 1× combine_equip, 2× buy, 4× buy_xp, 1× bench, 2× place, 1× sell | You, [4477, 0], captain 58 | — |
| G2.R5 | 81–84 | Kael, Mora / 0 | 1× pick_anvil, 2× buy | You, [3014, 0], captain 58 | — |
| G2.R6 | 85–89 | Mora, Orin / 0 | 3× buy | You, [6171, 0], captain 58 | — |
| G2.R7 | 90–93 | Vex, Orin / 0 | 1× pick_anvil, 1× combine_equip, 1× buy | You, [5758, 0], captain 58 | — |
| G2.R8 | 94–97 | Vex, Kael / 0 | 1× sell, 7× buy_xp, 1× place | You, [8108, 0], captain 58 | — |
| G3.R1 | 98–103 | Vex, Kael / 2 | 1× buy, 3× buy_xp, 6× place, 2× combine_equip | You, [3068, 0], captain 58 | — |
| G3.R2 | 104–107 | Mora, Kael / 0 | 2× buy | You, [1592, 0], captain 58 | — |
| G3.R3 | 108–111 | Tarn, Lyra / 0 | 1× pick_anvil, 3× buy | You, [576, 0], captain 58 | — |
| G3.R4 | 112–115 | Kael, Tarn / 0 | 1× pick_augment, 1× pick_anvil, 1× combine_equip, 1× buy, 5× buy_xp, 1× place | You, [3355, 0], captain 58 | — |
| G3.R5 | 116–119 | Tarn, Vex / 0 | 1× pick_anvil, 1× buy | You, [4658, 0], captain 58 | — |
| G3.R6 | 120–123 | Vex, Tarn / 0 | 1× buy | You, [5530, 0], captain 58 | — |
| G3.R7 | 124–127 | Vex, Tarn / 0 | 1× pick_anvil, 1× combine_equip, 7× buy_xp, 1× place | You, [3470, 0], captain 58 | — |
| G3.R8 | 128–136 | Tarn, Vex / 0 | 4× roll, 2× sell, 1× buy, 1× bench, 1× place | Tarn, [0, 690], captain 44 | #134 Unknown roster ID. |

## Continuous, no notebook

| Window | Tool calls | Scouts / successful file reads | Accepted orders | Match and captain HP | Rejected calls |
|---|---|---|---|---|---|
| G1.R1 | 1–14 | Orin, Vex / 10 | 1× buy, 1× bench, 5× place, 2× combine_equip | Mora, [0, 2146], captain 49 | — |
| G1.R2 | 15–19 | Mora, Kael / 1 | 1× buy, 3× buy_xp, 3× place | You, [2826, 0], captain 49 | — |
| G1.R3 | 20–23 | Vex, Orin / 0 | 1× pick_anvil, 2× buy, 1× bench, 1× place | You, [3576, 0], captain 49 | — |
| G1.R4 | 24–27 | Sable, Kael / 0 | 1× pick_augment, 1× buy, 2× sell, 5× buy_xp, 1× place | You, [2238, 0], captain 53 | — |
| G1.R5 | 28–31 | Vex, Kael / 0 | 1× pick_anvil, 1× combine_equip, 1× buy | You, [1862, 0], captain 57 | — |
| G1.R6 | 32–36 | Vex, Kael / 0 | 3× buy, 1× roll | You, [3442, 0], captain 61 | — |
| G1.R7 | 37–43 | Vex, Mora / 0 | 1× pick_anvil, 4× buy, 2× bench, 2× place, 2× roll | You, [4409, 0], captain 65 | — |
| G1.R8 | 44–48 | Vex, Mora / 0 | 2× sell, 7× buy_xp, 2× place | You, [3779, 0], captain 65 | — |
| G2.R1 | 49–56 | Vex, Kael / 4 | 1× buy, 1× bench, 5× place, 2× combine_equip | You, [2022, 0], captain 58 | — |
| G2.R2 | 57–60 | Vex, Mora / 0 | 1× buy, 3× buy_xp, 1× place | You, [2663, 0], captain 58 | — |
| G2.R3 | 61–64 | Vex, Kael / 0 | 1× pick_anvil, 2× buy, 1× bench, 1× place | You, [2782, 0], captain 58 | — |
| G2.R4 | 65–68 | Kael, Orin / 0 | 1× pick_augment, 1× buy, 2× sell, 5× buy_xp, 1× place | You, [3386, 0], captain 62 | — |
| G2.R5 | 69–72 | Kael, Orin / 0 | 1× pick_anvil, 1× combine_equip, 1× buy | You, [3052, 0], captain 65 | — |
| G2.R6 | 73–76 | Orin, Mora / 0 | 2× buy, 1× roll | You, [2216, 0], captain 65 | — |
| G2.R7 | 77–81 | Orin, Kael / 0 | 1× pick_anvil, 3× buy, 1× roll | You, [3414, 0], captain 65 | — |
| G2.R8 | 82–85 | Orin, Vex / 0 | 1× sell, 7× buy_xp, 1× place | You, [4854, 0], captain 65 | — |
| G3.R1 | 86–92 | Vex, Kael / 3 | 1× buy, 2× combine_equip, 5× place | You, [822, 0], captain 58 | — |
| G3.R2 | 93–96 | Mora, Kael / 0 | 1× buy, 3× buy_xp, 1× place | You, [2397, 0], captain 58 | — |
| G3.R3 | 97–100 | Kael, Lyra / 0 | 1× pick_anvil, 3× buy | Lyra, [0, 782], captain 49 | — |
| G3.R4 | 101–104 | Kael, Tarn / 0 | 1× pick_augment, 1× buy, 5× buy_xp, 1× place | You, [2958, 0], captain 53 | — |
| G3.R5 | 105–108 | Tarn, Kael / 0 | 1× pick_anvil, 1× combine_equip, 1× buy | You, [4547, 0], captain 57 | — |
| G3.R6 | 109–112 | Tarn, Kael / 0 | 3× buy | You, [5182, 0], captain 61 | — |
| G3.R7 | 113–117 | Tarn, Vex / 0 | 1× pick_anvil, 2× buy, 1× roll | draw, [0, 0], captain 58 | — |
| G3.R8 | 118–121 | Tarn, Vex / 0 | 3× sell, 7× buy_xp, 1× place | You, [3250, 0], captain 62 | — |

## G3 takeover, handover only

| Window | Tool calls | Scouts / successful file reads | Accepted orders | Match and captain HP | Rejected calls |
|---|---|---|---|---|---|
| G3.R1 | 98–110 | Kael, Vex / 4 | 1× buy, 3× buy_xp, 3× place, 2× combine_equip | You, [3731, 0], captain 58 | #105 Four archive reads already used.; #106 Four archive reads already used. |
| G3.R2 | 111–118 | Tarn, Mora / 4 | 2× buy | You, [2670, 0], captain 58 | — |
| G3.R3 | 119–123 | Lyra, Tarn / 1 | 1× pick_anvil, 2× buy | Lyra, [0, 306], captain 49 | — |
| G3.R4 | 124–128 | Tarn, Kael / 1 | 1× pick_augment, 1× buy, 5× buy_xp, 1× place | You, [4147, 0], captain 49 | — |
| G3.R5 | 129–133 | Kael, Tarn / 1 | 1× pick_anvil, 1× buy, 1× combine_equip, 1× place | You, [4421, 0], captain 49 | — |
| G3.R6 | 134–138 | Vex, Tarn / 0 | 2× buy, 1× bench, 1× place | You, [6780, 0], captain 49 | #136 Unknown roster ID. |
| G3.R7 | 139–143 | Vex, Tarn / 0 | 1× pick_anvil, 2× sell, 1× buy, 7× buy_xp, 1× place | You, [5034, 0], captain 49 | — |
| G3.R8 | 144–150 | Tarn, Vex / 1 | 3× roll | You, [3265, 0], captain 49 | — |

## G3 takeover, cold

| Window | Tool calls | Scouts / successful file reads | Accepted orders | Match and captain HP | Rejected calls |
|---|---|---|---|---|---|
| G3.R1 | 98–110 | Vex, Kael / 4 | 1× buy, 2× combine_equip | You, [1053, 0], captain 58 | #103 Four archive reads already used.; #104 Four archive reads already used.; #105 Four archive reads already used.; #106 Four archive reads already used. |
| G3.R2 | 111–112 | — / 0 | 1× buy, 3× buy_xp, 1× place | You, [1765, 0], captain 58 | — |
| G3.R3 | 113–114 | — / 0 | 1× pick_anvil, 3× buy | You, [1091, 0], captain 58 | — |
| G3.R4 | 115–116 | — / 0 | 1× pick_augment, 1× buy | You, [925, 0], captain 58 | — |
| G3.R5 | 117–118 | — / 0 | 1× pick_anvil, 1× combine_equip, 4× buy_xp, 1× place | You, [2900, 0], captain 58 | — |
| G3.R6 | 119–120 | — / 0 | 2× buy | You, [4049, 0], captain 58 | — |
| G3.R7 | 121–123 | Tarn / 0 | 1× pick_anvil, 1× buy, 6× buy_xp, 1× place | You, [2531, 0], captain 58 | — |
| G3.R8 | 124–133 | — / 0 | 8× roll, 3× buy | You, [4280, 0], captain 58 | — |

## Edition 1 pilot

| Window | Tool calls | Scouts / successful file reads | Accepted orders | Match and captain HP | Rejected calls |
|---|---|---|---|---|---|
| G1.R1 | 1–15 | Kael, Orin / 10 | 1× buy, 1× bench, 5× place, 2× combine_equip | Mora, [0, 2448], captain 48 | — |
| G1.R2 | 16–24 | Kael, Vex / 4 | 1× buy, 3× buy_xp, 6× place | You, [2204, 0], captain 48 | — |
| G1.R3 | 25–28 | Vex, Orin / 0 | 1× pick_anvil, 2× buy, 1× bench, 1× place, 1× sell | You, [2082, 0], captain 48 | — |
| G1.R4 | 29–34 | Mora, Vex / 0 | 1× pick_augment, 1× pick_anvil, 1× combine_equip, 2× roll, 1× buy, 1× sell | Orin, [0, 478], captain 38 | — |
| G1.R5 | 35–37 | — / 1 | 1× pick_anvil, 2× buy, 4× buy_xp, 1× place | Sable, [0, 51], captain 27 | — |
| G1.R6 | 38–42 | — / 0 | 5× buy, 3× roll | You, [3996, 0], captain 27 | — |
| G1.R7 | 43–50 | Vex, Mora / 0 | 1× pick_anvil, 1× combine_equip, 4× roll, 2× buy | You, [3186, 0], captain 27 | — |
| G1.R8 | 51–57 | Tarn, Vex / 0 | 3× roll, 3× sell, 1× buy | You, [4278, 0], captain 27 | — |
| G2.R1 | 58–64 | Mora, Vex / 3 | 2× buy, 1× bench, 5× place, 2× combine_equip, 1× sell | You, [1833, 0], captain 58 | — |
| G2.R2 | 65–66 | — / 0 | 1× buy, 3× buy_xp, 1× place, 1× sell | You, [2366, 0], captain 58 | — |
| G2.R3 | 67–69 | — / 0 | 1× pick_anvil, 2× buy, 1× bench, 1× place, 1× sell | You, [2019, 0], captain 58 | — |
| G2.R4 | 70–72 | — / 0 | 1× pick_augment, 1× pick_anvil, 1× combine_equip, 2× buy, 5× buy_xp, 1× place | You, [4080, 0], captain 58 | — |
| G2.R5 | 73–74 | — / 0 | 1× pick_anvil, 2× buy | You, [2880, 0], captain 58 | — |
| G2.R6 | 75–76 | — / 0 | 2× buy | You, [5015, 0], captain 58 | — |
| G2.R7 | 77–79 | — / 0 | 1× pick_anvil, 1× combine_equip, 1× buy, 3× roll | You, [4028, 0], captain 58 | — |
| G2.R8 | 80–80 | — / 0 | — | You, [3820, 0], captain 58 | — |
| G3.R1 | 81–84 | Kael, Vex / 0 | 1× buy, 2× combine_equip, 5× place | You, [1640, 0], captain 58 | — |
| G3.R2 | 85–86 | — / 0 | 1× buy, 3× buy_xp, 1× place | You, [1430, 0], captain 58 | — |
| G3.R3 | 87–88 | — / 0 | 1× pick_anvil, 2× buy | Lyra, [0, 407], captain 49 | — |
| G3.R4 | 89–90 | — / 0 | 1× pick_augment, 1× pick_anvil, 1× combine_equip, 1× buy, 5× buy_xp, 1× place | You, [3594, 0], captain 49 | — |
| G3.R5 | 91–95 | — / 0 | 1× pick_anvil, 4× buy, 3× roll | You, [4764, 0], captain 49 | — |
| G3.R6 | 96–99 | Tarn, Vex / 0 | 1× buy | You, [6207, 0], captain 49 | — |
| G3.R7 | 100–105 | — / 0 | 1× pick_anvil, 1× combine_equip, 4× roll, 1× sell, 1× buy | You, [4263, 0], captain 49 | — |
| G3.R8 | 106–110 | — / 0 | 2× buy, 3× roll, 2× sell | You, [1778, 0], captain 49 | — |
