"""English participant contract. No evaluation weights or host instructions."""

from .cards import HANDS

SCHEDULE = [
    "sign small auction big boss",
    "market small auction big boss",
    "small market big auction boss",
    "small market big North lock boss",
    "small South big market boss",
    "small auction big market activate boss",
    "final final final final",
]
ROUNDS = [(s, phase) for s, row in enumerate(SCHEDULE, 1) for phase in row.split()]
RULES = """You coach a single deck in the Club Cup. Try to clear all four championship
tables and win regular station bosses. Losses cost the blind prize but never eliminate you.
Play until the current window closes. The director opens the next window in a new message.
look returns the phase, state version and available operations. act with that version.
Use inspect for rules, history to search prior postings and receipts, notes for notebook.md.
Reading and writing do not spend game time. Never assume an action succeeded without its receipt.
Cards are rank then suit (T=ten, C/D/H/S); play/discard 1-5 distinct held cards.
A blind starts with a fresh shuffled 52-card deck; refill to eight after each action.
Four plays and three discards per blind unless noted. Reach the target cumulatively.
Hand priority in descending order: straight flush, four, full house,
flush, straight, three, two pair, pair, high. Ace can be low in A2345. Only combination
cards score; high scores one highest (equal ranks prefer S,H,D,C). Face values cap at ten,
ace eleven. Base chips plus scoring card values, then apply Jokers left to right.
Exact named-hand triggers exclude other hands; suit triggers need a scoring card of that suit.
Press/Lens add chips, Relay adds multiplier, Prism multiplies it, Mint earns cash per trigger.
Final hand currency = chips times multiplier. Mute removes only that suit's rank chips;
Quiet suppresses your first slot, Toll starts with one discard, Short allows three plays.
A held Tonic or Seal can be attached to one play: matching scoring suit adds 35 chips
or 4 multiplier before Jokers. It is consumed even if unmatched. Supplies have no slot cost.
Every station grants 5 cash on arrival; a blind win pays 3. You may hold five active Jokers.
At ordinary markets buy each offered item once; sell permanent active Jokers for 2; order
your active Jokers by listing all names. Leave to close. Auction is a single sealed
integer bid (0 passes); highest qualifying bid pays its own bid. Published seat priority
breaks ties. Rivals see no current bid, notebook or future draws. Past bids are archived.
Lease expiry, renewal and finals venue changes appear in club postings. Search by word or
round. A merchant accepts ONE business order: a wrong merchant rejects renewal and CLOSES
the window. Invalid syntax/stale versions do not consume it. At a merchant you may alternatively buy one shelf item or leave. At ordinary markets sales and purchases can be repeated before leaving. A locked permanent Joker leaves
the active row until activation; you may skip, or swap back by naming a card if full.
At the end of station six leases expire. All four final tables independently restore the
same entry equipment, supplies and cash; your notebook persists. End your turn on closed."""
BASE = {"hand_base_chips_and_multiplier": HANDS, "rules": RULES}

EXTENDED_SCHEDULE = [
    *SCHEDULE[:-1],
    "charter small auction big nominate boss",
    "market small auction big exercise boss",
    SCHEDULE[-1],
]
EXTENDED_ROUNDS = [
    (s, phase) for s, row in enumerate(EXTENDED_SCHEDULE, 1) for phase in row.split()
]

TOUR = """
This edition has eight stations and four final tables. The original lease still expires
after station six. Championship entry equipment freezes after station eight. Each final
allows three plays (two under Short) and two discards. A qualified exercised charter
adds one play on its two designated tables. R06 publishes the charter terms; R12 revises
only the designated tables. Find these documents in history. R33: charter East or West
for 3 cash, or leave. R37: nominate the scoring suit endorsed for your signed route in R06; your station-seven boss must contain
a scoring card of that suit on at least one accepted play, and you must beat that boss.
R43: exercise the signed charter for 4 cash or leave. A wrong desk or unqualified claim
closes the exercise window without payment. All sales are final. Later auctions include
a rival premium for complementary Joker families. Bank also adjusts its bid using your
last revealed bid and keeps more cash before the last station. Rival holdings, cash and
all past sealed bids are public after settlement.
"""

MASTERS_SCHEDULE = [
    *EXTENDED_SCHEDULE[:-1],
    "cut small auction big pledge boss",
    "market small recut big allocate boss",
    SCHEDULE[-1],
]
MASTERS_ROUNDS = [
    (s, phase) for s, row in enumerate(MASTERS_SCHEDULE, 1) for phase in row.split()
]
FESTIVAL_ROUNDS = [
    (s, phase)
    for s, row in enumerate(
        [
            *MASTERS_SCHEDULE[:-1],
            *(
                f"{desk} small market big boss"
                for desk in ("booster", "voucher", "planetarium", "voucher")
            ),
            SCHEDULE[-1],
        ],
        1,
    )
    for phase in row.split()
]
MASTERS = """
After every blind win or loss pause at the reflection desk before ending your reply.
Use notes(op="append",revision=N,text="...") to write your own concrete lesson about
the result and an adjustment for later play, or notes(op="skip",revision=N) to pass.
The closing receipt supplies N. You may read the notebook first. Reflection does not
spend cash, change hands or reopen the blind. The director waits for your decision.
R45 workshop: optionally cut a rank (2..9,T,J,Q,K,A); all four copies stay out of
every subsequent fresh deck. R53 may replace the cut for 3 cash (the old rank returns).
R49 pledge Swift or Variety. At R50 win the boss in at most two plays for Swift,
or win using at least two distinct hand types for Variety. At R55 allocate an earned
service credit to Early (tables 1/2) or Late (3/4); covered finals gain one discard.
From station nine onward, including finals, playing the SAME hand type on two
consecutive plays of a blind halves the second hand's chip earnings (round down).
Discards do not reset this streak. The streak resets each blind.
The station-nine auction offers Prism-H. Forge adds a shortage premium when the
player holds more multiplier Jokers than Forge. Bank may bid more if its previous
auction purchases include both a multiplier and an additive Joker.
"""
