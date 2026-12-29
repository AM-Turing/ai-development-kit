---
name: manage-worktrees
description: Use for coordinator worktree provisioning or validation of an assigned lane's repository, branch, and ownership boundaries. A worker may inspect its assignment but cannot reassign or create lanes.
---

# Validate or provision an assigned worktree

Default to inspection. Provision only for an authorized coordinator or explicitly delegated setup task with a named repository, branch, destination and base. Follow the assignment in the brief and planning records. Do not infer ownership from the current terminal or folder name.

## Inspect first

1. Resolve the product path from `PROJECTS.md` when applicable. Check the lane row in `lanes/lanes.conf` and its brief. A worktree root is a parent directory, not necessarily the assigned checkout. Reject unresolved placeholders.
2. Run these read-only checks with the assigned paths. Use the product checkout for the first two and an existing lane checkout for the remaining commands.

```bash
git -C "$PRODUCT" worktree list --porcelain
git -C "$PRODUCT" rev-parse --verify --end-of-options "$BASE^{commit}"
git -C "$LANE_PATH" rev-parse --show-toplevel --git-common-dir
git -C "$LANE_PATH" status --short --branch
git -C "$LANE_PATH" rev-parse HEAD
```

3. Compare canonical paths, repository identity, branch, tip and the expected starting commit. For a resumed lane, check ancestry and account for its own commits. A detached head, wrong branch, locked or missing checkout, or divergent history requires clarification. Preserve all existing edits.
4. Check active briefs for intersecting owned paths, including parent directories and generated files. Check temporary folders and assigned ports for collisions. Report unknown allocations as unverified. An isolated checkout does not resolve overlapping ownership.
5. Reuse a matching checkout. Report any mismatch to the coordinator before changing anything. Never create a nested checkout to bypass a mismatch.

## Provision only when assigned

Use the kit's prescribed procedure for batch merges or branch joins. For an ordinary new lane, verify that the destination is unused and outside other lane worktrees. Prefer the assigned sibling directory. For an approved product-local worktree, verify its relative path is ignored with `git check-ignore` before creation. Do not edit ignore rules automatically.

Validate the assigned branch with `git check-ref-format --branch "$BRANCH"`. Confirm it is not checked out elsewhere. Use the resolved base commit ID as BASE_SHA. Run only the applicable command.

```bash
# New branch explicitly authorized
git -C "$PRODUCT" worktree add -b "$BRANCH" "$LANE_PATH" "$BASE_SHA"
# Existing verified local branch explicitly assigned
git -C "$PRODUCT" worktree add "$LANE_PATH" "$BRANCH"
```

Repeat the inspection. Run baseline checks through `run-tests` only if assigned. Report lane, repository, path, branch, base, tip, dirty state, conflicts and outstanding checks. Leave failed setups intact for inspection. Never force, reset, stash, prune, delete, switch another lane, or merge through this skill.
