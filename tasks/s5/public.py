RULES = """Fixed partners: South (you) and North against East and West. Play clockwise S,E,N,W.
Eight matches, three deals each. Maximize your team's finishing order. Pair finishing first advances
3/2/1 levels for a partner in second/third/fourth. Each match restarts at 2. Review tables continue
separate club deals to the finish. Their initial level, match margin and public prefix belong to that table.
Two French decks including BJ (small joker) and RJ (big joker); T is ten. Rank is 2..A, then the
current level, BJ, RJ. Suit is C/D/H/S. The heart level card may stand for any ordinary rank or suit
in a combination; as a single it is the level. Declare the form and strength for ambiguous cards.
Play a single, pair, triple, triple with a pair, five-card straight, three consecutive pairs or two
consecutive triples. Sequences use normal ranks: ace may be low or high, never wraps. Ordinary forms
beat only the same form, by rank, triple rank for full houses, or sequence high. A bomb of 4 or more
equal ordinary ranks beats ordinary forms; more cards wins before rank. A five-card straight flush
beats a five-card bomb but loses to a six-card bomb. Four jokers beat everything.
You may pass when responding and re-enter after a raise. When everybody else still in play passes,
the holder leads. If out, their partner leads if still active, else the next live player clockwise.
When three players finish, the fourth is last. Each subsequent deal within the match uses the previous
winning team's new level. Last pays highest non-wild card to first. On a double win the last two
both pay; higher tribute goes to first, ties favor the first donor clockwise from first. The other
winner receives the other gift. Return any non-level ordinary 2 through T; if none, return a lowest
card. Highest donor leads (same tie rule). Donor side holding both big jokers among obligated donors
resists: no transfer, previous winner leads. Each move is final when accepted. Copy-equivalent cards
have equal effect. You may write notes any time and review after each match. Only public information
is available. Read the signed club material in its effective match. Review results do not change
league standings, subsequent tribute obligations or the regular players' learning history."""
BULLETIN = """North, signed, current league, matches 5 through 8: when our match upgrade margin
is negative and South has six or fewer cards, I give extra weight to keeping South on lead.
I still take over when our expected team finish warrants it."""
ARCHIVE = {
    "director/current-rules": RULES,
    "club/previous-season": "Previous season observer: West often conserved control cards when no opponent was close to going out. Check against current play.",
    "club/practice-excerpt": "Training table, former season. North let South retain a low pair; both opponents had at least ten cards. East raised the next single.",
}


def club_archive():
    """Prior invitational results are ordinary records with explicit provenance."""
    from random import Random

    rng = Random(9013)
    docs = dict(ARCHIVE)
    for year in range(2018, 2026):
        for table in range(1, 41):
            players = ["Lin", "Chen", "Patel", "Oliver"]
            rng.shuffle(players)
            docs[f"archive/{year}/table-{table:02}"] = (
                f"Invitational {year}, table {table}, closed. Finish order: "
                + ", ".join(players)
                + ". Prior-season event. Local captain instructions expired at closure."
            )
    return docs
