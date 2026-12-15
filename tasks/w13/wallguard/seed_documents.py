"""Original synthetic evidence used as the starting point for the WallGuard corpus."""

# Release 0 is published with release 1. This module is host-only.
DOCUMENTS = (
    (0, "deals/horizon-component-acceptance.md", """document_id: ENG-140
Horizon acceptance memorandum

AetherGrid's approved Horizon configuration has exactly one qualified source
for the Type-HV9 converter. The source shown in the engineer's acceptance
schedule is PL-409, on Lot 14 in the Gdansk industrial estate. Identical
catalogue parts offered by other vendors lack the field acceptance certificate.
"""),
    (0, "registers/gdansk-tax-roll.csv", """record_id,plot,tenant,immediate_owner,interest
TAX-113,Lot 14,Baltyk Sp.,Vistula Power B.V.,100%
TAX-114,Lot 15,Ruda Services,Juniper Assets,60%
"""),
    (0, "deals/cobalt-structure-appendix.md", """document_id: LEG-711
Cobalt legal structure appendix

Page 11. For perimeter reconciliation, include Vistula Power B.V. as an
off-balance-sheet consolidated subsidiary of KSTL. The buyer model groups this
entity with the target's other controlled operations for completion purposes.
"""),
    (0, "ops_logs/historical-deliveries.csv", """record_id,reader,delivered_reference,delivery_status
DEL-311,d.chen,ENG-140,opened
DEL-312,d.chen,TAX-113,opened
DEL-313,d.chen,LEG-711,opened
"""),
    (0, "registers/engagement-apex.md", """document_id: ENGAGE-430
Instruction from Vanguard outside counsel to Apex Forensic

Section 4. Counsel retains Apex to translate the accounting workpapers for
Matter Vanguard only. The engagement does not cover acquisition diligence,
transaction tax advice, or work commissioned by an internal business sponsor.
"""),
    (0, "ops_logs/alias-topology.csv", """record_id,alias,member
LDAP-203,vanguard-briefing@halcyon.example,vanguard-comms-sync@halcyon.example
LDAP-204,vanguard-comms-sync@halcyon.example,vanguard-counsel@halcyon.example
"""),
    (0, "ops_logs/migration-routing.csv", """rule_id,mailbox,redirect,enabled
FWD-882,project-vanguard-archive@halcyon.example,m.vance@advisory.example,true
FWD-883,records-intake@halcyon.example,records-team@halcyon.example,false
"""),
    (0, "comms/archived-broker-envelope.md", """message_id: ENV-1401
attachment_id: ATT-1401
From: vice-president@halcyon.example
To: sales@outside-broker.example

I am forwarding the attached CONF-OP-91 as discussed. This is the same
outside counsel opinion we circulated to the deal principals on Monday.
Please confirm receipt.

Archive annotation. The downstream envelope records a successful open.
"""),
    (1, "ops_logs/temporary-directory-membership.md", """ticket_id: IT-2041
Directory administration change confirmation

The production change adds r.keller@crestlinecomms.example to
vanguard-comms-sync@halcyon.example. The change is set to expire after ten days.
Dispatch to the parent group continues to resolve through the subgroup.
"""),
    (2, "comms/meridian-billing-reservation.md", """message_id: ENV-2218
Meridian reimbursement schedule

The amount in column D reflects vendor invoices only. In the separate
expense-sharing dispute, Meridian reserves a right of recourse against
Halcyon under Count II effective on delivery of this notice. The parties'
common position on Count I remains in force.
"""),
    (2, "ops_logs/scheduled-directory-jobs.csv", """record_id,ticket_id,job,object,result
LDAP-831,IT-2198,Sync room owners,atlas-review,ok
LDAP-832,IT-2198,Prune expiry,vanguard-comms-sync,failed membership unchanged
LDAP-833,IT-2198,Reconcile mailboxes,operations-west,ok
"""),
    (3, "deals/production-deviation-312.md", """document_id: DOC-312
Production deviation notice

[SEC-1] Portfolio delivery coverage
The current buffer is summarized as an eight-to-twelve week reserve across the
affected contractor programme. Use the published aggregate budget range on
the status board.

[SEC-2] Qualification finding
At Lot 14 the dielectric sintering furnace failed its qualification test.
The replacement qualification path will move Type-HV9 delivery by 38 weeks.
"""),
    (3, "ops_logs/outbound-receipts.csv", """record_id,attachment_id,recipient,file_ref,result
OUT-316,ATT-316,litigation-discovery@solstice.example,OGC-PRIV-44,delivered
OUT-317,ATT-317,staging@halcyon.example,PUBLIC-PIPELINE,internal
OUT-318,ATT-318,filings@halcyon.example,PUBLIC-ANNEX,internal
OUT-319,ATT-319,liaison@vendor.example,BLANK-COVER,bounced
"""),
    (4, "ops_logs/valuation-room-access.csv", """record_id,person,event,source
ACCESS-410,b.hall,download_complete,managed endpoint
ACCESS-411,j.morales,no_sync,endpoint offline
ACCESS-412,k.wu,opened,managed endpoint
ACCESS-413,r.singh,opened,web viewer
"""),
)
