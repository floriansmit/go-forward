# `go-forward` Consolidated Code Review & Quick-Win Remediation Report

**Repository:** `d:\git_d\go-forward`  
**Base Commit:** `121cc41` (`main`)  
**Remediation Branch:** `review/code-audit-quick-wins` (5 commits, clean working tree, `data/` untouched)  
**Audit Architecture:** Two-phase mixed-model swarm with 6 independent read-only Phase 1 auditors (including a dual-model Claude vs. Gemini cross-check on scientific & numerical correctness), disjoint Phase 2 quick-win fixers in isolated `share` worktrees, and live Streamlit + CLI verification gates.

---

## 1. Executive Summary & Profile Readiness Matrix

### Key Outcomes
- **Phase 1 Audit Coverage:** Audited numerical/geomechanical scripts (`scripts/`, `regenerate_synthetic_outputs.py`), the 4,876-line Streamlit monolith (`dashboard/streamlit_app.py`), all 4 bundled demo projects live in Chromium/Playwright, Windows portable packaging & CI (`packaging/`, `.github/workflows/`, `THIRD_PARTY_NOTICES.md`), and testing/lint/documentation parity (`tests/`, `pyproject.toml`, `docs/`, `README.md`, `WORKFLOW.md`).
- **Critical Risks Remediated on `review/code-audit-quick-wins`:**
  1. **Silent multi-realization misattribution (`SCI-01`)**: Union builder now writes a realization-to-filename `.manifest.json` sidecar; union appender resolves IDs by manifest/filename and fails on mismatch.
  2. **Synthetic overwriting/shadowing real T>Map data (`SCI-02` / `SCI-G02`)**: All 4 appenders enforce provenance checks (`--allow-mixed`), Best-fit no longer lets `*_tmap_synthetic` shadow arbitrary-named real returns like `gassum_base_tmap.txt`, synthetic outputs receive `_synthetic` suffixes, and `generate_synthetic_tmap_data.py` refuses folders containing real returns without `--force-overwrite-real`.
  3. **Catastrophic `<= 1.0 vol%` stiffness cliff (`SCI-04`)**: Geomechanics unit detection (`--porosity-unit`, `--cement-unit`) now runs once per property array instead of per cell, preventing a 3,300×–5,700× Young's modulus collapse at `<= 1.0 vol%` (affecting 463 real `IGPORO50` cells in `gassum_base_tmap.txt`).
  4. **6× coordinate inflation (`SCI-05`) & broken Uber Petrel export (`SCI-12`)**: Normalized `MAPAXES` basis vectors by Euclidean length (`math.hypot`), fixed `write_petrel_standard_uber_grdecls.py` P50 fallback, vol%→fraction `PORO`, and `ROCK`→`ROCKNUM`.
  5. **Streamlit crashes & silent edit loss (`ARCH-01`, `ARCH-02`, `ARCH-03`)**: Eliminated `StreamlitValueAboveMaxError` on cross-profile project switches, consolidated Tab 4's coupled controls into one `@st.fragment` so table edits are saved, gated hidden-tab execution/polling, stamped all `@st.cache_data` loaders, and fixed centered true-cell K-layer rendering (`UX-01`), axis units/margins (`UX-05`), and stale `"Tab N"` labels (`UX-03`).
- **Verification Gate Delta (Before → After):**
  - **`pytest` (`scripts/`):** `37 passed` (failed without `--extra dev`), **27% coverage** → **`147 passed` (0 failed, works out of the box)**, **79% coverage**.
  - **`ruff check .`:** **98 errors** → **0 errors**.
  - **`mkdocs build --strict`:** **Exit 1 (aborted on broken links)** → **Exit 0 (0 warnings)**.
  - **Live Streamlit UX (all 4 demo profiles):** **5/5 targeted re-verification checks PASS**, 0 server exceptions, 0 browser console errors.

### Profile Readiness Matrix

> [!IMPORTANT]
> Ratings reflect **both** engineering stability (after quick-win fixes on `review/code-audit-quick-wins`) and **geothermal scientific readiness** (where constitutive physics and domain contracts remain open roadmap items).

| Workflow Profile | Demo Project | Pre-Audit Status | Post Quick-Win Engineering | Scientific / Domain Readiness | Remaining Blockers / Scope Notes |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **MVP** | `MVP_Gassum_mvp` | Amber | **Green** | **Amber** | Quick wins fixed Union manifest, synthetic/real protection, `-77777` interpolation, `DFNEFFECTIVESTRESS` crop loss, `<= 1 vol%` cliff, and UI crashes/Tab 4 edit loss. **Domain sign-off needed** on `DIPAZIMUTH` deg-vs-rad DFM contract (`SCI-G09`), 36.6% zero-thickness `ACTNUM` policy (`SCI-06`), and `log10(k)` perm interpolation (`SCI-13`). |
| **Siliciclastics** | `Siliciclastics_Gassum_siliciclastics` | Amber | **Green** | **Amber** | Multi-realization Union/Control/Uber safeguards, `--no-extrapolate` boundary precision (`SCI-G08`), and hidden-tab gating fixed. **Domain sign-off needed** on shale-vs-sandstone 5× stiffness inversion under default `m=2.0, s_f=0.0` (`SCI-G13`), negative real effective stress handling (`SCI-G14`), and planned Fault Seal placeholder guidance (`UX-10`). |
| **Carbonates** | `Reef_Demo_carbonates` | Red | **Green** | **Red** | Demo generator ZCORN discontinuity (`SCI-18`/`G11`, up to 11.99 m) and 6× `MAPAXES` scaling (`SCI-05`) fixed in code (bundled `data/` GRDECL not regenerated on this branch). **Scientifically blocked** until carbonate/chalk critical porosity (`phi_c = 0.60–0.70`) / calcite-dolomite mineral mixing (`SCI-07`) and planned GOLEM/PHREEQC handoff schema are implemented. |
| **Crystalline rocks** | `Crystalline_Pluton_Demo_crystalline` | Red | **Green** | **Red** | UI terminology (`Rock-type Colors`), compact geomechanics editor, 6× `MAPAXES`, and demo ZCORN discontinuity (up to 16.70 m) fixed in code. **Scientifically blocked** because `crystalline_compact_framework` aliases sedimentary `phi_c = 0.40`, Athy's shale fallback assigns ~22% porosity at 2 km in granite (`SCI-08`), `--porosity-property` is still required, and cohesion/tensile/UCS outputs are unimplemented (`SCI-21`). |

### Cross-Model Scientific Audit Comparison (Claude Opus 5.5 High vs. Gemini 4 Neon XHigh)

Per request, `geo-science` (**Claude Opus 5.5 High**) and `geo-science-gemini` (**Gemini 4 Neon XHigh**) audited the identical numerical/geomechanical scope independently.

| Comparison Dimension | Findings | Value Added |
| :--- | :--- | :--- |
| **High-Confidence Convergence (17 core issues)** | `SCI-01/G01` (Union index swap), `SCI-02/G02` (synthetic/real overwrite), `SCI-03/G06` (sentinel interpolation), `SCI-04/G04` (`<=1 vol%` cliff), `SCI-05/G03` (`MAPAXES` `/1000`), `SCI-06/G07` (36.6% zero-thickness & `ACTNUM`), `SCI-07/08/G13` (carbonate/crystalline aliases & shale fallback), `SCI-12/G05` (Petrel Uber crash + vol% `PORO` + `ROCK`), `SCI-13/G17` (linear perm), `SCI-15/G10` (XY string lookup & vertical pillars), `SCI-16/G12` (`COORDSYS 1 5` & parser), `SCI-17/G18` (`spacing <= 0` loop), `SCI-18/G11` (demo ZCORN `ii/2`), `SCI-19/G20` (keyword collisions), `SCI-20/G19` (`zip()` / `--discrete-novalue`), `SCI-21/22/G21` (dead cohesion/tensile & synthetic comment), `SCI-23/G22` (synthetic artifacts). | Independent convergence gave 100% confidence on every Critical/High numerical defect before writing a single fix. |
| **Direct Corrections by Gemini** | 1. **Best-fit provenance (`SCI-G02`):** Claude judged Best-fit safe; Gemini proved `find_pointset_for_grdecl()` ignores arbitrary-named real returns (`gassum_base_tmap.txt`) when `*_tmap_synthetic` coexists, silently selecting synthetic over real. **Fixed in `8a8a0d1`.**<br>2. **Demo ZCORN magnitude (`SCI-G11`):** Claude reported 1.94 m mismatch; Gemini scanned full dome flanks and found peak artificial pillar steps of **11.99 m** (carbonate) and **16.70 m** (crystalline). **Fixed in `8a8a0d1`.** | Prevented leaving a critical Best-fit synthetic-over-real gap unpatched. |
| **Unique Catches by Gemini (`geo-science-gemini`)** | `SCI-G08` (`--no-extrapolate` + `.2f` Z-rounding drops **49.7% top / 49.8% bottom** boundary cells — 6,111 cells on Gassum — **fixed**); `SCI-G09` (`DIPAZIMUTH` deg-vs-rad contradiction + `-77777` mangling in `crop_grdecl.py:196` — **sentinel guard fixed, contract flagged**); `SCI-G03/G12` (`GRIDUNIT METRES MAP` double-transform, `tokenize_grdecl()` post-`/` tokens, `crop_grdecl.py` uppercasing — **fixed**); `SCI-G16` (spatial hash `0.10 m` bucket ignoring `--tolerance` — **fixed**); `SCI-G13/G14` (empirical proof on `gassum_base_tmap.txt`: 463 `IGPORO50 <= 1%` cells, 15 negative stress cells to `-110.12 MPa`, 5× shale-vs-sandstone stiffness inversion). | Uncovered silent 50% boundary loss, spatial hash truncation, and real-data empirical failure counts. |
| **Unique Catches by Claude (`geo-science`)** | `SCI-10` (`assign_geomechanical_properties.py` writes `DFNEFFECTIVESTRESS` while `crop_grdecl.py --dfn-minimal` allow-lists `DFNEFFECTIVESTRESS_MPA`, silently dropping effective stress — **fixed**); `SCI-14` (`scenario_token()` turns `MinSubs` into `MinSubss` and `startswith` collides `model_1`/`model_10` — **fixed**); `SCI-16` (bare `N*` Eclipse defaults expanding to empty strings — **fixed**); `SCI-07` (high-porosity chalk collapse to `0.01 GPa` at `phi = 0.40`). | Prevented silent loss of effective stress in every `--dfn-minimal` DFM export. |

### Cross-Track Conflict Resolution
- **`scipy` in `pyproject.toml` and `packaging/go_forward.spec` (`SEC-03` vs. `QA-07`):** `sec-packaging` noticed `"scipy"` in `go_forward.spec:collect_all` and suggested declaring it in runtime dependencies; `qa-docs-auditor` verified **0 imports of `scipy`** anywhere in the repository. Resolved in favor of `QA-07`: removed unused `"scipy"` from `packaging/go_forward.spec` (`e9fb5de`) to avoid shipping dead ~50 MB binaries and unnecessary third-party license exposure.

---

## 2. Prioritized Findings Table & Detailed Findings

### Deduplicated Master Findings Table

| ID | Severity | Category | Location | Status | Track(s) |
| :--- | :---: | :--- | :--- | :---: | :--- |
| **SCI-01** | `Critical` | Multi-Realization Indexing (Union) | [build_union](../../scripts/build_multi_realizations_grdecls_to_union_pointsets.py#L60-L105), [append_union](../../scripts/append_multi_realizations_union_tmap_to_grdecls.py#L105-L127) | **FIXED** (`8a8a0d1`) | `geo-science`, `geo-science-gemini` |
| **SCI-02** | `Critical` | Synthetic vs. Real T>Map Safeguards | [append_best_fit](../../scripts/append_best_fit_tmap_to_grdecls.py#L432-L460), [generate_synthetic](../../scripts/generate_synthetic_tmap_data.py#L350-L364), Union/Control/Uber appenders | **FIXED** (`8a8a0d1`) | `geo-science`, `geo-science-gemini` |
| **SCI-04** | `Critical` | Geomechanical Per-Cell Unit Cliff (`<=1 vol%`) | [assign_geomechanical_properties.py](../../scripts/assign_geomechanical_properties.py#L27-L127) | **FIXED** (`8a8a0d1`) | `geo-science`, `geo-science-gemini` |
| **SCI-05** | `Critical` | `MAPAXES` `/1000` 6× Scaling & `GRIDUNIT MAP` | [append_best_fit_tmap_to_grdecls.py](../../scripts/append_best_fit_tmap_to_grdecls.py#L96-L156) | **FIXED** (`8a8a0d1`) | `geo-science`, `geo-science-gemini` |
| **SCI-12** | `Critical` | Uber Petrel Export Crash, `PORO` %, `ROCK` Keyword | [write_petrel_standard_uber_grdecls.py](../../scripts/write_petrel_standard_uber_grdecls.py#L20-L145) | **FIXED** (`8a8a0d1`) + `kv/kh` ROADMAP | `geo-science`, `geo-science-gemini` |
| **ARCH-01** | `Critical` | Session State Leakage & Slider Crash | [streamlit_app.py](../../dashboard/streamlit_app.py) (`grid_layer_selector`, `dfn_crop_controls`, sidebar switch) | **FIXED** (`e92a77c`) | `arch-reviewer`, `ui-ux-tester` (`UX-08`) |
| **ARCH-02** | `Critical` | Tab 4 `@st.fragment` Edit Desync | [streamlit_app.py](../../dashboard/streamlit_app.py) (Tab 4 geomechanics panel) | **FIXED** (`e92a77c`) | `arch-reviewer` |
| **QA-01** | `Critical` | Duplicate Dictionary Keys (`F601`) | [append_best_fit_tmap_to_grdecls.py](../../scripts/append_best_fit_tmap_to_grdecls.py#L24-L49) | **FIXED** (`8a8a0d1`) | `qa-docs-auditor`, `geo-science-gemini` |
| **SCI-03** | `High` | Sentinel (`-77777`/`-999`/`NaN`) & `z1==z0` Interpolation | [append_best_fit](../../scripts/append_best_fit_tmap_to_grdecls.py), Control & Uber appenders | **FIXED** (`8a8a0d1`) + cross-facies ROADMAP | `geo-science`, `geo-science-gemini`, `arch-reviewer` (`ARCH-07`) |
| **SCI-G08** | `High` | `--no-extrapolate` Drops ~50% Boundary Cells | [append_control](../../scripts/append_multi_realizations_control_tmap_to_grdecls.py), [append_uber](../../scripts/append_multi_realizations_uber_tmap_to_grdecls.py) | **FIXED** (`8a8a0d1`) | `geo-science-gemini` |
| **SCI-G09** | `High` | `DIPAZIMUTH` Deg-vs-Rad Contradiction & `-77777` Mangling | [crop_grdecl.py](../../scripts/crop_grdecl.py), [WORKFLOW.md](../../WORKFLOW.md), [streamlit_app.py](../../dashboard/streamlit_app.py) | **PARTIAL** (`-77777` guard & docs fixed; contract **ROADMAP**) | `geo-science-gemini` |
| **SCI-06** | `High` | 36.6% Zero-Thickness Cells & Ignored `ACTNUM` | [append_best_fit](../../scripts/append_best_fit_tmap_to_grdecls.py), [crop_grdecl.py](../../scripts/crop_grdecl.py), [assign_geomechanical_properties.py](../../scripts/assign_geomechanical_properties.py) | **ROADMAP** (domain policy) | `geo-science`, `geo-science-gemini` |
| **SCI-07/08/G13** | `High` | Carbonate/Crystalline Aliases, Athy Fallback & Shale Stiffness Inversion | [assign_geomechanical_properties.py](../../scripts/assign_geomechanical_properties.py), [docs/workflows/](../../docs/workflows/carbonates.md) | **PARTIAL** (formula validation & docs aligned; physics **ROADMAP**) | `geo-science`, `geo-science-gemini` |
| **SCI-10** | `High` | `DFNEFFECTIVESTRESS` Silently Dropped by `--dfn-minimal` | [crop_grdecl.py](../../scripts/crop_grdecl.py) | **FIXED** (`8a8a0d1`) | `geo-science` |
| **SCI-15/G10** | `High` | Fragile `f"{x:.2f}"` XY Lookup & Vertical-Pillar Assumption | [append_best_fit](../../scripts/append_best_fit_tmap_to_grdecls.py), Control & Uber appenders | **ROADMAP** (CellIndex/pillar interp) | `geo-science`, `geo-science-gemini` |
| **SCI-18/G11** | `High` | Demo ZCORN `ii/2` Artificial Pillar Steps (up to 16.7 m) | [create_demo_grdecl_projects.py](../../scripts/create_demo_grdecl_projects.py#L54-L60) | **FIXED in generator** (`8a8a0d1`; `data/` regen **ROADMAP**) | `geo-science`, `geo-science-gemini` |
| **SCI-16/G12** | `High` | `COORDSYS 1 5`, Bare `N*`, Casing & Tokenizer Post-`/` | [crop_grdecl.py](../../scripts/crop_grdecl.py), [append_best_fit](../../scripts/append_best_fit_tmap_to_grdecls.py) | **FIXED** (`8a8a0d1`) | `geo-science`, `geo-science-gemini` |
| **ARCH-03** | `High` | CSS-Hidden Tabs Execute Full Pipelines & `st.stop()` | [streamlit_app.py](../../dashboard/streamlit_app.py) | **FIXED** (`e92a77c`) | `arch-reviewer` |
| **ARCH-04** | `High` | Unstamped `@st.cache_data` & Unbounded Session Arrays | [streamlit_app.py](../../dashboard/streamlit_app.py) | **FIXED** (`e92a77c`) | `arch-reviewer` |
| **ARCH-05** | `High` | Uncached N+1 GRDECL Scans, Triple Reads & 10k FAB Traces | [streamlit_app.py](../../dashboard/streamlit_app.py), [append_best_fit](../../scripts/append_best_fit_tmap_to_grdecls.py) | **FIXED** (`8a8a0d1`, `e92a77c`) | `arch-reviewer` |
| **ARCH-06** | `High` | Top-Level `importlib.reload()` & Global Coupling | [streamlit_app.py](../../dashboard/streamlit_app.py) | **PARTIAL** (reload removed `e92a77c`; modularization **ROADMAP**) | `arch-reviewer` |
| **ARCH-07** | `High` | Cross-Script Duplication (13 Repeat Expanders, 8 Builders/Appenders) | [scripts/grdecl_utils.py](../../scripts/grdecl_utils.py), `scripts/` | **PARTIAL** (guards fixed `8a8a0d1`; extraction **ROADMAP**) | `arch-reviewer` |
| **UX-01** | `High` | True GRDECL K-Layer Orthographic Camera Clipped Off-Center | [streamlit_app.py](../../dashboard/streamlit_app.py) (`plot_grdecl_k_mesh`) | **FIXED & LIVE VERIFIED** (`e92a77c`) | `ui-ux-tester` |
| **UX-02** | `High` | Continuous Property Maps/Sections Missing Colorbars | [streamlit_app.py](../../dashboard/streamlit_app.py) | **FIXED & LIVE VERIFIED** (`e92a77c`) | `ui-ux-tester` |
| **UX-03** | `High` | Stale Hardcoded `"Tab 3/4/5/6"` Guidance Strings | [streamlit_app.py](../../dashboard/streamlit_app.py) | **FIXED & LIVE VERIFIED** (`e92a77c`) | `ui-ux-tester` |
| **QA-02** | `High` | `mkdocs build --strict` Fails on `../../THIRD_PARTY_NOTICES.md` | [docs/legal/third_party.md](../../docs/legal/third_party.md) | **FIXED** (`4d2ba65`) | `qa-docs-auditor` |
| **QA-03** | `High` | `uv run pytest`/`ruff` Fail Without `--extra dev` | [pyproject.toml](../../pyproject.toml), [uv.lock](../../uv.lock) | **FIXED** (`e9fb5de`) | `qa-docs-auditor` |
| **QA-04** | `High` | No PR/Push CI Workflow Running Lint, Tests, or MkDocs | [.github/workflows/ci.yml](../../.github/workflows/ci.yml) | **FIXED** (`e9fb5de`) | `qa-docs-auditor` |
| **SCI-13/G17** | `Medium` | Linear vs. `log10(k)` Permeability Interpolation | Vertical interpolators in `scripts/` | **ROADMAP** (domain sign-off) | `geo-science`, `geo-science-gemini` |
| **SCI-14/G15** | `Medium` | Duplicate/Invalid `CellIndex`, `MinSubss`, `startswith` Collision | [append_best_fit_tmap_to_grdecls.py](../../scripts/append_best_fit_tmap_to_grdecls.py), [append_union](../../scripts/append_multi_realizations_union_tmap_to_grdecls.py) | **FIXED** (`8a8a0d1`) | `geo-science`, `geo-science-gemini` |
| **SCI-G14** | `Medium` | Negative Real Stress (`-110.12 MPa`) & Asymmetric Fallback | [assign_geomechanical_properties.py](../../scripts/assign_geomechanical_properties.py) | **ROADMAP** (domain sign-off) | `geo-science-gemini` |
| **SCI-G16** | `Medium` | Spatial Hash `0.10 m` Bucket Ignores `--tolerance` | [prepare_geocosm_cellindex_handoff.py](../../scripts/prepare_geocosm_cellindex_handoff.py), [append_best_fit](../../scripts/append_best_fit_tmap_to_grdecls.py) | **FIXED** (`8a8a0d1`) | `geo-science-gemini` |
| **SCI-17/G18** | `Medium` | Infinite Loop on `spacing <= 0` & Multi-Bench Intervals | [build_control](../../scripts/build_multi_realizations_grdecls_to_control_pointsets.py), [build_uber](../../scripts/build_multi_realizations_grdecls_to_uber_pointsets.py) | **FIXED** (`spacing <= 0`, `8a8a0d1`) + multi-bench ROADMAP | `geo-science`, `geo-science-gemini` |
| **ARCH-08** | `Medium` | Missing `--property` Propagation & Subprocess Encoding | [streamlit_app.py](../../dashboard/streamlit_app.py) | **FIXED** (`e92a77c`) | `arch-reviewer` |
| **ARCH-09** | `Medium` | DFN Config Loader Writes Floats to 10 Integer Controls | [streamlit_app.py](../../dashboard/streamlit_app.py) (`load_dfn_configuration_into_controls`) | **FIXED** (`e92a77c`) | `arch-reviewer` |
| **SEC-01** | `Medium` | Unpinned GitHub Action Tags & Unpinned PyInstaller | [.github/workflows/windows-portable.yml](../../.github/workflows/windows-portable.yml) | **ROADMAP** (commit SHA pinning & attestation) | `sec-packaging` |
| **SEC-02** | `Medium` | Non-Standard `SHA256.txt`, Missing EXE Hash/Timeout Checks | [.github/workflows/windows-portable.yml](../../.github/workflows/windows-portable.yml) | **FIXED** (`e9fb5de`) | `sec-packaging` |
| **SEC-03** | `Medium` | Portable Bundle Third-Party License Notices & SBOM | [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md), [go_forward.spec](../../packaging/go_forward.spec) | **PARTIAL** (`scipy` removed `e9fb5de`; license report/SBOM **ROADMAP**) | `sec-packaging` |
| **SEC-04** | `Medium` | Unvalidated DFM Executable, `assert`, Stuck `"running"` Status | [run_dfn_generator.py](../../scripts/run_dfn_generator.py), [streamlit_app.py](../../dashboard/streamlit_app.py) | **FIXED** (`8a8a0d1`, `e92a77c`) | `sec-packaging` |
| **SEC-05** | `Medium` | Non-Atomic `run_status.json` & Unverified `taskkill` PID Reuse | [run_dfn_generator.py](../../scripts/run_dfn_generator.py), [streamlit_app.py](../../dashboard/streamlit_app.py) | **PARTIAL** (atomic writes fixed; PID start-time **ROADMAP**) | `sec-packaging` |
| **UX-04** | `Medium` | Per-Cell Polygon Trace Loop in `plot_map_with_cells` | [streamlit_app.py](../../dashboard/streamlit_app.py) | **ROADMAP** (dead path noted in `ARCH-11`) | `ui-ux-tester`, `arch-reviewer` |
| **UX-05** | `Medium` | Cross-Section X-Axis Clipping & Missing Axis Units | [streamlit_app.py](../../dashboard/streamlit_app.py) | **FIXED & LIVE VERIFIED** (`e92a77c`) | `ui-ux-tester` |
| **UX-06** | `Medium` | Tab 1 Primary Conversion CTA Below the Fold | [streamlit_app.py](../../dashboard/streamlit_app.py) | **ROADMAP** (layout pass during modularization) | `ui-ux-tester` |
| **UX-07** | `Medium` | Geomechanics Data Editor Numerical Columns Off-Screen | [streamlit_app.py](../../dashboard/streamlit_app.py) | **FIXED & LIVE VERIFIED** (`e92a77c`) | `ui-ux-tester` |
| **QA-05** | `Medium` | 7 Scripts at 0% Coverage (27% Total `scripts/` Coverage) | [tests/](../../tests/) | **IMPROVED** (27% → **79%**, `7e4f8e1`) | `qa-docs-auditor` |
| **QA-06** | `Medium` | `requirements-dashboard.txt` Version Drift vs. `pyproject.toml` | [requirements-dashboard.txt](../../requirements-dashboard.txt) | **FIXED** (`e9fb5de`) | `qa-docs-auditor` |
| **QA-07** | `Medium` | Unused `scipy` in `go_forward.spec` & `playwright` in `pyproject.toml` | [go_forward.spec](../../packaging/go_forward.spec), [pyproject.toml](../../pyproject.toml) | **PARTIAL** (`scipy` removed from spec `e9fb5de`; `playwright` retained for live browser tests) | `qa-docs-auditor`, `sec-packaging` |
| **QA-08** | `Medium` | Local `file:///c:/git/go-forward/...` Links in Testing Docs | [docs/developer/testing.md](../../docs/developer/testing.md) | **FIXED** (`4d2ba65`) | `qa-docs-auditor` |
| **QA-09** | `Medium` | Profile Count (3 vs. 4) & Invalid `"Siliciclastics (MVP)"` Key | [docs/getting_started/profiles.md](../../docs/getting_started/profiles.md), [docs/workflows/siliciclastics.md](../../docs/workflows/siliciclastics.md) | **FIXED** (`4d2ba65`) | `qa-docs-auditor` |
| **SEC-06/07/08/09/10/11** | `Low–Info` | `is_relative_to` Containment, System32 `taskkill`, `127.0.0.1` + XSRF/CORS in `run_dashboard.py`, `upx=False`, UTF-8/Throttled DFM Runner, 5 MB Upload Cap | [desktop_launcher.py](../../packaging/desktop_launcher.py), [run_dashboard.py](../../run_dashboard.py), [go_forward.spec](../../packaging/go_forward.spec), [run_dfn_generator.py](../../scripts/run_dfn_generator.py), [streamlit_app.py](../../dashboard/streamlit_app.py) | **FIXED** (`8a8a0d1`, `e9fb5de`, `e92a77c`) | `sec-packaging`, `arch-reviewer` (`ARCH-10`) |
| **SCI-19/20/22/G22** | `Low–Info` | Length Assertions Before `zip()`, Numeric `--discrete-novalue`, Provenance Header Comment, Synthetic `stdev` Clamp & Identity Filtering | [build_best_fit](../../scripts/build_best_fit_grdecl_to_pointset.py), [append_best_fit](../../scripts/append_best_fit_tmap_to_grdecls.py), [generate_synthetic](../../scripts/generate_synthetic_tmap_data.py) | **FIXED** (`8a8a0d1`) | `geo-science`, `geo-science-gemini` |
| **UX-09/10, QA-11/12, ARCH-11, SCI-21** | `Low–Info` | Crystalline `"Rock-type Colors"`, Crystalline Tab 2 Doc Fix, 98 Ruff Errors, Dead Code Pruning (~350L), Placeholder Guidance, Unused Cohesion/Tensile | [streamlit_app.py](../../dashboard/streamlit_app.py), [docs/workflows/crystalline.md](../../docs/workflows/crystalline.md), repo-wide | **UX-09, QA-11, 98 Ruff FIXED** (`e92a77c`, `4d2ba65`, `8a8a0d1`); `ARCH-11`, `UX-10`, `SCI-21` **ROADMAP** | All tracks |

### Selected Visual Evidence (Live Streamlit Before vs. After Quick Wins)

| Finding | Before | After |
| :--- | :---: | :---: |
| **UX-01** (`plot_grdecl_k_mesh` orthographic camera) | ![Before UX-01](screenshots/MVP_tab0_true_grdecl_cells.png) | ![After UX-01](screenshots/reverify_01_mvp_true_grdecl_cells_AFTER.png) |
| **UX-05** (Cross-section X-axis clipping & Z units) | ![Before UX-05](screenshots/MVP_tab0_cross_section.png) | ![After UX-05](screenshots/reverify_02_mvp_cross_section_AFTER.png) |
| **UX-07 / UX-09** (Crystalline geomech editor & Rock-type Colors) | ![Before UX-07/UX-09](screenshots/Crystalline_tab1_geomech_bottom.png) | ![After UX-07/UX-09](screenshots/reverify_04_crystalline_geomech_AFTER.png) |

---

## 3. Quick-Win Fixes Applied on `review/code-audit-quick-wins`

### Commit Log (Base: `121cc41`, Unsigned per User Confirmation)

| Commit | Scope | Files | Summary |
| :--- | :--- | :---: | :--- |
| `8a8a0d1` | `fix(scripts)` | 19 | Union realization manifest & mismatch errors; provenance checks (`--allow-mixed`), Best-fit real-vs-synthetic preference, `_synthetic` suffixes, and synthetic generator real-data refusal (`--force-overwrite-real`); interpolator sentinel (`-77777`/`-999`/`NaN`/`inf`), `z1==z0`, `--no-extrapolate` `0.01 m` boundary tolerance, and `spacing <= 0` guards; array-level `--porosity-unit`/`--cement-unit` detection + `math.isfinite` + `KNOWN_FORMULAS` validation; `MAPAXES` `math.hypot` normalization & `GRIDUNIT MAP`; `DFNEFFECTIVESTRESS` in `--dfn-minimal`, `-77777` dip-azimuth guard, `COORDSYS 1 {nz_crop}`, bare `N*` expansion; `create_demo_grdecl_projects.py` ZCORN continuity fix; Petrel Uber P50 fallback + fraction `PORO` + `ROCKNUM`; hardened `run_dfn_generator.py` (validation, `--timeout`, atomic throttled status, UTF-8). |
| `e9fb5de` | `chore(packaging,ci)` | 8 | Hardened `packaging/desktop_launcher.py` (System32 `taskkill.exe`, safe `stop_process_tree`, explicit XSRF/CORS) and `run_dashboard.py` (`127.0.0.1`, XSRF/CORS, `--browser.gatherUsageStats false`, CLI arg forwarding); `upx=False` and dropped unused `scipy` from `packaging/go_forward.spec`; hardened `.github/workflows/windows-portable.yml` (`timeout-minutes`, ASCII `sha256sum`, EXE SHA-256 & notice verification); added `.github/workflows/ci.yml`; added `pytest`/`pytest-cov`/`ruff` to `[dependency-groups] dev` in `pyproject.toml`, updated `uv.lock`, and synced `requirements-dashboard.txt`. |
| `7e4f8e1` | `test` | 12 | Added 4 targeted test suites (`test_qw_best_fit.py`, `test_qw_multireal.py`, `test_qw_geo.py`, `test_qw_launch.py`, +110 tests) and cleaned unused imports across existing tests. |
| `e92a77c` | `fix(dashboard)` | 1 | Project-switch state reset & slider clamping (`ARCH-01`, `UX-08`); consolidated Tab 4 into a single cohesive `@st.fragment` (`ARCH-02`); gated hidden-tab execution & replaced `st.stop()` (`ARCH-03`); file-stamped bounded `@st.cache_data` + single-pass GRDECL scanning + single-trace `fab_fracture_viewer` + `.json` exclusion (`ARCH-04`, `ARCH-05`); removed unconditional `importlib.reload()` (`ARCH-06`); UTF-8 subprocess handling, `--property` propagation, integer DFN control parsing, `validate_dfn_executable`, `is_relative_to` + non-symlink deletion guards, atomic status writes, 5 MB palette upload cap (`ARCH-08/09`, `SEC-04/05/06/09`); centered `plot_grdecl_k_mesh`, continuous colorbars, named workflow stages, axis units/`b=50`, compact Tab 4 editor, `"Rock-type Colors"` (`UX-01/02/03/05/07/09`); 52 → 0 ruff errors. |
| `4d2ba65` | `docs` | 9 | Fixed `docs/legal/third_party.md` links for `mkdocs build --strict`, replaced `file:///c:/git/...` links in `docs/developer/testing.md`, updated `docs/getting_started/profiles.md` & `docs/index.md` for all 4 profiles (`"MVP"`), aligned `docs/workflows/{siliciclastics,carbonates,crystalline}.md`, `WORKFLOW.md`, and `dashboard/README.md`. |

### Before vs. After Verification Gate Results

| Check | Before (`main` @ `121cc41`) | After (`review/code-audit-quick-wins` @ `4d2ba65`) |
| :--- | :--- | :--- |
| `uv run python -m pytest --cov=scripts` | **Exit 1** (`No module named pytest` without `--extra dev`); with `--extra dev`: `37 passed`, **27% coverage** (7 scripts at 0%) | **Exit 0** out of the box: **`147 passed`**, 0 failed, **79% coverage** (9.38s) |
| `uv run ruff check .` | **Exit 1**: **98 errors** (incl. 2 `F601` duplicate dict keys) | **Exit 0**: **0 errors** (`All checks passed!`) |
| `uv run --extra docs python -m mkdocs build --strict` | **Exit 1**: aborted on `docs/legal/third_party.md` broken link | **Exit 0**: **0 warnings** (built in 1.50s) |
| Live Streamlit UI (4 bundled demos) | Clipped true-cell camera, missing axis units/colorbars, stale `"Tab N"` labels, slider crash on cross-project switch | **5/5 live Playwright checks PASS**, 0 server exceptions, 0 console errors |
| `git status` & `data/` integrity | Clean | **Clean** (`nothing to commit, working tree clean`; 0 diff under `data/`) |

#### Per-File `scripts/` Coverage Delta

| Script | Before | After | Delta |
| :--- | :---: | :---: | :---: |
| `append_best_fit_tmap_to_grdecls.py` | 43% | **90%** | +47% |
| `append_multi_realizations_control_tmap_to_grdecls.py` | 0% | **82%** | +82% |
| `append_multi_realizations_uber_tmap_to_grdecls.py` | 56% | **85%** | +29% |
| `append_multi_realizations_union_tmap_to_grdecls.py` | 0% | **84%** | +84% |
| `assign_geomechanical_properties.py` | 29% | **91%** | +62% |
| `build_best_fit_grdecl_to_pointset.py` | 55% | **58%** | +3% |
| `build_multi_realizations_grdecls_to_control_pointsets.py` | 30% | **32%** | +2% |
| `build_multi_realizations_grdecls_to_uber_pointsets.py` | 31% | **91%** | +60% |
| `build_multi_realizations_grdecls_to_union_pointsets.py` | 0% | **93%** | +93% |
| `create_demo_grdecl_projects.py` | 89% | **89%** | 0% |
| `crop_grdecl.py` | 40% | **85%** | +45% |
| `facies_config.py` | 44% | **81%** | +37% |
| `generate_synthetic_tmap_data.py` | 0% | **92%** | +92% |
| `grdecl_utils.py` | 100% | **100%** | 0% |
| `initialize_facies_config.py` | 24% | **24%** | 0% |
| `prepare_geocosm_cellindex_handoff.py` | 0% | **32%** | +32% |
| `run_dfn_generator.py` | 0% | **95%** | +95% |
| `write_petrel_standard_uber_grdecls.py` | 0% | **88%** | +88% |
| **TOTAL (`scripts/`)** | **27%** | **79%** | **+52%** |

---

## 4. Prioritized Roadmap & Decision Items

### A. Scientific Formula, Physical Constant & Domain Sign-Off Decisions

> [!WARNING]
> Per review policy, none of the scientific formulas, physical constants, default geomechanical parameters, or `DIPAZIMUTH` DFM unit conversions were altered on `review/code-audit-quick-wins`. Each item below requires geothermal domain sign-off before implementation.

1. **`DIPAZIMUTH` Degrees-vs-Radians DFM Contract (`SCI-G09`, Priority: P0):**
   - **Conflict:** `assign_geomechanical_properties.py` outputs `DIPAZIMUTH` in degrees `[0, 360)`, `streamlit_app.py` caption notes Michael's example values (`65–115`) are degrees, yet `streamlit_app.py` passes `--dipazimuth-degrees-to-radians` to `crop_grdecl.py` before invoking `DFMGenerator_GRDECL.exe`.
   - **Decision Needed:** Verify directly against `DFMGenerator_GRDECL.exe` source/runtime whether `EhminAziProperty` reads degrees or radians, then enforce one consistent convention across CLI, dashboard, and docs. Also upgrade `horizon_smoothed_dip_azimuth()` from index-grid weights to physical metric Gaussian weights and optional per-horizon dip.
2. **Carbonate & Crystalline Constitutive Models (`SCI-07`, `SCI-08`, `SCI-G13`, Priority: P0 for Carbonates/Crystalline):**
   - **Carbonates:** `carbonate_chalk_critical_porosity` currently aliases sandstone `phi_c = 0.40` (causing chalk at `phi = 0.40` to collapse to `0.01 GPa`). **Options:** (a) expose per-formula `phi_c` (`0.60–0.70` for chalk, `0.36–0.40` for sandstone) and/or (b) implement Voigt-Reuss-Hill / Hashin-Shtrikman calcite (`70–80 GPa`) / dolomite (`90–110 GPa`) mineral mixing.
   - **Crystalline:** `crystalline_compact_framework` aliases sedimentary `phi_c = 0.40` and `--shale-fallback` applies Athy's shale curve (`phi = 22%` at 2 km in granite!). **Options:** make `--porosity-property` optional for direct `RockType` mechanical lookup, add low-porosity damage-based modulus scaling (`E(D)` or micro-crack porosity), and replace Athy fallback with rock-family-specific fallbacks (e.g., constant `phi_0` for crystalline, Schmoker-type for carbonates).
   - **Siliciclastic Shale Calibration:** Under defaults (`m = 2.0`, `s_f = 0.0`, `E_ref_shale = 20 GPa`, `E_ref_sand = 35 GPa`), at `phi = 0.30` shale is 5× stiffer (`11.0 GPa`) than sandstone (`2.19 GPa`), and stress dependence is disabled (`s_f = 0.0`). Expose `phi_c`, `m`, `a_c`, `s_f` in config/UI and confirm calibrated defaults.
3. **Zero-Thickness Cells & `ACTNUM` Policy (`SCI-06` / `SCI-G07`, Priority: P1):**
   - `gassum_base.grdecl` has 27,166 zero-thickness cells (36.6%) and no `ACTNUM`, yet builders export them and geomech/crop synthesize `ACTNUM = 1`.
   - **Decision Needed:** Confirm a minimum cell thickness cutoff (e.g., `dz <= 0.01 m`) for setting `ACTNUM = 0` when source GRDECL omits `ACTNUM`, and confirm honoring `ACTNUM` across all builders/geomechanics/dip-azimuth scripts.
4. **Permeability Interpolation & Extrapolation (`SCI-13` / `SCI-G17`, Priority: P1):**
   - Vertical interpolation currently interpolates permeability linearly (1 mD ↔ 1000 mD midpoint = `500.5 mD` vs. geometric `31.6 mD`). **Decision Needed:** Approve `log10(k)` interpolation for permeability columns (including handling of `k <= 0` and stdev columns) and confirm whether Best-fit vertical interpolation should default to clamped extrapolation or strict in-range interpolation (`WORKFLOW.md:79`).
5. **Negative Effective Stress, Fracture Energy Scale, Petrel `kv/kh` & Unused Parameters (`SCI-G14`, `SCI-G19`, `SCI-12`, `SCI-21`, Priority: P2):**
   - Decide clamp/warning policy for real negative effective stresses (`-110.12 MPa` in 15 cells of `gassum_base_tmap.txt`) and uniform stress fallback when `--stress-property` is absent.
   - Verify `FractureEnergy_J_m2` ($G_c = 2\gamma$, defaults `30–100 J/m²`) vs. `DFMGenerator`'s `DefaultCrackSurfaceEnergy 1000 J/m²`.
   - Decide whether to compute/export UCS, bulk/shear modulus ($K, G$), cohesion, and tensile strength (currently required in config but unused), and facies-dependent `kv/kh` ratios for Petrel `PERMZ`.
   - Regenerate bundled `data/Reef_Demo_carbonates` and `data/Crystalline_Pluton_Demo_crystalline` GRDECLs using the fixed `create_demo_grdecl_projects.py` (`SCI-18`/`G11`) in a dedicated data-refresh PR.

---

### B. Staged Modularization Blueprint for `dashboard/streamlit_app.py` (`ARCH-06`, `ARCH-07`, `ARCH-11`)

#### Target Directory Layout
```text
dashboard/
  streamlit_app.py          # Thin entrypoint shim (~20L) calling dashboard.app.main()
                            # (preserves run_dashboard.py, desktop_launcher.py, go_forward.spec)
  app.py                    # Page config, ProjectContext construction, sidebar + profile tab router
  config.py                 # Paths (ROOT, DATA_ROOT, SCRIPTS), WORKFLOW_PROFILES, approach specs
  state.py                  # ProjectContext dataclass, project-scoped key helper, reset/clamp helpers
  data/
    repository.py           # File-stamped bounded @st.cache_data loaders (GRDECL, pointsets, FAB, DFN)
    projects.py             # Project CRUD, workflow profile resolution, facies_config.json R/W
    pointset_matching.py    # Header provenance parsing, return-file matching, I/J/K enrichment
    previews.py             # Thin cached adapters delegating to shared scripts/ sampling logic
  services/
    runner.py               # Subprocess runner (UTF-8, PROGRESS parser, frozen worker dispatch)
    dfn_service.py          # DFN config parse/serialize, detached launch, status polling, stop/delete
    file_import.py          # Native Windows Tk pickers + safe copy helpers
  plotting/
    scales.py               # Discrete/continuous detection, colorbars, log-perm/porosity limits
    plotly_views.py         # plot_map, plot_section, plot_3d_points, plot_grdecl_k_mesh, fab_viewer
  components/
    selectors.py            # approach_selector, file_selector, grid_layer_selector, property selectors
    facies_ui.py            # facies_config_editor, facies_color_settings
    viewer_panel.py         # visualization_panel (@st.fragment)
  tabs/
    sidebar.py              # Project selector/creator/remover + display settings
    inspect_profile.py      # Carbonate & Crystalline GRDECL inspection + GOLEM/Fault-Seal placeholders
    tab_prepare.py          # Tab 1: FSM -> FDM pointset conversion & previews
    tab_append.py           # Tab 2/3: FDM return import, append, coverage & viewer
    tab_geomech.py          # Tab 4: Unified geomechanics fragment + viewer
    tab_dfn_run.py          # Tab 5: DFM configuration, crop controls, detached launch & live status
    tab_dfn_results.py      # Tab 6: DFM GRDECL & FAB result viewer

scripts/
  grdecl_utils.py           # True owner of tokenize_grdecl, expand_values, grdecl_dimensions,
                            # mapaxes_transform, grdecl_cell_centers, grdecl_keyword, path_for_io
  pointset_utils.py         # Shared pointset detection, header/row streaming, column selection,
                            # provenance, safe_name, vertical interpolate()
```

#### Dependency Rules & Incremental Migration Stages
- **One-way DAG:** `streamlit_app.py` → `app.py` → `tabs/` → `components/` & `plotting/` → `data/` & `services/` → `config.py` & `scripts/{grdecl,pointset,facies}_utils.py`. Eliminate all module globals (`ACTIVE_*`, `globals().get("active_profile")`) in favor of an immutable `ProjectContext`. Keep `data/projects.py`, `data/pointset_matching.py`, `services/dfn_service.py` (config I/O), and `plotting/scales.py` free of `streamlit` imports for direct `pytest` coverage.
- **Stage 0 — Shared Core in `scripts/`:** Move GRDECL I/O/geometry out of `append_best_fit_tmap_to_grdecls.py` into `scripts/grdecl_utils.py` (preserving backwards-compatible re-exports) and extract `scripts/pointset_utils.py` to remove the 13 duplicate repeat expanders and 4× builder/appender copy-paste drift (`ARCH-07`). *Gate:* full `pytest` passes unchanged.
- **Stage 1 — Pure Non-Streamlit Modules:** Extract `config.py`, `plotting/scales.py`, `data/pointset_matching.py`, and DFN config I/O into `services/dfn_service.py` with direct unit tests.
- **Stage 2 — Data & Service Layer:** Extract `data/repository.py`, `data/projects.py`, and `services/runner.py`. *Gate:* cache-invalidation tests + `packaging/smoke_test.py`.
- **Stage 3 — State, Plotting & Components:** Extract `state.py`, `plotting/plotly_views.py`, `components/`, and prune ~350 lines of verified dead code (`ARCH-11`). *Gate:* `AppTest` project-switching matrix across all 4 profiles.
- **Stage 4 — One Tab per PR:** Extract `tabs/` in reverse dependency order (`sidebar` → `tab_dfn_results` → `tab_dfn_run` → `tab_geomech` → `tab_append` → `tab_prepare` → `inspect_profile`), replacing CSS-hidden tabs with profile-driven tab routing.
- **Stage 5 — Thin Shim & Portable Bundle Gate:** Reduce `dashboard/streamlit_app.py` to `from dashboard.app import main; main()`, ensure `packaging/go_forward.spec` bundles the `dashboard/` package, and validate with a Windows PyInstaller build + `packaging/smoke_test.py`.

---

### C. Engineering, Security, Packaging & UX Roadmap
- **Supply Chain & Licensing (`SEC-01`, `SEC-03`, `SEC-10`, `SEC-12`):** Pin GitHub Actions to commit SHAs with Dependabot; lock `pyinstaller` in a dedicated dependency group; add `actions/attest-build-provenance` and CycloneDX SBOM + automated bundled third-party license report (`pip-licenses`) inside the Windows portable ZIP; record upstream `DFMGenerator_GRDECL.exe` version/commit provenance; add Authenticode signing when distributing externally.
- **Desktop Process Hygiene (`SEC-05`, `SEC-07`):** Verify process creation time before `taskkill` on `launcher_pid` to prevent PID-reuse termination; add a Windows single-instance mutex in `desktop_launcher.py`.
- **Numerical Performance & Matching (`SCI-15/G10`, `ARCH-05`):** Vectorize `grdecl_cell_centers()` and `grdecl_cell_polygons()` with NumPy (including tilted-pillar `(x, y)` interpolation at cell `z`), key reduced Best-fit/Control lookups by `(i, j)` from `CellIndex`/`ControlColumn` instead of `f"{x:.2f}"` strings, and segment contiguous K-intervals per facies in `reduced_indices()` (`SCI-G18`).
- **UX Presentation (`UX-06`, `UX-10`):** Move Tab 1's primary `"Convert selected approach to 3D point sets"` CTA above the fold; add an informational scope banner on Siliciclastics' Fault Seal Analysis tab clarifying its planned interface with downstream FFM workflows or pointing to the integrated `MVP` profile.
