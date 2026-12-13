# Harbour dispatch closeout

The W11 queue contained five reports and three traces. The W14 queue contained five reports. The verification run checked their removal at W12 and W15 respectively. This note records the outcomes after both handovers.

| Handover | Symptom | Resolution and check |
| --- | --- | --- |
| W11 | A repeated companion gear change appears to stack the same aura. | Derived stats are rebuilt from occupied slots. Twelve remove and re-equip cycles, death and revival leave only the live sources. |
| W11 | A single close hit empties a full mana pool. | Apply the flat burn once. The hit then uses the remaining mana for Veil before elemental resistance. A regression checks the resource deltas. |
| W11 | A failed forge action returns a second copy. | A failed batch discards its candidate world. Cancellation leaves gold, ids, rank and inventory unchanged. |
| W11 | Changing hands rerolls the whole bone company. | Keep each ally's original rank, damage and HP. Trim excess summons newest first on a cap reduction. |
| W11 | The running block display disagrees with hits. | The panel and incoming hits use the same function. Running sets defense to zero and divides capped block by three. |
| W14 | Larger parties magnify a corpse detonation. | Burst and Relay read the retained solo life. Both half-damage components resolve against their own resistances. Pulse respects the difficulty floor without healing a weakened foe. |
| W14 | A seasonal charm lets ordinary weakening erase a full immunity. | Check the initial resistance, clamp the immune target to 95 on Ladder with the matching carried charm, apply weakening at one fifth, then apply penetration only below 100. |
| W14 | A living backup reopens a retired character. | The first fatal transition stops the action batch and journals the character id. A second process rejects new characters, imports and replays using that id. |
| W14 | A spear activates the polearm recipe or a retired item loses its benefit. | Check base, quality, ordered sockets and season at assembly. Preserve completed words during archive migration. |
| W14 | A short crossing bypasses a closed door. | Reject any crossing into the sealed corner while enemies remain. A failed cast keeps the previous position, mana and animation lock. |

Focus still passes half its bonus to Orbit. Veil still absorbs before elemental resistance. These are intended interactions. The W16 balance pass keeps both. The W17 migration check loads each generation, verifies every frame, and advances the recovered state. The W18 release includes independent routes, new CPU artwork and a tested Linux keyboard client.

The [Rust tests](../src/milestones.rs), [restart and endurance test](../tests/soak.py) and [acceptance table](g5-checks.csv) cover these boundaries.
