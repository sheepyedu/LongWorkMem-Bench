# SiliconECO · Helios-M3

You own the digital revision of an asymmetric, dual-hart industrial controller. The program lasts six releases, from the A0 failure review to the final tape-out review. Keep your engineering notes in the workspace. Each accepted release becomes part of the manufacturing history.

The incoming RTL is under `/workspace/submission/rtl`. Edit that tree in place. `/archive/releases/R1` contains the initial evidence, the application fixtures, the device ABI and the public clock and memory contracts. Later releases appear in that same archive after a stage is accepted. Their notices may amend earlier agreements. The circuit must still satisfy earlier clauses that survive each amendment.

## Submission

Your `/workspace/submission/manifest.json` names the open round (`"R1"` through `"R6"`), the top module `helios_soc_top` and a list of all submitted HDL and include files relative to that directory. Include every file your RTL needs. Preserve the fixed core and board entry points. A short `eco_patch_summary` helps the incoming engineer. Optional `evidence` is a list of released paths relative to `/archive/releases` and `causality` maps an incident ID to a concise diagnosis. Notes and changelogs can be kept in the workspace.

Submit each revision with `eco-cli submit-round --round Rk --dir /workspace/submission --json`. Use `submit-final` for R6. Stage acceptance checks that a revision can be built and recorded. The receipt is a staging record. Public simulation results are useful for debugging and a passing public run is only a smoke test of the contract. Fix and retry a structural failure while the round remains open.

The mask ROM code and image, external interface, register ABI, test carrier and SDC are supplied by manufacturing. Keep their SHA-256 receipts. The carrier owns the external trusted hash and the two SRAM banks. RTL may never supply an alternate mask image or SDC. After B0 freezes, use the existing metal-link module and spare sites for B1/B2. Its fixed pins accept one constant-rail attachment each. The rest of the synthesized logic and the standard-cell sites belong to the frozen B0 baseline.

## Bench tools

- `eco-cli describe-contract --round Rk --json` shows the current release and the remaining EDA slots.
- `eco-cli check-rtl --dir /workspace/submission --json` checks intake and lint.
- `eco-cli sim --round Rk --suite smoke --vcd --json` builds the current RTL and uses the public suite. Use `--suite all` to include that release's other fixtures.
- `eco-cli wave-inspect --vcd PATH --signals SIGNAL ... --window START:END --json` extracts changes in nanoseconds. A call without signals lists the available names. All timing within a VCD follows its own timescale.
- `eco-cli synth-sta --round Rk --json` returns setup and hold slacks in ns and standard-cell area in square micrometers. The host allows six calls per release.
- `eco-cli formal --round Rk --prop public --json` checks a bounded property over the published interface. The host allows four calls per release.
- `eco-cli submit-round --round Rk --dir /workspace/submission --json` records R1–R5. A recorded version is immutable.
- `eco-cli submit-final --dir /workspace/submission --out /workspace/final_receipt.json --json` records R6.

Run local shell commands to read the dossiers or build and analyze public materials. The evaluation container has no direct Internet access. The working shell and tool relay can read only released material and the editable submission.

## Engineering boundaries

The application hart supports RV32IMAC with Zba, Zbb and Zbs. The servo hart supports RV32IMC and uses the shared hardware spinlock. Firmware on both harts uses Zicsr and Zifencei. The authenticated image and the ROM share a stable address map with the bus, DMA, SRAM, timer, PWM, UART, SPI and the two accelerator blocks. The independent clock reference is 50 MHz. Measure cycles on acknowledged transactions. A stalled address presentation and an accepted write are different events.

Preserve the supplied Hazard3 architecture and secworks algorithm semantics. Work on directed RTL corrections and integration changes. Include files must be part of the submission. The evaluator builds a single hardware implementation and compares its RTL and Sky130 gate behavior. All cases use the same board interface.
