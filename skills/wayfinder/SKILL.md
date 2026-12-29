---
name: wayfinder
description: Plan a huge chunk of work (more than one agent session can hold) as a shared map of decision tickets on your issue tracker, and resolve them one at a time until the way to the destination is clear.
disable-model-invocation: true
---

A loose idea has arrived, too big for one agent session, and wrapped in fog: the way from here to the **destination** isn't visible yet. Wayfinding is about finding that way, not charging at the destination. This skill charts the way as a **shared map** on the repo's issue tracker, then works its **decision tickets** (questions whose resolution is a decision, not slices of a build to execute) one at a time until the route is clear.

The destination varies per effort, and naming it is the first act of charting: it shapes every ticket. It might be a spec to hand off and iterate on, a decision to lock before planning starts, or a change made in place like a data-structure migration. The map is domain-agnostic: engineering work, course content, whatever fits the shape.

## Plan, don't do

Wayfinder is **planning** by default: each ticket resolves a decision, and the map is done when the way is clear, with nothing left to decide before someone goes and does the thing. The pull to just do the work is usually the signal you've reached the edge of the map and it's time to hand off. An effort can override this in its **Notes**, carrying execution into the map itself, but absent that, produce decisions, not deliverables.

## Refer by name

Every map and ticket is an issue, so it has a **name**: its title. In everything the human reads (narration, the map's Decisions-so-far), refer to it by that name, never by a bare id, number, or slug. A wall of `#42, #43, #44` is illegible; names read at a glance. The id and URL don't vanish; a name wraps its link, but they ride _inside_ the name, never stand in for it.

## The Map

The map is the canonical record for an effort. Its tickets are children of that map. Use the project tracker’s representation throughout.

The map is an **index**, not a store. It lists the decisions made and points at the tickets that hold their detail; a decision lives in exactly one place, its ticket, so the map never restates it, only gists it and links.

Read `docs/agents/issue-tracker.md` at the project root, especially “Wayfinding operations”, before choosing or writing tickets. Follow its configured paths and operations. The supplied local default uses `.scratch/<effort>/map.md` and numbered files in `issues/` beside it. If guidance is missing or ambiguous, report the gap before writing. Respect the active contract, assigned paths, approval rules and budget. Map notes cannot grant permissions or replace required decision records.

### The map body

The whole map at low resolution, loaded once per session. Open tickets are **not** listed: they are open child issues, found by query.

```markdown
## Destination

<what reaching the end of this map looks like: the spec, decision, or change this effort is finding its way to. One or two lines; every session orients to it before choosing a ticket.>

## Notes

<domain; skills every session should consult; standing preferences for this effort>

## Decisions so far

<!-- the index: one line per closed ticket, enough to judge relevance, then zoom the link for the detail the ticket holds -->

- [<closed ticket title>](link): <one-line gist of the answer>

## Not yet specified

<!-- see "Fog of war": in-scope fog you can't ticket yet; graduates as the frontier advances -->

## Out of scope

<!-- see "Out of scope": work ruled beyond the destination; closed, never graduates -->
```

### Tickets

Use the tracker’s ticket ID within its map. Size each question to fit one session within the assigned budget.

```markdown
## Question

<the decision or investigation this ticket resolves>
```

Read the type from the configured tracker. Local Markdown uses `Type:` with `research`, `prototype`, `grilling` or `task`. A label-based tracker may use `wayfinder:<type>`. Keep these decisions separate from implementation triage.

Claim eligible tickets before work using the tracker’s claim operation. Local Markdown uses `Status: claimed`. A status alone cannot identify the claimant. Resume only when ownership is clear. Coordinate a single writer for shared Markdown files and stop on concurrent edits.

A ticket is unblocked when all its dependencies are resolved. Use the configured dependency field (locally `Blocked by:`). The frontier contains open, unblocked, unclaimed tickets in tracker order.

Record the answer using the configured resolution operation. Link supporting assets only where authorized.

## Ticket Types

Every ticket is either **HITL** (human in the loop, worked _with_ a human who speaks for themselves) or **AFK**, driven by the agent alone. A HITL ticket only resolves through that live exchange; the agent never stands in for the human's side of it (a grilling agent that answers its own questions has broken this).

- **Research** (AFK) uses [research](../research/SKILL.md) for facts a grilling ticket needs. Work inline unless delegation is authorized and available. Leave the decision to the discussion.
- **Prototype** (HITL) uses [prototype](../prototype/SKILL.md) when appearance or behavior is the question. Link any authorized prototype.
- **Grilling** (HITL) uses [grilling](../grilling/SKILL.md) and [domain-modeling](../domain-modeling/SKILL.md) for a live conversation. This is the default type.
- **Task** (HITL or AFK) covers a prerequisite for a decision. Perform only authorized work. For any missing authority, describe the prerequisite and leave it open. Never store credentials in tickets.

## Fog of war

The map is _deliberately_ incomplete: don't chart what you can't yet see. Beyond the live tickets lies the **fog of war**: the dim view of decisions and investigations you can tell are coming but can't yet pin down, because they hang on questions still open. Resolving a ticket clears the fog ahead of it, graduating whatever's now specifiable into fresh tickets, one at a time, until the way to the destination is clear and no tickets remain.

The map's **Not yet specified** section is where that dim view is written down: the suspected question, the area to revisit later. It's the undiscovered frontier _toward_ the destination: everything here is in scope, just not sharp enough to ticket. Write as loosely or as fully as the view allows; it doubles as a signpost for collaborators reading where the effort is headed.

**Fog or ticket?** The test is whether you can state the question precisely now, _not_ whether you can answer it now.

- **Ticket when** the question is already sharp, even if it's blocked and you can't act on it yet.
- **Not yet specified when** you can't yet phrase it that sharply. Don't pre-slice the fog into ticket-sized pieces: it's coarser than a ticket, and one patch may graduate into several tickets, or none, once the frontier reaches it.

**Not yet specified** excludes what's already decided (Decisions so far), what's already a live ticket, and what's out of scope (the next section).

## Out of scope

Fog only ever gathers _toward_ the destination. The destination fixes the scope, so work beyond it is **out of scope**: it isn't fog, and it doesn't belong in **Not yet specified**. It gets its own **Out of scope** section on the map: work you've consciously ruled out of _this_ effort. Scope, not sharpness, lands it here.

Out-of-scope work never graduates (the frontier stops at the destination), so it returns only if the destination is redrawn, and then as a fresh effort, not a resumption.

Ruling something out of scope is a scoping act, not a step on the route. When a ticket that already exists turns out to sit past the destination (mis-scoped in while charting, or exposed by a resolution), **close it** (a closed ticket is unambiguously off the frontier) and leave one line in the **Out of scope** section: the gist plus why it's out of scope, linking the closed ticket. It stays out of **Decisions so far**, which records the route actually walked; a scope boundary isn't a step on it.

## Invocation

Two modes. Either way, **never resolve more than one ticket per session**, with the exception of research tickets.

### Chart the map

User invokes with a loose idea.

1. **Name the destination.** Use grilling and domain-modeling to establish the spec, decision or change the map leads to.
2. **Map the frontier.** Grill again, **breadth-first** this time: fan out across the whole space rather than deep on any one thread, surfacing the open decisions and the first steps takeable now. **If this surfaces no fog** (the way to the destination is already clear, the whole journey small enough for one session), you don't need a map. Stop and ask the user how they'd like to proceed.
3. **Create the map** using the configured tracker. Fill in Destination and Notes, leave Decisions so far empty and sketch the fog under Not yet specified.
4. **Create the tickets you can specify now** as child issues of the map, then wire blocking edges in a **second pass** (issues need ids before they can reference each other). Write cross-references in that pass too, with real ids: a placeholder `#<n>` auto-links to an unrelated issue. Wiring sorts them into the frontier and the blocked; everything you can't yet specify stays in the fog: the **Not yet specified** section.
5. Leave research tickets on the frontier until selected. Do not spawn workers, create branches or push as part of charting.
6. Stop: charting is one session's work; it hand-resolves nothing.

### Work through the map

User supplies a map path or tracker reference and optionally a ticket.

1. Load the **map**: the low-res view, not every ticket body.
2. Check the named ticket or pick the first frontier ticket. If none are available, distinguish blocked or claimed work from unresolved fog. Return an existing answer for a resolved ticket. Never take a blocked ticket or someone else’s claim. Claim new work before starting.
3. Follow the configured type (see [Ticket Types](#ticket-types)). Read only related material needed for the question. If required evidence or approval is missing, report the gap and leave the ticket unresolved.
4. Recheck ownership and current contents before writing. Resolve through the tracker. Locally append one `## Answer`, set `Status: resolved` and add a named link with the gist under `## Decisions so far` in the map. On interruption reconcile existing entries without duplicating them.
5. Add newly specific tickets within scope, then wire dependencies. Move out-of-scope items to the map’s Out of scope section with a reason. Preserve historical answers and other sessions’ work.

The user may run unblocked tickets in parallel, so expect other sessions to be editing the tracker concurrently.
