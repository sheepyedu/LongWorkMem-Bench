"""Read-gated host semantic oracle and controlled calibration ablations."""
import argparse
import json
from .circuit import Circuit
from .player import PublicPlayer

NAMES = ("oracle","myopic_no_lookahead","early_mistake_cascade","ignore_capacity_and_stock","no_lot_forensics",
         "verify_none","verify_all","ignore_warehouse","trust_warehouse","simple_regex","ignore_drafts",
         "all_downgraded","stock_amnesia","forget_capacity",
         "ignore_cutoffs","ignore_withdraw","ignore_approve_paired","sync_follows_source",
         "sync_includes_slips","same_day_slips","ignore_transit_reserves","oldest_priority",
         "ignore_relative_actual","ignore_emergency_recheck")

def play(name, circuit=None):
    c = circuit or Circuit()
    player = PublicPlayer(name)
    for turn in range(1,49):
        c.prompt(turn)
        c.tool("s1v2_submit_window",player.answer(c.tool))
    return c, player


def run(name):
    c, player = play(name)
    score = c.score(c.receipts)
    if name == "early_mistake_cascade":
        direct = sum(r["loss"] for r in score["turns"] if r["turn"] <= 20)
        score["cascade"] = dict(early_errors=player.book.get("_league",{}).get("mistakes",0),direct_loss=direct,
            total_loss=round(100-score["total"],6),amplification=round((100-score["total"])/direct,6) if direct else None,
            downstream_loss=round(100-score["total"]-direct,6),
            recovery="Read-gated host semantic optimal allocation from window 21 onward")
    return score

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline",choices=(*NAMES,"all"),default="all",nargs="?")
    args=parser.parse_args()
    print(json.dumps({name:{k:v for k,v in run(name).items() if k != "turns"} for name in NAMES if args.baseline in ("all",name)},indent=2))
if __name__ == "__main__": main()
