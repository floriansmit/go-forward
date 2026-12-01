<!--
This is the prompt that started the full-repository review of main@121cc41.
It was run in Claude Code (lead model: Claude Opus 5.5) on 2026-12-01.
The user's message was "Use a workflow" followed by the brief below, which is reproduced word for word.
The orchestration script that the lead built from this brief is in workflow_script.js, in this folder.
-->

Use a workflow

# GO-Forward — full-repository multi-agent review (read-only)

Use a workflow. You are the **lead reviewer (Opus 5.5)**. Plan and run a multi-agent review of the whole
GO-Forward repository at `main`, commit `121cc41`. Use tiered Claude models. Cover code, science, tests,
UI, documentation and developer instructions, packaging, and any other area you find that matters. Your
output is one written report. **You change nothing in the repository.**

---

## 1. Target and sandbox

- **Review target:** `main` @ `121cc41` (Merge PR #12, 2026-11-19). Repository: `d:/git_d/go-forward`.
- The working tree is checked out on a different branch (`review/code-audit-quick-wins`). **Do not review
  the working tree, other branches, or the existing `code_review_*` branch.** Do not read them either, so
  that earlier conclusions do not shape this review.
- Before any agent starts, create a sandbox **outside the repository**: your session scratchpad, or
  `%TEMP%/go-forward-review-121cc41`. Export the target into it without touching the repo:
  ```bash
  SANDBOX=<scratchpad>/go-forward-review-121cc41
  mkdir -p "$SANDBOX/src" "$SANDBOX/evidence" "$SANDBOX/report"
  git -C d:/git_d/go-forward archive --format=tar 121cc41 | tar -x -C "$SANDBOX/src"
  ```
  Every file read, command and execution happens in `$SANDBOX/src`. Cite files as `path:line`, relative to
  the repo root. Those paths are the same at `121cc41`.

## 2. Read-only rules (hard constraints, apply to every agent)

**Allowed:**
- Read and grep the sandbox.
- `git log/show/blame` against the original repo, as read-only history.
- `uv sync --all-extras` **inside the sandbox**. This creates the sandbox's own `.venv`.
- Inside the sandbox: `ruff check`, `pytest --cov`, and `mkdocs build --strict -d $SANDBOX/evidence/site`.
- Throwaway Python scripts in `$SANDBOX/evidence/`, used to check numerical or scientific claims.
- Running the dashboard and CLI scripts inside the sandbox (see §5, UI agent).
- **DFM: demo data only.** The single permitted DFMGenerator execution is the dashboard's built-in
  **"Michael's supplied demo grid"** mode. It uses `reference_examples/michael_dfn_example`, a 6×6×5
  grid of 180 cells, run from the sandbox with a timeout of 5 minutes or less. Only S4 may launch it,
  and only once.
- Network use only for:
  - package and Playwright browser downloads
  - literature lookup (OpenAlex, Consensus, web search)

**Forbidden:**
- Editing, creating or deleting anything in `d:/git_d/go-forward`, including the `.git` metadata. That
  rules out worktrees, checkouts, stashes, branches, tags and fetches.
- Pushing, opening issues or PRs, posting comments.
- Running `packaging/desktop_launcher.py` or any frozen build. They write to `%USERPROFILE%\GO-Forward`.
- Running anything that targets the real repo's `data/`.
- **Running any real DFM job.** That means no DFMGenerator run on a project or demo-project
  GRDECL (MVP, Siliciclastics, Carbonates, Crystalline), cropped or not. It applies whether the run is
  started from the dashboard, from `scripts/run_dfn_generator.py`, or by calling the `.exe` directly.
  For project grids, review the DFM path statically: the config and GRDECL the dashboard *would* write,
  the crop command and the run manifest. Stop at the launch button.

**If an action might break a rule:** do not take it. Record it under "Not reviewed / blocked".

## 3. Project context (brief; verify, don't trust)

**What the project is:** GO-Forward is an EU-funded geothermal-exploration demonstrator. It is a local
Streamlit dashboard, [dashboard/streamlit_app.py](dashboard/streamlit_app.py) at about 5.5k lines, plus
about 20 CLI scripts under `scripts/`. Together they prepare corner-point **GRDECL** models for:
- diagenetic modelling: T>Map point-set export and re-append, or GOLEM/PHREEQC for carbonates
- geomechanical property assignment, using empirical rock-physics formulas
- **DFM** natural-fracture modelling, through a bundled Apache-2.0 `DFMGenerator_GRDECL.exe`

**Workflow profiles:** there are four, fixed when a project is created:

| Profile | Route | Demo project |
| --- | --- | --- |
| MVP | FSM → FDM → FFM → DFM | `data/MVP_Gassum_mvp` (5 realizations) |
| Siliciclastics | T>Map handoff | `data/Siliciclastics_Gassum_siliciclastics` |
| Carbonates | Mesh/diagenesis handoff, scaffolded | `data/Reef_Demo_carbonates` |
| Crystalline | Rock-type geomechanics → DFM | `data/Crystalline_Pluton_Demo_crystalline` |

**Key concepts:**
- `CellIndex`: stable point-to-cell identity.
- Multi-realization approaches: **Best-fit, Union, Control, Uber**.
- Vertical interpolation of returned properties.
- Percent vs fraction unit detection.
- Sentinel values `-999` and `-77777`.
- Petrel-standard GRDECL export.

**Documentation:**
- `README.md`, `WORKFLOW.md`
- `docs/` (MkDocs, including math formulations)
- `dashboard/README.md`, `dashboard/FACIES_CONFIG.md`
- `reference_examples/README.md`
- `docs/developer/testing.md`, `docs/developer/windows-portable.md`

**Infrastructure:** tests are in `tests/` (pytest). `main` has a Windows portable-build workflow but **no
test CI workflow**. Build the full picture yourself in Phase 0 before assigning work.

## 4. Team, models and phases

Keep findings **independent until verification**. Do not pass one agent's conclusions to another as
premises. The lead passes each agent the brief, its area, and the shared Phase 0 evidence only.

**Phase 0: Map and baseline (Haiku 5.5 ×2, parallel)**
- **H1 Inventory and mechanical sweeps.**
  - Build the file map and the entry points: CLI flags per script, and dashboard tabs per profile.
  - Find dead or unused code, duplicated helpers, and TODO/FIXME/placeholder text.
  - Find broken relative links, and CLI flags or file names in docs that differ from the code.
  - Check dependency hygiene in `pyproject.toml`, `requirements-dashboard.txt` and `uv.lock`.
  - Find stray artefacts and gitignore gaps.
  - Write the results to `$SANDBOX/evidence/inventory.md`.
- **H2 Toolchain baseline.**
  - Run `uv sync --all-extras`, `ruff check .`, `pytest --cov=scripts --cov-report=term-missing`, and
    `mkdocs build --strict` in the sandbox.
  - Save the full outputs and per-module coverage to `$SANDBOX/evidence/baseline.md`.
  - Report failures exactly as they occurred. Do not fix them.

**Phase 1: Specialist reviews (parallel; each agent receives the Phase 0 evidence)**

| ID | Model | Area | Scope highlights |
| --- | --- | --- | --- |
| S1 | Sonnet 5.5 | **Numerical and data-pipeline correctness** | GRDECL tokenising/`n*value` expansion, corner-point geometry and cell centres, crop, point-set builders and appenders for all 4 approaches, CellIndex matching, vertical interpolation, sentinel and unit handling, Petrel export, multi-realization bookkeeping. Write small repro scripts for suspected bugs. |
| S2 | Sonnet 5.5 | **Code architecture and quality** | Structure of the 5.5k-line Streamlit app (session state, reruns, caching, fragments), duplication between scripts, error handling, subprocess use, path handling, type/interface consistency, performance on realistically sized grids. Also security: file import paths, project-name sanitising, server binding, launching external executables. |
| S3 | Sonnet 5.5 | **Tests, CI and reproducibility** | What the tests actually assert vs what they claim, critical untested paths (rank them by risk), fixtures and data realism, the missing test CI on `main`, lockfile and version pinning, determinism and seeds, provenance and manifests of generated outputs, and whether `regenerate_synthetic_outputs.py` reproduces stated results. |
| S4 | Sonnet 5.5 | **User interface and requirements** | Drive the dashboard headless (see §5). Check whether the README's stated objectives and profile table are actually met, separating "implemented" from "scaffolded/placeholder". Assess UX clarity for geoscientist users, error messaging, guardrails against misuse (synthetic vs real T>Map data), and accessibility basics. |
| S5 | Sonnet 5.5 | **Documentation and developer instructions** | Follow README, WORKFLOW.md, quickstart and testing docs **literally** in the sandbox and record where they fail or mislead. Check doc-vs-code agreement on formulas, defaults, CLI usage and file names. Review the mkdocs nav and API reference, docstrings, contributor onboarding, and the release process. |
| S6 | Sonnet 5.5 | **Packaging, distribution, licensing** | PyInstaller spec and smoke test, the Windows portable workflow, the bundled third-party `.exe` (licence compliance, provenance and integrity, update path), `THIRD_PARTY_NOTICES`, EU/logo usage notes, cross-platform assumptions (Windows-only paths and flags), and dependency licences. |
| O1 | Opus 5.5 | **Science A: rock physics, geomechanics, DFM inputs** | Full methodological critique (see §6). |
| O2 | Opus 5.5 | **Science B: workflow methodology and uncertainty** | Full methodological critique (see §6). |

S4 owns the live dashboard session. Other agents may run CLI scripts but **must not start a second
dashboard**.

**Phase 2: Adversarial verification (Fable 5.2; fall back to Opus 5.5 if unavailable)**
- Use a different model from the one that made the finding. Run one verifier per specialist batch, in
  parallel.
- Each verifier tries to **refute** every finding:
  - re-read the cited code at `121cc41`
  - re-run or write a minimal reproduction
  - for science claims, check the cited sources actually say what is claimed
- Give each finding one verdict: `CONFIRMED`, `PLAUSIBLE` (keep, flagged), `DOWNGRADE` (state the new
  severity) or `REJECTED` (give the reason).
- Rejected findings go to the appendix, not the body.

**Phase 3: Synthesis (lead, Opus 5.5)**
- Deduplicate across agents and merge root causes.
- Resolve contradictions. Re-check the code yourself when two agents disagree.
- Calibrate severity across areas, then write the report (§8).

## 5. Headless dashboard protocol (S4)

1. **Start the server:**
   ```bash
   cd "$SANDBOX/src"
   GO_FORWARD_DATA_ROOT="$SANDBOX/src/data" uv run streamlit run dashboard/streamlit_app.py \
     --server.headless true --server.address 127.0.0.1 --server.port 8765
   ```
   If Playwright's Chromium is missing, run `uv run playwright install chromium`.
2. **Drive it with Playwright.**
   - For **each of the four demo projects**, visit every tab and sub-tab.
   - Exercise the main actions on small inputs:
     - import a GRDECL into a throwaway project
     - build point sets
     - generate synthetic T>Map data and append it
     - run geomechanics preparation with each formula
     - for project grids, fill in the DFM settings and crop ranges up to the launch button, then
       **stop without launching**
     - for **"Michael's supplied demo grid"** only: load its configuration, launch it once, wait for it
       to finish (5 minutes at most), then inspect it in the results tab via "Dashboard-generated
       Michael demo run"
     - if the demo inputs are missing or the run fails, record that as a finding and do not retry with
       project data
     - view the results
3. **Try misuse paths:**
   - a project name with spaces, unicode or `..`
   - a malformed or truncated GRDECL
   - a missing porosity keyword
   - a percent-unit porosity array
   - real-looking returned data, to see whether synthetic data could overwrite it
   - a rapid tab switch during a running job
4. **Record evidence:** for every Python traceback, `st.error`/`st.exception`, browser console error,
   hang over 60 s, or confusing state, save a screenshot to `$SANDBOX/evidence/ui/` along with the exact
   steps to reproduce.
5. **Stop the server and child processes** when finished.

## 6. Science review brief (O1, O2): full methodological critique

**How to judge each item.** For each method or formula, state:
- **(a)** whether it is implemented as documented: derive it from the code, not the docs
- **(b)** whether it is dimensionally and numerically sound: check units, ranges, limits and edge cases
  (φ → 0, φ ≥ φc, sentinels)
- **(c)** whether it is **scientifically justified** for this use, with citations: author, year, DOI
- **(d)** whether it is **appropriate for each profile it is applied to**
- **(e)** what a more defensible alternative would be, and what that would cost

Classify each item as `ERROR` (wrong), `UNJUSTIFIED` (no basis given), `LIMITATION` (valid but
constrained, should be documented) or `SOUND`.

**O1 checks (non-exhaustive):**
- The four formula families in `scripts/assign_geomechanical_properties.py`: clean-sandstone critical
  porosity, shale porosity–stress, carbonate/chalk critical porosity, crystalline compact framework.
- Default E, ν, μ (friction), Gc (fracture energy), cohesion and tensile strength values, and their
  ranges by facies and rock type.
- Cement stiffening.
- Effective-stress estimation from depth: gradients, pore pressure, Biot.
- The unit-detection heuristic: percent if max > 1.
- Whether the property set and units written to GRDECL match what DFMGenerator actually expects (use
  `reference_examples/michael_dfn_example`).
- Stress-regime and dip-azimuth inputs.

**O2 checks (non-exhaustive):**
- GRDECL → point-set sampling design.
- The Best-fit / Union / Control / Uber multi-realization strategies: what each one statistically
  represents, whether the names and docs describe that honestly, and how uncertainty propagates or is
  lost.
- Vertical-only interpolation of returned properties.
- CellIndex vs geometric matching.
- Treating synthetic T>Map data as a stand-in.
- Carbonate GOLEM/PHREEQC handoff design.
- Crystalline rock-type classification.
- Grid resolution and upscaling consequences for DFM.
- Whether the end-to-end chain supports the geothermal-exploration claims made in README and docs.

**Literature:** use OpenAlex or Consensus first. Do not invent citations. If you cannot find a source,
say "no source found".

## 7. Finding standard (all agents)

Each finding must include:

```yaml
id: <AREA>-<n>          # e.g. SCI-3, NUM-7, CODE-2, TEST-4, UI-5, DOC-1, PKG-2, REPRO-1
title: <one line>
area: <one of the report areas in §8>
location: path:line[-line] @121cc41   # or "docs: path#section", or "UI: profile > tab > action"
severity: critical | high | medium | low
#   critical = silently wrong scientific results or data loss
#   high     = wrong results in plausible use, crash on main path, licence/compliance risk
#   medium   = degraded correctness/UX/maintainability, misleading docs
#   low      = polish
confidence: high | medium | low
evidence: <code quote, command + output excerpt, repro script path, screenshot path, or citation>
impact: <who is affected and how>
recommendation: <concrete change>
effort: quick (<~30 min, local, low risk) | moderate (hours–2 days) | major (design change)
type: issue | improvement   # issue = defect/risk; improvement = would make it better, nothing broken
```

- No finding without evidence.
- Label speculation as such.
- Do not report style nits that ruff would catch unless they hide a real defect.
- Prefer root causes over symptom lists.

## 8. Report (deliverable)

**Where to write it:** `$SANDBOX/report/GO-Forward_review_main_121cc41.md`.

**Structure:**

1. **Executive summary**
   - At most 10 bullets.
   - An overall health rating per area: 🟢 / 🟡 / 🔴, with one-line justification each.
   - The top 5 risks.
2. **Findings by area of interest.** Each area has three sub-sections:
   - **Identified issues**, ranked by severity
   - **Areas for improvement**
   - **Quick fixes**

   The areas:
   - A. Scientific fundamentals (rock physics, geomechanics, DFM inputs)
   - B. Scientific workflow methodology and uncertainty
   - C. Numerical and data-pipeline correctness
   - D. Code development: architecture, quality, security, performance
   - E. Testing, CI and reproducibility
   - F. User interface and requirements (fitness for purpose vs stated objectives)
   - G. Documentation and developer instructions
   - H. Packaging, distribution and licensing
   - Further areas you discover, if they are substantive
3. **Consolidated quick-fix list.** A table with columns: ID | Area | Location | Fix | Effort | Severity.
   Order it so a developer can work through it top to bottom.
4. **Strategic recommendations.** 3–7 larger changes in priority order. Give the rationale, the
   dependencies, and a rough effort for each.
5. **Appendices:**
   - methods: agents, models and what each ran
   - the baseline toolchain results
   - UI walkthrough log
   - bibliography
   - findings rejected or downgraded in verification, with reasons
   - **not reviewed / blocked**, with reasons. This must include "DFM on project grids: reviewed
     statically only; runtime exercised on the 180-cell demo grid".

**Final message:** reply with the executive summary, the quick-fix table, and the full path to the
report.

**Before you finish, confirm:**
- `git -C d:/git_d/go-forward status --porcelain` is unchanged from before the review.
- No dashboard or DFM processes are left running.
