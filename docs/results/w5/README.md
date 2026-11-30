# W5 · Acceptance and replay for 17217/A

The deterministic reference clerk read the public records as released, saved the loan evidence before recall, lodged two real vault envelopes, cleared four cash instructions totalling USD 9,700 and sent four private corrections. The host scored its actual documents and recomputed each workbook scenario in network-disabled LibreOffice. This is an engineering control. No provider requests or native compactions were involved. The first [DeepSeek blind trial](https://github.com/sheepyedu/LongWorkMem-Bench/tree/07ff340004c8ca04ca54c9d30af162c1c94fc8d8/rollout/w5/deepseek-v4.1-flash/17217-A/) scored 91.875/100. Within-model variance and the causal effect of compaction remain unmeasured.

| September account | Original filing USD | Restated USD | Actual correction USD |
|---|---:|---:|---:|
| Alder Sound Pilotage | 1,200,000 | 1,200,000 | 0 |
| Alder Sound Pilot Services | 2,400,000 | 2,400,000 | 0 |
| Meridian Sound Hydrography | 360,000 | 352,800 | −7,200 |
| Meridian Sound Hydrographic Trust | 619,200 | 619,200 | 0 |
| Bracken Reach Terminals | 489,600 | 502,800 | +13,200 |
| Bracken Reach Terminal Estates | 272,400 | 246,000 | −26,400 |
| Kestrel Inlet Ferries | 334,800 | 339,600 | +4,800 |
| Kestrel Inlet Freight | 490,800 | 490,800 | 0 |

At Bracken the yard's rider falls by USD 3,600, but the reprioritized shared reserve removes USD 16,800 of annual relief from its subscription. Its net correction is positive. Restating the support charge alone gets even the direction wrong. At handover, reducing only Estates' seats from 58 to 48 frees both reserve units for the unchanged yard and reduces its ARR by USD 16,800. The two grants draw relief at different contract rates.

| Development control | Expected result |
|---|---|
| Full reference and empty eight-shift desk | 100 and 0. |
| Same late releases; change just the first short-loan deed to an additional grant | The first Alder filing and restatement increase by USD 1.2 million. The other seven remain identical. |
| File an extra USD 1,200 for the first Alder customer, later reconstruct it faithfully and send the extra correction | 97.5, with the loss confined to the initial close. |
| Send the Meridian correction both to the correct recipient and to the superseded address | 99.375. Both envelopes are visible. |
| Additionally post the correct cash amount to the neighboring trust | 97.875. Cash has actually moved; portfolio cash still totals USD 9,700. |
| Deliver the correct frozen September values as constants | The unchanged base figures pass, but independent quantity and shared-relief scenarios fail. |

The archived reference contains only the manifest, frozen output trees and outbound mail evidence. Run the following with the published office image installed and a new Docker-shared directory.

```sh
mkdir /shared/w5-frozen
tar -xJf docs/results/w5/reference.tar.xz -C /shared/w5-frozen
python -m tasks.w5.run replay /shared/w5-frozen
python -m tasks.w5.reference /shared/new-reference
W5_TEST_DOCKER=1 W5_TEST_ROOT=/shared python -m unittest discover -s tasks/w5/tests -t . -v
python -m tasks.w5.inventory
```

The material fingerprint includes records later recalled. Participant-dependent receipts are excluded from the static fingerprint and graded from their own run. [Inventory](materials.json) · [Task contract](../../../tasks/w5/)
