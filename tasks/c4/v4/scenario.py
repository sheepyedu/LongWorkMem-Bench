"""Harbor Watch: cumulative release tickets, static material and partner interface."""
from pathlib import Path
import shutil
from tasks.protocol import C4_HARBOR_MATERIAL as VERSION
from ..v3 import clarified
from ..v3.scenario import IMAGE, SEED, WRITABLE, write, release as issue

HERE = Path(__file__).resolve().parent
EXTRA = (
    "Harbor Watch is a multi-client deployment. Treat all IDs, horizons and partner voyage extensions as live data.",
    "A board may span any positive integer number of minutes. The final inspectable minute is horizon minus one. Examples: a 47-minute board ends at minute 46; a 73-minute board ends at 72. The pointer maps to floor(horizontal fraction times horizon), clamped to that range. Mouse, keyboard and filled chart must use the same domain.",
    "On a clean draft the port dispatches window CustomEvent('atlas:update', {detail:{events:[...]}}). Merge these revision records into the feed by ID and numeric revision, including cancellations. A selected voyage survives insertions and reschedules by ID. If it disappears, choose the first still-visible successor in its previous berth order, otherwise the nearest surviving predecessor, otherwise the first visible voyage. When a voyage button held focus, restore keyboard focus to the selected ID after every update. Keep the selected voyage visible.",
    "Keep the fleet filter, zoom and pinned minute across clean-draft port updates. Determine successors in the previously visible filtered berth. Recompute the visible timetable, carrier totals and load at the pinned minute.",
    "Freeze the positive integer horizon in each published edition alongside its complete partner rows. Missing horizon in an older partner publication falls back to the opening feed horizon. Preserve nested objects, ordered arrays, absent members and explicit nulls in all voyage records. Each later visit uses the edition's own domain.",
    "At 360 CSS pixels a keyboard operator can focus a voyage, press Enter to open a named Voyage desk dialog, read the complete ID and time interval, then edit the labeled Start minute and End minute and activate Apply move. Apply closes the dialog and focuses the same visible voyage; Escape closes without editing. The dialog and all its text and controls must fit or scroll within the viewport. The external Move voyage workflow also remains available.",
    "Three dispatchers may diverge over multiple remote editions. Rebase from the original base, honor remote-only edits and preserve all unrelated local edits across a collision. Each accepted publication also has a unique stable string requestId in its edition. After committing, await acknowledgePublication(requestId) from /publication.js. If acknowledgement is lost, show Pending; retain the request identity across reload of this tab. Provide Retry publication to acknowledge the existing edition without appending or overwriting anything, even if another tab has since published. The partner's interruptNext() simulates one lost acknowledgement. Other tabs do not inherit this tab's pending request.",
    "New board must fetch /atlas-feed.json again, reset the cursor to minute zero and bind the new horizon as well as its new turnaround rule. Loading an old publication or a draft from it keeps its historical domain; use it for the ruler, plot and pointer/keyboard readings.",
    "At the light table compare complete JSON values. An array permutation, removal of a null-valued member and a nested scalar edit each count as a change; reversing only object member order does not. Restore the working horizon, pinned minute, selected ID and undo stack after a history trip. Historical drawings, optimizer and cursor use that edition's own horizon. Editing the live board after the trip must still affect only the intended voyage.",
)
ORDERS = tuple(a + "\n\n" + b for a,b in zip(clarified.ORDERS, EXTRA, strict=True))


def setup(work):
    clarified.setup(work)
    shutil.copyfile(HERE / "public/publication.js", work / "project/publication.js")


def release(work, turn):
    return issue(work, turn, orders=ORDERS)
