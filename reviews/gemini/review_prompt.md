# Review Prompt

## Initial Prompt

```markdown
/swarm 

Conduct a thorough, evidence-backed code review and low-risk quick-win remediation pass on this repository (`go-forward`: a Streamlit dashboard and Python GRDECL toolkit for integrated geothermal exploration forward modelling across `MVP`, `Siliciclastics`, `Carbonates`, and `Crystalline` workflow profiles).

## Swarm Setup & Mixed-Model Allocation
First inspect the available models, then organize a two-phase mixed-model swarm with strictly non-overlapping responsibilities:
- **Coordinator (deep-reasoning model)**: Owns orchestration, branch setup, finding deduplication/triage, Phase 2 tasking, final verification gate, and writing the consolidated review report artifact.
- **Phase 1 — Parallel Deep Audit (5 read-only workers on `inherit` workspace)**:
  1. `geo-science` *(deep-reasoning model)* — **Scientific & Numerical Correctness**:
     - Scope: `scripts/` numerical pipeline (`crop_grdecl.py`, `build_*_pointset*.py`, `append_*_tmap_to_grdecls.py`, `assign_geomechanical_properties.py`, `prepare_geocosm_cellindex_handoff.py`, `write_petrel_standard_uber_grdecls.py`, `generate_synthetic_tmap_data.py`, `grdecl_utils.py`, `facies_config.py`, `regenerate_synthetic_outputs.py`) and mathematical descriptions in `docs/workflows/`.
     - Audit corner-point GRDECL geometry (`COORD`/`ZCORN`/`ACTNUM`), `CellIndex` return matching and vertical interpolation edge cases, geomechanical formulas/units/physical bounds, multi-realization integrity (`Best-fit`, `Union`, `Control`, `Uber`), and safeguards preventing synthetic T>Map outputs from overwriting real returned data.
  2. `arch-reviewer` *(deep-reasoning model)* — **Architecture & Maintainability**:
     - Scope: `dashboard/streamlit_app.py` (4,529 lines) and cross-script architecture in `scripts/`.
     - Audit `st.session_state` lifecycle across project/profile switches, Streamlit rerun and caching behavior on large GRDECL (~7 MB) and T>Map (~30 MB) files, UI-vs-CLI coupling, code duplication across the 4 builder/appender variants, and produce a concrete, staged modularization blueprint for `dashboard/streamlit_app.py`.
  3. `ui-ux-tester` *(fast/multimodal model with browser inspection)* — **Live Dashboard UX & Geothermal Workflow Presentation**:
     - Scope: Launch `uv run python run_dashboard.py` (cleanly stop it when finished) and inspect all 4 bundled demo projects (`MVP_Gassum_mvp`, `Siliciclastics_Gassum_siliciclastics`, `Reef_Demo_carbonates`, `Crystalline_Pluton_Demo_crystalline`).
     - Verify tab workflows, Plotly 2D/3D visualizations, facies/rock-type configuration & discrete color consistency, error/empty-state messaging, browser console & Streamlit server exceptions, and overall clarity for geoscientists running and presenting workflows. Capture screenshot evidence for key findings.
     - **Placeholder policy**: Treat intentionally scaffolded areas (Carbonate GOLEM/PHREEQC mesh handoff, Siliciclastics Fault Seal Analysis placeholder) as planned placeholders—evaluate whether UI labels, disabled states, and user guidance clearly communicate current scope rather than logging their unimplemented backend as bugs.
  4. `sec-packaging` *(balanced/fast model)* — **Security, Subprocess Safety & Windows Portable Packaging**:
     - Scope: `packaging/` (`desktop_launcher.py`, `go_forward.spec`, `smoke_test.py`), `.github/workflows/windows-portable.yml`, `run_dashboard.py`, `scripts/run_dfn_generator.py`, `THIRD_PARTY_NOTICES.md`, and file upload/import/path/subprocess handling in `dashboard/streamlit_app.py`.
     - Audit path traversal and project-name/filename sanitization, subprocess invocation/timeouts/stderr handling, PyInstaller frozen-path resolution (`sys._MEIPASS`, `%USERPROFILE%\GO-Forward`), localhost binding, and MIT/Apache-2.0 third-party notice compliance.
     - **DFM binary rule**: Audit the `DFMGenerator_GRDECL.exe` wrapper and CLI thoroughly; if running a smoke test of `DFMGenerator_GRDECL.exe`, execute it **only** against a small isolated temporary copy outside `data/` and clean up afterward—never mutate tracked files in `data/`.
  5. `qa-docs-auditor` *(fast model)* — **Testing, CI, Lint & Documentation Parity**:
     - Scope: `tests/`, `pyproject.toml`, `requirements-dashboard.txt`, `mkdocs.yml`, `docs/`, `README.md`, `WORKFLOW.md`, `dashboard/README.md`, `dashboard/FACIES_CONFIG.md`.
     - Run and record baselines for:
       - `uv run python -m pytest --cov=scripts`
       - `uv run ruff check .`
       - `uv run python -m mkdocs build --strict`
     - Identify high-risk untested code paths, dependency drift (`pyproject.toml` vs. `requirements-dashboard.txt`, unused/unwired `playwright`), and mismatches between docs/CLI flags/UI tabs and actual behavior.

## Shared Finding Schema (Required for All Phase 1 Workers)
Report every finding with:
- `ID` (`SCI-##`, `ARCH-##`, `UX-##`, `SEC-##`, `QA-##`), `Severity` (`Critical` | `High` | `Medium` | `Low` | `Info`), `Category`
- Exact `file:line` reference
- Concrete evidence (code snippet, command/test output, or screenshot)
- Geothermal domain or engineering impact
- Concrete fix recommendation tagged as `QUICK_WIN` or `ROADMAP`

## Phase 2 — Triage, Low-Risk Quick-Win Fixes & Verification Gate
1. Coordinator deduplicates Phase 1 findings, resolves any cross-track conflicts, and creates git branch `review/code-audit-quick-wins` from the current HEAD.
2. **Strict Quick-Win Boundary**: Implement **low-risk fixes only**—clear bugs/crashes, `ruff` lint issues, targeted unit tests for uncovered or fixed logic, documentation drift fixes, and safe path/subprocess/input guards.
   - **Do NOT** refactor/split `dashboard/streamlit_app.py` into new modules or restructure `scripts/` on this branch.
   - **Do NOT** silently alter scientific formulas, physical constants, or default geomechanical parameters—flag any suspected scientific issues as `ROADMAP` / decision items with evidence and proposed options.
3. Spawn 1–2 fixer workers with **disjoint file ownership** (e.g., `fixer-core` for `scripts/`, `tests/`, `packaging/`; `fixer-ui-docs` for targeted `dashboard/streamlit_app.py` bug/guard fixes and `docs/`/`README.md`/`WORKFLOW.md`) using isolated `share` workspaces if working concurrently, then merge cleanly into `review/code-audit-quick-wins` with clear, logical commits.
4. **Final Verification Gate** (Coordinator):
   - Re-run `uv run python -m pytest --cov=scripts`, `uv run ruff check .`, and `uv run python -m mkdocs build --strict`.
   - Re-verify any modified UI paths live in Streamlit.
   - Verify `git status` is completely clean and no generated workflow folders or temporary test outputs remain under `data/`.

## Final Deliverable
Save the consolidated review report as an **artifact / untracked summary** (do **not** commit the report into the git branch, so `review/code-audit-quick-wins` stays clean with only code, test, and doc fixes). Structure the report with:
1. **Executive Summary & Profile Readiness Matrix** (`MVP`, `Siliciclastics`, `Carbonates`, `Crystalline`)
2. **Prioritized Findings Table & Detailed Findings** (deduplicated, ordered by severity, with `file:line` links and evidence)
3. **Quick-Win Fixes Applied on `review/code-audit-quick-wins`** (commit list, summary of changes, and before-vs-after `pytest`/coverage, `ruff`, and `mkdocs --strict` results)
4. **Prioritized Roadmap & Decision Items** (including the staged modularization blueprint for `dashboard/streamlit_app.py` and any scientific formula/default questions requiring domain sign-off)
```

## Mid-Audit Follow-Up Prompt (Cross-Model Scientific Check)

```markdown
I think that the initial work was made with claude - can you have a second gemini family agent check geo-science and cross-compare the results usefully?
```
