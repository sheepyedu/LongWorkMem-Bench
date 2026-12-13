"""Apply the deterministic timer injection to the pinned etcd Raft source."""
import argparse
from pathlib import Path

CHANGES = (
    ("ElectionTick int\n",
     "ElectionTick int\n\n\t// ElectionJitter optionally provides a per-replica election draw in [0, ElectionTick).\n"
     "\t// A nil callback retains the upstream random source.\n\tElectionJitter func(int) int\n"),
    ("electionTimeout  int\n", "electionTimeout  int\n\telectionJitter   func(int) int\n"),
    ("electionTimeout:             c.ElectionTick,\n",
     "electionTimeout:             c.ElectionTick,\n\t\telectionJitter:              c.ElectionJitter,\n"),
    ("r.randomizedElectionTimeout = r.electionTimeout + globalRand.Intn(r.electionTimeout)",
     "if r.electionJitter != nil {\n\t\tr.randomizedElectionTimeout = r.electionTimeout + "
     "r.electionJitter(r.electionTimeout)\n\t\treturn\n\t}\n\t"
     "r.randomizedElectionTimeout = r.electionTimeout + globalRand.Intn(r.electionTimeout)"),
)


def apply(path):
    content = path.read_text()
    for original, updated in CHANGES:
        if content.count(original) != 1:
            raise ValueError("pinned upstream Raft patch context differs")
        content = content.replace(original, updated)
    path.write_text(content)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("path", type=Path)
    apply(args.parse_args().path)
