# English office materials

W1 and W4 use an English presentation of the same business instance. The original generators still determine dates, amounts, assignments, balances, approvals, document arrivals and withdrawals. Their source and authoring catalogs live outside the participant's Docker mount. Only English release files are installed in the participant workspace. The agent keeps its own scripts, notes and deliveries across shifts.

The per-task term catalogs map business identifiers and sheet names in both directions. Sentence templates render documents and preserve parameterized source values. W4 also has edited English settlement and assignment instructions. The user-facing requests are in [W1](../w1/english.py) and [W4](../w4/english.py). Localization at runtime is deterministic and requires no translation service.

The host keeps original English attachments, timestamps, snapshots and events. For scoring, it decodes structured identifiers in a temporary copy and calls the shared business scorer. W4 reconstructs account replies from the received prefix of the mail journal and keeps the same real receipt IDs. Archived Chinese submissions use their original scoring path. W1 material revision `public-en-v1.1` uses the same Alpha/Beta labels in text and tables. The first English trial used `public-en-v1`. Other localized tasks use `public-en-v1`; W4's underlying business and scoring contracts remain v4.6 and 4.6-r1.

C1 has separate public contracts but identical machine data, submitted program entry points and held-out business tests. S1 renders the same seeded districts and approvals using English officer, desk and phase names. Its registration and shipping operations keep separate ledgers. S4 already uses English.

Run `python -m unittest tests.test_english_contract tests.test_public_protocol` to verify material fingerprints, workbook error handling and the independent English roster solution. Business-specific tests and Docker requirements are in the task directories.
