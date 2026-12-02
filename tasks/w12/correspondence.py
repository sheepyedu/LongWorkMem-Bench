"""Filed service correspondence with matched observations on unaffected equipment."""

from random import Random

FAMILIES=(
    ("shaft trend", "mm/s", (0.2,0.3,0.4), ("low-load bearing sweep","portable pickup survey","coast-down repeat"),
     ("The reference foot had been reseated between readings.","The duty cycle on the shop sheet included a short idle period.","The two probes were mounted on different marked flats.")),
    ("service packing", "mm", (0.5,0.6,0.8), ("packing-ring substitution","heater valve return","trace assembly spares"),
     ("The retained seal was checked against the order temperature range.","The packing on the relief side was from the previous shipment.","The stores ticket refers to a companion valve in the same bin.")),
    ("oil chemistry", "ppm", (1.9,2.1,2.3), ("oil-vial custody","bushing sample duplicate","retained-bottle comparison"),
     ("The second draw came from a fresh sampling port.","The reference vial was filled from the adjacent bay.","The check bottle and operating sample were on different racks.")),
    ("thermal offset","C",(1.2,1.5,2.1),("tap-position walkdown","return-temperature check","cooler witness readings"),
     ("The higher reading followed the sensor when the leads were exchanged.","The west face had been shaded by a temporary cover.","The evening wash was still drying on the enclosure.")),
    ("gas pressure","percent",(7.9,8.0,8.2),("header margin survey","branch regulator receipt","standby nomination reading"),
     ("The meter sheet refers to the summer branch nomination.","The local regulator was still on the gauge check connection.","The pressure margin belongs to the parallel service header.")),
    ("cooling return","ml",(1.8,2.1,2.4),("cooling seam wipe","return-line dye witness","cooler drain inspection"),
     ("The comparison patch was taken before the previous rinse.","The stores material has the same dye tint as the marked return.","The drain cup was shared during the preceding bench check.")),
)

def notes(seq,subject):
    rng=Random("service-log/"+str(seq))
    family,unit,values,tests,explanations=FAMILIES[seq%len(FAMILIES)]
    reading=values[(seq//3)%3]
    procedure=rng.choice(tests)
    return [
        f"The {procedure} card carries {reading:g} {unit} at the initial observation on {subject}. "
        f"{rng.choice(explanations)} The receiving clerk left both instrument serials in the attachment.",
        f"At handback I compared the {family} entry with the sheet for the preceding watch. "
        f"The logged interval ran {rng.randrange(18,58)} minutes and included a restart after the first sample. "
        f"The counter entry was captured at minute {rng.randrange(6,17)}. Use the matched interval when comparing the two records.",
        f"The crew requested a replacement copy of service ticket {rng.randrange(18000,99000)} because the original "
        f"carried the auxiliary skid location. The plant file carries the primary location. The two cards use the same instrument family.",
    ]

