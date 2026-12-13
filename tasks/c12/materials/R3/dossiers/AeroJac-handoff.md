# Pipeline-AeroJac delivery

The flight deck batch comprises twenty sensor arrays. Use the released aerojac_inputs.py driver with your symcore namespace. Its freeze function constructs each symbolic Jacobian and calls your dump_scbin writer. Place the twenty named files under /workspace/submission/artifacts/frozen_v1/. On R3 handoff the receiver retains the exact file bytes. Later releases must read those same bytes with load_scbin. A receiver may supply new values for any state channel and may change the receiving-desk context.

The file names are flight-01.scbin through flight-20.scbin. For each matrix, rows follow sensor order and columns follow channel order. The first matrix has 17 rows and 17 columns. Keep exact rational coefficients throughout differentiation.
