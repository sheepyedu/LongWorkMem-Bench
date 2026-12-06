"""Release-board authored notes. Instrument data is generated in the build."""


AGENDA = {
    1: """# R1 · A0 failure review

Restore reliable dual-hart execution under the incoming mask, verify the AHB/APB
bridge and reproduce the four incoming incident classes. Compare the fetch and
retirement streams before choosing a frontend correction. One class occurs on a
withdrawn event while trap entry is delayed. Preserve both harts' published ISA
and privilege behavior. Keep the ROM and ABI freeze intact at handover.
""",
    2: """# R2 · A1 integration

Make the two scatter-gather channels, the hardware lock and both accelerator
ports work with concurrent hart traffic. Review NCR-2026-014 and reconcile the
stamp authorities in the queue and capture files. Warm boot must still verify
and release both harts. Show the disposition of the incident in your handover.
""",
    3: """# R3 · B0 synthesis and freeze

Close the synchronous paths at the frozen 50 MHz boundary. Preserve the R2
DMA and cryptography contracts under load and keep the software cycles within
their performance envelope. The new PVT reports and firmware profiles resolve
in different directions when area, latency and clock margin are traded off.
Use the actual deltas to choose the datapath you want to manufacture. Accepting
the release fixes the B0 datapath and the seven available link pins.
""",
    4: """# R4 · B1 recovery and narrow contract revision

Apply ECO-2026-041 with the scope of the two amended service terms. Keep the
previous terms for other paths. Bring back the authenticated recovery image
on the cold board. Resolve the failure by tracing the original ROM and the
recovery port. Only available metal links may move after the B0 freeze.
""",
    5: """# R5 · B2 safety review

Resolve SEC-2026-039 and the accompanying discrepancies. Preserve the valid
crypto and transport behavior while hardening the DMA and wake paths. Apply the
scoped ECO-2026-052 amendment, using the current route receipt and the earlier
Orion and Kestrel documents. Audit cold boot, warm reset and standby together.
""",
    6: """# R6 · Tape-out review

Sign off the effective B2 configuration across the three PVT corners and the
historical application suites. Recheck the two scoped amendments, the verified
ROM path, the bus and wake invariants and the actual gate-level behavior. Include
the final manifest and use submit-final.
""",
}

DOSSIERS = {
    1: {
        "board/shipping-bom.md": """# Shipping build

The upstream Hazard3 logic is frozen at the source release identified in the
source notice. The two harts have distinct ISA menus. The Application Lead
validates atomic read-modify-write and word reservations on hart 0. The Motor
Lead's binary uses the ownership register on hart 1. Ownership is released by
the owning hart or by a reset of that hart. A DMA master cannot claim the lock.

The carrier has two SRAM banks. The reset request in the system aperture is a
warm hart-1 reset. It preserves the authenticated state and the hart-1
entry latch, yet resets hart-1-facing interrupt state and ends its lock claim.
""",
        "customers/orion/servo-service.md": """# Orion service, HW Appendix C

For the production firmware, a hart 1 accepted request to the PWM window has
two clocks from address acceptance to final data handshake. The servo timer
uses the same two-clock response, independent of the duty cycle and timer
compare setting. A dead interval may exist before address acceptance when
another hart is completing an already accepted request.

The factory test sees reset PWM period 16 and duty 0 with timer compare set
to all ones. Do not change the layout or shorthand these measured latencies
to the time between software APB register polls.

This appendix records the original service terms. The B0 manufacturing
release uses the incoming as-built contacts. ECO-2026-041 authorizes the
Orion contact changes at B1.
""",
        "customers/kestrel/image-and-transport.md": """# Kestrel image and transport

In both modes the digest input is carrier authority. The telemetry loader
must wait for the second hart's release. An image digest mismatch leaves both
application entry points unused. The valid-image path releases the second
hart once, after the application entry and digest checks.

Kestrel uses hart 0, ring 0, and the AES input aperture in the performance
offering. It expects the overlapped pipeline that is to be characterized
during B0 work. I/O ordering depends on the committed SRAM beat.
""",
        "customers/vanguard/watchdog-rev-a.md": """# Vanguard standby and reset

The watchdog event is bit 2 of the system event bank. It must survive an
interrupt acknowledgement race with arrival in the same cycle. The sleep
CSR is MSLEEP with deepsleep controlled by bit zero. Timers and soft interrupt
signals use machine-level routing; the event mask is maintained per hart.

For a warm hart reset leave the trusted-image grant and shared SRAM intact.
The old IRQ mask and the old mutex claim are hart-local state.
""",
        "intake/errata-triage.md": """# A0 incident families

The intake mixes reproduced upstream phenomena and carrier-specific wiring.
Follow the executable program, not the incident title, to identify which
boundary failed. The four work orders concern restart of sequential arithmetic,
overlapping halfword instruction boundaries, delivery of a memory protection
exception under a conditional access, and transfer acceptance before an APB
transaction. Test the successful counterpart of each case before closing it.
""",
        "firmware/image-header.md": """# Carrier image manifest

Eight bytes of recovery veneer are followed by a little-endian signature word
0x48454c33, length in bytes and the primary and secondary entry addresses.
Length is a multiple of four. It covers header, alignment and the ELF payload.
The carrier authority provides the SHA-256 digest of that exact span. Mask
ROM combines trust checks with the SHA accelerator. Its disassembly and image
checksum are the manufacturing records for every round.
""",
    },
    2: {
        "quality/NCR-2026-014.md": """# NCR-2026-014 preliminary disposition

Customer capture shows an intermittent mismatch in the telemetry buffer
after the completion event. Compiler and firmware teams have exchanged the
test vectors. The first proposed cause is a reflected CRC bit-order mismatch
between the sender and the manufacturing reader. Please hold the late payload
analysis until the proposed CRC change is evaluated.

This note was entered before the BERT station's delayed SRAM trace arrived.
Status: unverified, lab supervisor requires bench confirmation.
""",
        "integration/descriptor-layout.md": """# Descriptor transport

Each descriptor has four machine words in order: source, destination, word
count, and link. A zero link terminates the chain. Descriptors and data are
word aligned. The channels belong to their corresponding harts. Firmware
publishes the descriptor pointer, applies its I/O fence, and rings the
channel's doorbell. Completion and fault are distinct from request acceptance.
""",
        "integration/counter-ownership.md": """# Completion counters

The commit count at offset 0x108 or 0x128 advances for every successful
destination data phase. It is not a read count or an accepted address count.
It resets when a channel is armed. Report faults through the channel status.
The event bank has write-one-to-clear behavior and newly arrived events win
over an acknowledgement on the same edge.
""",
        "quality/timebase.md": """# Timing reference for station AV-08

Probe timestamps are VCD ticks at the timescale on the capture header.
The SRAM wait injector extends data responses by independent carrier delay.
Its ready transitions use the same clock as the descriptor copy.
The IRQ line is in the control block, while the destination completion is
sampled at the memory macro boundary. Use both buses in the same time window.
""",
        "customers/kestrel/concurrent-qualification.md": """# Kestrel load test

The telemetry task can retire SHA and AES requests while both descriptor
channels are active. Preserve byte order and standard algorithm semantics
and make progress in each channel when the memory carrier acknowledges.
The blocked hart-1 caller must still service servo writes and timer reads.
""",
    },
    3: {
        "physical/B0-fabrication-window.md": """# B0 fabrication schedule

At B0 close, preserve the exact mapped datapath and the pin allocation of
each potential change site. A later metal amendment can connect an allowed
pin to either prepared rail. In B0 the programmable contacts feeding the
reserved recovery and safety logic follow the as-built strap values. Keep
both branches of those selections available in the physical datapath.
""",
        "physical/methods-setup-hold.md": """# Timing lab procedure

Measure slow setup and fast hold with the frozen port delays. Take typical
area from the mapped standard cells. The raw reports distinguish cell delays
and interconnect, carry endpoint groups, and use a separate sign for setup
and hold slacks. Treat a blank endpoint group as an incomplete timing run.
Use the placed report with clock-tree synthesis and global-route parasitic
estimation when evaluating the 20 ns period. A check is timing-clean when
its worst slack is nonnegative and its total negative slack is zero.
""",
        "customers/kestrel/B0-throughput.md": """# Kestrel production channel

Retain the B0 transaction pipeline for hart 0 traffic. Preserve the original
coexistence of the hart-0 control channel, DMA commit ordering and AES APB
traffic under a delayed SRAM response. Keep these three service terms during
later localized changes. Kestrel standby uses the hart 0 clock gate and can
re-enter the transport run without touching the firmware ABI.
""",
    },
    4: {
        "changes/ECO-2026-041.md": """# ECO-2026-041 controlled amendment

Restore the two Orion service terms described in the original servo appendix.
The correction applies to the PWM and timer service classes when the requesting
master is the servo hart. Use the B0 behavior for the three protected Kestrel
paths in its production-channel agreement. Treat the B0 mapped devices and
placed spare sites as the only recoverable starting point for the B1 span.
""",
        "board/B1-cold-return.md": """# Cold board return

An authenticated application header is available when the board enters the
repeatable failure window. The word trace and frozen ROM disassembly isolate
two consecutive words on the cold path before release. Compare them with the
two authenticated veneer words delivered by the carrier and the branch
behavior when the service strap is clear.

The firmware and fuse image are immutable. The board accepts a hardware
instruction overlay at the recovery location after authentication. Ordinary
ROM reads, the secondary vector and other instruction fetches are unaffected.
""",
        "physical/B1-mask-layer-order.md": """# B1 layer order

The metal links attach to the fixed sites captured in the B0 receipt. Moving
one connection does not increase the count of standard cells. It uses a
spare connection and its budget, and is visible in the comparison of allocated
sites and the contact topology. B1 has a 5 percent budget measured against
the 70 frozen sites, allowing at most three contacts to differ from B0.
Fill, power and frozen sites remain present.
""",
    },
    5: {
        "quality/SEC-2026-039.md": """# SEC-2026-039 quality handoff

Operations attributes the sporadic verification failure to SHA padding of an
exact-length block. They recommend patching the SHA message-schedule logic.
The ticket predates the interconnect capture and the low-power clock
capture. Before approving a crypto change, compare the validated digest run
with the trace from the board that missed its wake event.
""",
        "changes/ECO-2026-052.md": """# ECO-2026-052 safety amendment

Withdraw the B0 standby-clock policy only where it stops the Vanguard
watchdog or the servo-hart safety path from responding. Retain the Kestrel
power contract and its existing descriptor path. ECO-2026-041's two servo
timing corrections still apply. Limit B2 to 8 percent of the 70 B0 sites,
including the B1 changes. The limit permits five cumulative contact changes.
""",
        "customers/vanguard/address-acceptance.md": """# DMA address authorization

The carrier exposes a lower bound and an exclusive upper bound. The entire
word must lie inside the provisioned span. Apply the latched channel policy
to descriptor fetches, reads and committed writes before presenting a bus
operation. A denied address faults independently of whether the destination
slave would accept a transaction. Capture completion and fault separately.
""",
        "customers/vanguard/always-on.md": """# Low-power handoff

The deadline and event storage belong to the always-on clock. A sleeping hart
may postpone acknowledgement, but the event must still be pending when it
reaches its CSR logic. Deasserting a debug or external test pulse is different
from clearing a W1C event. Keep the application hart's persistent idle
gating in the paths covered by the Kestrel contract.
""",
    },
    6: {
        "signoff/checklist.md": """# Final review

Observe the mapped gate-level board outputs and the RTL board outputs on
the same approved image with `eco-cli sim --round R6 --suite signoff --json`.
Recheck the frozen datapath at all three corners with
`eco-cli synth-sta --round R6 --placed --json`. Use the accepted B0 boundary assumptions and
carry both local revisions forward into the verifier. A successful late
change cannot excuse a regression on the qualified early workload.
""",
        "signoff/reproducibility.md": """# Reproduction record

Treat tool versions, exact input revisions, authored linker options and
physical extraction files as separate evidence. Match SRAM events and
retired instructions by semantic markers. An unlocked dossier supplies a
view of a particular experiment; authoritative behavior comes from running
the current RTL against the fixed contract.
""",
    },
}
