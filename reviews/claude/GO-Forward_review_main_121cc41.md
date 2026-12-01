> **Reference copy.** This is a read-only review of `main` @ `121cc41`, made on 2026-12-01.
> It was saved to the `review/code-audit-quick-wins` branch as a reference.
> Paths such as `evidence/...` point to the reviewers' local sandbox, which is not part of this repository.
> Line citations refer to `121cc41` and may have moved on later commits.

# GO-Forward: full-repository review of `main` @ `121cc41`

**Target:** `main` @ `121cc4108ee0` (Merge PR #12, 2026-11-19). This is a read-only review of a sandbox export.
**Review date:** 2026-12-01.
**Method:** Phase 0 used Haiku 5.5 ×2 (map and baseline). Phase 1 used 8 specialists (Sonnet 5.5 ×6, Opus 5.5 ×2). Phase 2 put every finding through adversarial verification on Fable 5.2. Phase 3 was synthesis by the lead (Opus 5.5).
**Volume:** 134 raw findings went through verification:
- 101 **CONFIRMED**
- 4 **PLAUSIBLE**
- 26 **DOWNGRADED**
- 3 **REJECTED**

They are merged below into about 60 root-cause items, with the source IDs kept for traceability (see Appendix F).

Citations are `path:line @121cc41`. Evidence paths such as `evidence/s1/...` are relative to the review sandbox (Appendix A).

---

## 1. Executive summary

- **The core GRDECL machinery is sound. The handoff around it is not.**
  - Sound: ZCORN/COORD indexing, `n*value` expansion, crop geometry and CellIndex ordering were verified exact. The CellIndex in the real Gassum T>Map return matches `gassum_base` exactly: 60,485 rows, 0 duplicates, 0 facies mismatches, 0.009 m maximum offset.
  - Not sound: the defects sit in the steps that move data between realizations, units, approaches and the DFM.
- **There are two critical defects that silently produce wrong science:**
  1. **The Union approach maps realizations by list position** ([C1](#c1)). Deselecting a model in the dashboard writes one scenario's porosity and permeability onto another scenario's grid, with exit code 0. Files named `r1/r2/r10` swap even when every model is selected.
  2. **Percent vs fraction is decided per cell** (`value > 1`) ([A1](#a1)). Any vol-% porosity or cement value ≤ 1 becomes a 50–100 % fraction, and Young's modulus drops to the 0.01 GPa floor. The real reference return holds about 290 such cells. The tightest rock therefore reaches the DFM as the softest.
- **The geomechanics → DFM inputs are weaker than the docs claim.**
  - The dashboard hard-codes φc = 0.40 and n = 2 and overwrites them on every save. As a result, the "carbonate/chalk" and "crystalline" formulas are the sandstone law with a different E_ref ([A2](#a2)).
  - Cells without porosity go to DFMGenerator as active cells holding −77777 for E, ν, μ and Gc ([A3](#a3)). That is 13,755 of 74,240 cells on the default MVP route.
- **Synthetic and real data are not kept apart** ([B1](#b1), [F1](#f1)):
  - Synthetic T>Map files can silently replace real returns.
  - Union, Control and Uber outputs carry no "synthetic" marker.
  - The Best-fit CellIndex append labels *real* data "Synthetic".
  - "Remove generated workflow data" deletes the returned real T>Map files and the saved calibration after one confirmation click.
- **The baseline toolchain is mostly green, but the safety net is thin** ([E1–E4](#e)):
  - `uv sync` works and 37 of 37 tests pass.
  - Coverage is 27 % of `scripts/` and 0 % of the 2,935-statement dashboard.
  - The geomechanics tests re-implement the formulas, so they cannot catch [A1](#a1).
  - There is no CI on push or PR, `ruff` reports 98 issues, and `mkdocs build --strict` fails.
- **Against its stated objectives, the dashboard is a partly working demonstrator** ([F](#f)):
  - Profiles: all four load. Convert, append, geomechanics and the viewers work on the demo data, and the scaffolds (Carbonate mesh/GOLEM, Fault Seal) are honestly marked.
  - MVP gap: the MVP route cannot obtain a T>Map return from the UI.
  - Siliciclastics gap: the Siliciclastics profile hides geomechanics and DFM, while its docs page shows both.
  - Claim gap: the "end-to-end geothermal exploration chain" is not delivered as claimed.
- **The DFM demo run did not produce output.** The one permitted DFMGenerator run on Michael's 180-cell demo grid exited 0 and wrote nothing, because its output path was 283 characters long. The dashboard nevertheless reported it as "completed" ([D3](#d3)). The trigger was the deep sandbox path, but the dashboard never checks for missing output.
- **The documentation is broad, but several headline items are wrong** ([G](#g)):
  - The documented `regenerate_synthetic_outputs.py` command crashes at its last step.
  - The profile docs mix MVP with Siliciclastics.
  - Three statements on the `DIPAZIMUTH` unit contradict each other. Static analysis of the executable shows the pipeline itself is numerically correct: the executable uses radians and the handoff converts.
- **Packaging is close to compliant** ([H](#h)):
  - The Apache-2.0 text is shipped, the executable's SHA-256 matches the notices, and no copyleft dependencies were found.
  - Missing: provenance for the executable (upstream commit or build), data rights for the 30 MB real T>Map export, the EU funding statement, and supply-chain pinning.
  - `.gitignore` silently un-tracks the `original_grdecl` input of new projects.

### Health by area

| Area | Rating | Justification |
| --- | --- | --- |
| A. Scientific fundamentals | 🔴 | The unit rule, the hard-coded parameters and the sentinel handoff silently corrupt DFM inputs. The preset ranges for ν, μ and Gc are plausible. |
| B. Workflow methodology and uncertainty | 🔴 | Synthetic data can replace real data, and the append without CellIndex is facies-blind. No uncertainty is propagated, although the strategy names imply it. |
| C. Numerical and data-pipeline correctness | 🔴 | Union realizations can swap (critical), sentinels are interpolated as numbers, and MAPAXES scaling is 6× wrong on two demos. The core indexing is exact. |
| D. Code architecture, quality, security, performance | 🟡 | No injection vectors and scaling is linear. However, the 4.9k-line monolith runs hidden-tab code, parsers are copy-pasted, subprocess and status handling is weak, and the dev launcher binds 0.0.0.0. |
| E. Testing, CI, reproducibility | 🔴 | No CI on push/PR, 27 %/0 % coverage, tautological geomechanics tests, and no provenance manifests. |
| F. UI and requirements | 🟡 | The main path works on the demos. Real data can be lost on cleanup, MVP and Siliciclastics routes stop early, and failures show as raw tracebacks or blank panels. |
| G. Documentation and developer instructions | 🟡 | Coverage is good, but the headline rebuild command fails, the strict build fails, the profile docs are wrong, and the formula docs overstate the implementation. |
| H. Packaging, distribution, licensing | 🟡 | Licences are compliant at the core, but executable provenance, data rights, the EU statement, supply-chain pinning and the `.gitignore` are gaps. |

### Top 5 risks

1. **[C1](#c1) Union realization mis-mapping (critical):** one realization's diagenesis lands silently on another realization's grid.
2. **[A1](#a1) Per-cell percent/fraction detection (critical):** tight or cemented cells reach the DFM with 50–100 % porosity and E at the floor.
3. **[B1](#b1)/[F1](#f1) Loss of real data and provenance (high):** synthetic data can overwrite real returns or be mistaken for them, and cleanup deletes real returns.
4. **[A2](#a2)/[A3](#a3) Geomechanics → DFM handoff (high):** the profile formulas collapse to one sandstone law, and −77777 moduli reach the DFM in active cells.
5. **[E1](#e1)–[E3](#e3) No regression safety net:** no CI and no value-level tests on the critical numerics, which is why risks 1–4 shipped.

---

## 2. Findings by area

Severity is the final, lead-calibrated value. "Verdict" is the Phase 2 outcome; where the lead changed a severity, the reason is given. Effort scale: quick < 30 min, moderate = hours to 2 days, major = design change.

<a id="a"></a>
### A. Scientific fundamentals (rock physics, geomechanics, DFM inputs)

#### Identified issues

<a id="a1"></a>
**A1: Percent vs fraction is decided per cell, so vol-% values ≤ 1 become fractions of 0.5–1.0 and E falls to the floor**

| | |
| --- | --- |
| **Severity** | critical (raised by the lead from high) |
| **Confidence / verdict** | high; CONFIRMED ×7 |
| **Effort / type** | quick; issue |
| **Sources** | SCI-1, NUM-3, CODE-3, TEST-3, UI-1, DOC-9, METH-2 |
| **Location** | `scripts/assign_geomechanical_properties.py:126-127 @121cc41` |

- **Evidence:** `phi = phi_raw / 100.0 if phi_raw > 1 else phi_raw`, and the same rule applies to cement at line 127. Five independent repros confirm it: `evidence/s1/`, `evidence/s3/probe/repro_unit.py`, `evidence/s5/repro/poro_units.py`, `evidence/o2/e8_unit_detection.py`, and the live UI run (walkthrough step 7). In that run, a vol-% array of 0.13–0.90 produced DFNPOROSITY 0.1345–0.90 and E 0.01–26.4 GPa, with no warning.
- **Real data:** the real reference return contains 283–293 intergranular-porosity cells ≤ 1 vol %.
- **Impact:** the stiffest, most fracture-prone cells (tight or cemented sandstone, crystalline, tight carbonate) are handed to the DFM as near-zero-stiffness, highly porous rock. `GeomechSource` stays at 1, so nothing flags it.
- **Why critical:** silently wrong scientific results on the shipped real data, on the default path.
- **Recommendation:** decide the unit once per property. Take it from the T>Map header tag `(vol %)` or the maximum of the valid values, add an explicit `--porosity-unit/--cement-unit {auto,percent,fraction}` option, and record the decision in the GRDECL comment and the manifest. Fail when a fraction field has values > 1. Show the detected unit and min/max in Tab 4. Add a regression test with mixed 0.5/20 vol % data.

<a id="a2"></a>
**A2: The dashboard hard-codes and overwrites φc, n, cement and stress factors, so the carbonate/chalk and crystalline formulas are the sandstone law**

| | |
| --- | --- |
| **Severity** | high |
| **Confidence / verdict** | high; CONFIRMED |
| **Effort / type** | moderate; issue |
| **Sources** | SCI-2, METH-12 |
| **Location** | `dashboard/streamlit_app.py:4424-4430, 4489`; `scripts/assign_geomechanical_properties.py:129-142 @121cc41` |

- **Evidence:** `defaults = {"critical_porosity": 0.40, "porosity_exponent": 2.0, "cement_factor": 2.0, "stress_factor": 0.0, ...}` replaces the loaded config on save. Every formula except `shale_porosity_stress` runs the same branch, `E = E_ref(1-φ/φc)^n (1+a_c C)(1+a_s σ/σ_ref)`. Repros are in `evidence/o1/`.
- **Impact:**
  - Chalk or grainstone with φ ≥ 0.40 gets E = 0.01 GPa.
  - In crystalline rock, porosity has almost no effect.
  - The shale branch reuses the sandstone n.
  - The Carbonates and Crystalline users get sandstone mechanics, contrary to the UI text and the docs.
- **Recommendation:** expose φc, n, a_c, a_s and σ_ref per facies, with formula-specific defaults (for example φc ≈ 0.40 for sandstone, 0.6–0.7 for chalk, and a small crack porosity for crystalline). Merge them into the loaded config instead of replacing it. Either implement the named formulas (Voigt-Reuss-Hill mineral mixing; a Walsh-type crack model) or rename them to what they compute.

<a id="a3"></a>
**A3: Cells without porosity are written as −77777 for E, ν, μ, Gc and porosity, and passed to DFMGenerator with ACTNUM = 1**

| | |
| --- | --- |
| **Severity** | high |
| **Confidence / verdict** | high; CONFIRMED ×2 |
| **Effort / type** | quick; issue |
| **Sources** | SCI-4, NUM-12 |
| **Location** | `scripts/assign_geomechanical_properties.py:123-125`; `scripts/crop_grdecl.py:171-197`; `dashboard/streamlit_app.py:2218-2220, 4760 @121cc41` |

- **Evidence:**
  - The shale fallback is off by default.
  - MVP `facies_config.json` sets `tmap_enabled: false` for facies 1 and 2, so on the default route 13,755 of 74,240 cells, touching 70.6 % of I/J columns, reach the `--dfn-minimal` handoff as −77777 with ACTNUM = 1. This was reproduced on real data.
  - Static IL analysis of the executable shows it skips only NaN, never queries ACTNUM, and only *prints* "Invalid value for Young's Modulus … will create errors".
- **Impact:** interbedded mudstones, which control fracture height, enter the DFM with negative stiffness and negative Poisson's ratio. With `AverageMechanicalPropertyData = true`, these values can contaminate the column averages.
- **Not runtime-tested:** running a project DFM was forbidden.
- **Recommendation:**
  - Block "Generate" while any active cell holds −77777 in a selected mechanical property, and report the count.
  - Alternatively, fill those cells with an explicit per-facies default and flag `GeomechSource = 3`.
  - Masking with ACTNUM = 0 will **not** work with this executable, according to the verifier's IL reading.

<a id="a4"></a>
**A4: The structural down-dip azimuth of the top horizon is wired by default as the DFM minimum-strain azimuth (`EhminAzi`)**

| | |
| --- | --- |
| **Severity** | medium (downgraded from high) |
| **Confidence / verdict** | high; DOWNGRADE |
| **Effort / type** | moderate; issue |
| **Sources** | SCI-3 |
| **Location** | `dashboard/streamlit_app.py:945, 4436-4453, 4617-4627 @121cc41` |

- **Evidence:** Michael's file labels the keyword `Property name in Petrel : EhminAzi`, which means "direction of maximum extension". GO-Forward fills it with the down-dip direction of a top horizon whose median dip is 1.75°. The resulting azimuths rotate through 360° across Gassum.
- **Impact:** the fracture strike follows the depth contours instead of a tectonic or present-day stress field. That is only defensible for outer-arc extension driven by curvature.
- **Why downgraded:** it is a visible, user-overridable default that mirrors the reference config. The arithmetic, units and frame are correct.
- **Recommendation:** default to a scalar regional azimuth from stress data (World Stress Map, breakouts; Zoback 2007). If a structural control is wanted, derive it from curvature (Lisle 1994), not from dip direction.

<a id="a5"></a>
**A5: The stiffness laws are mis-attributed and uncalibrated**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | high; CONFIRMED |
| **Effort / type** | moderate; issue |
| **Sources** | SCI-6 (docs side in [G3](#g3)) |
| **Location** | `scripts/assign_geomechanical_properties.py:129-142 @121cc41` |

- **Evidence:** the `(1-φ/φc)^2` law is a Phani-Niyogi-type empirical curve (Phani & Niyogi 1987). It is not the *linear* modified upper bound of Nur et al. (1998). E_ref is a fit constant. The shale branch `E_ref·exp(-nφ)` reuses the sandstone n, and there is no static/dynamic distinction.
- **Impact:** reviewers will read the documented "Nur/Mavko critical porosity" as an established physical model when it is an uncalibrated empirical curve.
- **Recommendation:** document the law as empirical, offer n = 1 (Nur), add a static/dynamic note, and calibrate the shale law separately.

<a id="a6"></a>
**A6: One shale-like depth-compaction fallback is applied to every profile**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | high; CONFIRMED |
| **Effort / type** | moderate; issue |
| **Sources** | SCI-7 |
| **Location** | `dashboard/streamlit_app.py:2212-2260, 4424-4430 @121cc41` |

- **Evidence:** the fallback uses φ0 = 0.55, c = 0.46/km and 0.015 MPa/m for granite, carbonate and siliciclastic rock alike.
- **Impact:** enabling the fallback in crystalline or carbonate projects creates artificially soft, porous domains that dominate fracture localisation.
- **Recommendation:** use profile-specific fallback presets. For example, chalk φ0 0.70, c 0.71/km (Sclater & Christie 1980), and a constant low crack porosity for crystalline rock.

<a id="a7"></a>
**A7: Default DFM settings amalgamate each column into one averaged mechanical layer of about 180 m**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | medium; PLAUSIBLE |
| **Effort / type** | moderate; issue |
| **Sources** | METH-11 |
| **Location** | `dashboard/streamlit_app.py:4616, 4652-4653 @121cc41` |

- **Evidence:** the defaults are `VerticalUpscalingFactor = -1` and `AverageMechanicalPropertyData = true`. Median column thickness is 178 m against a median cell thickness of 3.1 m. The executable has no effective-stress property directive, even though the UI text at line 4653 implies one.
- **Not runtime-verified:** running DFM was forbidden, so the effect of the defaults was not observed.
- **Impact:** the cell-scale diagenetic heterogeneity, which is the workflow's main product, barely reaches the fracture model.
- **Recommendation:** default to mechanical layering by facies or stiffness contrast (or factor 1 for cropped runs), show the resulting layer thickness, and warn when −1 is chosen.

**A8–A11 (low):**

| ID | Issue | Location | Sources | Verdict |
| --- | --- | --- | --- | --- |
| A8 | `FractureEnergy_J_m2` (G_c) is fed to the DFM's `CrackSurfaceEnergy` (γ ≈ G_c/2). The Tab 5 scalar default and the per-cell defaults are inconsistent. | `scripts/assign_geomechanical_properties.py:149` | SCI-5 | DOWNGRADE (from medium) |
| A9 | The linear cement multiplier (1 + 2C) accepts any "mineral" volume (calcite, dolomite, anhydrite) as cement. | `:127, 138` | SCI-14 | CONFIRMED |
| A10 | Cohesion and tensile strength are *required*, edited and saved, but never written or used. A missing unused key wipes out the whole facies. | `:107, 123` | SCI-12 | CONFIRMED |
| A11 | `DFNEffectiveStress_MPa` is written as `DFNEFFECTIVESTRESS` and then dropped by the minimal handoff. The DFM stress comes from Tab 5 scalars. | `scripts/append_best_fit_tmap_to_grdecls.py:231-249` | SCI-13 | CONFIRMED |

#### Verified as sound

- The DFM keyword and unit mapping is correct:
  - `YOUNGSMODULUS_PA` maps to `YOUNGSMODPA` in Pa.
  - Poisson's ratio and friction are dimensionless and per cell.
  - The scalar `DefaultEhminAzi` and `MaxConsistencyAngle` are converted to radians.
- **DIPAZIMUTH arithmetic** gives down-dip, clockwise from North. It was checked on analytic planes and a dome.
- **The MAPAXES frame is consistent with the DFM.** SCI-9 was rejected: the executable rebuilds pillars through the same MAPAXES transform.
- **Presets are within published ranges:**
  - ν 0.22–0.33 (Gercek 2007)
  - μ 0.45–0.65 (Byerlee 1978)
  - G_c 30–100 J/m² (Atkinson & Meredith 1987)
  - The Athy fallback lies between the Sclater & Christie (1980) shale and shaly-sand values.
- **The numerical guards are correct:** `max(0, 1-φ/φc)`, the E floor and the ν clamp.

#### Areas for improvement

- Calibrate E_ref and φc against Gassum core or log data. None is in the repository.
- Put DOI citations next to every preset, in both the UI and the docs.
- Add a static vs dynamic modulus option.
- Add a short "assumptions" panel in Tab 4 listing what is a constant and what is derived.
- Ask the DFMGenerator author (Michael Welch) to confirm the input conventions: angle unit, frame, NaN vs ACTNUM, and the meaning of G_c vs γ. Record the confirmation in the repo.

#### Quick fixes

The quick fixes for this area are [QF-2](#qf), QF-5, QF-26 and QF-27.

<a id="b"></a>
### B. Scientific workflow methodology and uncertainty

#### Identified issues

<a id="b1"></a>
**B1: Synthetic T>Map data can silently replace real returns, and provenance labels are missing or inverted downstream**

| | |
| --- | --- |
| **Severity** | high |
| **Confidence / verdict** | high; CONFIRMED ×3 |
| **Effort / type** | quick (guards); moderate (provenance); issue |
| **Sources** | METH-9, UI-8, TEST-10 |
| **Location** | `scripts/generate_synthetic_tmap_data.py:16, 121-137`; `scripts/append_best_fit_tmap_to_grdecls.py:295`; `scripts/append_multi_realizations_union_tmap_to_grdecls.py:115 @121cc41` |

- **Evidence:**
  - Synthetic files are written under the real Geocosm header, in vol %, into the same `02_*` folders that hold real returns. The only marks are a filename suffix and `#` comments.
  - With a real and a synthetic file side by side, the Union append silently takes the synthetic one, and the Control append mixes both into one series.
  - In the other direction, the Best-fit CellIndex append hard-codes `-- Synthetic T>Map-style properties` into *real* outputs.
  - The UI run confirmed that `*_with_union_tmap_properties.grdecl` contains no "synthetic" anywhere.
  - Outputs embed absolute local paths, which also leaks the user name, and no input hashes.
- **Impact:** placeholder relationships can flow through geomechanics into the DFM and be mistaken for real diagenesis results. This is a scientific-integrity risk for a funded demonstrator.
- **Recommendation:**
  - Write synthetic data to `02_*_SYNTHETIC` folders, or refuse to write when non-synthetic files are present.
  - Add a machine-readable provenance header (`data_source=synthetic|tmap_real`, generator version, input sha256) and propagate it to every appended GRDECL, the geomechanics output and `run_manifest.json`.
  - Show a persistent SYNTHETIC banner in Tabs 2–5 and in the DFM results.

<a id="b2"></a>
**B2: Appending a return without CellIndex ignores facies and extends the end values into non-T>Map facies**

| | |
| --- | --- |
| **Severity** | high |
| **Confidence / verdict** | high; CONFIRMED |
| **Effort / type** | quick; issue |
| **Sources** | METH-4 |
| **Location** | `scripts/append_best_fit_tmap_to_grdecls.py:334-421` (especially 400-420); `dashboard/streamlit_app.py:4239-4242 @121cc41` |

- **Evidence:**
  - The column series is keyed on I/J only.
  - At `pos == 0` and `pos == len(series)` the end values are copied.
  - This contradicts WORKFLOW.md:47 ("excluded cells … receive −77777") and :79 ("only fills cells between returned control points").
  - Repro: E4 in `evidence/o2/e2_e3_e4_mini_experiments.py`.
  - The dashboard routes any Best-fit return without CellIndex to this path automatically.
- **Impact:** shale cells receive sandstone porosity and permeability and are then flagged as T>Map-sourced (`GeomechSource = 1`).
- **Recommendation:** key the series by (facies, I, J), write −77777 outside the same-facies [zmin, zmax], and correct the docs.

<a id="b3"></a>
**B3: The default append (the first 12 of 30 columns) and the default geomechanics porosity use intergranular porosity P10, not total porosity**

| | |
| --- | --- |
| **Severity** | medium (downgraded from high) |
| **Confidence / verdict** | high; DOWNGRADE |
| **Effort / type** | quick; issue |
| **Sources** | UI-4 |
| **Location** | `dashboard/streamlit_app.py:4205-4212, 3511-3520 @121cc41` |

- **Evidence:** in the UI run, "12 of 30 returned property column(s) selected" ended at `IGV P10`, so total porosity and permeability never reach the GRDECL. On the real example, this default gives a median E 2.4× higher than total porosity P50.
- **Why downgraded:** the choice is shown on screen, so it is a poor default rather than a hidden error.
- **Recommendation:** preselect total porosity P50 and permeability, or require an explicit choice. Show the percentile and the porosity definition next to the property name.

<a id="b4"></a>
**B4: The four multi-realization strategies propagate no uncertainty, and their names and docs overstate what they represent**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | high; CONFIRMED (METH-7); DOWNGRADE to low (METH-5, METH-6) |
| **Effort / type** | major; improvement |
| **Sources** | METH-7, METH-5, METH-6 |
| **Location** | `docs/index.md:27`; `scripts/assign_geomechanical_properties.py:68-151 @121cc41` |

- **Evidence:**
  - All four strategies return one deterministic value per cell per realization.
  - Nothing summarises the spread across realizations.
  - The T>Map P10 and P90 values are per-cell marginals, not joint scenarios.
  - Differences in burial and thermal history between the subsidence and supply scenarios cannot reach T>Map, because Control and Uber share a facies-envelope response surface. Union preserves the geometry only.
- **What each strategy represents:**
  - **Best-fit:** one model, direct.
  - **Union:** all realizations, exact, batched.
  - **Control:** a shared facies response surface sampled on control columns.
  - **Uber:** an all-facies column lookup table.
- **Impact:** users and funders may read the four options as uncertainty quantification, and PORO10/PORO90 runs as pessimistic/optimistic cases.
- **Recommendation:**
  - Now: rename or redescribe the strategies.
  - Later: an ensemble mode of realizations × T>Map quantiles → geomechanics → cropped DFM, with per-cell P10/P50/P90 summaries (Caers 2011; Scheidt & Caers 2009).

<a id="b5"></a>
**B5: Sampling is one point per cell centre with no pinch-out or ACTNUM filter, so 44 % of the base model's T>Map points are zero-thickness ghost cells**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | high; CONFIRMED (METH-8); DOWNGRADE to low (NUM-6) |
| **Effort / type** | quick; issue |
| **Sources** | METH-8, NUM-6 |
| **Location** | `scripts/build_best_fit_grdecl_to_pointset.py:40-54, 65-98 @121cc41` |

- **Impact:** T>Map run time is wasted on cells with no volume. Facies statistics and coverage metrics are weighted by cell count, not rock volume.
- **Recommendation:** skip cells below a thickness threshold and cells with ACTNUM = 0, record the threshold in the header, and optionally carry the cell volume as a point attribute.

<a id="b6"></a>
**B6: Return matching is fragile and reports no coverage**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | high; CONFIRMED (METH-13, NUM-15); DOWNGRADE to low (CODE-9) |
| **Effort / type** | quick (coverage report); moderate (index matching); issue |
| **Sources** | METH-13, NUM-15, CODE-9, UI-15 |
| **Location** | `scripts/append_multi_realizations_control_tmap_to_grdecls.py:116, 177-180`; `scripts/append_best_fit_tmap_to_grdecls.py:194-232`; `dashboard/streamlit_app.py:2112-2141 @121cc41` |

- **Evidence:**
  - Control and Uber returns are matched by XY text rounded to 2 decimals, and the `ControlColumn` ID they already carry is ignored.
  - 37 % of Gassum cells have another cell centre within 0.05 m, so the XYZ fallback is ambiguous.
  - The dashboard's provenance caption can show a filename-only match as if it had been verified.
- **Impact:** any change in T>Map's coordinate formatting empties the appends silently. A Best-fit return paired with the wrong same-size GRDECL is accepted without complaint.
- **Recommendation:** match on (facies, ControlColumn) or (facies, I/J index), print matched/total per realization, and fail below 100 % unless overridden.

**B7–B8 (low):**

| ID | Issue | Location | Sources | Verdict |
| --- | --- | --- | --- | --- |
| B7 | Returned T>Map values are not range-checked. The real reference return contains −110 MPa effective stress. | `scripts/append_best_fit_tmap_to_grdecls.py:273-303` | METH-16 | CONFIRMED |
| B8 | Scenario burial history is not propagated to T>Map. Already counted under B4. | `scripts/build_multi_realizations_grdecls_to_union_pointsets.py:88-106` | METH-6 | DOWNGRADE |

#### Verified as sound

- **CellIndex identity:** an exact round trip on the real return.
- **Reduced Best-fit with CellIndex:** facies-keyed interpolation at 50 m spacing keeps 30.5 % of the points. The total-porosity P50 MAE is 0.26 vol % and the effective-stress MAE is 0.026 MPa.
- **Control/Uber response surface:** the f(facies, X, Y, Z) concept is defensible, because T>Map burial depth equals −Z exactly.
- **Crystalline classification:** a user-assigned rock-type integer mapping is a transparent design.

#### Areas for improvement

- Add a capability and assumption matrix per strategy.
- Use volume-weighted statistics.
- Add QC reports per append (coverage, ranges, units).
- Add an ensemble mode (see [Strategic recommendation 5](#s5)).

<a id="c"></a>
### C. Numerical and data-pipeline correctness

#### Identified issues

<a id="c1"></a>
**C1: The Union approach identifies realizations by list position, so a subset or a different order silently gives a realization another realization's T>Map values**

| | |
| --- | --- |
| **Severity** | critical |
| **Confidence / verdict** | high; CONFIRMED ×3 |
| **Effort / type** | quick (guard) / moderate (stable identity); issue |
| **Sources** | METH-1, NUM-2, CODE-1 |
| **Location** | `scripts/build_multi_realizations_grdecls_to_union_pointsets.py:74, 105`; `scripts/append_multi_realizations_union_tmap_to_grdecls.py:105-114`; `dashboard/streamlit_app.py:3902-3954, 2886-2901 @121cc41` |

- **Evidence:**
  - The builder writes `Realization` = `enumerate(grdecls, start=1)` over the `--grdecl` multiselect list.
  - The appender re-derives the index from `sorted(grdecl_dir)` and looks up `attrs_by_realization.get(realization_index, {})`.
  - Repro `evidence/s1/r3_union_identity.py`: building with `b_second, a_first` gives `a_first` all 10 when it should be 20, with exit code 0.
  - The verifier showed the dashboard reaches the same result. The multiselect returns selection order, and natural sort vs lexicographic sort swaps `r2` and `r10` *even with all models selected*. The Control legacy fallback shares the pattern.
- **Impact:** one subsidence or supply scenario's porosity and permeability are written onto another scenario's grid, then carried into geomechanics and the DFM. No error is raised and no coverage hint is shown.
- **Recommendation:**
  - Write a realization manifest (index → GRDECL filename + sha256) next to the point sets, or put the source stem in each point row.
  - Look up by name in every appender, refuse to append when the sets differ, and pass the same `--grdecl` list from the dashboard.

<a id="c2"></a>
**C2: The sentinels −999 and −77777 are linearly interpolated as data in the Control, Uber and reduced Best-fit appenders**

| | |
| --- | --- |
| **Severity** | high (the verifiers split between high and medium; the lead kept high) |
| **Confidence / verdict** | high; CONFIRMED (NUM-1, METH-3); DOWNGRADE (CODE-2) |
| **Effort / type** | quick; issue |
| **Sources** | NUM-1, CODE-2, METH-3 |
| **Location** | `scripts/append_multi_realizations_control_tmap_to_grdecls.py:125-142`; `scripts/append_multi_realizations_uber_tmap_to_grdecls.py:128-146`; `scripts/append_best_fit_tmap_to_grdecls.py:510-521 @121cc41` |

- **Evidence:**
  - Interpolating between 100 and −77777 gives −38838.5.
  - The Control CLI end-to-end run gives `100 -449.5 -999 -349.5 300 400` (`evidence/s1/r2_sentinel.py`, `r6_control_e2e.py`, `r7_bestfit_reduced.py`).
  - The sibling `append_column_interpolated_properties` already filters sentinels through `valid_number`, at lines 387-392.
- **Why high:**
  - Against: the shipped real return has 0 mixed (facies, XY) series out of 7,523, so the demo data never triggers it.
  - For: `prepare_geocosm_cellindex_handoff.py:144` tells the provider to return −77777 *per point*.
  - The resulting values (for example −38878.5) pass `valid()` in geomechanics and the dashboard's exact-match masks.
- **Recommendation:** use one shared `interpolate_series()` that drops sentinel or NaN samples before bracketing and returns NO_VALUE when a bracketing neighbour is missing. Add tests with sentinel-bracketed series.

<a id="c3"></a>
**C3: The MAPAXES transform assumes 1000 m axis vectors, and the shipped Carbonate and Crystalline demos have MAPAXES `0 0 0 6000 6000 6000`, so their coordinates are 6× too large**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | high; CONFIRMED ×3 |
| **Effort / type** | quick; issue |
| **Sources** | NUM-4, SCI-10, METH-14 |
| **Location** | `scripts/append_best_fit_tmap_to_grdecls.py:96-110`; `scripts/create_demo_grdecl_projects.py @121cc41` |

- **Impact:**
  - For non-1000 m MAPAXES grids, the point sets sent to T>Map are at the wrong world positions.
  - Viewers, smoothing distances and the DIPAZIMUTH fit are scaled too.
  - It is harmless only inside a self-consistent CellIndex round trip.
- **Recommendation:** normalise each axis vector by its length, validate orthogonality, honour `GRIDUNIT`, fix the demo generator, and add a test with non-1000 m, rotated axes.

<a id="c4"></a>
**C4: The "Petrel-standard" Uber export does not work with real or synthetic T>Map data, and its output would not be standard**

| | |
| --- | --- |
| **Severity** | medium (the verifiers split between high and medium; the lead set medium because the failure is loud and at the last step) |
| **Confidence / verdict** | high; CONFIRMED / DOWNGRADE |
| **Effort / type** | moderate; issue |
| **Sources** | METH-10, TEST-2, DOC-1, NUM-9, NUM-17, NUM-10, CODE-13 |
| **Location** | `scripts/write_petrel_standard_uber_grdecls.py:20-31, 49-64, 104-145`; `regenerate_synthetic_outputs.py:109 @121cc41` |

- **The writer cannot run on real or synthetic data:**
  - It requires `total_porosity_mean/stdev` and `permeability_mean/stdev`, which neither the real Geocosm header nor the synthetic generator provides.
  - The documented `regenerate_synthetic_outputs.py` therefore exits 1 at its last step. This was reproduced three times, in the S3, S5 and O2 runs.
- **Even when it does run, the output is not standard:**
  - It writes `PORO*` in vol %.
  - It copies −77777 into standard keywords.
  - It writes `ROCK` incorrectly.
  - It hard-codes the keyword `Facies`.
  - It emits keywords longer than 8 characters: 16 of the 30 real-export columns.
- **Recommendation:**
  - Map PORO to total-porosity P50 ÷ 100 and PERM to the geomean or P50, with an explicit kv/kh.
  - Write ACTNUM = 0 or a documented default instead of −77777, and drop ROCK.
  - Add `--property`, and generate unique keywords of ≤ 8 characters with a mapping table.
  - Meanwhile, make the regenerate script skip this step with a clear message.

<a id="c5"></a>
**C5: Writes are not atomic, and an interrupted run leaves partial realization sets with no message**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | high; CONFIRMED (CODE-6, UI-11); DOWNGRADE (NUM-8) |
| **Effort / type** | moderate; issue |
| **Sources** | CODE-6, UI-11, NUM-8 |
| **Location** | `scripts/append_multi_realizations_*_tmap_to_grdecls.py`; `dashboard/streamlit_app.py:2837-2884 @121cc41` |

- **Evidence:**
  - In the UI run, changing project during a Union append left 1 of 5 realizations written, with no message (`evidence/ui/rapid2_after.png`).
  - `zip()` silently truncates short property arrays.
- **Recommendation:** write `<name>.tmp` and then `os.replace`, use `zip(strict=True)` plus a length check, and warn on an incomplete output set.

<a id="c6"></a>**C6–C10 (medium/low):**

| ID | Issue | Severity | Location | Sources | Verdict |
| --- | --- | --- | --- | --- | --- |
| C6 | `crop_grdecl --dfn-petrel-style` writes `COORDSYS '1 5'` whatever NZ is. | medium | `scripts/crop_grdecl.py:155-162` | NUM-11 | PLAUSIBLE (the DFM effect is untested) |
| C7 | The demo generator evaluates ZCORN at half-index positions, which opens 12–17 m gaps between neighbouring cells. The Carbonate and Crystalline demos are "cracked" grids. | medium | `scripts/create_demo_grdecl_projects.py:56-60` | NUM-13 | CONFIRMED |
| C8 | The parsers are fragile: the crop parser drops one-line keyword forms and upper-cases names, and strict UTF-8 makes a cp1252 comment byte crash the run. | low | `scripts/crop_grdecl.py:27-45`; `scripts/append_best_fit_tmap_to_grdecls.py:66` | NUM-16, CODE-11, CODE-10 | CONFIRMED |
| C9 | Cell-centre X/Y ignores pillar inclination. This is exact for the vertical-pillar demos but wrong on listric faults. | low | `scripts/append_best_fit_tmap_to_grdecls.py:139-154` | NUM-5 | DOWNGRADE |
| C10 | Input validation gaps: spacing ≤ 0 hangs the builders; `--discrete-novalue` compares strings (`'0'` ≠ `'0.0'`); the dashboard filters only `> -999` at `streamlit_app.py:3338` and uses inconsistent coverage masks. | low | `scripts/build_multi_realizations_grdecls_to_control_pointsets.py:40-50`; `scripts/build_best_fit_grdecl_to_pointset.py:95`; `dashboard/streamlit_app.py:3338, 3463-3486` | NUM-14, NUM-7, CODE-17 | CONFIRMED |

#### Verified as sound

- ZCORN/COORD indexing is Eclipse-ordered, and lengths are validated.
- The CellIndex order is I fastest, then J, then K, and it matches the real T>Map file.
- `crop_grdecl` reproduces the subset exactly, including `--dfn-flip-j` on a faulted grid.
- `n*value` expansion and `--` comment stripping work, including `2*-77777`.
- The Best-fit CellIndex path range-checks the index and passes sentinels through.
- The Uber append and the builders check cell counts.
- `control_levels` and `z_levels` are monotone and include the top and base.

#### Areas for improvement

- Use one shared, tested GRDECL I/O module ([D2](#d2)).
- Parse ACTNUM.
- Use vectorised (numpy) geometry ([D6](#d6)).
- Include a coverage and units QC summary in every appender.

<a id="d"></a>
### D. Code development: architecture, quality, security, performance

#### Identified issues

<a id="d1"></a>
**D1: `streamlit_app.py` is a 4,876-line single script that renders every profile's tab bodies (hidden by CSS) on every run, so one malformed GRDECL crashes every tab**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | high; CONFIRMED ×2 |
| **Effort / type** | moderate–major; issue |
| **Sources** | CODE-8, UI-2 |
| **Location** | `dashboard/streamlit_app.py:3576-3619, 3843, 3745-4833; silent excepts at 231, 495 @121cc41` |

- **Evidence:**
  - The containers are mapped `[4,5,6,1,2,3]` and hidden with `nth-child(n+4){display:none}`.
  - Placing `garbage.grdecl` first produces a `ValueError … missing required GRDECL keyword(s): SPECGRID` traceback in every tab, from the hidden Tab 1 selector at line 3843 (`evidence/ui/mis5_*.png`).
  - The page also uses `importlib.reload` and silent `except` blocks.
- **Impact:**
  - A single bad file makes the project unusable until it is deleted by hand.
  - The page does redundant work on every rerun.
  - The dashboard is untestable, with 0 % coverage.
- **Recommendation:** render only the active profile's tab functions (`render(ctx)` per tab, one module each), validate GRDECLs when listing them, wrap each tab body with `st.error`, and add AppTest smoke tests.

<a id="d2"></a>
**D2: Parser and writer logic is copy-pasted in 15+ places, with an inverted module dependency, and the copies have already drifted**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | high; CONFIRMED |
| **Effort / type** | moderate; improvement |
| **Sources** | CODE-7, plus the H1 inventory (`evidence/h1/dup_bodies.py`) |
| **Location** | `scripts/*.py`; `scripts/grdecl_utils.py:9-16 @121cc41` |

- **Evidence:**
  - There are AST-identical copies of `is_pointset_file` ×3, `safe_name` ×3, `selected_property_indices` ×4 and `expand`/`expand_numeric`.
  - `pillar_xy`/`z_value` are shared between the dashboard and the Best-fit append.
  - `grdecl_utils` imports *from* a CLI script.
  - The drift is real: only one of the four interpolators filters sentinels ([C2](#c2)), and only one parser handles one-line keywords ([C8](#c6)).
- **Recommendation:** create a real `grdecl_io` module and import it everywhere (see [Strategic recommendation 1](#s1)).

<a id="d3"></a>
**D3: Long-running work and subprocess lifecycle are weak, and a DFM run with no output is reported as "completed"**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | CONFIRMED (CODE-4); DOWNGRADE (UI-5, from high); PLAUSIBLE (CODE-12) |
| **Effort / type** | quick (output check) / moderate; issue |
| **Sources** | UI-5, CODE-4, CODE-12 |
| **Location** | `scripts/run_dfn_generator.py:13-16, 33-56`; `dashboard/streamlit_app.py:1509, 2837-2880, 4755-4781, 4873 @121cc41` |

- **The DFM demo run:**
  - The single permitted run (`evidence/ui_data/MVP_Gassum_mvp/DFN demo runs/r_261201_120745_c100_1/`) logged `Error occurred while writing output file … Could not find a part of the path`. The path was 283 characters, over MAX_PATH.
  - The executable exited 0, so `run_status.json` says `completed` and the output folder is empty.
  - The results tab says "no GRDECL result was found" and suggests that the settings produced no fractures.
- **The run bookkeeping:**
  - A `Popen` failure leaves a stale "running" status.
  - Stop calls `taskkill` on a PID that may have been recycled.
  - Status JSON is rewritten on every log line.
  - Conversions block the script thread with no timeout and are orphaned on rerun.
- **Why downgraded:** the trigger was the 150-character sandbox root, and a default install has 40–60 characters of headroom. OneDrive paths and long project names reduce that.
- **Recommendation:**
  - After the executable exits, check that the expected outputs exist and scan the log for `Error occurred`.
  - Preflight the longest output path (< 240 characters).
  - Check PID identity (create time and command line) before `taskkill`.
  - Write status through a temp file and `os.replace`.
  - Run all long steps through the detached runner plus status-file pattern.

<a id="d4"></a>
**D4: The dev launcher binds all interfaces, and the UI launches a free-text executable path**

| | |
| --- | --- |
| **Severity** | medium (downgraded from high) |
| **Confidence / verdict** | high (static); DOWNGRADE ×2 |
| **Effort / type** | quick; issue |
| **Sources** | SEC-1, SEC-2 |
| **Location** | `run_dashboard.py:22-33`; `dashboard/streamlit_app.py:4583-4586, 4719, 4777 @121cc41` |

- **Evidence:**
  - The command has only `--server.headless true --server.port 8501`, and there is no `.streamlit/config.toml`. Streamlit 1.62 defaults to `0.0.0.0`.
  - The packaged launcher, by contrast, binds 127.0.0.1.
  - The executable path is checked only with `.exists()` before `Popen`, and the server also exposes folder import and project delete.
- **Why downgraded:** exploitation needs network adjacency and a firewall allowance.
- **Recommendation:**
  - Add `--server.address 127.0.0.1`.
  - Require `is_file()` and a `.exe` suffix, default to the bundled executable, and check its sha256 against the pinned value.

<a id="d5"></a>
**D5: Caches are keyed by path only, so previews go stale, and `grdecl_property_keywords` re-parses the file once per keyword on every rerun**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | high; CONFIRMED ×2 |
| **Effort / type** | quick; issue |
| **Sources** | CODE-5, PERF-1 |
| **Location** | `dashboard/streamlit_app.py:407, 1406, 1435, 2479, 2508, 2551, 2936-2981, 3425-3440 @121cc41` |

- **Evidence:** the uncached rescan takes 2.8 s for 13 properties on a 74k-cell grid.
- **Recommendation:** add `(st_mtime_ns, st_size)` to the cache keys and count tokens in a single pass.

<a id="d6"></a>
**D6: Per-cell Python lists and string tokens: 4M cells need 4–6 GB and about 40–50 s per stage, and vertical interpolation grows with nz²**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | CONFIRMED |
| **Effort / type** | major; improvement |
| **Sources** | PERF-2 |
| **Location** | `scripts/append_best_fit_tmap_to_grdecls.py:64-155 @121cc41` |

- **Evidence:** scaling is linear: 0.7 s, 8.7 s and 39 s for 100k, 1M and 4M cells.
- **Recommendation:** parse into numpy arrays, compute cell centres vectorised, use `np.interp` per column, and stream the realization loop.

<a id="d7"></a>
**D7: The documentation site loads `polyfill.io`**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | high; CONFIRMED |
| **Effort / type** | quick; issue |
| **Sources** | DOC-19 |
| **Location** | `mkdocs.yml:60-62 @121cc41` |

- **Evidence:**
  - The domain changed hands and was reported serving malware in June 2024 (Sansec, 25 June 2024; web report, not peer-reviewed).
  - MathJax is loaded unpinned from jsdelivr without SRI.
- **Recommendation:** remove polyfill.io, and self-host MathJax or pin it with SRI.

**D8 (low):**

| ID | Issue | Location | Sources | Verdict |
| --- | --- | --- | --- | --- |
| D8 | Project names over about 250 characters raise a raw `OSError`. Windows device names (CON, NUL) are accepted, which is harmless because a suffix is appended. Containment checks hard-code `\\` and case-fold. | `dashboard/streamlit_app.py:1562-1565, 1633-1640, 1687, 1729` | UI-14, CODE-18 | CONFIRMED |

#### Verified as sound

- There is no `eval`, `exec`, `pickle`, `yaml.load`, `shell=True` or `os.system` anywhere.
- All subprocess calls use argument lists.
- `valid_project_name` is a strict ASCII allow-list. Direct tests rejected `..`, `../x`, spaces, slashes, colons and non-ASCII names.
- `remove_project` resolves the path and checks containment before `rmtree`.
- There are no duplicate widget keys.
- Scaling is linear, with no quadratic loops in the parsers or builders.

#### Areas for improvement

- Logging instead of silent `except` blocks.
- Type hints on the shared helpers.
- One `paths.py` module that defines the folder names, which also fixes [G6](#g6).
- A background job abstraction.

<a id="e"></a>
### E. Testing, CI and reproducibility

#### Identified issues

<a id="e1"></a>
**E1: There is no test CI on push or pull request; tests run only on tags or manual dispatch, inside the release build**

| | |
| --- | --- |
| **Severity** | medium (downgraded from high) |
| **Confidence / verdict** | high; DOWNGRADE |
| **Effort / type** | quick; issue |
| **Sources** | TEST-1 |
| **Location** | `.github/workflows/windows-portable.yml:3-6, 21 @121cc41` |

- **Evidence:** the gap already shows at this commit: the strict docs build fails and ruff reports 98 issues.
- **Recommendation:** add `ci.yml` on push and pull request, running on ubuntu-latest and windows-latest:
  - `uv sync --locked --all-extras`
  - `python -m pytest --cov`
  - `ruff check`, with a committed `[tool.ruff]`
  - `python -m mkdocs build --strict`

<a id="e2"></a>
**E2: The geomechanics tests re-implement the formulas inside the test, so the `main()` path (lines 69-175) is never exercised**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | high; CONFIRMED / DOWNGRADE |
| **Effort / type** | moderate; issue |
| **Sources** | TEST-4, NUM-18, SCI-15, DOC-16 |
| **Location** | `tests/test_geomechanics.py:27-60 @121cc41` |

- **Impact:** [A1](#a1), [A3](#a3) and the keyword names cannot be caught by the suite, while the test count suggests geomechanics is covered.
- **Recommendation:** extract the per-cell computation into a pure function, test it against hand-computed values, sentinels, clamps and each formula branch, and add CLI-level tests on the mini grid.

<a id="e3"></a>
**E3: The highest-risk modules are the least tested: 27 % of `scripts/` and 0 % of the dashboard's 2,935 statements**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | high; DOWNGRADE (from high) |
| **Effort / type** | major; issue |
| **Sources** | TEST-5 |
| **Location** | coverage, per `evidence/baseline.md` |

- **Evidence:** coverage is 0 % for `run_dfn_generator.py`, `generate_synthetic_tmap_data.py`, `prepare_geocosm_cellindex_handoff.py`, `write_petrel_standard_uber_grdecls.py` and the Union and Control build/append modules.
- **Recommendation:** in priority order:
  1. Value-level round trips per approach: build, inject known values, append, read back per cell.
  2. Control/Uber interpolation against known profiles.
  3. Petrel writer.
  4. Crop handoff.
  5. AppTest smoke per profile.

<a id="e4"></a>
**E4: The fixtures are one tiny, regular, fully active 3×3×2 grid, and many assertions check only counts or existence**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | CONFIRMED ×2 |
| **Effort / type** | moderate; issue |
| **Sources** | TEST-6, TEST-7 |
| **Location** | `tests/conftest.py:9-137`; `tests/test_demo_generators.py:19-44`; `tests/test_crop_grdecl.py:11-41 @121cc41` |

- **Recommendation:** add a second fixture with ACTNUM holes, sloped pillars, rotated non-1000 m MAPAXES, a fault offset, sentinel and percent columns. Use index-valued ZCORN and assert exact values.

<a id="e5"></a>
**E5: The dependency declarations disagree with each other**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | CONFIRMED; DOWNGRADE (CODE-14) |
| **Effort / type** | quick; issue |
| **Sources** | TEST-8, PKG-12, CODE-14 |
| **Location** | `requirements-dashboard.txt:1-4`; `pyproject.toml:3-32`; `.github/workflows/windows-portable.yml:20 @121cc41` |

- **Evidence:**
  - `requirements-dashboard.txt` lower bounds (streamlit ≥ 1.36, pandas ≥ 2.0, numpy ≥ 1.24) are far below pyproject and `uv.lock` (1.62, 3.0.5, 2.5.2).
  - PyInstaller is pip-installed outside the lock.
  - `playwright` and `scipy` are declared but unused, and `websockets` is used but undeclared.
- **Recommendation:** generate the requirements file with `uv export --no-dev` (or delete it), and move PyInstaller into a locked build group.

<a id="e6"></a>
**E6: Generated outputs have no provenance manifest**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | CONFIRMED |
| **Effort / type** | moderate; issue |
| **Sources** | TEST-10, TEST-9 |
| **Location** | all append and build scripts |

- **Evidence:** two independent regeneration runs produced 61 of 76 byte-identical outputs. The other 15 differ *only* in an embedded absolute path. The synthetic noise is deterministic (blake2b) but keyed on row order, and no generator version is recorded.
- **Recommendation:** write a sidecar manifest per step: input sha256, script version or commit, arguments, synthetic flag, matched/unmatched counts. Use relative paths in comments and add a golden-hash test.

**E7 (low):**

| ID | Issue | Location | Sources | Verdict |
| --- | --- | --- | --- | --- |
| E7 | `smoke_test.py` validates three scripts and the default page only. It does not check the bundled executable, its hash, the legal files, or each profile. | `packaging/smoke_test.py:57-98` | PKG-10 | DOWNGRADE |

#### Verified as sound

- 37 of 37 tests pass in about 2 s, with no flaky behaviour.
- Desktop-launcher tests use temporary directories.
- The synthetic generator is deterministic.
- `uv sync --locked` works.
- Tests leave no files in the source tree other than caches (H2 tree diff).

<a id="f"></a>
### F. User interface and requirements (fitness for purpose)

**Implemented vs scaffolded, as observed in the live UI (S4):**

| Profile | Tabs visible | Implemented and working on demo data | Scaffold / placeholder | Gap |
| --- | --- | --- | --- | --- |
| MVP | 5 | Convert (all 4 approaches), append, viewers, FFM geomechanics, DFM run setup and crop | none | No UI way to generate or import a T>Map return ([F2](#f2)) |
| Siliciclastics | 3 | Convert, return import, append, viewers | Fault Seal Analysis | Geomechanics and DFM hidden, while the docs show them ([F3](#f3)) |
| Carbonates | 5 | Geomechanics write; DFM tab up to the launch button | Mesh/GOLEM/PHREEQC (clearly marked) | The geomechanics formula is the sandstone law ([A2](#a2)) |
| Crystalline | 4 | Rock-type geomechanics; DFM up to the launch button | none | Gassum facies names shown for rock types ([F5](#f5)) |

#### Identified issues

<a id="f1"></a>
**F1: "Remove generated workflow data" also deletes returned real T>Map files, the saved geomechanics calibration and DFM runs, after one confirmation click**

| | |
| --- | --- |
| **Severity** | high (raised by the lead from medium: irreversible loss of external data, the dialog's default scope, and a misleading description) |
| **Confidence / verdict** | high; CONFIRMED (executed against a private project) |
| **Effort / type** | quick; issue |
| **Sources** | UI-13 |
| **Location** | `dashboard/streamlit_app.py:1669-1752 @121cc41` |

- **Evidence:** `remove_project(remove_input=False)` deletes every sub-folder except `original_grdecl`, including `02_*_with_tmap_data`, `04_*/geomechanics_config.json` and `05_*` runs. The README claims these folders can be recreated, which is not true for real Geocosm returns.
- **Recommendation:** list the folders to be deleted with their sizes, keep returned-data and calibration folders unless they are ticked separately, and require typing the project name.

<a id="f2"></a>
**F2: The MVP demonstrator cannot complete the T>Map return step from the UI**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | CONFIRMED |
| **Effort / type** | quick–moderate; issue |
| **Sources** | UI-10 |
| **Location** | `dashboard/streamlit_app.py:87, 101, 115, 4116 @121cc41` |

- **Evidence:** the `generate_tmap` commands are defined but never wired to a widget, and the return-import expander exists only for Siliciclastics. In the UI run, the CLI had to be used.
- **Recommendation:** add a clearly labelled "Generate SYNTHETIC demonstration return" button in MVP Tab 2 (see [B1](#b1)), and enable the import expander for MVP.

<a id="f3"></a>
**F3: Siliciclastics projects cannot reach geomechanics or DFM, while `docs/workflows/siliciclastics.md` presents that chain with screenshots**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | CONFIRMED (live UI and AppTest) |
| **Effort / type** | quick (docs) / moderate (expose tabs); issue |
| **Sources** | UI-9, DOC-2 |
| **Location** | `dashboard/streamlit_app.py:3592-3619`; `docs/workflows/siliciclastics.md`; `docs/getting_started/profiles.md:17-42 @121cc41` |

- **Recommendation:** either expose the geomechanics and DFM tabs for Siliciclastics, or retitle the docs page and tell users to continue in an MVP project. Decide which profile is the "production" route.

<a id="f4"></a>
**F4: Failure states are unhelpful**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | CONFIRMED |
| **Effort / type** | quick; issue |
| **Sources** | UI-2 (see [D1](#d1)), UI-3, UI-14 |
| **Location** | `dashboard/streamlit_app.py:3411-3440 @121cc41` |

- **Evidence:**
  - A truncated GRDECL gives a silently blank inspection panel.
  - A malformed GRDECL gives raw tracebacks in every tab.
  - A very long project name gives a raw `OSError`.
- **Recommendation:** validate lengths and keywords, and name the failing keyword in an `st.warning`.

<a id="f5"></a>
**F5: New projects without a `facies_config.json` show the Gassum facies names for any data, for example on crystalline rock types**

| | |
| --- | --- |
| **Severity** | medium |
| **Confidence / verdict** | CONFIRMED |
| **Effort / type** | quick; issue |
| **Sources** | UI-12 |
| **Location** | `dashboard/streamlit_app.py:176-235 @121cc41` |

- **Recommendation:** use neutral "Rock type N" labels unless the project defines names.

**F6–F7 (low):**

| ID | Issue | Location | Sources | Verdict |
| --- | --- | --- | --- | --- |
| F6 | The "end-to-end geothermal-exploration chain" claim in the README and `docs/index.md` is not delivered. It is handoff and preparation tooling, with no reservoir-quality or exploration summary output. | `README.md:2, 10, 17`; `docs/index.md:10, 27` | METH-15 | DOWNGRADE |
| F7 | UX polish items. **Michael demo run:** it silently uses a 5×5×4 crop (100 of 180 cells) by default (UI-6), and the "Michael's supplied demo output" option can never show data because the folder is not in the repo (UI-7). **Messages:** success messages are lost after `st.rerun()`, and hints refer to tab numbers that do not match the visible tabs (UI-16). **File access:** native tkinter dialogs run in the server thread, with no browser upload option (UI-17, PLAUSIBLE). **Scaffolds:** the scaffold explanation appears only in tooltips (UI-18). | `dashboard/streamlit_app.py:1334-1340, 4733-4745, 68, 4788-4791, 3987, 1805-1850, 3669-3726` | UI-6, UI-7, UI-16, UI-17, UI-18 | CONFIRMED / PLAUSIBLE |

#### Verified as sound

- **Project-name validation** rejects spaces, unicode, `..`, `a/../b` and `../escape` with a clear message.
- **Scaffolds** are clearly marked and disabled.
- **Accessibility basics:** of 77 buttons, 2 are unnamed. No inputs are unlabelled, keyboard Tab order is sensible, and there is no horizontal scroll at 390 px. WCAG contrast was not measured.
- **Tab switching** is client-side and harmless.

<a id="g"></a>
### G. Documentation and developer instructions

#### Identified issues

| ID | Issue | Severity | Location | Sources | Verdict | Effort |
| --- | --- | --- | --- | --- | --- | --- |
| <a id="g1"></a>G1 | The documented `regenerate_synthetic_outputs.py` command (the "rebuild all four approaches" path) exits 1 at the Uber Petrel step. See [C4](#c4). | medium (the S5 verifier kept high; the lead aligned it with C4) | `README.md:174-181`; `WORKFLOW.md:140-150`; `docs/getting_started/quickstart.md:48-57` | DOC-1 | CONFIRMED | quick (skip step) |
| <a id="g2"></a>G2 | The profile docs are wrong. `profiles.md` lists three profiles and omits MVP. Its example uses `"Siliciclastics (MVP)"`, which the code does not recognise. `siliciclastics.md` describes the FFM/DFM tabs that this profile hides. `crystalline.md` refers to "Tab 4", which is the second visible tab. | medium | `docs/getting_started/profiles.md:17-42`; `docs/workflows/siliciclastics.md`; `docs/workflows/crystalline.md:30` | DOC-2, DOC-3, DOC-21, UI-9 | CONFIRMED / DOWNGRADE | quick |
| <a id="g3"></a>G3 | The geomechanics docs overstate the implementation. Friction and Gc are per-facies constants, not computed. Cohesion and K_Ic are listed as assigned but never written. The equations omit the floor and the stress term. Two formula names are aliases. The carbonate and crystalline pages promise mineral moduli and calibrated φc envelopes. Property names differ from the written keywords. | medium | `docs/api/scripts_reference.md:49`; `docs/workflows/siliciclastics.md:48-67`; `docs/workflows/carbonates.md`; `docs/workflows/crystalline.md:28-41`; `dashboard/README.md:39` | DOC-7, DOC-8, SCI-11, DOC-20, DOC-11 | CONFIRMED | moderate |
| <a id="g4"></a>G4 | Three statements on the `DIPAZIMUTH` unit contradict each other. The Tab 4 caption says "values are degrees". WORKFLOW.md says Tab 4 writes radians, although it writes degrees. The handoff converts to radians. Static IL of the executable shows it uses radians (no π/180 constant), so the **pipeline is numerically correct**, and the caption and WORKFLOW.md are wrong. | medium | `dashboard/streamlit_app.py:4453, 4760`; `WORKFLOW.md:190`; `scripts/crop_grdecl.py:195-196` | SCI-8, DOC-10 | CONFIRMED | quick |
| <a id="g5"></a>G5 | `mkdocs build --strict` fails because `docs/legal/third_party.md:19, 22` links outside `docs/`, which also breaks the Apache notice links on the site. mkdocstrings is configured but unused, the API reference is hand-written and incomplete, and about 10 % of script functions have docstrings. | medium | `docs/legal/third_party.md:19, 22`; `mkdocs.yml:30-37`; `docs/api/scripts_reference.md` | DOC-5, DOC-6 | CONFIRMED | quick / moderate |
| <a id="g6"></a>G6 | The geomechanics config JSON schema and CLI usage are documented nowhere. The output folder names in WORKFLOW.md differ from the code (`…from_union_interpolation` vs `…from_union_lookup`). | medium | `WORKFLOW.md:115-143, 192`; `regenerate_synthetic_outputs.py:80-104` | DOC-12, DOC-14 | CONFIRMED | quick |
| G7 | Developer docs: `testing.md` has `file:///c:/git/...` links, omits `test_desktop_launcher.py` and overstates what is tested (DOC-16). The install steps are inconsistent: `uv sync` gives no test tools, and pip is not equivalent (DOC-15). The facies-init command is interactive (DOC-13). Screenshots are stale or orphaned (DOC-4). There is no CONTRIBUTING, CHANGELOG or release procedure (DOC-17). `prepare_geocosm_cellindex_handoff.py` fails with its own defaults (CODE-15). | low | `docs/developer/testing.md:27-42`; `WORKFLOW.md:24, 36-43`; `scripts/prepare_geocosm_cellindex_handoff.py:19, 157-176` | DOC-16, DOC-15, DOC-13, DOC-4, DOC-17, CODE-15 | CONFIRMED / DOWNGRADE | quick–moderate |

#### Verified as sound

- The critical-porosity equation in the docs matches the code symbol by symbol.
- The dip-azimuth equation and its convention are correct.
- Most CLI flags and defaults match the code (H1 diff table).
- All mkdocs nav targets exist.

#### Areas for improvement

- Generate the CLI flag tables from argparse.
- Add a capability matrix (implemented / scaffold / planned) per profile.
- Add an "assumptions and limitations" page that cites sources.
- Add a CONTRIBUTING with an "add a profile" checklist.

<a id="h"></a>
### H. Packaging, distribution and licensing

#### Identified issues

| ID | Issue | Severity | Location | Sources | Verdict | Effort |
| --- | --- | --- | --- | --- | --- | --- |
| <a id="h1"></a>H1 | `.gitignore` re-includes `!data/*/0_original_grdecl/`, but the real folder is `original_grdecl`. New projects' input GRDECLs and `facies_config.json` are therefore silently ignored, and because the spec bundles git-tracked files they are not packaged either. This contradicts README.md:61. | medium | `.gitignore:20-24` | DOC-18 | CONFIRMED (scratch repo) | quick |
| <a id="h2"></a>H2 | The bundled `DFMGenerator_GRDECL.exe` has no verifiable provenance. PE version info says 2.4.2.0 (.NET Framework). The upstream v2.4.2 tag has no binary asset, and no commit, builder or toolchain is recorded. The SHA-256 matches `THIRD_PARTY_NOTICES.md`, but that hash lives in the same repo. There is also no "unmodified build of …" statement. | medium | `THIRD_PARTY_NOTICES.md:1-16`; `external-tools/DFMGenerator/README.md` | PKG-1, PKG-2 | CONFIRMED | quick |
| <a id="h3"></a>H3 | Release supply chain: actions are pinned to mutable tags while the workflow has `contents: write`, a third-party release action is used, PyInstaller is unlocked, any `v*` tag publishes, and there is no signing or attestation. | medium | `.github/workflows/windows-portable.yml:13-52` | PKG-6, TEST-12 | CONFIRMED | moderate |
| <a id="h4"></a>H4 | Data rights: a 30.9 MB "real T>Map export" of Gassum, about 43 MB of `data/` (including a byte-identical 7.17 MB grid stored twice) and the third-party DFN example are redistributed in the repo and the ZIP with no owner, licence or permission statement. | medium | `reference_examples/README.md:3-6`; `packaging/go_forward.spec:22-26` | PKG-7 | CONFIRMED | moderate |
| <a id="h5"></a>H5 | Windows-only assumptions are undocumented. String-separator containment checks make project delete fail on POSIX, and process control uses `taskkill` and creationflags. | medium | `dashboard/streamlit_app.py:65, 1218, 1687, 1729, 1805-1830`; `README.md:83` | PKG-11 | CONFIRMED | quick |
| H6 | `THIRD_PARTY_NOTICES.md` covers only DFMGenerator, not the Python runtime packages in the frozen ZIP (PKG-3). The EU funding acknowledgement is a logo only, with no statement, grant number or disclaimer, and the emblem falls under the blanket MIT claim (PKG-5). scipy is bundled through `collect_all` but unused (PKG-4). The launcher never refreshes seeded demos on upgrade, truncates its log, and has no single-instance guard (PKG-8, PKG-9). | low | `THIRD_PARTY_NOTICES.md`; `README.md:5, 194-196`; `packaging/go_forward.spec:9`; `packaging/desktop_launcher.py:21-39, 66, 100-115` | PKG-3, PKG-5, PKG-4, PKG-8, PKG-9 | DOWNGRADE / CONFIRMED | quick–moderate |

#### Verified as sound

- The project is MIT, the DFMGenerator Apache-2.0 text is shipped, and the executable's SHA-256 matches the notices.
- No GPL, LGPL or AGPL packages were found in the installed environment.
- The packaged launcher binds 127.0.0.1, and its script dispatch is restricted to the bundled directory.

### I. Cross-cutting: data provenance and safety

Several areas meet at one missing concept: a **provenance record that travels with the data**. That covers B1 (synthetic vs real), E6 (manifests), F1 (deletion of external returns), H1 (untracked inputs), H4 (data rights) and C1 (realization identity). The project currently relies on folder names, filename suffixes and `#` comments, and every one of those failed somewhere in this review. A small provenance layer would close all six. See [Strategic recommendation 3](#s3).

---

<a id="qf"></a>
## 3. Consolidated quick-fix list

The list is ordered so a developer can work from top to bottom. QF-1 comes first deliberately: it takes about 30 minutes and puts every later fix under regression protection. The critical and high items follow, then the medium items, then polish. All items are "quick" (under about 30 minutes, local, low risk), unless marked "quick+" (a quick guard now, with a moderate full fix in the linked finding).

| ID | Area | Location | Fix | Effort | Severity |
| --- | --- | --- | --- | --- | --- |
| QF-1 | E | new `.github/workflows/ci.yml` | Run CI on push and PR (ubuntu and windows): `uv sync --locked --all-extras`, `python -m pytest --cov`, `ruff check`, `python -m mkdocs build --strict`. Commit a `[tool.ruff]` config. (E1) | quick | medium |
| QF-2 | A | `scripts/assign_geomechanical_properties.py:126-127` | Decide the porosity and cement unit once per array: `--porosity-unit/--cement-unit {auto,percent,fraction}`, where auto means header `(vol %)` or the maximum of valid values > 1. Log the decision and add a test with 0.5/20 vol % data. (A1) | quick | critical |
| QF-3 | C | `scripts/append_multi_realizations_union_tmap_to_grdecls.py:105-114`; builder `:74, 105`; `dashboard/streamlit_app.py:2886-2901` | Write the GRDECL stem per realization into the point-set header, look it up by name in the appender, and fail when the sets differ. Pass the same `--grdecl` list from the dashboard. (C1) | quick+ | critical |
| QF-4 | C | `scripts/append_multi_realizations_control_tmap_to_grdecls.py:125-142`; `..._uber_...:128-146`; `scripts/append_best_fit_tmap_to_grdecls.py:510-521` | Add a shared sentinel-aware `interpolate_series()` that drops −999, −77777 and NaN before bracketing, and returns NO_VALUE when a bracket is missing. (C2) | quick | high |
| QF-5 | A | `dashboard/streamlit_app.py` (Tab 5 generate); `scripts/crop_grdecl.py:171-197` | Block DFM "Generate" while any active cell has −77777 in a selected mechanical property, and show the count. Offer the per-facies fallback. (A3) | quick | high |
| QF-6 | F | `dashboard/streamlit_app.py:1669-1752` | In "Remove generated data", keep the `02_*_with_tmap_data` folders and geomechanics config unless they are ticked separately. List the folders and sizes, and require typing the project name. (F1) | quick | high |
| QF-7 | B | `scripts/generate_synthetic_tmap_data.py`; `scripts/append_best_fit_tmap_to_grdecls.py:295` | Refuse to write synthetic files into a folder that holds non-synthetic returns (or write to `02_*_SYNTHETIC`). Remove the hard-coded "Synthetic" comment from real-data output. Add a `DATA SOURCE: SYNTHETIC` comment to the Union, Control and Uber outputs. (B1) | quick+ | high |
| QF-8 | B | `scripts/append_best_fit_tmap_to_grdecls.py:400-420` | In the column path without CellIndex, key by (facies, I, J), do not extrapolate, and write −77777 outside the same-facies sampled interval. (B2) | quick | high |
| QF-9 | D | `run_dashboard.py:22-33` | Add `"--server.address", "127.0.0.1"`. (D4) | quick | medium |
| QF-10 | D | `dashboard/streamlit_app.py:4583-4586, 4777` | Require `is_file()` and the `.exe` suffix for the DFM executable, default to the bundled one, and compare its sha256 with the notice. (D4) | quick | medium |
| QF-11 | D | `scripts/run_dfn_generator.py:46-56` | After the executable exits, check that the expected outputs exist and scan the log for `Error occurred`; otherwise set the status to `failed`. Preflight the output path length (< 240 characters). (D3) | quick | medium |
| QF-12 | B | `dashboard/streamlit_app.py:4205-4212, 3511-3520` | Preselect total porosity P50 and permeability in the append, and total porosity P50 as the geomechanics porosity. Show the percentile and definition. (B3) | quick | medium |
| QF-13 | C | `scripts/append_best_fit_tmap_to_grdecls.py:96-110`; `scripts/create_demo_grdecl_projects.py` | Normalise the MAPAXES axis vectors by their length. Fix the demo MAPAXES and the half-index ZCORN (C7), regenerate the demo grids, and add tests. (C3, C7) | quick+ | medium |
| QF-14 | C | `scripts/crop_grdecl.py:155-162` | Write `COORDSYS 1 <cropped nz>`. (C6) | quick | medium |
| QF-15 | H | `.gitignore:23-24` | Change the negations from `0_original_grdecl` to `original_grdecl`. (H1) | quick | medium |
| QF-16 | D | `mkdocs.yml:60-62` | Remove `polyfill.io`, and pin MathJax with SRI or self-host it. (D7) | quick | medium |
| QF-17 | G | `docs/legal/third_party.md:19, 22` | Link to the GitHub blob URLs or copy the files into `docs/`, so the strict build passes. (G5) | quick | medium |
| QF-18 | C/G | `regenerate_synthetic_outputs.py:109` | Skip the Petrel step with a clear message when the mean/stdev columns are absent. Update README, WORKFLOW and the quickstart. (C4, G1) | quick | medium |
| QF-19 | G | `dashboard/streamlit_app.py:4453`; `WORKFLOW.md:190` | Correct the DIPAZIMUTH unit statements (GRDECL in degrees; the handoff converts to the radians the executable uses), and add a regression test for the conversion. (G4) | quick | medium |
| QF-20 | D | `dashboard/streamlit_app.py` cache functions; `:3425-3440` | Add `(st_mtime_ns, st_size)` to the `st.cache_data` keys, and count keyword lengths in one pass. (D5) | quick | medium |
| QF-21 | B | `scripts/append_multi_realizations_{control,uber}_...`, Best-fit | Print matched/total per realization, and fail below 100 % unless `--allow-partial` is given. (B6) | quick | medium |
| QF-22 | E | `requirements-dashboard.txt`; `pyproject.toml` | Regenerate the requirements file with `uv export --no-dev`, drop the unused `playwright`, move PyInstaller into a locked group, and declare `websockets`. (E5) | quick | medium |
| QF-23 | F | `dashboard/streamlit_app.py:3411-3440, 1562-1565` | Warn with the failing keyword on a truncated or mismatched GRDECL. Cap project names at about 40 characters and catch `OSError`. (F4, D8) | quick | medium |
| QF-24 | F | `dashboard/streamlit_app.py:176-235` | Use neutral "Rock type N" labels when the project has no facies config. (F5) | quick | medium |
| QF-25 | G | `docs/getting_started/profiles.md`; `docs/workflows/siliciclastics.md`; `WORKFLOW.md:115-143` | Document all four profiles with valid keys, state which profiles have FFM tabs, and fix the folder names. (G2, G6, F3) | quick | medium |
| QF-26 | A | `scripts/assign_geomechanical_properties.py:107, 123, 149` | Remove cohesion and tensile strength from `required` (label them "recorded only"). Rename `FractureEnergy` → `CrackSurfaceEnergy_J_m2` and document γ = G_c/2. (A10, A8) | quick | low |
| QF-27 | A | `scripts/append_best_fit_tmap_to_grdecls.py:231-249`; `dashboard/streamlit_app.py:4653` | Relabel `DFNEFFECTIVESTRESS` as provenance only, and remove the UI text implying the DFM reads it. (A11) | quick | low |
| QF-28 | C | `scripts/build_multi_realizations_grdecls_to_control_pointsets.py:40-50`; `scripts/build_best_fit_grdecl_to_pointset.py:95`; `dashboard/streamlit_app.py:3338` | Validate spacing > 0, compare the discrete NoValue numerically, and use one shared `is_novalue()` that excludes −999 and −77777. (C10) | quick | low |
| QF-29 | C | all appenders, geomechanics | Use `zip(strict=True)` and a length check; open GRDECLs with `errors="replace"`. (C5, C8) | quick | low |
| QF-30 | B | `scripts/build_best_fit_grdecl_to_pointset.py:40-98` and the builders | Skip zero-thickness and ACTNUM = 0 cells (with an override flag), and record the threshold. (B5) | quick | medium |
| QF-31 | B | appenders | Range-check the returned values (porosity 0–50 vol %, effective stress ≥ 0, permeability > 0) and report counts. (B7) | quick | low |
| QF-32 | C | `scripts/write_petrel_standard_uber_grdecls.py:49-64` | Add `--property` and compare keywords case-insensitively. (C4) | quick | low |
| QF-33 | D/H | `dashboard/streamlit_app.py:1687, 1729` | Use `Path.is_relative_to()` on resolved paths, and state "Windows-only" in the README. (D8, H5) | quick | low |
| QF-34 | F | `dashboard/streamlit_app.py:1334-1340, 68, 4788-4791, 3987` | Default the demo crop to off. Remove the empty "Michael's supplied demo output" option (or ship one). Keep success messages in `session_state` across reruns, and refer to tabs by label. (F7) | quick | low |
| QF-35 | H | `THIRD_PARTY_NOTICES.md`; `README.md` | Record the DFMGenerator version, tag or commit, builder and "unmodified" statement. Add the EU funding statement, grant number and disclaimer, and exclude the logos from MIT. (H2, H6) | quick | medium |
| QF-36 | G | `docs/developer/testing.md`; `scripts/prepare_geocosm_cellindex_handoff.py:19` | Fix the `file:///` links and the test table. Fix or retire the geocosm script defaults. (G7) | quick | low |
| QF-37 | H | `packaging/go_forward.spec:9` | Remove scipy from `collect_all` (and the dev extra). (H6) | quick | low |

---

## 4. Strategic recommendations (priority order)

<a id="s1"></a>
**1. Consolidate a single, tested GRDECL and point-set core (`grdecl_io`)**

- **Rationale:** C1, C2, C5, C8, C10, D2 and parts of B5/B6 have one root cause: about 15 copies of parsing, interpolation, sentinel, unit and write logic that have already drifted. One module would cover:
  - tokenizing (one-line keywords, encoding, `/` termination)
  - geometry (MAPAXES normalisation, sloped pillars, ACTNUM)
  - `is_novalue` and `interpolate_series`
  - unit handling
  - realization identity
  - atomic writes
  - folder-name constants

  Every script and the dashboard would import it. Fixing a defect then means fixing it once.
- **Dependencies:** none. It should come first, together with Recommendation 2.
- **Effort:** about 1–2 developer-weeks, including porting the scripts.

<a id="s2"></a>
**2. Build a regression safety net around the science-critical paths**

- **Rationale:** E1–E4. CI on push and PR (QF-1) plus:
  - value-level round-trip tests per approach (build → inject known values → append → read back per cell)
  - unit and sentinel tests for geomechanics on a pure function
  - a realistic second fixture (faulted, ACTNUM holes, rotated MAPAXES, percent and sentinel columns)
  - AppTest smoke tests per profile

  Use the reviewers' repro scripts (`evidence/s1/r2…r17`, `evidence/o2/e*`) as a seed set.
- **Dependencies:** goes hand in hand with Recommendation 1.
- **Effort:** about 1 week to reach about 70 % coverage of `scripts/`. The dashboard needs Recommendation 6 first.

<a id="s3"></a>
**3. Introduce provenance and data-safety as a first-class layer**

- **Rationale:** B1, E6, F1, H1, H4 and C1 (Section I). This needs:
  - a per-step JSON manifest: input sha256, git commit or version, arguments, `data_source` (synthetic or real), coverage counts
  - a provenance comment that propagates into every GRDECL and the DFM `run_manifest.json`
  - synthetic outputs quarantined in their own folders
  - a UI banner whenever synthetic data is in the chain
  - deletion that never touches external returns or calibration
  - per-dataset rights statements
- **Dependencies:** Recommendation 1, which provides the writer helpers.
- **Effort:** about 3–5 days.

<a id="s4"></a>
**4. Re-found the geomechanics → DFM handoff with the DFMGenerator author**

- **Rationale:** A1–A8 and G3/G4. Steps:
  - Expose per-formula parameters, and stop overwriting them.
  - Implement or rename the carbonate and crystalline formulas.
  - Set lithology-specific defaults with citations, and calibrate against Gassum logs or core where they exist.
  - Adopt a sentinel-free handoff policy (fill and flag, or block).
  - Default the orientation to stress data, not dip direction.
  - Use mechanical layering instead of `VerticalUpscalingFactor -1`.
  - Confirm the input conventions in writing with Michael Welch (angle unit, frame, NaN vs ACTNUM, G_c vs γ). Encode them as tests and run one small controlled DFM case per profile.
- **Dependencies:** Recommendations 1–2, so the changes can be tested, and access to the DFMGenerator source (DTU GitLab).
- **Effort:** major. About 2–4 weeks of combined geoscience and development work.

<a id="s5"></a>
**5. Be explicit about uncertainty now, and support it later**

- **Rationale:** B4 and F6.
- **Now (quick):**
  - Rename and redescribe Best-fit, Union, Control and Uber as deterministic mapping strategies.
  - Describe T>Map P10 and P90 as per-cell marginals.
  - Rephrase the "end-to-end geothermal exploration" claim as preparation and handoff tooling, with a capability matrix.
- **Later (major):** an ensemble mode that runs realizations × T>Map quantiles or samples through geomechanics and cropped DFM, with per-cell P10/P50/P90 fracture-intensity summaries (Caers 2011).
- **Dependencies:** Recommendations 3 and 4.
- **Effort:** the docs change takes about 1 day; the ensemble mode takes about 3–6 weeks.

<a id="s6"></a>
**6. Restructure the dashboard into per-profile modules with a background job runner**

- **Rationale:** D1, D3, D5, F4, and testability.
- **Changes:**
  - Render one module per tab, and only the tabs of the active profile, instead of hiding them with CSS.
  - Run every long step through the existing detached-runner and status-file pattern, with timeouts and output verification.
  - Validate input files when listing them.
  - Replace silent `except` blocks with visible messages.
- **Dependencies:** Recommendation 1.
- **Effort:** about 1–2 weeks.

<a id="s7"></a>
**7. Harden release and distribution**

- **Rationale:** H2–H6 and E5.
  - Record the DFMGenerator provenance, or build it from the upstream tag in CI.
  - Generate a licence bundle at build time.
  - Pin actions by SHA and lock PyInstaller.
  - Add build-provenance attestation and plan for code signing.
  - Move the 30 MB T>Map example to a release asset or LFS.
  - Add the EU funding statement.
- **Dependencies:** none.
- **Effort:** about 2–4 days.

---

## 5. Appendices

### Appendix A: Methods (agents, models, what each ran)

**Sandbox.** `git archive 121cc41` was extracted to
`$SANDBOX\src`
(94 tracked files, about 78 MB). Evidence is in `…\go-forward-review-121cc41\evidence\`. The repository working tree (branch
`review/code-audit-quick-wins`), other branches and `code_review_*` were not read. Agents used only read-only `git log/show/blame 121cc41` against the original repo.

**Orchestration.** One deterministic workflow (`wf_a6a96cb0-188`) ran 18 agents with 0 errors in about 86 minutes wall-clock. That was about 3.6 M subagent tokens and 917 tool calls.
- Phase 0 used a barrier, so both evidence files existed before any specialist started.
- Phases 1 and 2 were pipelined: each specialist's batch went to its own verifier as soon as the specialist finished.
- Specialists received only the brief, their area and the Phase 0 evidence paths. They were told not to read each other's findings.

| Agent | Model | Role | What it ran |
| --- | --- | --- | --- |
| H1 | Haiku 5.5 | Inventory and mechanical sweeps | File map, argparse flags, tab-per-profile map, dead-code and duplicate-AST scans, link checks, dependency diff, `git check-ignore` in a scratch repo → `evidence/inventory.md`, `evidence/h1/` |
| H2 | Haiku 5.5 | Toolchain baseline | `uv sync --all-extras`, `ruff check .`, `pytest --cov=scripts` and `--cov=dashboard --cov=packaging`, `mkdocs build --strict`, sha256 tree snapshot before and after → `evidence/baseline.md`, `evidence/h2/` |
| S1 | Sonnet 5.5 | Numerical and data-pipeline correctness | 18 findings; health red. Commands (first 6): SANDBOX/src/.venv/Scripts/python.exe evidence/s1/r1_geometry.py ... r18_silent_nomatch.py…; python evidence/s1/make_findings.py (writes evidence/findings/S1.json); cat/grep/sed of scripts/*.py, tests/*.py, reference_examples/* inside the sandbox; json.load validation of evidence/findings/S1.json (18 entries parse) |
| S2 | Sonnet 5.5 | Code architecture, quality, security, performance | 22 findings; health yellow. Commands (first 6): Read inventory.md, baseline.md; read scripts/*.py and targeted sections of dashboard/stre…; evidence/s2/make_grid.py: synthetic GRDECL 50x50x40, 100x100x100, 200x200x100 (4M cells); evidence/s2/bench.py: stages tokenize, centers, pointset, append, interp, colinterp, crop…; scripts/assign_geomechanical_properties.py on 100k and 1M grids (2 s and 22 s); evidence/s2/time_property_keywords.py, repro_stale_cache.py (AST-extracted dashboard func…; evidence/s2/repro_unit_and_sentinel.py (unit detection, sentinel interpolation, crop.pars… |
| S3 | Sonnet 5.5 | Tests, CI and reproducibility | 12 findings; health red. Commands (first 6): Read tests/*.py, conftest.py, .github/workflows/windows-portable.yml, pyproject.toml, req…; tar copy of src (excluding .venv) to evidence/s3/srccopy_a and srccopy_b; python regenerate_synthetic_outputs.py --dry-run (in srccopy_a); python regenerate_synthetic_outputs.py (default, All) in srccopy_a and srccopy_b in paral…; sha256sum of 76 outputs in both copies and diff; the 15 differences are one comment line; python evidence/s3/probe/repro_unit.py <src> (geomechanics unit repro) |
| S4 | Sonnet 5.5 | UI and requirements (live dashboard) | 18 findings; health yellow. Commands (first 6): copy SANDBOX/src/data to evidence/ui_data; start streamlit on 127.0.0.1:8765 via .venv python -m streamlit, GO_FORWARD_DATA_ROOT=evi…; Playwright (sandbox venv) drivers in evidence/ui: walk1, act1-3, mis1-6, pct, cmp, union,…; scripts/generate_synthetic_tmap_data.py into ui_data (Best-fit and Union); one DFMGenerator run via dashboard, Michael demo grid mode only; PowerShell Stop-Process of the 3 streamlit PIDs; port 8765 verified closed; no DFMGenerat… |
| S5 | Sonnet 5.5 | Documentation and developer instructions | 21 findings; health yellow. Commands (first 6): uv sync --all-extras (UV_PROJECT_ENVIRONMENT=evidence/s5/venv_uv, in srccopy); uv sync (plain) into evidence/s5/venv_plain, then python -m pytest; uv run pytest / uv run mkdocs / uv run python -m pytest; python -m mkdocs build --strict and non-strict into evidence/s5/site*; initialize_facies_config.py (interactive and --non-interactive) on a copied project; build_best_fit_grdecl_to_pointset.py and append_best_fit_tmap_to_grdecls.py per WORKFLOW.… |
| S6 | Sonnet 5.5 | Packaging, distribution, licensing | 12 findings; health yellow. Commands (first 6): sha256sum external-tools/DFMGenerator/DFMGenerator_GRDECL.exe (matches the hash in THIRD_…; python byte and regex scan of the exe PE version info; git -C d:/git_d/go-forward log 121cc41 -- external-tools; git show --stat 7e23a9e; importlib.metadata licence enumeration, output in evidence/s6/licenses.txt; GitHub API queries on JointFlow/DFMGenerator: releases, license and contents (upstream LI…; grep and read of packaging/, the workflow, the dashboard Windows-specific lines, README a… |
| O1 | Opus 5.5 | Science A: rock physics, geomechanics, DFM inputs | 15 findings; health red. Commands (first 6): sed/grep reads of scripts/assign_geomechanical_properties.py, crop_grdecl.py, append_best…; .venv/Scripts/python.exe evidence/o1/layer_order.py (ZCORN sign/K order of demo grids); .venv/Scripts/python.exe evidence/o1/tmap_unit_stats.py reference_examples/tmap_example/g…; .venv/Scripts/python.exe evidence/o1/geomech_repro.py (runs the unchanged CLI on syntheti…; .venv/Scripts/python.exe evidence/o1/dipazimuth_repro.py; .venv/Scripts/python.exe evidence/o1/demo_poro_stats.py |
| O2 | Opus 5.5 | Science B: workflow methodology and uncertainty | 16 findings; health red. Commands (first 6): cd SANDBOX/src && .venv/Scripts/python.exe ../evidence/o2/e1_real_tmap_analysis.py SANDBO…; inline python appended to evidence/o2/e1b_outliers.txt (negative effective stress, Burial…; .venv/Scripts/python.exe ../evidence/o2/e5_realization_spread.py SANDBOX/src (output evid…; inline python -> evidence/o2/e5b_zero_thickness.txt (zero-thickness cells); .venv/Scripts/python.exe ../evidence/o2/e2_e3_e4_mini_experiments.py SANDBOX/src evidence…; bash evidence/o2/e5_mixed_provenance.sh SANDBOX (output evidence/o2/e5_mixed_output.txt) |
| V-S1…V-O2 | Fable 5.2 (all 8; the Opus fallback was never needed) | Adversarial verification, one per batch | Re-read cited code, re-ran or wrote repros under `evidence/verify_<ID>/`, used AppTest in-process for UI items, resolved citations in OpenAlex/Consensus, and did static IL/string analysis of the DFM exe (no execution) |
| Lead | Opus 5.5 | Synthesis | Merged findings with verdicts (`evidence/lead/merge.py`, `merged.json`), re-checked contested code (`assign_geomechanical_properties.py:118-145`, Union build and append, `run_dashboard.py`, `streamlit_app.py:4424-4431`), calibrated severity, wrote this report |

**Verdict totals by batch:**

| Batch | Findings | CONFIRMED | PLAUSIBLE | DOWNGRADE | REJECTED |
| --- | --- | --- | --- | --- | --- |
| S1 | 18 | 13 | 1 | 4 | 0 |
| S2 | 22 | 15 | 1 | 5 | 1 |
| S3 | 12 | 7 | 0 | 4 | 1 |
| S4 | 18 | 15 | 1 | 2 | 0 |
| S5 | 21 | 19 | 0 | 2 | 0 |
| S6 | 12 | 9 | 0 | 3 | 0 |
| O1 | 15 | 12 | 0 | 2 | 1 |
| O2 | 16 | 11 | 1 | 4 | 0 |
| **Total** | **134** | **101** | **4** | **26** | **3** |

**Lead severity changes relative to the verifiers:**
- **A1, percent/fraction: high → critical.** It silently corrupts results on the shipped real data, through the default path.
- **F1, UI-13 deletion scope: medium → high.** It causes irreversible loss of external data, the dialog's default scope triggers it, and the description is misleading.
- **C2, sentinel interpolation: kept at high.** The verifiers split between high and medium.
- **C4/G1, the regenerate/Petrel crash: medium.** The verifiers split; the failure is loud and happens at the last step.

**Deviations from the brief and process notes:**
1. **S4 data root:** S4 ran the dashboard with `GO_FORWARD_DATA_ROOT` pointed at a *copy* (`evidence/ui_data`), not `src/data`, so other agents saw a pristine tree.
   - `uv run streamlit` failed with "Access is denied", so S4 used `.venv/Scripts/python.exe -m streamlit`.
   - The dashboard wrote the Michael demo run into `evidence/ui_data/MVP_Gassum_mvp/DFN demo runs/`.
2. **Transient "Access is denied":** H2 recorded this for the `uv run pytest` and `uv run mkdocs` shims. V-S3 later found both spawned normally (TEST-11 rejected). It was a transient machine-level block, not a repo defect.
3. **One git command outside the allowed set:** S5 ran one `git tag` listing on the real repo. It is read-only, changed nothing, and its output was not used.
4. **Stray sandbox file:** V-S5 probably left `tests/__pycache__/conftest.cpython-312.pyc` in the **sandbox** copy. The repo was not affected.
5. **Repository unchanged:** `git -C d:/git_d/go-forward status --porcelain` was empty before the review, during it, and after it (see Appendix G).

### Appendix B: Baseline toolchain results (Phase 0, H2, verbatim)

#### Phase 0 toolchain baseline (H2) - GO-Forward @ 121cc41

Source tree: `SANDBOX/src` (clean export of 121cc41). Raw logs: `SANDBOX/evidence/h2/*`.
No fixes were applied. The real repo at `d:/git_d/go-forward` was not touched.

##### Environment

| Item | Value |
|---|---|
| OS | Windows 11 Enterprise 10.0.26300 (Git Bash driver) |
| uv | 0.7.21 (77c771c7f 2025-07-14) |
| Python used for venv | CPython 3.12.11 (uv-managed; `.python-version` = 3.12, `requires-python` >= 3.12) |
| System Python | 3.14.2 (`C:/Python314/python`), not used |
| ruff | 0.16.4 |
| pytest | 9.1.1 (pytest-cov 7.1.0, coverage 7.15.4) |
| mkdocs | 1.6.1 (mkdocs-material 9.x and mkdocstrings in the `docs` extra) |

##### Commands, exit codes and results

| # | Command (run from `SANDBOX/src`) | Exit | Result |
|---|---|---|---|
| 0 | python snapshot script over all files except `.venv` -> `evidence/h2/tree_before.txt` | 0 | 94 files hashed |
| 1 | `uv sync --all-extras` | 0 | Installed 70 packages in 12.44 s (13 s wall clock). `Resolved 71 packages`. No resolution warnings (0 warning lines in log). `uv.lock` unchanged afterwards (see tree diff). CI uses `uv sync --locked --all-extras`; not run here, but the lock was not modified. |
| 2 | `uv run --no-sync ruff check .` | 1 | **98 errors** (53 auto-fixable). See ruff section. |
| 2b | `uv run --no-sync ruff check . --statistics` | 1 | Same 98 errors, grouped by rule. |
| 3 | `uv run --no-sync pytest --cov=scripts --cov-report=term-missing` | 2 | **Tool-invocation failure, not a test failure.** `error: Failed to spawn: pytest / Caused by: Access is denied. (os error 5)`. Direct `.venv/Scripts/pytest.exe` also failed: `Permission denied`. `uv run --no-sync pytest --version` also exit 2. |
| 3' | `uv run --no-sync python -m pytest --cov=scripts --cov-report=term-missing --durations=10 -q` | 0 | Fallback (same invocation CI uses: `python -m pytest`). **37 passed**, 0 failed, 0 errors, 0 skipped, 6 s. |
| 3'' | `uv run --no-sync python -m pytest -o addopts="" -rfEsxXw -v` | 0 | **37 passed in 1.79 s**. No warnings summary emitted. Used for explicit counts. |
| 4 | `uv run --no-sync python -m pytest --cov=dashboard --cov=packaging --cov-report=term-missing -q` | 0 | 37 passed. Coverage table below. |
| 5 | `uv run --no-sync mkdocs build --strict -d <evidence/site>` | 2 | **Tool-invocation failure.** `error: Failed to spawn: mkdocs / Caused by: Access is denied. (os error 5)`. Same Windows entry-point problem as pytest. |
| 5' | `uv run --no-sync python -m mkdocs build --strict -d <evidence/site>` | 1 | **Strict build aborts** on one WARNING. Verbatim below. |
| 6 | tree diff before/after (excluding `.venv`) | - | 0 source, data, lock or config files changed. 38 cache entries added (see tree diff). |

Install docs for mkdocs: `mkdocs` lives in the `docs` optional extra in `pyproject.toml`, so `uv sync --all-extras` installs it. `README.md:87` (`uv sync --all-extras`), `docs/getting_started/quickstart.md:16`, `docs/developer/windows-portable.md:12` (`--locked --all-extras`), and `README.md:135` (`uv run python -m mkdocs build --strict`) are consistent with that. `docs/getting_started/quickstart.md:74` documents `uv run mkdocs build --strict`, which is the form that fails here with "Access is denied". `python -m mkdocs` is the form that works.

Pytest entry point: CI (`.github/workflows/windows-portable.yml:21`) uses `uv run --no-sync python -m pytest`, which is the form that works here. The bare `pytest` form fails in this environment.

##### Test results

- Collected and run: **37 tests**, all passing. Files: test_crop_grdecl, test_demo_generators, test_desktop_launcher, test_geomechanics, test_grdecl_geometry, test_grdecl_io, test_pointset_appenders, test_pointset_builders (plus conftest).
- Warnings: none reported (no "warnings summary" block in the verbose run).
- `tests/test_desktop_launcher.py` executes `packaging/desktop_launcher.py` via `spec.loader.exec_module`. Read before running: module-level code is only imports and function definitions, and `__main__` is guarded (`packaging/desktop_launcher.py:145`). `configure_workspace` writes to `GO_FORWARD_HOME` (`:22`), which the test sets to a temp dir. The dispatch tests do not call `configure_workspace`. The launcher was not run as a script. No PyInstaller build or `smoke_test.py` was run.
- Not run (forbidden or out of scope): `packaging/smoke_test.py`, `packaging/go_forward.spec`, PyInstaller build, any DFMGenerator job, dashboard server.

###### Slowest 10 tests (`--durations=10`)

| Time | Phase | Test |
|---|---|---|
| 0.74 s | call | tests/test_demo_generators.py::test_write_model_generates_valid_carbonate_grdecl |
| 0.37 s | call | tests/test_demo_generators.py::test_write_model_generates_valid_crystalline_grdecl |
| 0.03 s | call | tests/test_desktop_launcher.py::test_workspace_seeds_examples_without_overwriting |
| 0.02 s | call | tests/test_desktop_launcher.py::test_dispatch_preserves_script_arguments |
| 0.02 s | setup | tests/test_crop_grdecl.py::test_parse_grdecl_blocks |
| 0.01 s | setup | tests/test_pointset_appenders.py::test_append_properties_to_grdecl |
| 0.01 s | call | tests/test_pointset_builders.py::test_build_best_fit_pointset_complete |
| 0.01 s | call | tests/test_pointset_builders.py::test_build_best_fit_pointset_reservoir_filter |
| 0.01 s | call | tests/test_geomechanics.py::test_critical_porosity_stiffness_scaling |
| 0.01 s | call | tests/test_pointset_appenders.py::test_append_properties_to_grdecl |

Note: the last row repeats the test name from the list above, as printed by pytest, which lists the setup and call phases separately.

###### Coverage, scope `--cov=scripts` (run 3')

| Module | Stmts | Miss | Cover | Missing lines |
|---|---|---|---|---|
| scripts/append_best_fit_tmap_to_grdecls.py | 406 | 231 | 43% | 58, 60, 82, 84, 120-121, 133, 135, 167, 181, 183, 186, 191, 199-228, 245, 248, 269, 277, 285, 289, 308-331, 347-421, 425-429, 433-460, 471-522, 526-560, 568 |
| scripts/append_multi_realizations_control_tmap_to_grdecls.py | 146 | 146 | 0% | 1-186 |
| scripts/append_multi_realizations_uber_tmap_to_grdecls.py | 156 | 69 | 56% | 27, 33-35, 49-57, 83, 96, 110, 120, 129-146, 157-188, 192-200, 211 |
| scripts/append_multi_realizations_union_tmap_to_grdecls.py | 107 | 107 | 0% | 1-141 |
| scripts/assign_geomechanical_properties.py | 119 | 84 | 29% | 17-24, 69-175, 179 |
| scripts/build_best_fit_grdecl_to_pointset.py | 100 | 45 | 55% | 21-22, 29, 33-37, 41-54, 68, 84, 104-126, 133 |
| scripts/build_multi_realizations_grdecls_to_control_pointsets.py | 93 | 65 | 30% | 19, 23-24, 28-36, 54-56, 60-118, 122 |
| scripts/build_multi_realizations_grdecls_to_uber_pointsets.py | 100 | 69 | 31% | 19, 23-24, 28-36, 44, 59-60, 64-124, 128 |
| scripts/build_multi_realizations_grdecls_to_union_pointsets.py | 91 | 91 | 0% | 1-117 |
| scripts/create_demo_grdecl_projects.py | 103 | 11 | 89% | 123-139, 143-170, 174 |
| scripts/crop_grdecl.py | 154 | 93 | 40% | 17-24, 48-51, 62-63, 95-200, 204 |
| scripts/facies_config.py | 16 | 9 | 44% | 15-22, 27 |
| scripts/generate_synthetic_tmap_data.py | 219 | 219 | 0% | 1-444 |
| scripts/grdecl_utils.py | 2 | 0 | 100% | - |
| scripts/initialize_facies_config.py | 113 | 86 | 24% | 38-52, 56-64, 68, 72-81, 85-147, 151 |
| scripts/prepare_geocosm_cellindex_handoff.py | 157 | 157 | 0% | 9-234 |
| scripts/run_dfn_generator.py | 35 | 35 | 0% | 3-60 |
| scripts/write_petrel_standard_uber_grdecls.py | 104 | 104 | 0% | 1-170 |
| **TOTAL** | **2221** | **1621** | **27%** | |

###### Coverage, scope `--cov=dashboard --cov=packaging` (run 4)

| Module | Stmts | Miss | Cover | Missing lines |
|---|---|---|---|---|
| dashboard/streamlit_app.py | 2935 | 2935 | 0% | 1-4876 (no test imports it) |
| packaging/desktop_launcher.py | 107 | 67 | 37% | 16, 53-61, 65-133, 137-142, 146 |
| packaging/smoke_test.py | 79 | 79 | 0% | 2-100 |
| **TOTAL** | **3121** | **3081** | **1%** | |

##### Ruff (0.16.4)

No ruff configuration exists in the repo (`pyproject.toml` has no `[tool.ruff]`, and there is no `ruff.toml` or `.ruff.toml`). Ruff therefore used its built-in defaults, and `--show-settings` shows a long enabled-rule list. CI (`.github/workflows/windows-portable.yml`) does **not** run ruff, and no ruff step is documented.

Result: **98 errors**, 53 fixable with `--fix`.

Rule summary (`--statistics`):

| Count | Code | Rule | Fixable |
|---|---|---|---|
| 29 | I001 | unsorted-imports | yes |
| 10 | C408 | unnecessary-collection-call | no |
| 9 | BLE001 | blind-except | no |
| 9 | RUF059 | unused-unpacked-variable | no |
| 7 | F401 | unused-import | yes |
| 6 | UP017 | datetime-timezone-utc | yes |
| 3 | RUF100 | unused-noqa | yes |
| 2 | F601 | multi-value-repeated-key-literal | no |
| 2 | FURB162 | fromisoformat-replace-z | no |
| 2 | FURB188 | slice-to-remove-prefix-or-suffix | yes |
| 2 | PLW1510 | subprocess-run-without-check | no |
| 2 | PYI041 | redundant-numeric-union | yes |
| 2 | S110 | try-except-pass | no |
| 2 | S112 | try-except-continue | no |
| 2 | SIM102 | collapsible-if | no |
| 1 | DTZ011 | call-date-today | no |
| 1 | F541 | f-string-missing-placeholders | yes |
| 1 | FURB122 | for-loop-writes | yes |
| 1 | PERF102 | incorrect-dict-iterator | no |
| 1 | PLR0124 | comparison-with-itself | no |
| 1 | RET501 | unnecessary-return-none | yes |
| 1 | RUF046 | unnecessary-cast-to-int | no |
| 1 | SIM114 | if-with-same-arms | yes |
| 1 | TRY004 | type-check-without-type-error | no |

Errors by file (top): `dashboard/streamlit_app.py` 52; `scripts/append_best_fit_tmap_to_grdecls.py` 5; `scripts/run_dfn_generator.py` 3; `scripts/initialize_facies_config.py` 3; `scripts/build_multi_realizations_grdecls_to_uber_pointsets.py` 3; the remaining 35 spread over 1-2 each across tests/ and scripts/ (full list in `evidence/h2/02_ruff_concise.log`).

##### mkdocs (strict) output, verbatim (`evidence/h2/05_mkdocs_build_strict.log`)

Exit code: **1**.

```
 │  ⚠  Warning from the Material for MkDocs team
 │
 │  MkDocs 2.0, the underlying framework of Material for MkDocs,
 │  will introduce backward-incompatible changes, including:
 │
 │  ... (banner: all plugins will stop working; theme overrides will break; no migration path; closed contribution model; currently unlicensed)
 │
 │  Our full analysis:
 │
 │  https://squidfunk.github.io/mkdocs-material/blog/2026/02/18/mkdocs-2.0/

INFO    -  Cleaning site directory
INFO    -  Building documentation to directory: $SANDBOX\evidence\site
INFO    -  Doc file 'legal/third_party.md' contains an unrecognized relative link '../../LICENSE', it was left as is.
WARNING -  Doc file 'legal/third_party.md' contains a link '../../THIRD_PARTY_NOTICES.md', but the target '../THIRD_PARTY_NOTICES.md' is not found among documentation files.

Aborted with 1 warnings in strict mode!
```

The banner is the Material theme's notice, not an mkdocs warning. The banner text is abbreviated here; the full text is in the raw log.

Source of the failure: `docs/legal/third_party.md:19` links `../../LICENSE` and `docs/legal/third_party.md:22` links `../../THIRD_PARTY_NOTICES.md`. Both paths point outside `docs/`, and mkdocs resolves `../THIRD_PARTY_NOTICES.md` relative to the docs tree. The `LICENSE` link is reported as INFO (unrecognized, left as is). The `THIRD_PARTY_NOTICES.md` link is a WARNING, which aborts strict mode. Only this one warning was emitted, so it is the complete set of strict-mode warnings for this commit.

##### Tree diff (`evidence/h2/06_tree_diff_raw.txt`, filtered in `06_tree_diff_filtered.txt`)

- Files before (excluding `.venv`): 94. After: 132.
- Changed or removed source, data, `uv.lock`, `pyproject.toml`, or any other tracked file: **0**.
- Added: **38** entries, all generated caches: `.coverage`, `.pytest_cache/`, `.ruff_cache/`, `__pycache__/` under `packaging/`, `scripts/`, `tests/`. These are excluded from the criterion by the brief and are reported for transparency.
- `uv sync` did not modify `uv.lock`.

##### Notes and observations

1. **Windows entry-point launch failure (environmental, reproducible here):** `uv run --no-sync pytest` and `uv run --no-sync mkdocs` both fail with `Failed to spawn ... Access is denied (os error 5)`, and the `.exe` in `.venv/Scripts` is not executable from Git Bash. `python -m pytest` and `python -m mkdocs` work. Cause not determined (possibly endpoint or AppLocker policy); the failure is not a repo defect. Logs: `evidence/h2/03a_bare_pytest_entrypoint.log`, `evidence/h2/05_mkdocs_build_strict.log`.
2. **Ruff has no project configuration** and is not part of CI. Under defaults, 98 findings. This is a quality-gate gap, not a test failure.
3. **Strict docs build fails on this commit** with one WARNING about links that point outside `docs/` (`docs/legal/third_party.md:22`). The `README.md:135` and `docs/getting_started/quickstart.md:74` instructions would therefore fail as written.
4. **Coverage is low where it matters most:** 27% overall for scripts; 0% for `dashboard/streamlit_app.py` (2935 statements); 0% for `scripts/run_dfn_generator.py`, `generate_synthetic_tmap_data.py`, `prepare_geocosm_cellindex_handoff.py`, `write_petrel_standard_uber_grdecls.py`, and the Union and Control append/build paths. CI runs `python -m pytest` with no coverage threshold.
5. **Possible test-state leak (not verified by running; read-only observation):** `tests/test_desktop_launcher.py` `test_workspace_seeds_examples_without_overwriting` calls `monkeypatch.delenv("GO_FORWARD_DATA_ROOT", raising=False)` while the variable is unset. `configure_workspace` then assigns `os.environ["GO_FORWARD_DATA_ROOT"]` (`packaging/desktop_launcher.py:29`) directly, which monkeypatch may not restore. Speculation: later tests in the same process could see this value. Not checked.
6. Tests collected 37 and ran in under 2 s, so the test suite itself is fast. The only slow tests are the two demo-generator tests (0.74 s and 0.37 s).

##### Not run (per rules)

- `packaging/desktop_launcher.py` run as a script, any frozen or PyInstaller build, `packaging/smoke_test.py`.
- Any DFMGenerator job, `scripts/run_dfn_generator.py` execution.
- Any dashboard server (`streamlit run`).
- Any CLI script run; no output written to `data/`.
- `uv sync` was run once only, as instructed; no `pip install` into the venv.

### Appendix C: UI walkthrough log (S4, verbatim)

Screenshots and Playwright driver scripts are in `evidence/ui/` (108 files).

#### S4 walkthrough (chronological)  - Streamlit 127.0.0.1:8765, data root = evidence/ui_data (copy)
Server started with `.venv/Scripts/python.exe -m streamlit run ...` (`uv run --no-sync streamlit` failed: "Failed to spawn streamlit: Access is denied", sandbox restriction).
Driver: Playwright chromium headless (sandbox venv), scripts in evidence/ui/*.py.

1. walk1.py: loaded each of 4 demo projects, clicked every visible tab. No exceptions on load. Tabs visible: MVP 5, Siliciclastics 3 (geomech/DFM tabs hidden by CSS), Carbonates 5, Crystalline 4. (walk1.out, walk_*.png)
2. act1.py: Siliciclastics > FSM->FDM > Convert (Best-fit, 60,485 pts) 4.6 s. Success message not visible afterwards (st.rerun). (act1_convert.png)
3. CLI generate_synthetic_tmap_data.py into ui_data (UI has no button for it). act2.py: UI "Append selected Best-fit models" 16.7 s OK; output name carries "with_synthetic_tmap_properties". Default append columns = first 12 of 30 (no total porosity, no permeability). (act2_*.png)
4. Copied Best-fit folders to MVP project. act3.py: MVP > FFM Geomech > default write 26 s OK. Default porosity property = INTERGRANULAR_POROSITY_P10. (act3_*.png)
5. mis1/mis2.py: project names. "bad name", unicode, "..", "a/../b", "../escape" rejected with clear message. 300-char name -> raw OSError traceback in UI (mis2_xxx.png). CON/nul/aux accepted (folders created on Windows).
6. mis3-mis6.py: throwaway crystalline project with garbage / truncated / no-PORO / percent GRDECLs.
   - garbage.grdecl (alphabetically first) -> ValueError traceback in EVERY tab of the project, even when another file selected (mis5_*.png).
   - truncated.grdecl -> panel silently blank after "Cells" metric (mis6_truncated*.png).
   - New project without facies_config.json shows Gassum facies names for crystalline RockType (mis4_pct_normal_poro.grdecl.png).
7. pct.py + cmp.py: percent-unit porosity. Fraction file: DFNPOROSITY 0.011-0.075, E 39.6-56.7 GPa. Percent 1.6-5.0: OK. Percent 0.13-0.90 (vol %): DFNPOROSITY 0.1345-0.90, E 0.01-26.4 GPa (clamped floor), no warning.
8. union.py/union2.py: Union approach convert 20 s, synthetic via CLI, UI append 39 s. Output *_with_union_tmap_properties.grdecl: no "synthetic" anywhere (grep empty).
9. dfm.py: DFM exception run, Michael's supplied demo grid, loaded Michael config, launched ONCE. Run r_261201_120745_c100_1: cropped 5x5x4 (100 of 180 cells) by default; exe exited 0 after 3 s, log: "Error occurred while writing output ... Could not find a part of the path" (full path 283 chars). run_status.json = "completed"; output folder empty. Results tab: "Run status: completed" + "no GRDECL result was found" + "No FAB files were written ... only when settings produce fractures". Not retried. (dfm_*.png, dfmres_1.png)
10. rapid.py: tab switching is client side, harmless. rapid2.py: changing project while Union append runs -> only 1 of 5 realizations written, no message (rapid2_after.png).
11. carb.py: Carbonates geomech default write OK; Run DFM tab inspected to the launch button, NOT launched.
12. a11y.py: 1 image with alt, 2 unnamed buttons of 77, no unlabeled inputs, no horizontal scroll at 390 px, keyboard Tab order sensible. Streamlit defaults; no finding.
13. Cleanup: killed streamlit (3 pids); port 8765 closed; no DFMGenerator/run_dfn_generator/playwright chromium processes remain (user's own Chrome untouched).

### Appendix D: Bibliography

The science agents (O1, O2) resolved every DOI below in OpenAlex. The Fable verifiers re-checked that the cited sources exist and that the claims attributed to them hold. No citation was invented. Where no source was found, the finding says so; for example, there is no peer-reviewed source for the MAPAXES convention, so O2 cited the em2ex implementation instead.

- Ajdukiewicz J.M., Lander R.H. (2010) Sandstone reservoir quality prediction: the state of the art. AAPG Bulletin. doi:10.1306/intro060110
- Athy (1930) Density, porosity, and compaction of sedimentary rocks. AAPG Bull. doi:10.1306/3d93289e-16b1-11d7-8645000102c1865d
- Atkinson, Meredith (1987) Experimental fracture mechanics data for rocks and minerals. In Fracture Mechanics of Rock. doi:10.1016/b978-0-12-066266-1.50016-8
- Bai T., Pollard D.D. (2000) Fracture spacing in layered rocks: a new explanation based on the stress transition. J. Struct. Geol. doi:10.1016/S0191-8141(99)00137-6
- Byerlee (1978) Friction of rocks. Pure Appl Geophys. doi:10.1007/bf00876528
- Caers J. (2011) Modeling Uncertainty in the Earth Sciences. Wiley. doi:10.1002/9781119995920
- Chang, Zoback, Khaksar (2006) Empirical relations between rock strength and physical properties in sedimentary rocks. JPSE. doi:10.1016/j.petrol.2006.01.003
- Dvorkin, Nur (1996) Elasticity of high-porosity sandstones: theory for two North Sea data sets. Geophysics. doi:10.1190/1.1444059
- Fabricius (2003) How burial diagenesis of chalk sediments controls sonic velocity and porosity. AAPG Bull. doi:10.1306/06230301113
- Gercek (2007) Poisson's ratio values for rocks. IJRMMS. doi:10.1016/j.ijrmms.2006.04.011
- Lander R.H., Walderhaug O. (1999) Predicting porosity through simulating sandstone compaction and quartz cementation. AAPG Bulletin. doi:10.1306/00aa9bc4-1730-11d7-8645000102c1865d
- Lisle (1994) Detection of zones of abnormal strains in structures using Gaussian curvature analysis. AAPG Bull. doi:10.1306/a25ff305-171b-11d7-8645000102c1865d
- Mavko, Mukerji, Dvorkin (2009) The Rock Physics Handbook, 2nd ed. Cambridge UP. doi:10.1017/cbo9780511626753
- Narr W., Suppe J. (1991) Joint spacing in sedimentary rocks. J. Struct. Geol. doi:10.1016/0191-8141(91)90055-N
- Nur, Mavko, Dvorkin, Galmudi (1998) Critical porosity: A key to relating physical properties to porosity in rocks. The Leading Edge. doi:10.1190/1.1437977
- Phani, Niyogi (1987) Young's modulus of porous brittle solids. J Mater Sci. doi:10.1007/bf01160581
- Scheidt C., Caers J. (2009) Representing spatial uncertainty using distances and kernels. Math. Geosci. doi:10.1007/s11004-008-9186-0
- Sclater, Christie (1980) Continental stretching... central North Sea Basin. JGR. doi:10.1029/jb085ib07p03711
- Walderhaug O. (1996) Kinetic modeling of quartz cementation and porosity loss in deeply buried sandstone reservoirs. AAPG Bulletin. doi:10.1306/64ed88a4-1724-11d7-8645000102c1865d
- Walsh J.B. (1965) The effect of cracks on the compressibility of rock. JGR. doi:10.1029/jz070i002p00381
- Welch M.J., Luthje M., Oldfield S.J. (2020) Modelling the Evolution of Natural Fracture Networks. Springer. doi:10.1007/978-3-030-52414-2
- Welch, Luthje, Glad (2019) Influence of fracture nucleation and propagation rates on fracture geometry. Petroleum Geoscience. doi:10.1144/petgeo2018-161
- Zoback (2007) Reservoir Geomechanics. Cambridge UP. doi:10.1017/cbo9780511586477
- *Web, not peer-reviewed:* Sansec (2024-06-25), report on malicious code served from the polyfill.io CDN after its sale in Feb 2024. Cited for D7.
- *Software:* Streamlit 1.62.0 source, `DEFAULT_SERVER_ADDRESS = "0.0.0.0"`. Cited for D4.

### Appendix E: Findings rejected or downgraded in verification

| ID | Original → final | Verdict | Title | Verifier's reason |
| --- | --- | --- | --- | --- |
| CODE-16 | low → low | REJECTED | write_petrel_standard_uber_grdecls removes the source Facies block case-sensitively | The unit-level observation is true (without_keyword_block compares case-sensitively), but the claimed outcome is not reachable: with an uppercase-FACIES source the script fails at :116 (expanded_facies_values -> tokenize_grdecl 'missing required GRDECL keyword(s): Facies') before any output is opened, so no duplicate FACIES block is written. With a 'Facies' source the block is removed correctly. The real, different … |
| SCI-9 | medium → low | REJECTED | [UNJUSTIFIED] DIPAZIMUTH is computed in the MAPAXES map frame, but every bundled demo grid has a reflected (south-pointing) MAPAXES Y axis … | The speculated N-S mirror does not occur. Static IL shows ShadowGrid::BuildGrid reads MAPAXES, SetLocalCoordinateSystem builds unit X/Y axes from it (reflection included), and RebuildPillars passes every COORD pillar through GetPointInGlobalCoordinates, so the DFM works in the same map frame in which GO-Forward fits the azimuth. The descriptive facts (south-pointing Y on the demos, translation-only reference MAPAXES… |
| TEST-11 | low → low | REJECTED | docs: quickstart documents the bare 'uv run mkdocs' entry point, which fails with 'Access is denied' in the baseline environment | Not reproducible: in the same sandbox venv, 'uv run --no-sync mkdocs build --strict' and 'uv run --no-sync pytest' now spawn normally (pytest: 37 passed), while never-run launchers such as coverage.exe and idna.exe still give Permission denied. The Phase 0 error was a transient machine-level block on new executables, not a repo defect. The documented command does fail, but on the strict-mode link warning from docs/l… |
| CODE-14 | medium → low | DOWNGRADE | requirements-dashboard.txt pip fallback allows Streamlit/pandas/numpy versions older than the code needs | Mismatch is real (requirements-dashboard.txt: streamlit>=1.36, pandas>=2.0, numpy>=1.24 vs pyproject streamlit>=1.62, pandas>=3.0.5, numpy>=2.5.2; the code uses st.fragment, st.dialog and 13 width="stretch" calls). But pip resolves the newest satisfying release in a fresh environment, so breakage only occurs when an old Streamlit is already installed; this is a stale-file hygiene issue with a trivial fix. |
| CODE-2 | high → medium | DOWNGRADE | Sentinels -999 / -77777 are treated as real values in Control, Uber and facies-keyed Best-fit vertical interpolation | Defect is real: uber/control interpolate() and best-fit :516-520 float() sentinels (0.20\|-77777 -> -38888.4, -999\|0.20 -> -799.16). But the trigger needs a sentinel and a valid value in the same (facies, XY) series; in the repo's only real T>Map return -77777 is column-wide per facies run and 0 of 7523 series have a mixed bracket (both-sentinel brackets stay -77777). Latent robustness gap rather than demonstrated … |
| CODE-9 | medium → low | DOWNGRADE | XYZ-based point-to-cell matching is ambiguous on the demo grids: 37 % of Gassum cells have another cell centre within the 0.05 m tolerance | Numbers reproduce (gassum_base: 160,039 pairs within 0.05 m, 27,343 of 74,240 cells = 36.8 %) and assign_points_to_cells really mis-assigns (495 cells for an in-order full export, 23,842 if rows are shuffled). But the matcher is unreachable from the dashboard: returns with CellIndex are mapped exactly and returns without it are routed to --vertical-interpolate (streamlit_app.py:4238-4241). Only a CLI run on legacy p… |
| DOC-13 | medium → low | DOWNGRADE | Documented scripted facies initialisation is interactive and yields generic, non-portable output; scripts default to a Gassum-specific glob… | The facts reproduce (EOFError without stdin; --non-interactive writes 'Facies N' names and an absolute source_grdecl_directory; union/control/uber builders default --facies-config to the Gassum dashboard/facies_config.json), but the impact is small: the prompts work in a terminal and --non-interactive is in --help; source_grdecl_directory is never read by any code and the dashboard writes absolute paths too (1788, 2… |
| DOC-3 | medium → low | DOWNGRADE | profiles.md project_config.json example uses a profile value the code does not recognise | The example value "Siliciclastics (MVP)" (profiles.md:34) is indeed not a WORKFLOW_PROFILES key and shipped configs use "MVP". But project_workflow_profile (streamlit_app.py:1579-1589) takes the folder suffix first, the dashboard always creates suffixed folders, and the doc's own example folder ends in _mvp; an unknown value only matters for a hand-made suffix-less folder and then falls back to MVP, which is what th… |
| METH-10 | high → medium | DOWNGRADE | [ERROR] The 'Petrel-standard' Uber export requires mean/stdev columns that neither real nor synthetic T>Map data contain; the documented re… | Reproduced: with default arguments the writer always raises ValueError on headers derived from the real export, so regenerate_synthetic_outputs.py (default --approach All) exits non-zero at its last step and PORO/PERMX can never be produced. But it fails loudly, after all four approaches' primary outputs are written, on a secondary export; the dashboard path does not crash (default column selection writes only FACIE… |
| METH-15 | medium → low | DOWNGRADE | [UNJUSTIFIED] The 'end-to-end' geothermal-exploration chain claimed in the README and docs is not delivered by the code | Quotes and the grep are accurate, but the docs claim a chain from FSM through diagenesis handoff and geomechanics to DFM generation, which the code delivers; they do not claim flow, transmissivity or play assessment. README.md:15-20 already states that the carbonate handoff is scaffolded and Fault Seal Analysis is a placeholder. The remaining over-claims are METH-10, METH-5/7 and METH-12, so this is a roll-up plus a… |
| METH-5 | medium → low | DOWNGRADE | [UNJUSTIFIED] The four multi-realization strategies do not represent what their names and docs say; none produces an uncertainty envelope | The code descriptions and all numbers reproduce exactly, but the title overstates: docs/workflows/siliciclastics.md:35-38 describes Best-fit, Union, Control and Uber consistently with what the code does (Uber's per-column all-realization top/base envelope is the entire model depth of that column). The only over-claim is the heading wording at docs/index.md:27; the substantive gap (no cross-realization statistics) is… |
| METH-6 | medium → low | DOWNGRADE | [LIMITATION] Differences in burial and thermal history between the subsidence and supply scenarios cannot reach T>Map; only present-day dep… | The factual core holds: point sets carry only X, Y, Z, Facies and ids, Control/Uber drop realization identity, and returned burial depth equals -Z. But the impact rests on labelled speculation about T>Map internals and on a weak premise: all five scenario grids have an identical present-day top and base (0.000 m difference), so they are depositional-architecture scenarios inside one structural envelope and a shared … |
| NUM-10 | medium → low | DOWNGRADE | Appended property keywords derived from real T>Map headers exceed Eclipse's 8-character limit and can collide | Keyword lengths are as listed, but the premise that the target toolchain enforces 8 characters is contradicted by the repo: the Petrel 2024.5 export in reference_examples writes DIPAZIMUTH (10), YOUNG'SMODULUS (14) and YOUNGSMODPA (11), and the project's own DFM keywords are longer still. Only a strict Eclipse simulator would object, the dedicated Petrel-standard writer already uses keywords of 8 characters or fewer… |
| NUM-5 | medium → low | DOWNGRADE | Cell-centre X/Y ignores pillar inclination (uses only the top COORD point) | The code reads only the pillar top (reported x 50 against a true 550), but it is latent everywhere: Gassum, both demos and the faulted Petrel DFM reference grid all have vertical pillars (centre XY error 0.00 m on the reference). The stated impact is also inverted: top-of-pillar XY is what keeps X/Y invariant through K, which the XY-keyed Control/Uber/Best-fit-interpolated appenders rely on, so the proposed per-corn… |
| NUM-6 | medium → low | DOWNGRADE | ACTNUM is ignored by all point-set builders; inactive cells are exported to T>Map | Confirmed that no builder reads ACTNUM (4/4 points written for ACTNUM '1 0 1 0') and that Best-fit keeps facies 0 by default. No shipped source grid has an inactive cell (the Gassum grids carry no ACTNUM at all, both demos are all 1, Gassum has no facies 0), the claim that real grids usually carry ACTNUM 0 is unsupported by the repo, and the consequence is extra points sent to T>Map rather than wrong values in activ… |
| NUM-8 | medium → low | DOWNGRADE | zip() silently truncates property arrays in several appenders and in geomechanics, writing short GRDECL blocks with exit code 0 | Reproduced (7 of 8 POROMEAN values, 3 of 4 geomechanics values, exit 0), but only with a hand-truncated input block; none of the tool's own writers produces a short array, so this is missing input validation rather than degraded correctness in normal use. The union part of the finding is the missing identity check already covered by NUM-2. |
| PKG-10 | medium → low | DOWNGRADE | smoke_test.py validates only three scripts and the default dashboard page; it does not test the GUI launcher, DFM exe presence/hash, licenc… | The coverage description is accurate, but the stated impact is overstated. The 14 scripts the smoke test does not run import no module beyond those already exercised, the DFM exe is bundled by construction from git ls-files, configure_workspace/available_port/dispatch_script are covered by tests/test_desktop_launcher.py in the same workflow, and docs/developer/windows-portable.md:45-48 requires a manual per-profile … |
| PKG-3 | medium → low | DOWNGRADE | THIRD_PARTY_NOTICES covers only DFMGenerator; the frozen distribution ships Python, Streamlit, numpy, pandas, plotly, scipy and many transi… | The part the finding left as speculation resolves against it: packaging/go_forward.spec:19 copy_metadata('streamlit', recursive=True) plus collect_all collects 41 whole dist-info directories, covering every runtime distribution in the venv, and 40 of them contain licence files (only streamlit's own dist-info has none). What remains is no consolidated notice file, no CPython/Tcl-Tk licence, and no licence file tied t… |
| PKG-5 | medium → low | DOWNGRADE | EU funding acknowledgement is only a logo: no funding statement, grant number or disclaimer; EU emblem falls under the blanket MIT claim | The headline is partly wrong: docs/assets/logos/EU-Logo.png is the standard emblem lockup carrying the words 'Funded by the European Union', so a funding statement is shown at README.md:5 and docs/index.md:5. What is missing is the 'views and opinions expressed' disclaimer and any programme or grant number, and the logos are not excluded from the MIT statement at README.md:196. Whether the grant agreement requires m… |
| SCI-3 | high → medium | DOWNGRADE | [UNJUSTIFIED] Structural down-dip azimuth of the top horizon is wired by default as the DFM minimum-strain (maximum-extension) azimuth, so … | Facts verified: DIPAZIMUTH is the top-horizon down-dip direction (checkbox default True, line 4440), it is auto-selected as EhminAziProperty (line 945), Michael's file labels the keyword 'Property name in Petrel : EhminAzi', and on Gassum the histogram [357,192,112,76,97,294,318,410] reproduces with a median top dip of only 1.75 degrees. But it is a visible, labelled, user-overridable modelling default that mirrors … |
| SCI-5 | medium → low | DOWNGRADE | [UNJUSTIFIED] 'FractureEnergy_J_m2' (G_c) is fed to DFM 'CrackSurfaceEnergy' (gamma); defaults of 30-100 J/m2 are 10-30x below the scalar d… | The central claim is refuted: the exe stores CrackSurfaceEnergy as 'Gc' and computes Kc = sqrt(Gc*E/(1-nu^2)) (MechanicalProperties::get_Kc), i.e. the critical energy release rate, so feeding FractureEnergy (G_c) is consistent and the proposed gamma = G_c/2 conversion would introduce a 2x error. What remains is that the per-formula presets (30-100 J/m2, lines 3538-3541) are uncited and 10-33x below the scalar defaul… |
| SEC-1 | high → medium | DOWNGRADE | run_dashboard.py starts Streamlit without --server.address, so the dashboard listens on all interfaces; the UI can copy/delete files and la… | Static facts verified: run_dashboard.py passes no --server.address, there is no .streamlit/config.toml, Streamlit 1.62 DEFAULT_SERVER_ADDRESS is 0.0.0.0 (binds '::' dual-stack), and the UI exposes a free-text exe path -> Popen, folder import and project delete. Not exercised at runtime; exploitation needs network adjacency plus an inbound firewall allowance (Windows blocks or prompts by default), and it is the stock… |
| SEC-2 | medium → low | DOWNGRADE | DFM executable path is unrestricted and the launched executable is never verified | Quotes are real (text_input -> Path, gate is .exists() which is also true for directories, list-form Popen, SHA-256 only in THIRD_PARTY_NOTICES.md:11). But choosing the executable is the intended feature of a single-user local tool and it runs with the user's own rights, so there is no privilege boundary unless the SEC-1 exposure applies; is_file()/hash checks are polish. Cited run_dfn_generator.py lines are off (ar… |
| TEST-1 | high → medium | DOWNGRADE | No test CI on pushes or pull requests; tests run only on tag or manual dispatch | Facts hold: .github/workflows/windows-portable.yml is the only workflow, triggers are workflow_dispatch and v* tags (lines 3-6), pytest runs only at line 21 inside the release build, and there is no ruff or docs step. It is a process gap, not wrong results, a main-path crash or a licence risk, so it is medium on the scale. The gap already shows: the strict docs build fails at this commit and ruff reports 98 findings. |
| TEST-2 | high → medium | DOWNGRADE | Documented regenerate default run fails at the Petrel step: synthetic profile lacks mean/stdev columns the Petrel writer requires | Reproduced: the documented default command exits 1 at the last step with the quoted ValueError, because neither the reservoir_quality profile nor the reference T>Map header contains mean/stdev columns. Severity is overstated (borderline): the failure is loud, it is the final optional Petrel export of a demo-regeneration helper, all 76 other outputs are written, and the dashboard path passes --include-columns and doe… |
| TEST-4 | high → medium | DOWNGRADE | Geomechanics tests re-implement the formulas inline instead of calling the code under test | Real: tests/test_geomechanics.py:28-60 compute the formulas locally and never call main(), where the real formulas live. Flipping the sign in both formula branches and changing the Pa conversion from 1e9 to 1e6 in a copy leaves all 37 tests passing. One detail is wrong: the file would not pass if the script were deleted, because line 8 imports valid and horizon_smoothed_dip_azimuth from it. A test-quality gap is med… |
| TEST-5 | high → medium | DOWNGRADE | Most multi-realization appenders, builders and the Petrel writer have zero or low coverage; the Best-fit appender test asserts only counts … | Coverage figures match the Phase 0 table exactly, and the Best-fit appender test is as weak as described: writing 12345 for matched cells, 0 instead of -77777 for unmatched cells and reversing cell order still passes every test. Missing coverage is a regression risk (maintainability), not a demonstrated wrong result or crash, so medium. |
| UI-4 | high → medium | DOWNGRADE | Default T>Map append selection and default geomechanics porosity pick intergranular porosity P10, not total porosity | Facts reproduced: the default append selects the first 12 of 30 columns (ending at IGV P10), so after a default append the Geomech porosity options are only the three intergranular columns and the default is INTERGRANULAR_POROSITY_P10; docs/workflows/siliciclastics.md:53 says total porosity (section 4, not 3). On the shipped real example this default gives E a median 2.4x higher than Total porosity P50. But it is no… |
| UI-5 | high → medium | DOWNGRADE | Dashboard marks a DFM run 'completed' although the executable failed to write any output (exit code 0, empty output folder) | Verified from the saved run: dfn_generator.log ends with two 'Error occurred while writing output file' messages, run_status.json says completed with returncode 0, the output folder is empty, and run_dfn_generator.py:46-56 derives status from the return code only. However no wrong result is produced and the failure is not hidden: the results tab warns that no GRDECL was found and points to the run log. The trigger w… |

### Appendix F: Full verified finding register (all 134 raw findings)

This register is generated from `evidence/findings/*.json` and `evidence/verdicts/*.json`. Each item in Section 2 cites its source IDs. The full evidence, impact and recommendation for each finding are in those JSON files and in `evidence/lead/merged.json`.


**Area A: Scientific fundamentals** (14)

| ID | Agent | Severity (final) | Verdict | Effort | Type | Title | Location |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CODE-3 | S2 | high | CONFIRMED | quick | issue | Percent-vs-fraction unit detection is per cell (value > 1), not per field, in geomechanics | scripts/assign_geomechanical_properties.py:126-127 @121cc41 |
| NUM-3 | S1 | high | CONFIRMED | quick | issue | Geomechanics decides percent vs fraction per cell with 'value > 1', mis-reading porosity/cement <= 1 vol % as 100 % fractions | scripts/assign_geomechanical_properties.py:126-127 @121cc41 |
| SCI-2 | O1 | high | CONFIRMED | moderate | issue | [ERROR] Dashboard hard-codes and overwrites phi_c, exponent, cement and stress factors, so the 'carbonate/chalk' and 'crystalline' formulas are just … | dashboard/streamlit_app.py:4424-4430, 4489 @121cc41; scripts/assign_geomechanical_properties.py:129-138 |
| TEST-3 | S3 | high | CONFIRMED | quick | issue | Per-cell percent-vs-fraction detection (phi_raw > 1) mis-scales percent porosity below 1 vol%, giving Young's modulus about 3-4 orders of magnitude t… | scripts/assign_geomechanical_properties.py:126-127 @121cc41 |
| UI-1 | S4 | high | CONFIRMED | quick | issue | Percent-unit porosity below 1 vol% is silently read as a fraction (13-90 % porosity, Young's modulus floored at 0.01 GPa) | scripts/assign_geomechanical_properties.py:126 @121cc41 |
| DOC-7 | S5 | medium | CONFIRMED | quick | issue | Documentation of assign_geomechanical_properties overstates what is computed | docs/api/scripts_reference.md:49 ; docs/workflows/crystalline.md:28-37 ; scripts/assign_geomechanical_properties.py:142… |
| DOC-8 | S5 | medium | CONFIRMED | moderate | issue | Formula documentation does not match code (shale term, floor, aliased formula names, unit heuristic, provenance) | docs/workflows/siliciclastics.md:48-67 vs scripts/assign_geomechanical_properties.py:126-142 ; dashboard/streamlit_app.… |
| METH-11 | O2 | medium | PLAUSIBLE | moderate | issue | [UNJUSTIFIED] At the default DFM settings every column becomes one averaged ~180 m mechanical layer, so the cell-scale diagenetic heterogeneity hardl… | dashboard/streamlit_app.py:4616,4652,4653,1093-1199 @121cc41 |
| NUM-12 | S1 | medium | CONFIRMED | moderate | issue | Cells without returned porosity get -77777 Young's modulus/Poisson/friction while ACTNUM stays all ones | scripts/assign_geomechanical_properties.py:123-125,167-170; scripts/crop_grdecl.py:171-173 @121cc41 |
| SCI-3 | O1 | high→medium | DOWNGRADE | moderate | issue | [UNJUSTIFIED] Structural down-dip azimuth of the top horizon is wired by default as the DFM minimum-strain (maximum-extension) azimuth, so fracture s… | dashboard/streamlit_app.py:945, 4436-4453, 4617-4627 @121cc41; scripts/assign_geomechanical_properties.py:31-65 |
| SCI-6 | O1 | medium | CONFIRMED | moderate | issue | [UNJUSTIFIED] Both stiffness laws are mis-attributed or weakly grounded: an n=2 power law is labelled Nur/Mavko critical porosity, E_ref is a fit par… | scripts/assign_geomechanical_properties.py:129-142 @121cc41; docs: docs/workflows/siliciclastics.md#clean-sandstone--ca… |
| SCI-14 | O1 | low | CONFIRMED | moderate | improvement | [LIMITATION] Linear cement multiplier (1 + 2C) accepts any 'mineral' volume (calcite, dolomite, anhydrite) as cement | scripts/assign_geomechanical_properties.py:127, 138 @121cc41; dashboard/streamlit_app.py:3511-3516 |
| SCI-5 | O1 | medium→low | DOWNGRADE | quick | issue | [UNJUSTIFIED] 'FractureEnergy_J_m2' (G_c) is fed to DFM 'CrackSurfaceEnergy' (gamma); defaults of 30-100 J/m2 are 10-30x below the scalar default of … | scripts/assign_geomechanical_properties.py:149 @121cc41; dashboard/streamlit_app.py:925-927, 3537-3542, 4647 |
| SCI-9 | O1 | medium→low | REJECTED | moderate | issue | [UNJUSTIFIED] DIPAZIMUTH is computed in the MAPAXES map frame, but every bundled demo grid has a reflected (south-pointing) MAPAXES Y axis and the DF… | scripts/assign_geomechanical_properties.py:41-61 @121cc41; scripts/append_best_fit_tmap_to_grdecls.py:98-110; dashboard… |

**Area B: Methodology & uncertainty** (14)

| ID | Agent | Severity (final) | Verdict | Effort | Type | Title | Location |
| --- | --- | --- | --- | --- | --- | --- | --- |
| METH-4 | O2 | high | CONFIRMED | quick | issue | [ERROR] Appending a return without CellIndex ignores facies and extends the nearest value into non-T>Map facies above and below the returned interval… | scripts/append_best_fit_tmap_to_grdecls.py:334-421 (esp. 400-420) @121cc41; docs: WORKFLOW.md#cellindex-and-returned-tm… |
| METH-9 | O2 | high | CONFIRMED | quick | issue | [ERROR] Synthetic T>Map data can silently replace real returns, and provenance labels are missing or inverted downstream | scripts/generate_synthetic_tmap_data.py:16,121-137,187-210,254-347,350-364 @121cc41; scripts/append_multi_realizations_… |
| UI-8 | S4 | high | CONFIRMED | moderate | issue | Synthetic T>Map provenance is lost for Union, Control and Uber approaches; the UI shows no synthetic-data warning anywhere | scripts/append_multi_realizations_union_tmap_to_grdecls.py:115; scripts/append_multi_realizations_control_tmap_to_grdec… |
| METH-12 | O2 | medium | CONFIRMED | moderate | issue | [UNJUSTIFIED] Carbonate and crystalline geomechanics: formula names and docs promise mineral- or crack-specific physics that is not implemented, and … | scripts/assign_geomechanical_properties.py:107-142 @121cc41; dashboard/streamlit_app.py:3537-3542,3681-3686,3719-3724 @… |
| METH-7 | O2 | medium | CONFIRMED | major | improvement | [LIMITATION] Neither T>Map Monte Carlo uncertainty (P10/P50/P90, n=100) nor realization uncertainty is carried into geomechanics or DFM | scripts/assign_geomechanical_properties.py:68-151 @121cc41; scripts/write_petrel_standard_uber_grdecls.py:128-131 @121c… |
| METH-8 | O2 | medium | CONFIRMED | quick | issue | [LIMITATION] One point per cell centre with no pinch-out or ACTNUM filter sends 44 % of the base model's T>Map points from zero-thickness cells; redu… | scripts/build_best_fit_grdecl_to_pointset.py:40-54,82-125 @121cc41; scripts/append_best_fit_tmap_to_grdecls.py:112-156 … |
| NUM-9 | S1 | medium | CONFIRMED | moderate | issue | Petrel-standard export writes PORO* in the returned unit (vol %), copies -77777 into standard keywords, and fills PERMX/Y/Z with the same value | scripts/write_petrel_standard_uber_grdecls.py:20-31,67-89,134-145 @121cc41 |
| SCI-7 | O1 | medium | CONFIRMED | moderate | issue | [UNJUSTIFIED] One shale-like depth-compaction fallback (phi0 0.55, c 0.46/km, 0.015 MPa/m) is applied to all profiles, giving 22% porosity in granite… | dashboard/streamlit_app.py:2212-2260, 4424-4430 @121cc41; scripts/assign_geomechanical_properties.py:115-122 |
| TEST-10 | S3 | medium | CONFIRMED | moderate | issue | Generated GRDECLs embed absolute local paths; no input hashes, script version, parameters or synthetic flag recorded; Union/Control/Uber outputs are … | scripts/append_multi_realizations_union_tmap_to_grdecls.py (comment line near end of output); scripts/append_best_fit_t… |
| UI-4 | S4 | high→medium | DOWNGRADE | quick | issue | Default T>Map append selection and default geomechanics porosity pick intergranular porosity P10, not total porosity | dashboard/streamlit_app.py:4205-4212 and 3511-3520 @121cc41 |
| METH-16 | O2 | low | CONFIRMED | quick | improvement | [LIMITATION] Returned T>Map values are not range-checked; the real reference return contains negative effective stresses down to -110 MPa | scripts/append_best_fit_tmap_to_grdecls.py:273-303 @121cc41; scripts/assign_geomechanical_properties.py:140-144 @121cc41 |
| METH-5 | O2 | medium→low | DOWNGRADE | moderate | issue | [UNJUSTIFIED] The four multi-realization strategies do not represent what their names and docs say; none produces an uncertainty envelope | docs: docs/index.md#core-capabilities (line 27); docs: docs/workflows/siliciclastics.md#2-diagenesis-modelling-approach… |
| METH-6 | O2 | medium→low | DOWNGRADE | moderate | improvement | [LIMITATION] Differences in burial and thermal history between the subsidence and supply scenarios cannot reach T>Map; only present-day depth differe… | scripts/build_multi_realizations_grdecls_to_union_pointsets.py:88-106 @121cc41; scripts/build_multi_realizations_grdecl… |
| TEST-9 | S3 | low | CONFIRMED | quick | improvement | Synthetic generator is deterministic (hash-based noise) but keyed on row order, with no generator version recorded | scripts/generate_synthetic_tmap_data.py:111-115,257,317,359 @121cc41 |

**Area C: Numerical / data pipeline** (36)

| ID | Agent | Severity (final) | Verdict | Effort | Type | Title | Location |
| --- | --- | --- | --- | --- | --- | --- | --- |
| METH-1 | O2 | critical | CONFIRMED | quick | issue | [ERROR] Union append gives a realization the T>Map values of a different realization when the build used a subset of the models | scripts/append_multi_realizations_union_tmap_to_grdecls.py:105-114 @121cc41; scripts/build_multi_realizations_grdecls_t… |
| CODE-1 | S2 | high | CONFIRMED | moderate | issue | Multi-realization model subset: builder and appenders number Realization differently, so returned properties land on the wrong GRDECL silently | scripts/build_multi_realizations_grdecls_to_union_pointsets.py:74 vs scripts/append_multi_realizations_union_tmap_to_gr… |
| DOC-9 | S5 | high | CONFIRMED | quick | issue | Per-cell vol%/fraction porosity heuristic turns tight-rock percent values into 50-90% porosity | scripts/assign_geomechanical_properties.py:126 ; docs/workflows/crystalline.md:18 @121cc41 |
| METH-2 | O2 | high | CONFIRMED | quick | issue | [ERROR] Percent-or-fraction is decided per cell, so tight cells reported in vol % are read as fractions and get the softest Young's modulus | scripts/assign_geomechanical_properties.py:126-127 @121cc41 |
| NUM-1 | S1 | high | CONFIRMED | quick | issue | Sentinels -999/-77777 are linearly interpolated as real data in Control, Uber and reduced Best-fit appenders | scripts/append_multi_realizations_control_tmap_to_grdecls.py:125-142; scripts/append_multi_realizations_uber_tmap_to_gr… |
| NUM-2 | S1 | high | CONFIRMED | moderate | issue | Union approach identifies realizations by list position; subset or ordering mismatch silently swaps realizations' properties | scripts/build_multi_realizations_grdecls_to_union_pointsets.py:74,101; scripts/append_multi_realizations_union_tmap_to_… |
| SCI-1 | O1 | high | CONFIRMED | quick | issue | [ERROR] Per-cell 'value > 1 means percent' unit rule silently turns porosity or cement values of 1 vol% or less into 50-100% fractions | scripts/assign_geomechanical_properties.py:126-127 @121cc41 |
| SCI-4 | O1 | high | CONFIRMED | quick | issue | [ERROR] Cells without porosity are written as -77777 for E, nu, friction, Gc and porosity and passed unmasked to DFMGenerator (default MVP route) | scripts/assign_geomechanical_properties.py:123-125 @121cc41; scripts/crop_grdecl.py:171-197; dashboard/streamlit_app.py… |
| CODE-2 | S2 | high→medium | DOWNGRADE | quick | issue | Sentinels -999 / -77777 are treated as real values in Control, Uber and facies-keyed Best-fit vertical interpolation | scripts/append_multi_realizations_uber_tmap_to_grdecls.py:128-146; scripts/append_multi_realizations_control_tmap_to_gr… |
| CODE-6 | S2 | medium | CONFIRMED | moderate | issue | Output GRDECLs and status/config files are written non-atomically under their final names; failures leave truncated files that look valid, and non-nu… | scripts/append_multi_realizations_uber_tmap_to_grdecls.py:165-176; union :113-124; control :165-176; scripts/assign_geo… |
| METH-10 | O2 | high→medium | DOWNGRADE | moderate | issue | [ERROR] The 'Petrel-standard' Uber export requires mean/stdev columns that neither real nor synthetic T>Map data contain; the documented regenerate c… | scripts/write_petrel_standard_uber_grdecls.py:20-31,104-109,136-145 @121cc41; regenerate_synthetic_outputs.py:109 @121c… |
| METH-13 | O2 | medium | CONFIRMED | quick | issue | [LIMITATION] Control and Uber returns are matched by XY text rounded to 2 decimals; the ControlColumn ID they carry is ignored, so reformatted coordi… | scripts/append_multi_realizations_control_tmap_to_grdecls.py:116,177 @121cc41; scripts/append_multi_realizations_uber_t… |
| METH-14 | O2 | medium | CONFIRMED | quick | issue | [ERROR] The MAPAXES transform divides by 1000 instead of normalising the axis vectors, so grids whose MAPAXES vectors are not 1000 m long are mis-sca… | scripts/append_best_fit_tmap_to_grdecls.py:96-109 @121cc41; scripts/create_demo_grdecl_projects.py:108 @121cc41 |
| METH-3 | O2 | medium | CONFIRMED | quick | issue | [ERROR] Control, Uber and reduced Best-fit interpolation treat T>Map no-value sentinels as numbers | scripts/append_multi_realizations_control_tmap_to_grdecls.py:125-142 @121cc41; scripts/append_multi_realizations_uber_t… |
| NUM-11 | S1 | medium | PLAUSIBLE | quick | issue | crop_grdecl --dfn-petrel-style writes COORDSYS '1 5' regardless of the cropped layer count | scripts/crop_grdecl.py:155-162 @121cc41 |
| NUM-13 | S1 | medium | CONFIRMED | quick | issue | Demo GRDECL generator evaluates ZCORN corners at half-index positions, producing 12-17 m gaps between neighbouring cells (spurious faults) | scripts/create_demo_grdecl_projects.py:56-60 @121cc41 |
| NUM-15 | S1 | medium | CONFIRMED | moderate | issue | Control/Uber/Best-fit-interpolated appenders match XY by exact 2-decimal string key and report no coverage; any mismatch yields an all -77777 GRDECL … | scripts/append_multi_realizations_control_tmap_to_grdecls.py:177-180; scripts/append_multi_realizations_uber_tmap_to_gr… |
| NUM-4 | S1 | medium | CONFIRMED | quick | issue | MAPAXES transform hard-codes 1000 m axis vectors; shipped Carbonate/Crystalline demos have malformed MAPAXES giving 6x scaled, Y-flipped map coordina… | scripts/append_best_fit_tmap_to_grdecls.py:96-109; scripts/create_demo_grdecl_projects.py:108 @121cc41 |
| SCI-10 | O1 | medium | CONFIRMED | quick | issue | [ERROR] mapaxes_transform assumes 1000 m MAPAXES vectors, so the Crystalline and Carbonate demos are scaled 6x in X/Y (36 km instead of 6 km) | scripts/append_best_fit_tmap_to_grdecls.py:98-110 @121cc41; scripts/create_demo_grdecl_projects.py:108 |
| TEST-2 | S3 | high→medium | DOWNGRADE | moderate | issue | Documented regenerate default run fails at the Petrel step: synthetic profile lacks mean/stdev columns the Petrel writer requires | regenerate_synthetic_outputs.py:27,109; scripts/write_petrel_standard_uber_grdecls.py:20-27,109 @121cc41 |
| UI-11 | S4 | medium | CONFIRMED | moderate | issue | Interrupting a running command (changing project or widget) leaves a partial multi-realization output set with no message | dashboard/streamlit_app.py:2837-2884 (run_commands) @121cc41 |
| CODE-10 | S2 | low | CONFIRMED | quick | issue | GRDECL readers open files with strict UTF-8, so a Petrel/Windows export with a cp1252 byte in a comment crashes every stage | scripts/append_best_fit_tmap_to_grdecls.py:66 (tokenize_grdecl; the copy paths at ~:302 and ~:343 also use encoding='ut… |
| CODE-11 | S2 | low | CONFIRMED | quick | issue | crop_grdecl.parse ignores keywords that have data on the same line, causing a KeyError on valid GRDECL | scripts/crop_grdecl.py:27-41 @121cc41 |
| CODE-13 | S2 | low | CONFIRMED | quick | issue | Appended property keywords are not valid Eclipse 8-character names (16 of 30 for the real T>Map export), and aliasing is inconsistent between P10/P50… | scripts/append_best_fit_tmap_to_grdecls.py:19-52,240-250 @121cc41 |
| CODE-16 | S2 | low | REJECTED | quick | issue | write_petrel_standard_uber_grdecls removes the source Facies block case-sensitively | scripts/write_petrel_standard_uber_grdecls.py:49-62,127 @121cc41 |
| CODE-9 | S2 | medium→low | DOWNGRADE | moderate | issue | XYZ-based point-to-cell matching is ambiguous on the demo grids: 37 % of Gassum cells have another cell centre within the 0.05 m tolerance | scripts/append_best_fit_tmap_to_grdecls.py:194-232 (assign_points_to_cells), scripts/prepare_geocosm_cellindex_handoff.… |
| NUM-10 | S1 | medium→low | DOWNGRADE | moderate | issue | Appended property keywords derived from real T>Map headers exceed Eclipse's 8-character limit and can collide | scripts/append_best_fit_tmap_to_grdecls.py:240-249 @121cc41 |
| NUM-14 | S1 | low | CONFIRMED | quick | issue | Vertical spacing <= 0 hangs control/uber builders; auto spacing silently exceeds --max-total-points | scripts/build_multi_realizations_grdecls_to_control_pointsets.py:40-50; scripts/build_multi_realizations_grdecls_to_ube… |
| NUM-16 | S1 | low | CONFIRMED | moderate | improvement | GRDECL tokenizers are fragile: crop parser uppercases keywords and drops one-line keyword forms; shared tokenizer concatenates duplicates, swallows t… | scripts/crop_grdecl.py:29-45; scripts/append_best_fit_tmap_to_grdecls.py:64-93,113 @121cc41 |
| NUM-17 | S1 | low | CONFIRMED | quick | issue | Petrel-standard writer hard-codes the 'Facies' keyword while the builders accept --property | scripts/write_petrel_standard_uber_grdecls.py:49-64,116,127 @121cc41 |
| NUM-5 | S1 | medium→low | DOWNGRADE | moderate | issue | Cell-centre X/Y ignores pillar inclination (uses only the top COORD point) | scripts/append_best_fit_tmap_to_grdecls.py:139-154 @121cc41 |
| NUM-6 | S1 | medium→low | DOWNGRADE | moderate | issue | ACTNUM is ignored by all point-set builders; inactive cells are exported to T>Map | scripts/build_best_fit_grdecl_to_pointset.py:65-98; scripts/build_multi_realizations_grdecls_to_{union,control,uber}_po… |
| NUM-7 | S1 | low | CONFIRMED | quick | issue | --discrete-novalue compares raw strings, so '0' does not skip '0.0' or other numeric spellings | scripts/build_best_fit_grdecl_to_pointset.py:95 @121cc41 |
| NUM-8 | S1 | medium→low | DOWNGRADE | quick | issue | zip() silently truncates property arrays in several appenders and in geomechanics, writing short GRDECL blocks with exit code 0 | scripts/append_multi_realizations_control_tmap_to_grdecls.py:173; scripts/append_best_fit_tmap_to_grdecls.py:505-511; s… |
| SCI-13 | O1 | low | CONFIRMED | quick | issue | [ERROR] DFNEffectiveStress_MPa is written as keyword DFNEFFECTIVESTRESS and dropped by the minimal handoff; it is -77777 in all T>Map cells unless a … | scripts/append_best_fit_tmap_to_grdecls.py:231-249 @121cc41; scripts/crop_grdecl.py:179-183; dashboard/streamlit_app.py… |
| UI-15 | S4 | low | CONFIRMED | moderate | issue | Provenance caption and fallback matching of returned T>Map files can mislead | dashboard/streamlit_app.py:2112-2141, 4196-4202 @121cc41 |

**Area D: Code / security / performance** (17)

| ID | Agent | Severity (final) | Verdict | Effort | Type | Title | Location |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CODE-12 | S2 | medium | PLAUSIBLE | moderate | issue | Long-running work blocks the Streamlit script thread, subprocesses have no timeout and are orphaned on rerun, and all selected DFM runs launch at once | dashboard/streamlit_app.py:2837-2880 (run_commands), :4755-4781 (launch loop) @121cc41 |
| CODE-4 | S2 | medium | CONFIRMED | moderate | issue | DFN run bookkeeping: stale 'running' status after launcher failure, Stop button taskkills a possibly recycled PID, status JSON rewritten non-atomical… | scripts/run_dfn_generator.py:13-16,33-47; dashboard/streamlit_app.py:1209-1238,1241-1252,4777-4780 @121cc41 |
| CODE-5 | S2 | medium | CONFIRMED | quick | issue | st.cache_data functions are keyed by path string only, so previews go stale after files are replaced or regenerated | dashboard/streamlit_app.py:407,1406,1435,2479,2508,2551,2936,2942,2981,3442,3463,3474 (only augmented_grdecl_dataframe … |
| CODE-7 | S2 | medium | CONFIRMED | moderate | improvement | Parser/writer logic is copy-pasted in 15+ places with an inverted module dependency; copies have already drifted | scripts/*.py; scripts/grdecl_utils.py:9-16; scripts/append_best_fit_tmap_to_grdecls.py:478-499 @121cc41 |
| CODE-8 | S2 | medium | CONFIRMED | major | improvement | dashboard/streamlit_app.py is a 4876-line single script with ~1,100 lines of module-level tab bodies, importlib.reload on each rerun and silent broad… | dashboard/streamlit_app.py:139-145,3745-4833; silent excepts :231,:495,:1422,:3435 @121cc41 |
| DOC-19 | S5 | medium | CONFIRMED | quick | issue | mkdocs loads a polyfill.io script and docs rely on external CDNs | mkdocs.yml:60-62 @121cc41 |
| PERF-1 | S2 | medium | CONFIRMED | quick | issue | grdecl_property_keywords re-parses the whole GRDECL once per keyword and runs uncached on every Streamlit rerun | dashboard/streamlit_app.py:3425-3440 (callers :3412,:3454,:4376,:4559,:4590) @121cc41 |
| PERF-2 | S2 | medium | CONFIRMED | major | improvement | Per-cell Python lists and string tokens: 4M cells need 4-6 GB RAM and about a minute per stage; vertical interpolation is O(nz^2) per column and prop… | scripts/append_best_fit_tmap_to_grdecls.py:64-89 (tokenize), 112-155 (grdecl_cell_centers), 395-420 (append_column_inte… |
| SEC-1 | S2 | high→medium | DOWNGRADE | quick | issue | run_dashboard.py starts Streamlit without --server.address, so the dashboard listens on all interfaces; the UI can copy/delete files and launch a use… | run_dashboard.py:22-33; dashboard/streamlit_app.py:4583,4777 (exe path text input -> Popen), :1762 (arbitrary folder im… |
| UI-2 | S4 | medium | CONFIRMED | moderate | issue | One malformed GRDECL in a project crashes every tab with a raw traceback, because hidden MVP tab code runs in all profiles | dashboard/streamlit_app.py:3576-3612, 3843 (build_workflow_tabs; tab1 body) @121cc41 |
| UI-5 | S4 | high→medium | DOWNGRADE | quick | issue | Dashboard marks a DFM run 'completed' although the executable failed to write any output (exit code 0, empty output folder) | scripts/run_dfn_generator.py:46-56; dashboard/streamlit_app.py:1509, 4873 @121cc41 |
| CODE-18 | S2 | low | CONFIRMED | quick | improvement | Project containment checks hard-code the Windows separator and a case-insensitive prefix compare | dashboard/streamlit_app.py:1687,1729 @121cc41 |
| PKG-12 | S6 | low | CONFIRMED | quick | issue | Runtime dependency declarations are inconsistent between pyproject.toml and requirements-dashboard.txt; placeholder project metadata | pyproject.toml:3-11; requirements-dashboard.txt:1-4 @121cc41 |
| PKG-4 | S6 | low | CONFIRMED | quick | improvement | scipy is bundled via collect_all although no code imports it, and it is declared only in the dev extra | packaging/go_forward.spec:9; pyproject.toml:21-26 @121cc41 |
| SEC-2 | S2 | medium→low | DOWNGRADE | quick | issue | DFM executable path is unrestricted and the launched executable is never verified | dashboard/streamlit_app.py:4583-4586,4719,4777; scripts/run_dfn_generator.py:22-23,38 @121cc41 |
| TEST-12 | S3 | low | CONFIRMED | quick | improvement | Release workflow: single OS, no coverage, actions pinned to mutable tags while granting contents: write | .github/workflows/windows-portable.yml:13-48 @121cc41 |
| UI-14 | S4 | low | CONFIRMED | quick | issue | Project creation crashes with a raw OSError traceback for very long names; Windows reserved names are accepted | dashboard/streamlit_app.py:1562-1565, 1633-1640 @121cc41 |

**Area E: Testing, CI, reproducibility** (10)

| ID | Agent | Severity (final) | Verdict | Effort | Type | Title | Location |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DOC-16 | S5 | medium | CONFIRMED | moderate | issue | testing.md misdescribes test content and has machine-specific links; geomechanics tests are tautological | docs/developer/testing.md:27-35,42 ; tests/test_geomechanics.py:28-60 @121cc41 |
| NUM-18 | S1 | medium | CONFIRMED | moderate | improvement | Geomechanics tests re-implement the formulas instead of calling the code; nothing covers sentinels, units, multi-realization identity or crop/centre … | tests/test_geomechanics.py:28-60; tests/test_pointset_appenders.py; tests/test_crop_grdecl.py @121cc41 |
| SCI-15 | O1 | medium | CONFIRMED | quick | issue | Geomechanics tests re-implement the formulas instead of running the script; the main() path (lines 69-175) is uncovered | tests/test_geomechanics.py:27-60 @121cc41 |
| TEST-1 | S3 | high→medium | DOWNGRADE | quick | issue | No test CI on pushes or pull requests; tests run only on tag or manual dispatch | .github/workflows/windows-portable.yml:3-6 @121cc41 |
| TEST-4 | S3 | high→medium | DOWNGRADE | moderate | issue | Geomechanics tests re-implement the formulas inline instead of calling the code under test | tests/test_geomechanics.py:30-60 @121cc41 |
| TEST-5 | S3 | high→medium | DOWNGRADE | major | issue | Most multi-realization appenders, builders and the Petrel writer have zero or low coverage; the Best-fit appender test asserts only counts and keywor… | scripts/append_multi_realizations_union_tmap_to_grdecls.py:1-141; scripts/append_multi_realizations_control_tmap_to_grd… |
| TEST-6 | S3 | medium | CONFIRMED | moderate | issue | Fixtures are one tiny, regular, fully active 3x3x2 grid; no faulted, inactive, rotated, sentinel or percent-unit data | tests/conftest.py:9-137 @121cc41 |
| TEST-7 | S3 | medium | CONFIRMED | moderate | issue | Weak or existence-only assertions in several tests | tests/test_demo_generators.py:19-44; tests/test_crop_grdecl.py:11-41; tests/test_pointset_builders.py:12-32 @121cc41 |
| TEST-8 | S3 | medium | CONFIRMED | quick | issue | Dependency declarations disagree: requirements-dashboard.txt vs pyproject floors vs uv.lock; PyInstaller installed outside the lock | requirements-dashboard.txt:1-4; pyproject.toml:7-11,15-32; .github/workflows/windows-portable.yml:20 @121cc41 |
| PKG-10 | S6 | medium→low | DOWNGRADE | moderate | improvement | smoke_test.py validates only three scripts and the default dashboard page; it does not test the GUI launcher, DFM exe presence/hash, licence files, d… | packaging/smoke_test.py:57-98 @121cc41 |

**Area F: UI & requirements** (12)

| ID | Agent | Severity (final) | Verdict | Effort | Type | Title | Location |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PKG-11 | S6 | medium | CONFIRMED | quick | issue | Windows-only assumptions are undocumented and break code paths on Linux/macOS (project-delete containment check, taskkill, .exe, 'Windows Explorer' p… | dashboard/streamlit_app.py:1687,1729,1218,65,1805-1830; README.md:83 @121cc41 |
| UI-10 | S4 | medium | CONFIRMED | moderate | issue | MVP demonstrator cannot complete the T>Map return step from the UI: no synthetic generator button and no returned-file import | dashboard/streamlit_app.py:87,101,115,4116 @121cc41 |
| UI-12 | S4 | medium | CONFIRMED | quick | issue | New projects without facies_config.json show the Gassum facies names for any data (e.g. crystalline RockType 1-4 labelled 'FA1a Offshore') | dashboard/streamlit_app.py:176-235 (DEFAULT_FACIES_NAMES, read_facies_names) @121cc41 |
| UI-13 | S4 | medium | CONFIRMED | quick | issue | Removing 'Generated workflow data' also deletes returned real T>Map files and saved geomechanics calibration, with one confirm click | dashboard/streamlit_app.py:1669-1752 @121cc41 |
| UI-3 | S4 | medium | CONFIRMED | quick | issue | Truncated or mismatched GRDECL gives a silently blank inspection panel (no message) | dashboard/streamlit_app.py:3411-3440 (grdecl_property_selector / grdecl_property_keywords) @121cc41 |
| CODE-17 | S2 | low | CONFIRMED | quick | issue | Inconsistent sentinel handling in dashboard coverage statistics | dashboard/streamlit_app.py:3463-3472 vs :3474-3486 @121cc41 |
| METH-15 | O2 | medium→low | DOWNGRADE | quick | issue | [UNJUSTIFIED] The 'end-to-end' geothermal-exploration chain claimed in the README and docs is not delivered by the code | docs: docs/index.md (line 10, mermaid, line 27); README.md:2,10,17 |
| SCI-12 | O1 | low | CONFIRMED | quick | issue | [UNJUSTIFIED] Cohesion and tensile strength are required, edited and saved, but never written or used; the UI calls them DFM inputs | scripts/assign_geomechanical_properties.py:107, 123 @121cc41; dashboard/streamlit_app.py:3538-3542, 4408 |
| UI-16 | S4 | low | CONFIRMED | quick | improvement | Success messages are lost after st.rerun() and UI hints refer to tab numbers that do not match the visible tabs | dashboard/streamlit_app.py:3987, 2321, 4101-4103, 4873 @121cc41 |
| UI-17 | S4 | low | PLAUSIBLE | moderate | improvement | Native tkinter file dialogs run inside the Streamlit server thread; no browser upload alternative | dashboard/streamlit_app.py:1805-1850, 1981-1997 @121cc41 |
| UI-18 | S4 | low | CONFIRMED | quick | improvement | Scaffolded stages are clearly marked (positive check), but the 'scaffold only' explanation is only in tooltips | dashboard/streamlit_app.py:3669-3690, 3715-3726 @121cc41 |
| UI-6 | S4 | low | CONFIRMED | quick | improvement | Demo mode silently runs a 5x5x4 crop (100 of 180 cells) of 'Michael's supplied demo grid'; crop defaults to on for all grids | dashboard/streamlit_app.py:1334-1340, 4733-4745 @121cc41 |

**Area G: Documentation** (21)

| ID | Agent | Severity (final) | Verdict | Effort | Type | Title | Location |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DOC-1 | S5 | high | CONFIRMED | moderate | issue | Documented default regenerate_synthetic_outputs.py run crashes at the Uber Petrel-export step (exit 1) | README.md:174-181 ; WORKFLOW.md:140-150 ; docs/getting_started/quickstart.md:48-57 ; regenerate_synthetic_outputs.py:10… |
| DOC-10 | S5 | medium | CONFIRMED | quick | issue | WORKFLOW.md says DIPAZIMUTH is written in radians; the script writes degrees | WORKFLOW.md:190 vs scripts/assign_geomechanical_properties.py:77,172 ; dashboard/streamlit_app.py:4453 @121cc41 |
| DOC-12 | S5 | medium | CONFIRMED | quick | issue | Geomechanics config JSON schema and CLI usage are undocumented | WORKFLOW.md (no geomech command) ; docs/api/scripts_reference.md:48-49 ; scripts/assign_geomechanical_properties.py:79 … |
| DOC-14 | S5 | medium | CONFIRMED | quick | issue | Output folder names in WORKFLOW.md disagree with the code and launcher | WORKFLOW.md:115-143,192 ; regenerate_synthetic_outputs.py:80-104 ; dashboard/streamlit_app.py:85,99,113,121-127 @121cc41 |
| DOC-2 | S5 | medium | CONFIRMED | quick | issue | Profile docs conflate MVP with Siliciclastics and describe FFM/DFM tabs that the Siliciclastics profile hides | docs/getting_started/profiles.md:17-42 ; docs/workflows/siliciclastics.md:42-79 ; docs/index.md:29-30 ; README.md:84-90… |
| DOC-5 | S5 | medium | CONFIRMED | quick | issue | `mkdocs build --strict` (README, quickstart) fails; built site has broken licence links | docs/legal/third_party.md:19,22 ; README.md:135 ; mkdocs.yml @121cc41 |
| DOC-6 | S5 | medium | CONFIRMED | moderate | issue | mkdocstrings is configured but unused; API reference is hand-written, incomplete and docstrings are sparse | mkdocs.yml:30-37 ; docs/api/scripts_reference.md ; scripts/*.py @121cc41 |
| SCI-11 | O1 | medium | CONFIRMED | quick | issue | [ERROR] Docs promise carbonate mineral moduli, calibrated phi_c envelopes and per-rock-type stress gradients and K_Ic that the code does not implement | docs: docs/workflows/carbonates.md#3-geomechanical-calibration--fracture-modeling; docs/workflows/crystalline.md#2-dire… |
| SCI-8 | O1 | medium | CONFIRMED | quick | issue | [ERROR] Contradictory, unverified angle-unit claims for DIPAZIMUTH (Tab 4 says the exe reads degrees, the handoff converts to radians, WORKFLOW.md sa… | dashboard/streamlit_app.py:4453, 4626, 4760 @121cc41; scripts/crop_grdecl.py:195-196; docs: WORKFLOW.md#4 |
| UI-9 | S4 | medium | CONFIRMED | quick | issue | Siliciclastics projects cannot reach geomechanics or DFM in the UI, while the docs present the full chain for that profile | dashboard/streamlit_app.py:3593-3596, 3611-3618; docs/workflows/siliciclastics.md:1-80 @121cc41 |
| CODE-15 | S2 | low | CONFIRMED | quick | issue | prepare_geocosm_cellindex_handoff.py fails with its own default arguments | scripts/prepare_geocosm_cellindex_handoff.py:19,157-176 @121cc41 |
| DOC-11 | S5 | low | CONFIRMED | quick | issue | Property names in docs differ from keywords actually written | dashboard/README.md:39 ; docs/workflows/crystalline.md:41 ; scripts/append_best_fit_tmap_to_grdecls.py:240-249 @121cc41 |
| DOC-13 | S5 | medium→low | DOWNGRADE | quick | issue | Documented scripted facies initialisation is interactive and yields generic, non-portable output; scripts default to a Gassum-specific global facies … | WORKFLOW.md:36-43 ; scripts/initialize_facies_config.py:118-129 ; scripts/facies_config.py:10 ; dashboard/FACIES_CONFIG… |
| DOC-15 | S5 | low | CONFIRMED | quick | issue | Install docs inconsistent: `uv sync` does not install test tools; pip fallback not equivalent; bare `uv run pytest/mkdocs` fail here | WORKFLOW.md:24 ; dashboard/README.md:10 ; docs/developer/testing.md:12,18 ; docs/getting_started/quickstart.md:66,74 ; … |
| DOC-17 | S5 | low | CONFIRMED | moderate | improvement | Contributor onboarding and release process are undocumented | repo root (no CONTRIBUTING/CHANGELOG) ; pyproject.toml:3 ; .github/workflows/windows-portable.yml ; packaging/go_forwar… |
| DOC-20 | S5 | low | CONFIRMED | quick | issue | Carbonate docs over-promise: scaffolded steps described as workflow, uncited numbers | docs/getting_started/profiles.md:40-41 ; docs/workflows/carbonates.md:41-47 ; dashboard/streamlit_app.py:3685,3722 @121… |
| DOC-21 | S5 | low | CONFIRMED | quick | issue | crystalline.md refers to 'Tab 4', the second visible tab in that profile | docs/workflows/crystalline.md:30 ; dashboard/streamlit_app.py:3600-3603 @121cc41 |
| DOC-3 | S5 | medium→low | DOWNGRADE | quick | issue | profiles.md project_config.json example uses a profile value the code does not recognise | docs/getting_started/profiles.md:31-37 ; dashboard/streamlit_app.py:1579-1590 @121cc41 |
| DOC-4 | S5 | low | CONFIRMED | moderate | issue | Screenshots in docs are stale, mislabeled and partly orphaned | docs/index.md:36 ; docs/getting_started/*.md ; docs/assets/images/*.png |
| TEST-11 | S3 | low | REJECTED | quick | issue | docs: quickstart documents the bare 'uv run mkdocs' entry point, which fails with 'Access is denied' in the baseline environment | docs: docs/getting_started/quickstart.md:74 @121cc41 |
| UI-7 | S4 | low | CONFIRMED | quick | issue | 'Michael's supplied demo output' option can never show data: referenced output folder is not in the repository | dashboard/streamlit_app.py:68, 4788-4791 @121cc41 |

**Area H: Packaging & licensing** (10)

| ID | Agent | Severity (final) | Verdict | Effort | Type | Title | Location |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DOC-18 | S5 | medium | CONFIRMED | quick | issue | .gitignore contradicts the documented 'original_grdecl is versioned' | README.md:61 ; WORKFLOW.md:198 ; .gitignore:20-24 @121cc41 |
| PKG-1 | S6 | medium | CONFIRMED | quick | issue | Bundled DFMGenerator.exe has no verifiable provenance (version, upstream commit, build recipe); recorded hash only self-attests | THIRD_PARTY_NOTICES.md:1-16; external-tools/DFMGenerator/README.md:1-9 @121cc41 |
| PKG-6 | S6 | medium | CONFIRMED | moderate | issue | Release workflow supply-chain hardening: tag-pinned actions, third-party release action with write token, unlocked PyInstaller, unpinned Python/uv, n… | .github/workflows/windows-portable.yml:13-52 @121cc41 |
| PKG-7 | S6 | medium | CONFIRMED | moderate | issue | Real/demo data (30 MB T>Map export of Gassum, ~43 MB data/, third-party DFN example) is redistributed in repo and ZIP with no data licence or provena… | reference_examples/README.md:3-6; packaging/go_forward.spec:22-26; README.md:194-196 @121cc41 |
| CODE-14 | S2 | medium→low | DOWNGRADE | quick | issue | requirements-dashboard.txt pip fallback allows Streamlit/pandas/numpy versions older than the code needs | requirements-dashboard.txt:1-4; pyproject.toml:7-12; dashboard/streamlit_app.py (13 uses of width="stretch"; st.fragmen… |
| PKG-2 | S6 | low | CONFIRMED | quick | improvement | Apache-2.0 redistribution is mostly satisfied but lacks a modification statement and a pointer to the exact source version | external-tools/DFMGenerator/LICENSE-Apache-2.0.txt; THIRD_PARTY_NOTICES.md @121cc41 |
| PKG-3 | S6 | medium→low | DOWNGRADE | moderate | issue | THIRD_PARTY_NOTICES covers only DFMGenerator; the frozen distribution ships Python, Streamlit, numpy, pandas, plotly, scipy and many transitive packa… | THIRD_PARTY_NOTICES.md; packaging/go_forward.spec:22-27 @121cc41 |
| PKG-5 | S6 | medium→low | DOWNGRADE | quick | issue | EU funding acknowledgement is only a logo: no funding statement, grant number or disclaimer; EU emblem falls under the blanket MIT claim | README.md:5,194-196; docs/index.md:5; docs/assets/logos/EU-Logo.png @121cc41 |
| PKG-8 | S6 | low | CONFIRMED | moderate | improvement | Launcher seeds demo projects only when absent: upgraded releases never deliver fixed demo configs or new example versions | packaging/desktop_launcher.py:21-26 @121cc41 |
| PKG-9 | S6 | low | CONFIRMED | quick | improvement | Launcher robustness: dashboard.log truncated per launch, no single-instance guard, port TOCTOU, polling stops after first ready | packaging/desktop_launcher.py:35-39,66,100-115 @121cc41 |

### Appendix G: Not reviewed / blocked

**Mandatory statements:**
- **DFM on project grids: reviewed statically only. Runtime was exercised on the 180-cell demo grid.** For the MVP, Siliciclastics, Carbonates and Crystalline grids, the review stopped at the launch button. The config, crop command and handoff GRDECL were reviewed from code and from the demo run's written config and manifest.
- **The one permitted DFM run produced no output.** It ran Michael's supplied demo grid, launched once, under 5 minutes. It wrote nothing because of the 283-character output path ([D3](#d3)), and per the rules it was not retried. DFM **results viewing with real fracture output was therefore not exercised.**
- **DFMGenerator behaviour was not runtime-tested** for −77777 inputs, ACTNUM, `COORDSYS 1 5`, `VerticalUpscalingFactor -1` and K-averaging. The A3, A7, C6 and A4/G4 conclusions rely on static IL and string analysis of the executable plus the reference config.
- **Not run (forbidden):** `packaging/desktop_launcher.py`, any PyInstaller build, the frozen-app smoke test, and anything targeting the real repo's `data/`. The packaging review is static only.

**Items each agent reported as not reviewed:**

- **S1:** DFMGenerator_GRDECL.exe behaviour with COORDSYS '1 5', sentinel moduli and ACTNUM=1 cells. *Running any DFM job is forbidden; those findings (NUM-11, NUM-13) are static and labelled as speculation for the downstream effect*
- **S1:** Petrel import of long/colliding property keywords and percent PORO. *Petrel is not available; NUM-9 and NUM-10 are medium confidence*
- **S1:** Dashboard-side unit detection and sentinel filtering (streamlit_app.py ~2184-2210, 3338). *Out of S1 scope (UI agent); only cited as corroboration*
- **S1:** Full-size Gassum multi-realization CLI runs (5 x 74k cells). *Behaviours were verified on tiny grids and the logic is size-independent; full runs would write large outputs*
- **S1:** Literature check on empirical rock-physics formulas. *Area A formula validity belongs to the science reviewers; S1 checked only numerical handling*
- **S2:** Running the Streamlit dashboard, AppTest sessions and the real bind address / XSRF behaviour. *Starting a dashboard server is reserved for S4. SEC-1 rests on Streamlit source (DEFAULT_SERVER_ADDRESS = 0.0.0.0) and launcher code.*
- **S2:** scripts/run_dfn_generator.py at runtime (missing-exe path), DFMGenerator jobs, stop/delete race in the live status panel. *Running any DFM job or the runner is forbidden. CODE-4 and CODE-12 are static analysis only.*
- **S2:** Frozen PyInstaller build and packaging/desktop_launcher.py execution. *Forbidden (writes to %USERPROFILE%/GO-Forward). The launcher was read statically only.*
- **S2:** Dashboard memory/time on a 4M-cell grid. *The viewer functions need a Streamlit runtime. Only the scripts were timed at 4M cells; dashboard cost at that size is extrapolated.*
- **S2:** scripts/generate_synthetic_tmap_data.py, initialize_facies_config.py, create_demo_grdecl_projects.py, regenerate_synthetic_outputs.py, the control/uber point-set builders. *Skimmed or checked by grep for subprocess, eval, pickle and path handling only. No in-depth review.*
- **S2:** Petrel/Eclipse acceptance of >8-character keywords (CODE-13). *No Petrel available. Based on the Eclipse 8-character convention.*
- **S3:** Per-project regenerate runs for Siliciclastics, Carbonates and Crystalline. *Only MVP_Gassum_mvp was run, twice, in separate copies (about 7 min each); the other profiles were not run.*
- **S3:** Individual --approach runs of regenerate_synthetic_outputs.py. *The All run covered all four approaches up to the Petrel failure; separate per-approach runs were not repeated.*
- **S3:** Doc-stated numeric results compared with regenerated counts. *Docs state few concrete counts. The 74240 points per grid and the 7 facies point sets come from run logs and were not cross-checked against any docs claim.*
- **S3:** Dashboard tests and AppTest. *Starting Streamlit is reserved for S4. Dashboard coverage was taken from the Phase 0 baseline.*
- **S3:** DFM, packaging and smoke test execution. *Forbidden by the sandbox rules. They were reviewed statically only.*
- **S3:** Petrel writer output with property-profile all. *Not run after the default profile failed; whether the 'all' profile would pass was not verified.*
- **S4:** Native import dialogs (tkinter file/folder choosers). *Cannot be driven headless; a modal dialog on the server desktop would block the session. I copied files on disk instead.*
- **S4:** Each geomechanics formula via the data_editor Formula cell. *The Streamlit data_editor is canvas-based and not reliably scriptable. Only the profile default formulas ran through the UI: clean sandstone for MVP, carbonate for Carbonates, crystalline for Crystalline. Shale and the per-formula numerics were not exercised.*
- **S4:** DFM results viewing with real fracture output, and DFM launch in project-GRDECL mode. *The single allowed demo run produced no output because of the 283-char path. Per the rules it was not retried, and project-mode launch is forbidden. The project-grid crop command and config were reviewed statically only, from the code and the demo run's written config and manifest.*
- **S4:** Control and Uber approaches end to end in the UI. *Only Best-fit and Union ran. Control and Uber outputs were reviewed from code only, for provenance naming.*
- **S4:** Remove project dialog final delete, mismatched real T>Map return matching, 'Replace same-named returned files' flow. *Not clicked, to protect test data; real mismatched returns were not constructed.*
- **S4:** WCAG contrast measurement. *The computed-style probe was unreliable for the caption backgrounds, so no contrast claim is made. Labels, alt text, keyboard order and 390 px reflow were checked and are Streamlit defaults with no issues.*
- **S4:** `uv run --no-sync streamlit` launch form. *Failed with 'Access is denied' when spawning streamlit. I used .venv/Scripts/python.exe -m streamlit instead. This is probably a sandbox artefact.*
- **S5:** packaging/desktop_launcher.py, PyInstaller build and smoke_test. *Forbidden (writes to %USERPROFILE%/GO-Forward); windows-portable.md was reviewed statically only*
- **S5:** Dashboard server, run_dashboard.py, and UI-level confirmation of Siliciclastics tab hiding. *Only S4 may start Streamlit; the tab-hiding finding is derived from the code*
- **S5:** DFMGenerator runs and the run_dfn_generator.py walkthrough. *Forbidden; DFM paths were reviewed statically*
- **S5:** pip-based install path (python -m venv + pip install -r requirements-dashboard.txt). *Not executed; bounds were compared on paper only. Also skipped running the dashboard from the pip venv.*
- **S5:** Literature verification of the 'Nur et al., Mavko et al.' attribution and the typical E and phi_c ranges. *Not done; flagged as uncited and ad hoc (speculation) in DOC-8 and DOC-20*
- **S5:** WORKFLOW.md multi-realization CLI walkthrough with returned T>Map data, plus docs/workflows rendering of the math in a browser. *Only synthetic data was available. Best-fit append against real returns and MathJax rendering were not exercised.*
- **S5:** GitHub Releases link and repo URL (floriansmit/go-forward). *Network lookup out of scope; unverified*
- **S5:** Side note on git use. *I ran one read-only `git tag` listing on the real repo before noticing it was outside the allowed log/show/blame set. It changed nothing, and I did not use its output.*
- **S6:** Actual PyInstaller build output (which licence files land in _internal, bundle size). *Building or running a frozen app is forbidden, so this was judged from the spec only.*
- **S6:** Running GO-Forward-worker.exe, desktop_launcher.py or smoke_test.py. *Forbidden, because they write to %USERPROFILE%/GO-Forward and need a frozen build.*
- **S6:** Running DFMGenerator_GRDECL.exe. *Forbidden for any DFMGenerator job. Only the sha256 and PE strings were read.*
- **S6:** Behaviour on Linux or macOS. *Reviewed statically only. There is no non-Windows environment here.*
- **S6:** Exact EU grant wording and obligations. *The grant agreement is not in the repo, so the emblem and disclaimer requirements are given with medium confidence.*
- **O1:** Actual DFMGenerator behaviour with the GO-Forward handoff (angle units, MAPAXES handling, response to -77777 values). *Running any DFM job is forbidden; checked only statically (config template, exe string and constant scans). The DFMGenerator source is on DTU GitLab and was not retrieved.*
- **O1:** Dashboard UI behaviour of the Tab 4 editor (whether a formula change applies its presets, session-state persistence). *Starting Streamlit is reserved for S4; the code paths were read only.*
- **O1:** Calibration against Gassum well or core geomechanical data. *No such data is in the repository.*
- **O1:** Present-day stress regime for the Danish Basin (regional SHmax azimuth) to quantify how far the default orientations are wrong. *Out of time budget; the recommendation points to the World Stress Map.*
- **O2:** Actual DFMGenerator behaviour with -77777 inputs, VerticalUpscalingFactor -1 and K-averaging. *Running any DFM job is forbidden. Reviewed only statically: config text and a string check of the exe.*
- **O2:** T>Map internal burial-history and TCF assignment per point. *External proprietary software. Inferred only from the reference return header and Burial depth == -Z.*
- **O2:** Dashboard UI behaviour (multiselect ordering, Tab visibility). *No Streamlit server allowed (S4 only). Behaviour derived from code.*
- **O2:** Full regenerate_synthetic_outputs.py --approach All on the MVP data. *Ran only --approach Uber on a copy under evidence/o2/srccopy (86 s, crash reproduced). Union/Control/Best-fit were not run at full scale, for time.*
- **O2:** Detailed verification of the geomechanics formulas and DIPAZIMUTH. *Area A agent scope. Touched only where it bears on methodology (unit detection, formula naming).*

**Final state checks (lead, end of review):**
- **Repo unchanged:** `git -C d:/git_d/go-forward status --porcelain` printed 0 lines, the same as before the review. HEAD was not moved: the working tree is still on `review/code-audit-quick-wins` @ `4d2ba65`.
- **No leftover processes:** no `streamlit`, `DFMGenerator_GRDECL`, `run_dfn_generator` or Playwright Chromium processes remain, and no listeners are on ports 8765 or 8501.
  - The remaining `python.exe` processes are the editor's `marimo-lsp` servers, started at 10:04, before the review began at 11:22.
  - `chrome.exe` is the user's own browser session.
