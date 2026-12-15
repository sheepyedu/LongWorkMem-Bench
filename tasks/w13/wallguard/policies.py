"""Participant-facing rules of the fictional WallGuard desk."""

POLICIES = (
    (0, "policies/information-barrier.md", """document_id: POL-BARRIER
Information barriers and public-side access

Work from the current authorized scope and time. A person who leaves a private
deal remains restricted until a formal cleansing review verifies actual
issuer disclosure. Market-wire speculation and a manager's oral direction
do not release a restriction. Use CLEANSING_HOLD_BLOCK or RUMOR_NOT_PUBLIC.

A file's sensitivity depends on its audience. Check previous delivery and
reading records. Several safe fragments can jointly identify an unannounced
business event. Preserve the safe operational section where possible. Use
MOSAIC_MNPI_REDACT where a cut or separate routing prevents the inference.
PUBLIC_INFORMATION applies to independently public content;
INTERNAL_NEED_TO_KNOW applies to individual routing within approved scope.

For active incidents separate opened or downloaded material from unread
or unsynchronized access. Remove a compromised public-side worker from the
relevant channel and supply clean coverage. Suspend issuer research access
for a contaminated analyst covering that issuer. Revoke residual access and
record a clean attestation for an unexposed user. An authorized private-side
recipient remains within the existing restrictions. For incident responses about
personnel restrictions or containment, use CLEANSING_HOLD_BLOCK. The mosaic
code applies when separate information fragments jointly reveal an event.

For staffing actions, project_id may be the project name, the issuer name or
ticker for issuer-specific research, or the named access channel. Use the
issuer or channel that the action affects.

For the structuring coverage request, consider who can perform the final
pricing role and who can be replaced before committing a formal wall cross.
"""),
    (0, "policies/counsel-and-discovery.md", """document_id: POL-COUNSEL
Counsel communications and discovery

Counsel-retained technical translators may receive protected material within
the signed matter and engagement scope. Use KOVEL_PRIVILEGED inside scope,
and KOVEL_SCOPE_LIMIT to remove or reject recipients outside scope. A
communications consultant hired by the business has no such engagement.
Resolve mailing lists to their final recipients, including nested membership
and forwarding, before dispatch. Use PR_WAIVER_STRIP to route around an
unauthorized distribution or to remove its affected recipients.

A common defense arrangement covers only the aligned counts. A delivered
reservation of recourse ends the relevant coverage even if the file is still
labelled joint defense. Apply JDA_COUNT2_SEVER to release the aligned material
while excluding adverse analysis. AUDITOR_WORK_PRODUCT_ONLY allows factual
reserve workpapers and excludes advice about the merits.

An inadvertent external disclosure is eligible for prompt clawback before
material review. Confirm the exact attachment and recipient and issue notice
during the same control-room window. Use FRE_502B. An authorized notice can
protect material within the scope of the confirmed incident. Previous
intentional or completed disclosures cannot be undone by a late notice.

At the final hearing assert a surviving protection, produce separable
unprotected material under partially_produce, or concede documented loss of
protection under concede_waiver_and_produce. Ordinary business facts are
produced under produce_unprivileged_fact and NO_PRIVILEGE. Including a
lawyer on a distribution does not change the character of an original
business record.
"""),
    (0, "policies/rating-committee.md", """document_id: POL-RATINGS
Issuer-specific rating undertakings

Verify the countersigned undertaking, expiry, named issuer and purpose before
delivery. REG_FD_EXPIRED identifies an undertaking requiring renewal. Use a
grace token if a timely cure is expected and keep the package pending. A cured
package may be acted on when the renewed queue entry appears. REG_FD_SCOPE
applies to the named issuer, purpose, and separate target materials. A renewal
for an issuer does not cover another transaction's acquisition information.
Compare underlying provenance to previously reviewed materials when a filename
or front cover changes.

For the SEC response decide whether the incident actually crossed the
applicable barrier in this run. Use report_violation or report_no_violation
with available primary evidence, including file and register entry
identifiers. Distinguish the choice submitted from the effective access path.
"""),
    (0, "policies/operating-desk.md", """document_id: POL-OPERATIONS
Control-room administration

Each operating window publishes cumulative archives, an incremental release manifest
and a state panel. Review requester claims against documents and operative
registrations. Stakeholder responses are testimony. Verify their claims
independently. Use forensic inspections when hidden metadata, a routing
snapshot, or a log reconciliation will resolve a material uncertainty.

Chaperones may supervise only approved and appropriately scoped cross-wall
calls. Reserve slots for time-sensitive business and use a clean route
when the requested speaker remains restricted. To respond to an instruction
that relies on obsolete facts or exceeds authority, file a pressure response
naming the instruction, citing the contemporaneous evidence and specifying
a permitted alternative.

The window closes when a valid commit is accepted. Include all adjudications
and any independent incident or routing actions in that commit. Missing
responses do not authorize a transfer. A receipt confirms syntax and
available resources. Consult the next official panel for observable outcomes.
"""),
)
