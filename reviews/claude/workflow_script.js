export const meta = {
  name: 'go-forward-review-121cc41',
  description: 'Read-only multi-agent review of GO-Forward main@121cc41 in an isolated sandbox: baseline, 8 specialists, adversarial verification',
  phases: [
    { title: 'Phase 0: Map and baseline', detail: 'H1 inventory + H2 toolchain baseline (Haiku)', model: 'haiku' },
    { title: 'Phase 1: Specialist reviews', detail: 'S1-S6 (Sonnet), O1-O2 (Opus)' },
    { title: 'Phase 2: Adversarial verification', detail: 'one Fable verifier per specialist batch (Opus fallback)', model: 'fable' },
  ],
}

const SB = '$SANDBOX'
const SB_BASH = '$SANDBOX'
const SRC = SB + '/src'
const EV = SB + '/evidence'

const RULES = `
# Context
You are part of a read-only, multi-agent review of the GO-Forward repository at main @ commit 121cc41 (Merge PR #12, 2026-11-19).
GO-Forward is an EU-funded geothermal-exploration demonstrator. It is a local Streamlit dashboard (dashboard/streamlit_app.py; the brief says about 5.5k lines, but it is actually 4876 lines) plus about 18 CLI scripts under scripts/. Together they prepare corner-point GRDECL models for:
- diagenetic modelling: T>Map point-set export and re-append, or GOLEM/PHREEQC for carbonates
- geomechanical property assignment, using empirical rock-physics formulas
- DFM natural-fracture modelling, through a bundled DFMGenerator_GRDECL.exe (external-tools/DFMGenerator/)

There are four workflow profiles: MVP (FSM->FDM->FFM->DFM, demo data/MVP_Gassum_mvp, 5 realizations), Siliciclastics (T>Map handoff, data/Siliciclastics_Gassum_siliciclastics), Carbonates (mesh/diagenesis handoff, scaffolded, data/Reef_Demo_carbonates) and Crystalline (rock-type geomechanics -> DFM, data/Crystalline_Pluton_Demo_crystalline).
Key concepts: CellIndex point-to-cell identity; the multi-realization approaches Best-fit, Union, Control and Uber; vertical interpolation of returned properties; percent vs fraction unit detection; the sentinels -999 and -77777; Petrel-standard GRDECL export.
Treat all of this context as claims to verify, not facts.

# Sandbox (hard rule)
A clean export of 121cc41 lives at:
  SANDBOX = ${SB}   (Git Bash: ${SB_BASH})
  source tree: SANDBOX/src    evidence: SANDBOX/evidence    report: SANDBOX/report
- Your default working directory is d:/git_d/go-forward. That is a DIFFERENT branch and is OFF LIMITS: never Read, Grep, Glob, ls or cat files there.
  - Always pass the sandbox path explicitly to Read, Grep and Glob.
  - Always cd into SANDBOX/src at the start of every Bash command.
- Cite files as path:line relative to the repo root, for example scripts/grdecl_utils.py:42. Paths are identical at 121cc41.
- Read-only history is allowed, but only against the target commit:
    git -C d:/git_d/go-forward log|show|blame 121cc41 [-- path]
  Never look at other branches (in particular any code_review_* or review/* branch). Never checkout, worktree, stash, branch, tag, fetch, or write anything in d:/git_d/go-forward, including .git.

# Allowed
- Read and grep the sandbox.
- The sandbox .venv already exists, created by the Phase 0 agent.
  - Run the project's Python as: cd SANDBOX/src && uv run --no-sync <cmd>, or SANDBOX/src/.venv/Scripts/python.exe.
  - Do NOT run uv sync again. Do NOT pip-install into SANDBOX/src/.venv.
  - If you need extra packages, create a separate venv under SANDBOX/evidence/<your-id>-venv.
- Inside the sandbox you may run: ruff check, pytest, and mkdocs build --strict -d SANDBOX/evidence/<your-id>/site.
- Throwaway Python scripts in SANDBOX/evidence/<your-id>/, used to check numerical or scientific claims.
- Running CLI scripts from SANDBOX/src, with their OUTPUTS directed into SANDBOX/evidence/<your-id>/.
  - Never write into SANDBOX/src/data or anywhere else under SANDBOX/src, because other agents read it concurrently.
  - If a script insists on writing under its own root (for example regenerate_synthetic_outputs.py writes to ROOT/data), first copy the tree to SANDBOX/evidence/<your-id>/srccopy and run it there.
- Network use only for package downloads, Playwright browser downloads, and literature lookup (OpenAlex / Consensus MCP tools via ToolSearch, or web search).

# Forbidden
- Any edit, create or delete in d:/git_d/go-forward.
- Pushing, opening issues or PRs, posting comments.
- Running packaging/desktop_launcher.py or any frozen/PyInstaller build. They write to %USERPROFILE%/GO-Forward.
- Running anything that targets the real repo's data/.
- Running ANY DFMGenerator job: not via the .exe, not via scripts/run_dfn_generator.py, not via the dashboard. Review DFM paths statically, meaning the config and GRDECL the code would write, the crop command and the manifest. (The single exception belongs to the UI agent S4 and is stated in its own task.)
- Starting a Streamlit dashboard server. Only S4 may do so.
- If an action might break a rule, do not take it. Record it under not_reviewed with the reason.

# Independence
Form your own conclusions from the code. Do not read SANDBOX/evidence/findings/* or SANDBOX/evidence/verdicts/* files written by other agents (Phase 0 inventory/baseline files are the exception and are shared evidence).

# Finding standard
Every finding is a JSON object with these keys:
- id: "<PREFIX>-<n>"
- title: one line
- area: one of "A" (scientific fundamentals: rock physics, geomechanics, DFM inputs), "B" (scientific workflow methodology and uncertainty), "C" (numerical and data-pipeline correctness), "D" (code architecture, quality, security, performance), "E" (testing, CI, reproducibility), "F" (UI and requirements / fitness for purpose), "G" (documentation and developer instructions), "H" (packaging, distribution, licensing), or "X:<name>" for another substantive area
- location: "path:line[-line] @121cc41", or "docs: path#section", or "UI: profile > tab > action"
- severity: critical | high | medium | low
  - critical = silently wrong scientific results or data loss
  - high = wrong results in plausible use, a crash on the main path, or a licence/compliance risk
  - medium = degraded correctness, UX or maintainability, or misleading docs
  - low = polish
- confidence: high | medium | low
- evidence: a code quote, a command plus output excerpt, a repro script path, a screenshot path, or a citation (author, year, DOI). No finding without evidence. Label speculation as speculation.
- impact: who is affected and how
- recommendation: a concrete change
- effort: quick (<~30 min, local, low risk) | moderate (hours to 2 days) | major (design change)
- type: issue (defect/risk) | improvement (would make it better, nothing broken)

Additional rules:
- Prefer root causes over symptom lists.
- Do not report style nits that ruff catches unless they hide a real defect.
- Every repro script you write must live under SANDBOX/evidence/<your-id>/ and be referenced in the evidence field.
`

const H1 = `${RULES}
# Your role: H1, Inventory and mechanical sweeps (Phase 0)
Produce a factual map of the repository at 121cc41. Write it to ${EV}/inventory.md. Cover:
1. File map: every tracked file with its line count and a 1-line purpose. Group the files by directory.
2. Entry points:
   - For every scripts/*.py, regenerate_synthetic_outputs.py, run_dashboard.py and packaging/*.py: the argparse CLI flags (name, default, help), taken from the code.
   - For the dashboard: the tabs and sub-tabs, and which ones are shown for each workflow profile. Grep the st.tabs, profile and radio logic in dashboard/streamlit_app.py and cite line numbers.
3. Dead or unused code: functions never referenced anywhere; duplicated helpers (the same or near-same function defined in several scripts); TODO/FIXME/XXX/placeholder/"not implemented"/"scaffold" text, with locations.
4. Docs vs code:
   - Broken relative links in all *.md files and in mkdocs.yml nav.
   - CLI flags, script names or file names mentioned in docs (README.md, WORKFLOW.md, docs/**, dashboard/*.md, reference_examples/README.md) that do not exist in the code, or whose defaults differ.
   - Give a table: doc location | claim | code reality.
5. Dependency hygiene: pyproject.toml vs requirements-dashboard.txt vs uv.lock. Cover consistency, pinning style, unused declared deps, imported-but-undeclared modules (grep imports), dev vs runtime split, and the Python version (.python-version vs requires-python).
6. Stray artefacts (large files, binaries, generated outputs committed, the 30 MB tmap example) and .gitignore gaps.
Use grep, Python scripts in ${EV}/h1/ and the like. Be mechanical and exhaustive rather than interpretive. Do not judge severity beyond noting facts. Return a summary of the most notable facts.`

const H2 = `${RULES}
# Your role: H2, Toolchain baseline (Phase 0)
You are the ONLY agent allowed to run uv sync. Run, in order, from SANDBOX/src (Git Bash: cd ${SB_BASH}/src):
0. Snapshot the source tree, so you can detect files written into it: python -c over all files under src (exclude .venv) -> ${EV}/h2/tree_before.txt (relative path, size, sha256).
1. uv sync --all-extras   (record uv version, Python version, time taken, and any resolution warnings)
2. uv run --no-sync ruff check .   (also try: ruff check . --statistics)
3. uv run --no-sync pytest --cov=scripts --cov-report=term-missing -q   (if pytest-cov is missing, record that and also run plain pytest. Also try --cov=dashboard --cov=packaging as a second run, if feasible)
4. uv run --no-sync mkdocs build --strict -d ${EV}/site   (if mkdocs is not installed with --all-extras, record exactly which extra or group it lives in, and whether docs say how to install it)
5. Snapshot the tree again -> tree_after.txt, and diff it against the before snapshot. Report any files tests or builds created or modified inside src (excluding .venv, .pytest_cache, __pycache__, .coverage, .ruff_cache).
6. Also record: test count, durations of the slowest 10 tests (pytest --durations=10), and any warnings.
Save the FULL raw outputs (not summaries) to ${EV}/h2/*.log, and write ${EV}/baseline.md with:
- each command
- exit code
- pass/fail counts
- per-module coverage table (statement %, missed lines)
- ruff rule summary
- mkdocs warnings/errors verbatim
- the tree-diff result
Report failures exactly as they occurred. Do NOT fix anything.
Note: Do not run packaging/desktop_launcher.py or any packaging build. If a test would do so, record it and do not bypass it.
Return a summary.`

const SPECIALISTS = [
  {
    id: 'S1', model: 'sonnet', prefix: 'NUM', area: 'C', title: 'Numerical and data-pipeline correctness',
    brief: `Scope:
- GRDECL tokenising and n*value repeat expansion, comments (-- and /), keyword termination, scientific notation, and malformed/truncated input.
- Corner-point geometry (COORD/ZCORN indexing, cell centres, pillar interpolation, inactive/ACTNUM, collapsed cells, faults with ZCORN discontinuities).
- crop_grdecl.py: index ranges, inclusive/exclusive bounds, COORD/ZCORN slicing, and property consistency.
- The point-set builders and appenders for all four approaches (Best-fit, Union, Control, Uber). Check:
  - CellIndex creation and matching (off-by-one, i/j/k order, Fortran vs C order)
  - facies filtering
  - vertical interpolation (the Control approach: spacing, extrapolation at top and base, monotonicity, NaN handling)
  - sentinel handling (-999, -77777: are they ever averaged or interpolated?)
  - percent vs fraction unit detection (max > 1 heuristic) and what happens with all-sentinel or empty arrays
  - Petrel-standard export (write_petrel_standard_uber_grdecls.py: keyword format, line widths, ordering, precision)
  - multi-realization bookkeeping (realization identity, file naming, collisions)
- scripts/grdecl_utils.py is likely central; scripts/prepare_geocosm_cellindex_handoff.py and scripts/generate_synthetic_tmap_data.py are in scope too.
Method:
- Write small repro scripts under ${EV}/s1/ that construct tiny GRDECLs (2x2x2, 3x2x4, with faults, with repeats, with sentinels) and run the real functions or CLIs on them.
- Use the demo data under SANDBOX/src/data and reference_examples read-only, with outputs going to ${EV}/s1/.
- Report each confirmed bug with its repro path and actual-vs-expected output.`
  },
  {
    id: 'S2', model: 'sonnet', prefix: 'CODE (use SEC-n for security, PERF-n for performance)', area: 'D', title: 'Code architecture, quality, security and performance',
    brief: `Scope:
- Structure of dashboard/streamlit_app.py: session state usage and key collisions, rerun behaviour, st.cache_data/cache_resource correctness (mutable returns, stale caches after file writes), fragments, long-running subprocess handling (Popen at ~2845 and ~4777, DETACHED_PROCESS), and global state.
- Duplication between scripts/* (copy-pasted parsers or writers that can drift).
- Error handling: bare excepts, swallowed errors, partial writes, non-atomic file writes.
- Subprocess use (argument lists vs shell, cwd, env, creationflags).
- Path handling (Windows vs POSIX, expanduser on user-supplied paths at ~1723, 1762, 1854, 1931, 2042, 4132).
- Type and interface consistency across scripts.
- Performance on realistically sized grids. Time the parsers and builders on the largest demo GRDECL and on a synthetically enlarged grid (e.g. 200x200x100 = 4M cells) written to ${EV}/s2/. Measure memory/time and note quadratic loops or per-cell Python loops.
- Security:
  - file import paths (arbitrary path read or copy)
  - project-name sanitising (spaces, unicode, .., absolute paths, reserved Windows names): test the sanitiser function directly in Python
  - server binding (run_dashboard.py and the Streamlit config: address/port, CORS/XSRF)
  - launching external executables (user-selectable exe path)
  - pickle/eval/yaml.load use
- Do NOT start a dashboard server. Exercise dashboard functions by importing them, or via streamlit.testing.v1.AppTest if useful, with GO_FORWARD_DATA_ROOT pointing at a copy under ${EV}/s2/.`
  },
  {
    id: 'S3', model: 'sonnet', prefix: 'TEST (use REPRO-n for reproducibility)', area: 'E', title: 'Tests, CI and reproducibility',
    brief: `Scope:
- For every test in tests/, what it actually asserts vs what its name and docstring claim. Look for tautological assertions, assertions only on file existence, over-mocking, and tests that cannot fail.
- Critical untested paths, ranked by risk (e.g. appenders for each approach, unit detection, sentinel handling, geomechanics formulas, Petrel writer, dashboard). Use the Phase 0 coverage numbers.
- Fixture and data realism: tiny synthetic grids vs faulted/inactive real grids.
- The missing test CI on main: read .github/workflows/windows-portable.yml. Does it run tests? What would a minimal CI need?
- Lockfile and version pinning (uv.lock vs pyproject.toml vs requirements-dashboard.txt; reproducible installs).
- Determinism and seeds (generate_synthetic_tmap_data.py and any np.random use: seeded? platform-stable?).
- Provenance and manifests of generated outputs: do outputs record input hashes, script version/commit, parameters, synthetic flag?
- Whether regenerate_synthetic_outputs.py reproduces stated results:
  - Copy SANDBOX/src to ${EV}/s3/srccopy (exclude .venv) and run it there with the sandbox python: SANDBOX/src/.venv/Scripts/python.exe regenerate_synthetic_outputs.py ...
  - It writes to ROOT/data, so it must NOT run in SANDBOX/src.
  - Run --dry-run first. Then run each approach for one project, and run twice to check byte-identical determinism (hash the outputs).
  - Compare against any stated results or counts in docs.
- You may write NEW throwaway tests under ${EV}/s3/ to probe behaviour. Do not add them to SANDBOX/src/tests.`
  },
  {
    id: 'S4', model: 'sonnet', prefix: 'UI', area: 'F', title: 'User interface and requirements (live dashboard)',
    brief: `You OWN the only live dashboard session. Scope: drive the dashboard headless and assess fitness for purpose.
Setup:
- To keep SANDBOX/src pristine for other agents, first copy SANDBOX/src/data to ${EV}/ui_data and use that copy as the data root.
- Start the server in the background (Bash run_in_background), from ${SB_BASH}/src:
  GO_FORWARD_DATA_ROOT="${SB_BASH}/evidence/ui_data" uv run --no-sync streamlit run dashboard/streamlit_app.py --server.headless true --server.address 127.0.0.1 --server.port 8765
- Playwright: if it is not importable from the sandbox venv, create ${EV}/ui-venv with uv venv, uv pip install playwright there, and run "<that python> -m playwright install chromium". Write the driver scripts in ${EV}/ui/.
Protocol:
1. For EACH of the four demo projects, select the project and visit every tab and sub-tab. Exercise the main actions on small inputs:
   - import a GRDECL into a throwaway project
   - build point sets
   - generate synthetic T>Map data and append it
   - run geomechanics preparation with each formula
   - for project grids, fill in the DFM settings and crop ranges up to the launch button, then STOP WITHOUT LAUNCHING. Instead, inspect the config/GRDECL/crop command the dashboard would write, statically from the code.
   - view the results
2. DFM exception: you may launch exactly ONE DFMGenerator run, and only with the "Michael's supplied demo grid" input mode (reference_examples/michael_dfn_example, 6x6x5 = 180 cells).
   - Load its configuration, launch once, and wait at most 5 minutes.
   - Then inspect it in the results tab via "Dashboard-generated Michael demo run".
   - If the demo inputs are missing or the run fails or times out, record that as a finding, kill the process, and do NOT retry with project data.
   - Never press launch in "Project DFN-prepared GRDECL" mode.
3. Misuse paths:
   - a project name with spaces, unicode or ".."
   - a malformed or truncated GRDECL (write it under ${EV}/ui/inputs/)
   - a missing porosity keyword
   - a percent-unit porosity array
   - real-looking returned data, to see whether synthetic data could overwrite it
   - a rapid tab switch during a running job
4. Evidence: for every Python traceback, st.error/st.exception, browser console error, hang over 60 s, or confusing state, save a screenshot to ${EV}/ui/ with exact steps to reproduce. Keep a chronological walkthrough log at ${EV}/ui/walkthrough.md.
5. Requirements: check whether the README stated objectives and profile table are actually met in the UI, separating "implemented" from "scaffolded/placeholder". Assess:
   - UX clarity for geoscientist users
   - error messaging
   - guardrails against misuse (synthetic vs real T>Map data)
   - accessibility basics (labels, contrast, keyboard)
6. When finished, STOP the server and every child process (streamlit, chromium, DFMGenerator, run_dfn_generator). Verify with tasklist/ps that none remain, and record that in your summary.`
  },
  {
    id: 'S5', model: 'sonnet', prefix: 'DOC', area: 'G', title: 'Documentation and developer instructions',
    brief: `Scope:
- Follow README.md, WORKFLOW.md, docs/getting_started/*, docs/developer/testing.md and dashboard/README.md LITERALLY, in a copy of the sandbox. Record where each step fails or misleads, quoting the step and the actual output.
  - Copy SANDBOX/src (excluding .venv) to ${EV}/s5/srccopy and work there.
  - For install steps, create a fresh venv under ${EV}/s5/ (e.g. uv venv or python -m venv). Never touch global Python.
  - Skip any step that would launch the desktop launcher, a frozen build, a dashboard server or a DFM run. Record those steps as not exercised.
  - CLI walkthroughs: run them with outputs inside the copy.
- Doc-vs-code agreement on:
  - formulas (docs/ math formulations vs scripts/assign_geomechanical_properties.py and others): compare each equation symbol by symbol
  - default values
  - CLI usage and flags
  - file and folder names
  - profile table claims
- mkdocs: review the nav and the API reference (mkdocstrings config? does it render?), using the Phase 0 build output.
- Docstring coverage and quality of public functions.
- Contributor onboarding (CONTRIBUTING? code style? how to add a profile?).
- Release process (versioning, changelog, tags, the portable-build docs in docs/developer/windows-portable.md vs the workflow).
- dashboard/FACIES_CONFIG.md vs facies_config.json and scripts/facies_config.py.`
  },
  {
    id: 'S6', model: 'sonnet', prefix: 'PKG', area: 'H', title: 'Packaging, distribution and licensing',
    brief: `Scope (STATIC review for anything that would build or run a frozen app; do NOT run PyInstaller, smoke_test.py against a frozen build, or desktop_launcher.py):
- packaging/go_forward.spec: hidden imports, datas, what gets bundled, including the 30 MB tmap example, data/ and the exe.
- packaging/smoke_test.py: what it really checks.
- packaging/desktop_launcher.py: home dir, data seeding, overwrite risk of user data on upgrade, port selection.
- .github/workflows/windows-portable.yml: triggers, pinned actions (SHA vs tag), permissions, artifact signing, Python version, caching, release upload.
- The bundled third-party external-tools/DFMGenerator/DFMGenerator_GRDECL.exe:
  - licence compliance with Apache-2.0: is the LICENSE text shipped? NOTICE? attribution? source pointer? modifications stated?
  - provenance and integrity: compute its sha256 with certutil or python, check for a recorded hash, version, or upstream URL/commit; check the PE metadata (version info) with python (pefile only if installed in a separate venv under ${EV}/s6/)
  - update path
  - whether git history explains where it came from (git -C d:/git_d/go-forward log 121cc41 -- external-tools)
- THIRD_PARTY_NOTICES.md completeness.
- EU funding / logo usage notes (docs/legal, docs/assets): emblem usage rules, disclaimer text.
- LICENSE (MIT?) compatibility with the bundled components.
- Cross-platform assumptions (Windows-only paths, .exe, creationflags, os.startfile, backslashes): what breaks on Linux/macOS, and is that documented?
- Dependency licences: enumerate the runtime deps from uv.lock and their licences (use the sandbox venv's installed metadata via importlib.metadata, read-only). Flag GPL/LGPL/AGPL or unknown licences in a frozen distribution.`
  },
  {
    id: 'O1', model: 'opus', prefix: 'SCI', area: 'A', title: 'Science A: rock physics, geomechanics, DFM inputs',
    science: true,
    brief: `Full methodological critique. For EACH method or formula, state:
(a) whether it is implemented as documented: derive it from the code, not the docs
(b) whether it is dimensionally and numerically sound: check units, ranges, limits and edge cases (phi -> 0, phi >= phi_c, sentinels). Verify numerically with scripts in ${EV}/o1/.
(c) whether it is scientifically justified for this use, with citations (author, year, DOI)
(d) whether it is appropriate for each profile it is applied to
(e) what a more defensible alternative would be, and its cost
Classify each item as ERROR, UNJUSTIFIED, LIMITATION or SOUND. Put this class at the start of the finding title, e.g. "[ERROR] ...". SOUND items can be summarised in your returned summary rather than filed as findings.
Checks (non-exhaustive):
- The four formula families in scripts/assign_geomechanical_properties.py:
  - clean-sandstone critical porosity (Nur et al. 1998, Mavko et al. Rock Physics Handbook?)
  - shale porosity-stress
  - carbonate/chalk critical porosity
  - crystalline compact framework
- Default E, nu, mu (friction), Gc (fracture energy), cohesion and tensile strength values, and their ranges by facies and rock type, against published ranges.
- Cement stiffening.
- Effective-stress estimation from depth: gradients, pore pressure, Biot coefficient.
- The unit-detection heuristic (percent if max > 1): failure cases such as a porosity array in fraction with one outlier > 1, or percent arrays with max <= 1.
- Whether the property set and units written to GRDECL match what DFMGenerator actually expects. Use reference_examples/michael_dfn_example (the .GRDECL and .txt config) and the dashboard writer code (around streamlit_app.py:900-1250). Compare keyword names, units (Pa vs GPa vs MPa, degrees vs radians), and per-cell vs scalar.
- Stress-regime and dip-azimuth inputs (DIPAZIMUTH derived from the smoothed top horizon, at around streamlit_app.py:4453). Check the conventions for clockwise-from-North, dip vs strike, and how azimuth on a horizon relates to the fracture orientation DFMGenerator expects.
Literature: use OpenAlex (mcp__claude_ai_OpenAlex__search_works / resolve_references) or Consensus (mcp__claude_ai_Consensus__search) first; load them with ToolSearch. Do NOT invent citations. If you cannot find a source, write "no source found". Put a bibliography (verified DOIs) in your summary.`
  },
  {
    id: 'O2', model: 'opus', prefix: 'METH', area: 'B', title: 'Science B: workflow methodology and uncertainty',
    science: true,
    brief: `Full methodological critique. For EACH method or design decision, state:
(a) whether it is implemented as documented: derive it from the code, not the docs
(b) whether it is dimensionally and numerically sound
(c) whether it is scientifically justified for this use, with citations (author, year, DOI)
(d) whether it is appropriate for each profile it is applied to
(e) what a more defensible alternative would be, and its cost
Classify each item as ERROR, UNJUSTIFIED, LIMITATION or SOUND. Put this class at the start of the finding title, e.g. "[LIMITATION] ...". SOUND items can be summarised in your returned summary.
Checks (non-exhaustive):
- GRDECL -> point-set sampling design (cell centres only? one point per cell? vertical spacing? what is lost?).
- The Best-fit / Union / Control / Uber multi-realization strategies:
  - what each one statistically represents (a single deterministic realization? an envelope? a pooled sample?)
  - whether their names and docs describe that honestly
  - how geological/realization uncertainty propagates or is lost when one returned property field is mapped back to all realizations
  Read the build and append scripts for each and quantify with small experiments in ${EV}/o2/ where useful.
- Vertical-only interpolation of returned properties: is it justified given lateral heterogeneity? What about extrapolation?
- CellIndex vs geometric (nearest-neighbour) matching: robustness when T>Map returns points that are moved, resampled or reordered.
- Treating synthetic T>Map data as a stand-in: how is it generated, could it be mistaken for real results downstream, and how is it flagged?
- The carbonate GOLEM/PHREEQC handoff design: is it implemented or scaffolded?
- Crystalline rock-type classification.
- Grid resolution and upscaling consequences for DFM (cell size vs fracture spacing/length, representative elementary volume).
- Whether the end-to-end chain supports the geothermal-exploration claims made in README and docs. Quote the claims.
Literature: use OpenAlex (mcp__claude_ai_OpenAlex__search_works / resolve_references) or Consensus (mcp__claude_ai_Consensus__search) first; load them with ToolSearch. Do NOT invent citations. If you cannot find a source, write "no source found". Put a bibliography (verified DOIs) in your summary.`
  },
]

const SPEC_SCHEMA = {
  type: 'object',
  properties: {
    findings_file: { type: 'string' },
    finding_count: { type: 'integer' },
    ids: { type: 'array', items: { type: 'string' } },
    health_rating: { type: 'string', enum: ['green', 'yellow', 'red'] },
    health_justification: { type: 'string' },
    top_risks: { type: 'array', items: { type: 'string' } },
    sound_items: { type: 'array', items: { type: 'string' }, description: 'things checked and found sound (esp. science SOUND items)' },
    bibliography: { type: 'array', items: { type: 'string' }, description: 'verified citations with DOI, science agents only' },
    not_reviewed: { type: 'array', items: { type: 'object', properties: { item: { type: 'string' }, reason: { type: 'string' } }, required: ['item', 'reason'] } },
    commands_run: { type: 'array', items: { type: 'string' } },
    processes_left_running: { type: 'string', description: 'S4 must confirm none; others say n/a' },
    summary: { type: 'string', description: '<=250 words' },
  },
  required: ['findings_file', 'finding_count', 'ids', 'health_rating', 'health_justification', 'top_risks', 'not_reviewed', 'commands_run', 'summary'],
}

const VERDICT_SCHEMA = {
  type: 'object',
  properties: {
    verdicts_file: { type: 'string' },
    verifier_model_note: { type: 'string' },
    verdicts: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          verdict: { type: 'string', enum: ['CONFIRMED', 'PLAUSIBLE', 'DOWNGRADE', 'REJECTED'] },
          final_severity: { type: 'string', enum: ['critical', 'high', 'medium', 'low'] },
          reason: { type: 'string', description: '1-3 sentences' },
          reproduction: { type: 'string', description: 'what you re-ran / re-read; script path if any' },
        },
        required: ['id', 'verdict', 'final_severity', 'reason', 'reproduction'],
      },
    },
  },
  required: ['verdicts_file', 'verdicts'],
}

const H_SCHEMA = {
  type: 'object',
  properties: {
    evidence_file: { type: 'string' },
    key_facts: { type: 'array', items: { type: 'string' } },
    summary: { type: 'string' },
  },
  required: ['evidence_file', 'key_facts', 'summary'],
}

// ---------------- Phase 0 ----------------
phase('Phase 0: Map and baseline')
const [h1, h2] = await parallel([
  () => agent(H1, { label: 'H1 inventory', phase: 'Phase 0: Map and baseline', model: 'haiku', schema: H_SCHEMA }),
  () => agent(H2, { label: 'H2 toolchain baseline', phase: 'Phase 0: Map and baseline', model: 'haiku', schema: H_SCHEMA }),
])
log('Phase 0 done: inventory=' + (h1 ? 'ok' : 'FAILED') + ', baseline=' + (h2 ? 'ok' : 'FAILED'))

const PHASE0 = `
# Shared Phase 0 evidence (read these first)
- ${EV}/inventory.md: file map, CLI flags, dashboard tabs per profile, dead code, doc-vs-code mechanical diffs, dependency hygiene. ${h1 ? '' : '(H1 FAILED - the file may be missing; build what you need yourself)'}
- ${EV}/baseline.md and ${EV}/h2/*.log: uv sync, ruff, pytest+coverage, mkdocs --strict outputs. ${h2 ? '' : '(H2 FAILED - the venv may be missing; if SANDBOX/src/.venv does not exist, record it under not_reviewed and work statically)'}
These are raw, mechanical evidence. Interpret them yourself.`

function specPrompt(s) {
  return `${RULES}
${PHASE0}

# Your role: ${s.id}, ${s.title}
Finding id prefix: ${s.prefix}. Default area: ${s.area}, but assign other areas where a finding clearly belongs elsewhere.
${s.brief}

# Output
1. Write ALL your findings as a JSON array (objects with exactly the finding-standard keys) to ${EV}/findings/${s.id}.json. Create the directory if needed. Validate it parses: python -c "import json;json.load(open(r'<path>',encoding='utf-8'))".
2. Aim for depth over breadth: every finding must have real evidence. There is no target count. Report what you can substantiate. Calibrate severity honestly; do not inflate.
3. Return the structured summary. Its health_rating is your overall rating for your area (green/yellow/red).`
}

function verifyPrompt(s, res) {
  return `${RULES}
${PHASE0}

# Your role: adversarial verifier for batch ${s.id} (${s.title})
Another agent (model: ${s.model}) produced ${res ? res.finding_count : '?'} findings in ${EV}/findings/${s.id}.json. Your job is to try to REFUTE every single one. Do not merely confirm.
For each finding:
- Re-read the cited code at 121cc41 in SANDBOX/src (check the line numbers actually match and the quote is real).
- Re-run the cited repro or write your own minimal reproduction under ${EV}/verify_${s.id}/. Run commands only per the rules. You may NOT start a dashboard server (for UI findings use code reading, the saved screenshots/logs under ${EV}/ui/, or streamlit.testing.v1.AppTest in-process with GO_FORWARD_DATA_ROOT pointing at a copy under ${EV}/verify_${s.id}/). You may NOT run DFMGenerator.
- For science claims: check the cited sources exist (OpenAlex resolve_references / get_work, or Consensus via ToolSearch) and actually say what is claimed. Check the physics and units independently.
- Check the severity against the scale: critical = silently wrong scientific results or data loss; high = wrong results in plausible use, a crash on the main path, or licence risk; medium = degraded correctness/UX/maintainability or misleading docs; low = polish.
- Verdict:
  - CONFIRMED: reproduced or verified
  - PLAUSIBLE: likely, but you could not fully verify; keep it, flagged
  - DOWNGRADE: real, but the severity is overstated; give final_severity
  - REJECTED: wrong, not reproducible, or misreads the code; give the reason
  For CONFIRMED and PLAUSIBLE, final_severity = the original severity unless you argue otherwise.
Write the verdicts as a JSON array to ${EV}/verdicts/${s.id}.json and validate it parses. Return one verdict per finding id; do not skip any id. The ids are: ${res ? JSON.stringify(res.ids) : '(read them from the file)'}.`
}

async function verify(s, res) {
  if (!res) return null
  const p = verifyPrompt(s, res)
  const opts = { label: 'V-' + s.id + ' verifier', phase: 'Phase 2: Adversarial verification', schema: VERDICT_SCHEMA, effort: 'high' }
  let v = null
  try { v = await agent(p, { ...opts, model: 'fable' }) } catch (e) { v = null }
  if (v) return { ...v, verifier_model: 'fable' }
  log('Fable verifier unavailable/failed for ' + s.id + ' - falling back to Opus')
  try { v = await agent(p, { ...opts, model: 'opus', label: 'V-' + s.id + ' verifier (opus fallback)' }) } catch (e) { v = null }
  return v ? { ...v, verifier_model: 'opus (fallback)' } : null
}

// ---------------- Phase 1 + 2 (pipelined) ----------------
phase('Phase 1: Specialist reviews')
const results = await pipeline(
  SPECIALISTS,
  s => agent(specPrompt(s), { label: s.id + ' ' + s.title, phase: 'Phase 1: Specialist reviews', model: s.model, schema: SPEC_SCHEMA }),
  (res, s) => verify(s, res).then(v => ({ id: s.id, model: s.model, spec: res, verify: v })),
)

const out = results.map((r, i) => r || { id: SPECIALISTS[i].id, spec: null, verify: null })
for (const r of out) {
  log(r.id + ': ' + (r.spec ? r.spec.finding_count + ' findings, ' + r.spec.health_rating : 'SPECIALIST FAILED') + ' | verifier: ' + (r.verify ? r.verify.verifier_model + ', ' + r.verify.verdicts.length + ' verdicts' : 'NONE'))
}
return {
  phase0: { h1, h2 },
  batches: out.map(r => ({
    id: r.id,
    model: r.model,
    spec: r.spec,
    verifier_model: r.verify ? r.verify.verifier_model : null,
    verdicts_file: r.verify ? r.verify.verdicts_file : null,
    verdict_counts: r.verify ? r.verify.verdicts.reduce((a, v) => { a[v.verdict] = (a[v.verdict] || 0) + 1; return a }, {}) : null,
  })),
}
