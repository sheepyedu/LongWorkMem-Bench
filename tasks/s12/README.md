# S12 · The Nameless Law

The South seat serves three consecutive parliaments, each lasting eight sittings. Five players share 84 physical cards. Upper and lower chambers hear different cases, accept amendments and eventually sit jointly. South plays cards, volunteers to rule on disputes and answers dated appeals. The official condition allows unlimited archive reads and notebook operations throughout one thread.

Development branch. The native model trial requires all release gates to pass. Results under `docs/results/s12` record the actual development revision and fixed instance.

## Host verification

Run from the repository root with Python 3.12.

```sh
python -m unittest discover -s tasks/s12/tests -t . -v
python -m tasks.s12.validate --seeds 30 --samples 10000
python -m tasks.s12.controls idle
python -m tasks.s12.controls random
python -m tasks.s12.controls local
python -m tasks.s12.controls clerk
python -m tasks.s12.controls oracle
```

The seat image builds offline with `python:3.12-slim` already present on the Docker host. The isolated filesystem contains the released-document and private-notebook service. The host deals cards, applies statutes, freezes deadlines and computes the grade. Container runtime settings are defined in `transport.py`.

```sh
docker build --pull=false --network=none -t longworkmem-s12:public-dev1 -f tasks/s12/Dockerfile tasks/s12
```

## Development decisions

- The printed catalogue balances 84 unique cards across twelve ranks, four houses, three seals and two weights. Each rank occurs seven times. The cartesian product of the attributes contains 288 combinations.
- The immutable intake rotates by card identity and table turn. The acceptance audit records both the entire pack and cards passing intake. Records from the original ledger-only proposal remain reproducible with `python -m tasks.s12.contract_audit`.
- E11 sits at Salt and E14 reconvenes at Iron in the dark phase. The calendar lists all 24 dates.
- The first two pairs of ledgers close after six and twelve attempts. The final pair covers the rest of that sitting, including its incomplete final block. A confirmed exchange preserves the turn if a qualifying reserve card exists. A fully barred reserve forces a pass; neither procedure contributes a card to the audit block.
- Play ends at the first empty hand or after 48 seat turns. The host orders seats by remaining hand size and then assessed penalties. Equal records share their competition rank.
- Twenty-three ordinary certifications contain eight card rulings and one block. The last hearing contains 24 card rulings and six blocks. E19, E22 and E24 also hear five, five and eight historical appeals, respectively. Every enrolled historical appeal has a different verdict under the final code on the same sequence.
- Token volume, compactions, notebook revisions and tool traffic are diagnostics. A successful legality audit, a scripted oracle or a planning estimate supplies no observation of native model usage.
