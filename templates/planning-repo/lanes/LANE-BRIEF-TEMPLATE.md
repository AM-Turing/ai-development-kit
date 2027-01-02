<!-- Lane brief. Fill the CAPITALS, keep it under 40 lines, save it as lanes/LANE/BRIEF.md.
     Say only what is new for this slice: the slice-brief skill says how. Limits live in lanes/LANE-RULES.md.
     Do not paste test lists a script can produce.
     TIME DATE come from tools/stamp.sh, never from memory; the pre-commit hook refuses a header ahead of the clock.
     Check it before the restart: tools/brief_check.py lanes/LANE/BRIEF.md --slice SLICE_ID -->


**Brief TIME DATE for lane LANE: slice SLICE_ID**

- Model: planner MODEL EFFORT (set by the launch command). Workers: MODEL for REASON, or "no workers" (default under about 5 files).
- Where: product PRODUCT, worktree WORKTREE, branch BRANCH from BASE_COMMIT. Owned paths: PATHS. Temp folder $LANE_ROOT/LANE.
- Issue: ISSUE_IDS (FEATURE/NN for a ticket in .scratch/), severity, and release (holds VERSION / next release).
- Other products this can affect: NAMES or "none" (see PROJECTS.md).

**Goal (one behavior change):** ONE_SENTENCE.

**Already known (do not re-derive):** FACTS, with file:line where known.

**Items**
1. ITEM. Files: FILES (about 8 at most). Commit.
2. ITEM. Commit.

**Proof**
- New test first: TEST_FILE::test_name fails before and passes after. Quote one assertion in the close.
- Run, one file per call, capped: the files from `AFFECTED=near PLANNING/tools/affected_tests.sh WORKTREE BASE_COMMIT HEAD`, plus EXTRA. (For security, stored data, backup or restore write "full list" and leave out AFFECTED=near.)
- Not needed unless named here: full gate, browser, container runs.

**Words:** humanizer skill on every new user-visible sentence. (Delete for non-wording slices.)

**New screen or changed behavior:** BEFORE and AFTER shots at WIDTHS into SHOTS_FOLDER from demo data. (Delete if none.)

**Start:** run `tools/lane_close.sh LANE SLICE_ID START` before anything else.

**Limits:** `lanes/LANE-RULES.md` holds. Context limit for this slice: PERCENT percent (or "the default"). Size the slice first; if reading it in will pass 100k, stop and say so.

**Decisions:** DECISION_IDS. Put new ones in the close in decision format. Do not ask and wait.

**Close:** `tools/lane_close.sh LANE SLICE_ID DONE|UNFINISHED|HOLD`, then the result packet (under 300 words) at the top of this file, with `Usage: planner MODEL, workers MODEL, turns, peak context`. Then stop and wait.
