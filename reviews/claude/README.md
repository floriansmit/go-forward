# Claude review of `main` @ `121cc41` (2026-12-01)

This is a read-only, multi-agent review run in Claude Code (lead: Claude Opus 5.5). It reviewed a clean export of `121cc41`. Nothing in the repository was changed during the review.

| File | Contents |
| --- | --- |
| `GO-Forward_review_main_121cc41.md` | The final report: executive summary, findings by area, quick-fix list, strategic recommendations and appendices. |
| `review_prompt.md` | The prompt that started the review, word for word. |
| `workflow_script.js` | The orchestration script the lead built from the prompt. It contains every agent's instructions. |
| `findings/<ID>.json` | The raw findings from each specialist, in the standard format (§7 of the prompt). |
| `verdicts/<ID>.json` | The adversarial verifier's verdict on each finding (CONFIRMED, PLAUSIBLE, DOWNGRADE or REJECTED), with its reason and reproduction notes. |

**Batch IDs and models:**
- **H1, H2:** Haiku 5.5. These are Phase 0 only and have no findings files.
- **S1–S6:** Sonnet 5.5.
  - S1: numerics
  - S2: code
  - S3: tests
  - S4: UI
  - S5: docs
  - S6: packaging
- **O1, O2:** Opus 5.5.
  - O1: rock physics, geomechanics and DFM inputs
  - O2: methodology and uncertainty
- **Verifiers:** all on Fable 5.2.

**Combining the files:** join a findings file and its verdicts file on `id`. That gives the 134 rows in Appendix F of the report. The final severity is the verdict's `final_severity`, except for four items whose severity the lead changed; these are listed in Appendix A.

**Notes:**
- `$SANDBOX` stands for the reviewer's local, temporary sandbox. It held the export, the repro scripts, the screenshots and the logs. These files are **not** in the repository, so paths like `$SANDBOX/evidence/s1/r3_union_identity.py` and `evidence/...` refer to files that may no longer exist. The repro logic is described in each finding's `evidence` field.
- Line numbers refer to `121cc41` and may have moved on later commits.
