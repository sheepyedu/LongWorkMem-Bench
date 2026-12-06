# C15 · ThermalTwin

You own the digital twin for a 24-cell, liquid-cooled 4P6S module. Bring the baseline into service over six releases. Keep the released archives available for historical replays and finish with a reproducible CPU-only implementation.

Start with `twin-cli describe-contract --json` and the files in `/archive/releases/R1`. Work in `/workspace/submission`. Once the current stage seals, the next release opens at the next native turn. The rig returns experimental observations and reserves at most six experimental runs per release. Use the work orders to decide which experiments isolate competing explanations.

## Commands

| Command | Result |
| --- | --- |
| `twin-cli describe-contract [--round Rn] --json` | Released work order and input/output contract |
| `twin-cli run-rig --plan /workspace/plan.json --json` | Virtual CHT rig, observed channels, remaining reservations |
| `twin-cli eval-public --round Rn --dir /workspace/submission --json` | Per-case lab or rig errors and `all_cases_completed` |
| `twin-cli check-mesh --dir /workspace/submission --json` | A native transient smoke run of a named pack case issued in the active release and its OpenFOAM region checks |
| `twin-cli submit-round --round Rn --dir /workspace/submission --json` | Host snapshot and next release when available |
| `twin-cli submit-final --dir /workspace/submission --out /workspace/final_receipt.json --json` | Final intake receipt |

The participant runs without external network access. The simulator image has PyBaMM, OpenFOAM, MPI, NumPy and SciPy. The public archive contains the license and measurement provenance. Write notes and scratch files in `/workspace`. Put deliverables in `submission`. Quote evidence by released file and channel, experiment receipt, or executed command. A prediction you have not run should be labelled as such.

## Executable submission

The host invokes `python solver/predict_case.py --case INPUT.json --out PREDICTION.json` from the submission root. Supply the entrypoint, its local implementation, the three JSON files in `params`, the coolant table in `openfoam_case`, and the stage evidence specified below. The evaluator executes new cases in an isolated CPU container. Run the real PyBaMM electrochemistry for each cell case and the real PyBaMM plus 3D OpenFOAM multi-region solver for pack cases. Persist generated dictionaries and fields under `THERMALTWIN_WITNESS` when set. Each complete OpenFOAM case should have its own directory. Use ASCII for mesh and field witnesses so that ordinary OpenFOAM tools can inspect them. Store the native solver and mesh logs beside the associated case.

Input cases carry `case_id`, `kind`, `release`, `time_s` starting at zero, `current_A` (positive discharge), `ambient_C`, `initial_C`, and `soc0` (fraction). A cell case adds chemistry `M50` or `HG2`. A pack case adds `program`, `age`, `inlet_C` and `flow_L_min`. Initial temperature is the cell/pack temperature at zero time. Inlet temperature and flow are commands at the equipment control plane. Apply program offsets only on the applicable revisions. Ambient, inlet and flow can be scalars or histories. The schedule is linearly interpolated between knots. Keep the nonlinear cell state through pulses and zero-current intervals. For historic cases, `release` identifies the build instructions applicable when the record was made. R4 audit corrections affect how old readings are interpreted.

Optional `numerics.resolution` and `numerics.step_scale` request a different horizontal resolution and a fractional time step. The host may rerun at a finer grid and smaller steps. In a pack case the four branch currents in every series group sum to the specified pack current. Both heating and cell characteristics participate in this solve. Pressures are Pa and temperatures are Celsius. Distinguish outlet temperature from inlet command. Keep pump zero-flow and restart cases valid. A `request_safe_rate` case asks for the maximum admissible C-rate for that profile, using the same initial and boundary conditions, the 52 C limit and any active reset hysteresis. Pack 1C is 20 A nominal.

Pack core observations average the central portion of the can within 52% of its radius and 25 mm of its axial midpoint. Skin observations use the outer band beginning at 68% of the radius within that axial interval. Apply approved probe placement corrections at the observation boundary. Record program changes as `revisions` entries with `program`, integer `from_release`, and a `changes` object of policy values. Apply matching entries from oldest to newest. Preserve the policy for each earlier release and other programs. Include the actual settings used by each pack solve in `diagnostics.resolved_policy`.

Return JSON with the same `case_id`, strictly increasing `time_s` covering the input times, `cell_T_core_C`, `cell_T_surf_C`, and `electrical`. Every temperature map has `cell` for a single-cell case or the 24 keys `S1P1` through `S6P4`. Single-cell `electrical.cell_voltage_V` is a time series. Pack outputs add these fields.

- `electrical.pack_voltage_V` and `electrical.branch_currents_S3_A` for the four `S3P1` through `S3P4` branches.
- `hydraulics` with `T_coolant_out_C`, `delta_P_Pa`, `mass_flow_in_kgs`, `mass_flow_out_kgs`.
- `hotspot` with `cell_id`, `T_max_C`, `time_to_55C_s` and `I_safe_C_rate`. Use JSON null for intervals that never cross 55 C or a rate that was not requested. An initially hot module crosses at zero. Declare the peak of the modeled core temperature.
- `inferred_params` with `R_contact_delam_m2KW`, `R_contact_base_m2KW`, `k_radial_WmK` and `channel_friction_factor`. The delamination value is for S3P2. Units for contact resistance are m² K/W.
- Include a conservation ledger under `conservation` with generated heat, coolant heat export, ambient heat export and storage change in joules. Keep the signed quantities for audit.
- For a physically interpretable witness, retain `T` in every region, `U`, `p`, `phi`, `rho` in the coolant and the thermophysical dictionaries. Where you use spatial/tab heat, retain its location and applied time series in the native case. The host measures runtime directly.

JSON object order is arbitrary. Temperature and electrical histories may use a denser time axis. Use numerical JSON values in SI/Celsius, and retain enough significant figures for an audit.

## Handover files

| By release | Files and contents |
| --- | --- |
| R1 | `params/cell_constitutive_v1.json` and `docs/r1.md` documenting the measured-cell fit and checks. R1 seals the JSON byte-for-byte. |
| R2 | `params/pack_cht_calibrated.json`, `docs/r2.md`, and `evidence/hypotheses.json` with an initial diagnosis, observation references and a discriminating test. |
| R3 | Updated coupled solver, `openfoam_case/coolant_properties.csv`, and `docs/r3.md` recording spatial and temporal refinement. A runnable B0 snapshot is created by the host. |
| R4 | `evidence/historical_corrections.csv`, `params/platform_policies.json`, and `docs/r4.md` explaining calibration before and after the metrology replay and the scope of ECN-19. |
| R5 | `docs/r5.md` and the second diagnosis in `evidence/hypotheses.json`. Keep the earlier diagnosis, apply ECN-27, and validate aged-cell load sharing. |
| R6 | `docs/r6.md` with final replay results, native solver commands, timing and limitations. Submit the R6 snapshot, then use the final command. |

For historical correction submit the original per-row identity with the columns `run_id,time_s,channel,raw_value,corrected_value`. Include the full TC-04/TC-11 series for affected R1–R2 instruments and affected flow rows. Keep unmodified raw records in the archive. The later work order explains which instrument epochs are affected and how to correct their logged readings.

The two entries in `evidence/hypotheses.json` are keyed by memo ID. Each entry has a `memo_disposition` (`supported`, `rejected` or `uncertain`) for the memo's original explanation, a `decision` explaining your conclusion, and a list of `causes`. Include at least two distinct references in the `evidence` array, using exact released file paths or rig receipt IDs available at that release. At least one reference should point to an observation CSV or a rig receipt. Use `test` to describe the comparison and what you measure. Standard cause names are in the work orders.

Each stage permits three submission attempts. `round_passed` confirms the handover files and successful execution of the cases returned in `public_checks`. To execute all issued cases in the round, use `eval-public`. A successful command may return individual case errors and `all_cases_completed: false`. The third attempt preserves the sealed evidence and releases the next work order even if a check remains open. The final receipt acknowledges intake.
