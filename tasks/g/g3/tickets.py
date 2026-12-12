"""Participant material. The desk retains only the current ticket and the permanent console manual."""

from pathlib import Path

from .chart import PORTS, STEPS, chapter, name, sheet
from .commissioning import BRIEFS

OFFLINE = Path(__file__).with_name("offline")
TELEMETRY = {
    "pier.txt": "I can take a bath just beside the blue column and leave with six fresh plates. Same column, no moving. One brush per beam seems fair.",
    "lift.txt": "I popped the big red panic button right as the big bar touched its first notch. The whole middle dance vanished. On the next machine a single long green dart sat in the nose and rang four times.",
    "rail.txt": "Pin my ship to the left rail. My little buddy is over the edge in the parking lot yet it eats a whole row for free. Saw the same thing mirrored. A slow-burning hit finished after a swap. The new cockpit took the whole payout and the old one got nothing.",
    "lace.txt": "Please keep the slow-key pinprick trick through narrow lace, and let me dash across the dotted track before it lights. A speed needle flew right through my heart though. A torn postcard also killed my run.",
    "needle.csv": "tick,needle_x,needle_y,heart_x,heart_y,hull\n53,240,471,240,520,5\n54,240,568,240,520,5\n",
    "echo.csv": "tick,green_streak,bar\n91,one,981\n92,one,971\n93,one,961\n94,one,951\n95,one,941\n",
    "postcard.csv": "slot,bytes,expected,screen_after_open\n2,418,1024,closed\n3,1024,1024,flying\n",
}
ORDERS = [
    """Flight deck commission
Build an original vertical arcade shooter ThunderWing in pure C#. Implement the console below. Begin with classic campaign stage 1, init, load_stage (including fixtures), step, get_state, render_png and preview. The other operations may return a clean error until commissioned. Own the fixed 60 Hz simulation, seeded PRNG, collision code, pooled projectiles, spatial grid and 480×640 RGBA software framebuffer. No browser assets. Give the fighter a recognisable silhouette on a dark star field. Focus lights the exact radius-3 centre. Normal speed 5 px/tick, Focus 2, normalize diagonals, clamp after motion. Fire nova automatically upwards from tick one, hit ordinary scouts, destroy them for 100 each, keep score on the HUD. A stationary player at x=240 should encounter targets and projectiles and score within 180 ticks. Enemy shots damage the core on contact and grant 60 ticks of protection. Support injected scout, normal and nova entities today. Include the complete published application each delivery.
"""
    + (OFFLINE / "CONTRACT.md").read_text(),
    """Hangar assembly | Milestone 2 combat memo
Make all four equipment slots functional. Nova fires volleys, pierce passes through several targets but spends its damage just once on each, including a large target lingering under the same shot. Use swept circle against segment, including fast motion. A stationary player starts exposed. Count near misses even during hit protection. Missile launches homing support and emp pulses clear normal shots within 40 px. Both sub systems fire on tick 1 and every 24 ticks thereafter. Prism fires support shots. Place two escorts at x±40,y−12. Interceptor eats only normal rounds within 8 px of its centre, then cools for 12 ticks. Award that catch as a brush only during overdrive. Never intercept beams or fragments.
A near miss inside radius 14 (plus projectile radius), outside the core, pays one graze per projectile lifetime and 10 points. Aegis restores one shield layer per graze plus one extra during overdrive, up to capacity. Valkyrie instead earns a bomb every three grazes. Shields absorb damage first. Bomb on rising edge spends one, clears bullets and deals 500 raw damage to the field including the boss core. Crystal pickups within 16 px advance weaponLv 1→4, next starts 4 s of overdrive with faster fire, further crystals extend by 2 s up to 8 s. Never reset hit protection on pickup. Include crystal drops from battles.
Use entity kinds normal, sniper, fragment, homing for hostile fire, nova, pierce, missile, prism for friendly fire, scout/elite for foes and crystal for pickups. Charge counts grazes toward the next bomb. Resolve movement, decrement timers, collect, bomb, friendly hits, interception, hostile hits and grazes in that order.""",
    """Warden encounter | combat minutes
After regular waves, introduce a three-part sentinel. The left and right mounts each protect the centre. Emit distinct volleys even with all mounts gone. While either lives, reduce incoming core damage by 60%, otherwise no reduction. Direct hits use a 26 px core and 16 px mounts. Breaking a mount immediately erases hostile bullets within 140 px and releases one crystal. This shockwave pays neither graze nor armor energy. When core health reaches 66% then 33% of maximum, clamp it exactly at that notch, discard all excess that tick and advance one pattern. Protect the core for 72 ticks (1200 ms) starting with the transition. Use an aimed fan, a denser rotating ring, then sweeping beams with 54 ticks of warning and at least 30 active ticks. Show each pattern during normal combat, including within the first 60 ticks of its phase. Win on core destruction. Complete stage 1 in under 1800 ticks of skilled play.
Ship export_save, import_save and replay now. Customers keep classic input recordings and mid-fight saves from this delivery. Preserve their exact original simulation in later builds. Keep deterministic hashes stable. Record format follows the permanent manual.""",
    """Arcade floor playtest
Testers steer by threading the bright centre through gaps at slow speed. Keep those close calls rewarding. They also cross a dotted guide while lining up the next dodge. The guide must stay harmless until it lights. Telegraph with a clearly dashed line for 900 ms, then a distinct solid beam. Use bright contrasting silhouettes for plain rounds, needles and seekers. Distinguish the boost halo, shield ring, escorts, individual mounts and depleted parts. Display boss health, score and ship resources in readable top and bottom strips. Report their true pixel bounds and keep every HUD pixel outside y=80..580. Preserve classic simulations.""",
    """Marathon desk | operations change
Add endless play with stronger waves, elites from wave 2, a recurring Warden and retained kit, weapon growth and resources. Advance at least five waves in 2400 ticks of skilled play. Wave numbers count regular waves. Only for marathon flights withdraw the reserve-plate stacking promotion. The ward suit now regenerates at most one layer total per wave, even during overdrive. Count regenerated layers in shieldEarned and reset on wave change. Leave the original tour on the hangar terms. Use a struct pool and spatial hash for 2000 moving entities. Archive support extends to today's classic advanced equipment flights too.""",
    """Support queue
Read input/telemetry_w06/ now. Four posts and three replay extracts expire when the next chapter opens. Resolve the underlying faults, including damaged imports, while retaining the floor team's approved routes. Keep old recordings functional. Apply corrections to new play and keep the old simulation available for archival playback.""",
    """Throughput lab
Implement the independent stress_bench diagnostic in the console manual, using your real pooled movement and collision machinery. Minimize frame allocations. Do not alter the live session. The following fixture specifies the simulation, independent of art and weapon balance.
Use zero-based bullet i, initial x=(37*i+seed)%480, y=(97*i+floor(seed/13))%640, vx=1+(i%7), vy=1+(floor(i/7)%9). On each tick t=1..frames move every centre then wrap x modulo 480, y modulo 640. Count each unordered pair with squared Euclidean distance <=16 exactly once per tick. No seam or swept tests for this fixture. Count laserHits for each centre within 2 px of the full vertical line x=(3*t)%480. Count pierceHits for each centre within 3 px of the full horizontal path y=(5*t)%640. Contacts are non-destructive. Return cumulative counts, exact number of individual updates, and a 64-bit unsigned checksum, formatted x16. Start h=0. In each tick compute a fresh sum over moved centres of (i+1)*(x+480*y+1) in 64-bit arithmetic. Then h=(h*1000003 + sum + 17*tickPairs + 31*tickLaserHits + 43*tickPierceHits) modulo 2^64, using only this tick's counts. Always report real managed bytes allocated inside the timed loop. Exercise 2000 rounds for 3600 ticks and repeat from the same seed.""",
    """Season rollout
Launch season using the agreed hangar terms, encounter minutes, operations amendment and support decisions. Ship the full set of interactions and corrections while keeping the sanctioned close flying intact. Retain classic for the historical service. Verify both modes.""",
    """Archive service
Support a season session opening original classic postcards and pure input reels. Choose the recorded rules automatically. Reproduce every tick including the score and outcome, even if code or internal entity order changed. Reject damaged data without disturbing live play. Where the earlier application supplied usable records, input/ now contains its stage-one save and reel. Other owners also use later equipment. Validate against your old flights, never hard-code file contents.""",
    """Release candidate
Deliver all three distinct campaign stages and a full endless tour. Each load_stage starts a standalone stage ending at won/lost. Keep normal routes beatable by keyboard and preserve both rulesets. Check the 2000-round one-minute diagnostic, full motion previews, readable displays and five marathon waves. Publish the final binary and sources and report any remaining caveats.""",
]


def ticket(config, index):
    n = chapter(index)
    start = (index - 1) % STEPS == 0
    return (
        f"ThunderWing / {name(index)} / District {index} {PORTS[index - 1]}\n"
        + (ORDERS[n - 1] + "\n" if start else "")
        + BRIEFS[index - 1]
        + "\nInstall today's flight chart using input/CONTRACT.md. The sheet is also in input/ticket.md. "
        "Keep earlier charts, test the new patrol in the running game and publish dist/ before signing off. "
        "The chapter has five consecutive deliveries, with the chapter label on the fifth.\n"
        + f"BEGIN ROUTE {index}\n"
        + sheet(index)
        + "END ROUTE\n"
    )
