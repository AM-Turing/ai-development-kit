# Principles: how AI agents work, and the rules that follow

Read this once. The four guides that follow are these rules turned into steps.

## How an AI coding agent works

An agent is four parts working together.

1. The model. It reads text and predicts what text comes next. It has no memory between requests and cannot do anything by itself.
2. The context. This is all the text the model is given for one request: its instructions, the conversation so far, and the results of the tools it used. It has a size limit, counted in tokens (a token is roughly three quarters of a word).
3. Tools. Read a file, edit a file, run a command. The model asks for a tool; something else runs it.
4. The harness. This is the program that runs the loop: Claude Code, Codex CLI, Gemini CLI. It sends the context to the model, runs the tools the model asks for, adds the results, and repeats.

Five facts follow from that, and almost every rule in this kit comes from one of them.

- The model forgets. Anything that must survive goes in a file the harness loads, never only in chat.
- The whole context is re-read on every turn. A big context costs more and runs slower on every single step.
- Quality drops as the context fills, well before the limit. A fresh session with a good short brief beats a long session that "knows everything".
- "All tests pass" from a model is a sentence it wrote. Only the tool output is evidence.
- Safety comes from the harness and the machine it runs on. "Never touch production" in a prompt is a request. A machine with no production credentials on it is a boundary.

## The rules

1. The repository is the memory. Decisions, state, rules and plans live in files under version control. Chat is not a record.
2. Decide the expensive things first. Who it is for, what must never happen, where the trust boundaries sit, how each core value is computed. One source project rebuilt its core calculation across six phases because each screen worked out "the same" figure its own way.
3. Your machine is not the product. Host names, paths, accounts and model names go in configuration from the first commit. Both source projects had to scrub these late.
4. Work in small slices with a written contract. A slice is the smallest change that can be built, tested, reviewed and released on its own. Before work starts, write what it is, what it must not change, and how you will know it is right. Reviewers find fewer defects once a change passes about 200 to 400 lines.
5. Evidence over claims. Exit codes, passed and failed counts, diffs, screenshots that exist. One source project reported browser tests passing for two phases while about 26 were failing, because the output was filtered and nobody read the failed line.
6. Keep context small. Short sessions, fresh starts, file paths instead of pasted text, helpers that return conclusions instead of transcripts.
7. Use the cheapest model that can do the job, and a different model to review it. Route by the cost of being wrong, not by how hard the task looks.
8. One owner per file at a time. Parallel work needs separate files and exactly one person (or coordinator) merging.
9. Agents prepare and verify. A person approves anything that cannot be undone: deploys, pushes, publishing, deleting real data, credentials, spending, messaging people.
10. When the same kind of problem comes back after a fix, change the design. Do not patch it a third time.
11. Batch everything that needs you: questions, reviews, approvals, releases. On a previous project, 18 answers in one sitting beat 18 interruptions.
12. A lesson becomes code. If a rule can be checked by a script, write the script. If you have written the same reminder twice, it becomes a hook, a test or a lint rule.

## Measure, don't trust the feeling

In a 2025 study, experienced developers believed AI made them about 20% faster. Measured, they were 19% slower. Speed depends on how the work is organized: AI gives the biggest gains on small, well-specified, well-tested work in a clean codebase, and the smallest on vague work in a tangled one. Count releases, rework and cost per release. `tools/aar_metrics.py` does the counting at wrap-up.

## Words used in these guides

- Agent session: one running conversation with a harness, in one terminal.
- Slice: one small, self-contained change with its own test.
- Contract or task packet: the one-page description of a slice, written before the code.
- Lane: one agent session working through slices in its own copy of the code. Multi-lane work runs two to four at once.
- Coordinator: the agent session that plans slices, writes briefs, checks finished work and merges it. It does not write product code.
- Worktree: a second working copy of the same git repository, on its own branch, so lanes cannot step on each other. Created with `git worktree add`.
- Gate: the full set of checks (lint and every test) that must pass before work joins `main`. Run with `tools/gate.sh`.
- Hook: a small script the harness runs before or after a tool call. The kit's hook blocks shell commands that are always wrong.
- Skill: a written procedure the agent loads when it needs it (`.agents/skills/NAME/SKILL.md`).
- Close: the moment a lane finishes a slice, marked by one machine-written line.
- Usage window: the limit on a subscription plan. There is a short window of a few hours and a weekly one.
