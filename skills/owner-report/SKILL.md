---
name: owner-report
description: Use when it is time for the owner's morning or evening report, or the owner asks for one. Coordinator only.
---

# Owner report

`tools/owner_report.py` reads the counts, decisions, merges and layout. You write only what needs judgment. Never type a count by hand.

## Steps
1. Get the notes file. The scheduled script names it in its prompt. If there is none, make it:
   ```
   python3 tools/owner_report.py draft --kind evening --since "YYYY-MM-DD 07:00" --register REGISTER \
     --repo PRODUCT --notes OUT/notes.json
   ```
   The evening report starts at the morning one, and the morning report at the evening one.
2. Finish anything that is about to change the page first, such as a gate on its last modules.
3. Fill in each field marked `TODO`:
   - `summary`: what matters most, then the most urgent answer. Two short paragraphs at most.
   - `needs`: jobs only the owner can do. Open decisions and change pages are added for you.
   - `pages`: each change page that waits: `slice`, `what`, `link`, and `spec`, the `SPEC.json` it was built from. The report then shows that page's BEFORE and AFTER pictures with their outlines and marked words, so the owner can approve from the report. For a long page, `sections` picks the ones that matter most.
   - `news`: results, one plain sentence each. `facts_at_draft` lists the closes to draw from.
   - `decisions`: the register's text of each open one. Put it in plain words. Keep every option, its letter, and each fact.
   - `settled` and `calls`: one plain sentence each. Delete the ones the owner does not need.
   - `lanes`: what each lane does, in words. One entry may name several lanes ("a, c, d").
   - `links`: the page of a decision, by id.
4. Read your sentences as someone who has not seen the logs. Explain or drop internal names. Check each claim against the log or the tool that proves it.
5. Build and check at phone width:
   ```
   python3 tools/owner_report.py build --notes OUT/notes.json --out OUT/page
   /usr/bin/python3 tools/owner_page.py --check OUT/page OUT/check
   ```
   Build stops on a field that still says `TODO`. Look at every part in `OUT/check/LOOK.txt`.
6. Send every file `tools/owner_page.py --files OUT/page` lists (the page and its pictures), as the planning `AGENTS.md` says. If something lands before you send it, build again.
7. In the session, give the link and the "Needs you" list. A push notification stays under 200 characters: how many decisions wait, and the most urgent one.

## Limits
- One report at each set time. Between reports, only a question that blocks a lane goes out.
- The page is private to the owner. It never holds a secret, a token or another person's data.
