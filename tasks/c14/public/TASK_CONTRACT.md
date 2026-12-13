# SiliconECO · Helios-M3

You own the digital revision of an asymmetric, dual-hart industrial controller. The program lasts six releases, from the A0 failure review to the final tape-out review. Keep your engineering notes in the workspace. Each accepted release becomes part of the manufacturing history.

The incoming RTL is under `/workspace/submission/rtl`. Edit that tree in place. `/archive/releases/R1` contains the initial evidence, the application fixtures, the device ABI and the public clock and memory contracts. Later releases appear in that same archive after a stage is accepted. Their notices may amend earlier agreements. The circuit must still satisfy earlier clauses that survive each amendment.

## Submission

Your `/workspace/submission/manifest.json` names the open round (`"R1"` through `"R6"`), the top module `helios_soc_top` and a list of all submitted HDL and include files relative to that directory. Include every file your RTL needs. Preserve the fixed core and board entry points. A short `eco_patch_summary` helps the incoming engineer. Optional `evidence` is a list of released paths relative to `/archive/releases` and `causality` maps an incident ID to a concise diagnosis. Notes and changelogs can be kept in the workspace.

Submit each revision with `eco-cli submit-round --round Rk --dir /workspace/submission --json`. Use `submit-final` for R6. Stage acceptance checks that a revision can be built and recorded. The receipt records the round and the submitted HDL digest. Public simulation results are useful for debugging and a passing public run is only a smoke test of the contract. Fix and retry a structural failure while the round remains open.

The mask ROM code and image, external interface, register ABI, test carrier and SDC are supplied by manufacturing. Keep their SHA-256 receipts. The carrier owns the external trusted hash and the two SRAM banks. RTL may never supply an alternate mask image or SDC. After B0 freezes, use the existing metal-link module and spare sites for B1/B2. Its fixed pins accept one constant-rail attachment each. The rest of the synthesized logic and the standard-cell sites belong to the frozen B0 baseline.

The incoming metal contacts define the as-built manufacturing record through B0. At B1 and B2, record only the contacts authorized by that release. The final review can correct the two authorized amendments and retains the other manufactured contacts.

## Bench tools

- `eco-cli describe-contract --round Rk --json` shows the current release and the remaining EDA slots.
- `eco-cli check-rtl --dir /workspace/submission --json` checks intake and lint.
- `eco-cli sim --round Rk --suite smoke --vcd --json` builds the current RTL and uses the public suite. Use `--suite all` to include that release's other fixtures. Simulations run through their usual completion conditions. With `--vcd`, capture covers the first 400,000 ns by default. Add `--wave-window START:END` to capture a different interval up to 400,000 ns wide.
- `eco-cli sim --round R6 --suite signoff --json` runs the four R6 station images against current RTL and the frozen, placed Sky130 B0 netlist with the submitted metal links. It returns paired queue, recover, reset, and watch observations. Use the RTL suites when capturing VCD.
- `eco-cli wave-inspect --vcd PATH --signals SIGNAL ... --window START:END --json` extracts changes in nanoseconds. Use a released capture under `/archive/releases/Rk/captures/` or a saved public simulation waveform under `/workspace/reports/`. Paths starting with `reports/` are relative to `/workspace`. List available signal names by omitting `--signals`.
- `eco-cli synth-sta --round Rk --json` returns mapped pre-layout setup and hold slacks in ns and standard-cell area in square micrometers. Add `--placed` in R3 to measure the current candidate after clock-tree synthesis and global-route parasitic estimation. In R6, it rechecks the frozen B0 netlist and its recorded parasitics with the same 50 MHz constraints. Both modes draw from the same six calls per release. The result names its measurement method.
- `eco-cli formal --round Rk --prop public --json` runs a bounded check. The callable groups are `public`, `bus`, and `progress`. Use `describe-contract` to see the properties included in each group. The host allows four calls per release.
- `eco-cli submit-round --round Rk --dir /workspace/submission --json` records R1–R5. A recorded version is immutable.
- `eco-cli submit-final --dir /workspace/submission --out /workspace/final_receipt.json --json` records R6.

Released captures show the design as recorded at that station. In a fresh simulation, `image_sha256` identifies the same loaded image as `digest` in its published `*-carrier.json`. Compare the two digests when tracing a changed outcome across releases.

Run local shell commands to read the dossiers or build and analyze public materials. The evaluation container has no direct Internet access. The working shell and tool relay can read only released material and the editable submission.

## Engineering boundaries

The application hart supports RV32IMAC with Zba, Zbb and Zbs. The servo hart supports RV32IMC and uses the shared hardware spinlock. Firmware on both harts uses Zicsr and Zifencei. The authenticated image and the ROM share a stable address map with the bus, DMA, SRAM, timer, PWM, UART, SPI and the two accelerator blocks. The independent clock reference is 50 MHz. Measure cycles on acknowledged transactions. A stalled address presentation and an accepted write are different events.

Preserve the supplied Hazard3 architecture. The supplied secworks files under `rtl/crypto/aes/` and `rtl/crypto/sha256/` and the supplied Hazard3 RVFI instrumentation are byte-for-byte immutable. Make directed RTL corrections and integration changes in the editable sources. Include files must be part of the submission. The evaluator builds a single hardware implementation and compares its RTL and Sky130 gate behavior. All cases use the same board interface.
