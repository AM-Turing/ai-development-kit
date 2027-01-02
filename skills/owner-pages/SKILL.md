---
name: owner-pages
description: Use when a slice changes anything the owner will see (a page, words, terminal text, docs), before you write a page brief or build a change page.
---

# Owner pages

A new screen or changed behavior gets a page. Small wording fixes do not: write each one, before and after, in the packet, and the coordinator puts them in one daily list. Do not write your own spec builder or copy "before" words from a packet.

## Build it
1. Copy `scripts/examples/change-page.json` to your temp folder as the spec. Fill in title, header, `ask`, `changes` and sections.
2. Words come from git, never from your draft:
   ```
   scripts/page_words.py WORKTREE BASE TIP PATH... > words.json
   ```
   It prints `words` entries (`label`, `before`, `removed`, `added`, `after`), one per changed line, with the changed words split out and the line at TIP in the label. Paste them into a section's `words`. It exits 2 with one line when an argument is wrong.
3. Take pictures at 390 px wide. Each links to its wide version (`desktop`). Outline each change with `outlines`, in percent of the picture.
4. Build: `scripts/owner_page.py SPEC OUT`.
5. Check: `/usr/bin/python3 scripts/owner_page.py --check OUT CHECK`. Use a python that has Pillow, and no prlimit. Look at every part listed in `CHECK/LOOK.txt`. Fix what you see and check again.

## What every page has
- A numbered list of each change.
- A view that marks each one: highlighted words, or outlined elements.
- For a command-line change, the terminal text before and after.
- An `ask` line that says exactly what to reply.
- A "not changed in this slice" band for known leftovers.

A bare before and after pair is not enough.

## Who creates the page
The owner reads on a phone, where a sent HTML file shows only as code. So the page goes to the coordinator as a folder: `OUT` and the output of `owner_page.py --files OUT`. The coordinator creates the private artifact. A lane never creates an artifact or messages anyone.

## In the close
- The path of the folder.
- The `--check` exit code and the number of parts in `LOOK.txt`.
- The parts you looked at, and anything you fixed because of them.
- Each known leftover, so the coordinator can put it in the band.

## Limits
- `page_words.py` reads git only. If the BASE is wrong, the page is wrong, so name BASE and TIP in the close.
- Merge only after the owner approves.
