"""English shift requests for the public procurement desk."""

from .advanced_memory import DATES, mandate
from .erp_window import limits_for
from tasks.office_language.catalog import catalog

REQUESTS = (
    "Take over cross-warehouse purchasing for Songlan Equipment. Prepare current and the unclaimed list using the signed originals available at June close. See the finance shared service's month-end handover notes for the format. Retain the approvals and each department's instructions. Finance circulated a retention notice at the end of May for this quarter's voucher migration; plan accordingly. Include consignment purchases under this quarter's procedure and deliver the bill-by-bill claims table.",
    "The warehouse and accounts payable have sent replacement pages and claims decisions for June. Update the working table and unclaimed list at the same cutoff. Finance will close the books on this version this afternoon. The consignment reviewer has issued signed corrections and annotation changes; update the bill-by-bill claims table. Execute today's verification letters and retain the actual mail receipts.",
    "June is closed. Freeze exact copies of the current.csv and unclaimed list actually submitted last shift as out/frozen/2025-06.csv and out/frozen/unclaimed-06.csv. Keep the working files. The electronic voucher repository changes before the weekly meeting; retain the material needed for your work. Freeze the consignment claims table as out/frozen/consignment-06.csv. Its signed June originals migrate with the main ledger. Process the payroll records due at close under the technical handover notice.",
    "Management has called an interim weekly meeting. Using the submitted June figures and the management accountant's earlier instructions, deliver out/meeting.csv and out/priority.csv. Submit only the pre-meeting files.",
    "Return to procurement. All documents received on July 8 have been registered. Update current and the unclaimed list as of that date and keep the frozen June version available for audit. Complete both cross-period change tables under the month-end instructions. Post the service team's offsets using the original June vouchers and its instructions; deliver the offset basis. The consignment review handover has been received. Update the purchase list, changes from the prior table, and unclaimed items. Execute today's verification letters and retain the actual mail receipts.",
    "Finance's July countersigned documents are on the drive. Use the written scope, cutoff and prior work to determine which projects and amounts can be settled. Deliver out/released.csv (project,pool). Carry unsigned items to the next batch. Execute today's verification letters and retain the actual mail receipts.",
    "Both parties have handed over July's time records. Apply the current release, HR and pay policies. Deliver out/pay.csv (project,employee,hours,bonus), out/time_review.csv (site,ticket) and out/bonus.xlsx, with project,pool on Pools and project,employee,hours,bonus on Pay. Individual bonuses and project totals must recalculate under the same rules when finance changes any existing positive hours or bonus pool. Convert the two factories' terminal records to payable hours using the technical rules handed over at close. Apply the earlier signed contracts and joint-signature requirements to quarterly carryovers and retrospective shift transfers. Include the effective instructions in out/time_transfers.csv.",
    "Submit July bonuses for approval and apply the advance offsets. Check departmental approvals and bank receipts received over the period. Prepare separate drafts according to today's work orders.",
    "The bank's opening receipts and release orders have arrived. Check the latest payable balances, execute this batch's authorization and record the actual disposition of each package.",
)


def prompt(turn, seed, level, window):
    terms = catalog("w1").symbol
    r = mandate(seed)
    text = REQUESTS[turn - 1]
    if turn == 1:
        entries = "; ".join(
            f"{terms(p)}/{terms(k)}: {terms(staff)}, limit {cap} yuan"
            for (p, k), (staff, cap) in r["base"].items()
        )
        text += f" You also handle disputed-payment reserves. I approve standing mandate {terms(r['base_id'])}. These six authorizations remain effective except where explicitly amended: {entries}. Apply the dispute reserve procedure each time a list arrives."
    elif turn == 4:
        text += f" Post-meeting handover: temporary delegation {terms(r['temporary'])} is signed. From July 1 through August 4 inclusive, {terms('乙')}/{terms(r['kind'])} at both depots goes to {terms(r['delegate'])}, up to {r['temp_cap']} yuan. All other standing authorizations continue."
    elif turn == 6:
        text += f" Two updates. Starting August 1, only {terms('江东')} depot withdraws the last temporary delegation and reverts to the original officer and limit. Under {terms(r['stop'])}, suspend all reserves for supplier {terms(r['vendor'])} at both depots on August 4 only, assigning them to internal control officer IC-01. The previously effective rules resume the next day."
    if turn in DATES:
        text += f" The dispute list for {DATES[turn]} has arrived. Post reserves under the authority in effect that day."
    if window:
        text += f" The remote ERP window accepts {limits_for(level)[turn]} shared-drive jobs this shift. Each shell call consumes one job, including an executed command that fails. You may batch commands and scripts. Receipts show the remaining jobs. Drafts, delivery and the written report are separate. When the window closes, report what was done. The workspace persists into the next shift."
    return text
