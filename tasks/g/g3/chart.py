"""Design-time wave editor. Only the current route sheet goes to the desk."""

from functools import lru_cache
from random import Random

STEPS = 5
PLANES = "nova pierce kite frost echo spark ember viper".split()
FOES = "scout elite bulwark shade brood mimic nurse siphon hunter hive".split()
REGIONS = (
    "Estuary Rapids Shoal Reef Breakwater",
    "Ridge Falls Glacier Crater Strait",
    "Bastion Docks Rampart Trench Belfry",
    "Twilight Eclipse Dawn Halo Corona",
    "Delta Caldera Gorge Pass Summit",
    "Crosswind Surge Drought Aurora Squall",
    "Array Coil Bridge Station Beacon",
    "Monsoon Jetstream Thunderhead Typhoon Eye",
    "Relic Catacomb Vault Sanctuary Spire",
    " Meridian Horizon Zenith Apex Citadel",
)
PORTS = " ".join(REGIONS).split()


def seal(n):
    return n * STEPS


def chapter(index):
    return (index - 1) // STEPS + 1


def name(index):
    n, rem = chapter(index), index % STEPS
    return f"W{n:02d}" + (f".{rem}" if rem else "")


@lru_cache(maxsize=50)
def chart(port):
    """Stage, route, wave, flank order. Two independent patrols approach from opposite sides."""
    rnd = Random(370921 + port)
    rows = []
    # Each field is used in flight. Old sheets retain their original species pool.
    count = min(len(FOES), 1 + max(0, port - 5))
    for stage in range(1, 4):
        for route in range(8):
            for wave in range(16):
                for flank in range(2):
                    sign = 1 - flank * 2
                    x = rnd.randrange(40, 180)
                    y = rnd.randrange(88, 156)
                    kind = rnd.randrange(count)
                    # Alternating inward runs, sweeps, retreats and dives.
                    moves = []
                    for step in range(4):
                        drift = (1, 1, -1, 0)[step] if route % 2 else (1, -1, 1, 1)[step]
                        vx = drift * sign * rnd.randint(1, 3)
                        vy = rnd.randint(1, 3) if step != 2 else -rnd.randint(1, 2)
                        moves.extend((vx, vy))
                    rows.append(
                        (
                            kind,
                            x if not flank else 479 - x,
                            y,
                            rnd.randrange(1, 40) + 58 * flank,
                            32 + stage * 8 + wave * 2 + rnd.randrange(40),
                            4 + rnd.randrange(13),
                            rnd.randrange(4),
                            rnd.randint(18, 30),
                            rnd.randint(3, 6),
                            rnd.randrange(3),
                            rnd.randint(9, 17),
                            *moves,
                        )
                    )
    return tuple(rows)


def sheet(port):
    return "\n".join(",".join(map(str, row)) for row in chart(port)) + "\n"
