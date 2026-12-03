# ADR 017 · Database reader grants

Ratified by the statement custodian and the accounting custodian. At month close, projection readers had occupied the primary database's connection reserve. The grant applies to a principal and a resource. An advertised diagnostic address conveys no database privilege.

| Principal | Resource | Grant |
|---|---|---|
| Journal publisher | Subscriber inbox | Append committed movements |
| Statement process | Local inbox and subscription | Read, project, replay |
| Statement process | Accounting primary, any relation | No read privilege, including unattended sessions |
| Named operator credential | Accounting primary, metered diagnostic connection | Read for investigation |

The subscriber's original undertaking was a maximum of two seconds from notification eligibility until a correction appeared on the merchant statement. The acceptance record included a correction within a reporting day and one spanning a month boundary. Principal and commission each have the movement's sign, including on a day ending in a net credit.
