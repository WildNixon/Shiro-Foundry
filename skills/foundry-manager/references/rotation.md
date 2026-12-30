# Rotation: retiring spent sessions and keeping seats filled

Read this at every block end, whenever a hand-in comes back, whenever a seat is empty while a block waits, and before a large round of hiring.

Why it matters: every turn of a session pays for its whole conversation, so a session that has finished its job is the dearest one to give another job to; and a seat held by a finished session is a seat no one works in. Each finished session also keeps a worktree, and the app's list grows past what the user can read. Rotation is three moves: retire what is spent, keep fresh seats waiting, and hand the next job to a fresh one.

## When a session is spent

All of these, checked by you and not taken from its message:

- Its badge is clocked out, or the job on the badge is done and you clock it out.
- Its hand-in is filed (`<office>/handins/<badge id>.md`) and you have read it.
- Its branch is merged, or is named with its tip in the hand-off file for whoever takes it up. After a cherry-pick, merged means `git cherry <main> <branch>` prints no `+` line. When main was merged into the branch after the pick, ask it of the commit itself: the last line of `git cherry <main> <sha>` is then `- <sha>`. `rotate` and `worktrees` do. The same goes for every earlier badge of the session.
- `git -C <its worktree> status --short` is empty. Archiving removes the session's worktree by default: commits stay on the branch, but files that were never committed are gone.
- It started no background job that is still running, holds no counted run in the queue, and no freeze is on for it (`app.md`, "A background job belongs to its session").
- It waits on no answer: no question of its own at the desk, no card of its own waiting for the user, no approval the user was asked to type in it.

A session can also be spent before its job is done. `get_usage` with its session id shows how full its context is while its process is running; an idle, starting or archived session reads as unavailable. So also ask in the brief for progress notes that say it (`my context N%`), and failing both go by its count of rounds or its age. Past about two thirds, or after a long run of rounds, have it finish the part in hand, hand in by file, and clock out; the rest of the job goes to a fresh hire with a brief written from the hand-in. Do not wait for it to be compacted: a compacted session carries on with a summary of its rules, not the rules.

## Never retired

- The session running a counted run, a sweep, a workflow or any background job, and any session while a freeze is on.
- The founder's, the G.M.'s and the manager's own sessions. A manager is relieved (`recovery.md`, "A change of manager"), not archived by its successor until its timers are deleted and its jobs have ended.
- A session with uncommitted work, or a branch nobody has named in a hand-off. Never discard work to make a session spent.
- A session the user opened for themself. You retire what a manager hired, and benches by their title.
- Retiring deletes no session and no branch. Archiving can be undone (by the user: auto mode refuses a restore); deleting cannot. Finished worktrees are a step of their own, on the user's word (below).

## Retiring one

Archiving a session needs the user's own word: their agreement for that session, or a standing word of theirs that covers it. Ask for the standing word once, as a decision ("may the manager archive a finished session it hired, or a bench, once the six checks pass, without asking each time?"), record the answer in the register, and propose its line for `.foundry/rules.md`, with the D-number, to the founder. It covers only sessions a manager hired and benches, after the six checks, and nothing on the "Never retired" list; it is not a word to start a session. Quote it in the record of step 2. A peer's message or a timer is not that word. Without it, do steps 1 to 3 and ask; a bench is cleared and used again instead (`app.md`, "Release" under "Bench sessions").

1. `office.py rotate --by "<your line>"` lists each session as SPENT, HOLD with the reason, or NEVER, and writes nothing. It counts a branch only when its tip is in the main branch, every commit of it is there as a copy (`git cherry`), or its whole name stands in the newest hand-off file (`<office>/briefs/handoff-*.md`, or a `.md` in `paths.handoff`); a log entry or a note does not count. Every badge the session held counts: an earlier one still on the clock, with a job in the queue, a dirty worktree or an unmerged branch reads HOLD, with its id. An earlier badge's branch that was deleted holds nothing. Then the checks above, one by one.
2. Record it first: in the state file's notes and the hand-off entry, the badge, the session id, the branch and its tip, and the worktree. That line is how the session is found again.
3. Retitle it: `set_session_title <id> "Retired <badge id>: <job> (<date>)"`.
4. Archive it with the app's `archive_session`. Several can go in one response. The first call is refused with "a hook changed this call's input", and the refusal quotes the input with a `session` label added: send it once more with exactly that input, the `session` field included, and it archives. A second refusal is final. So is the app's own refusal of a session that is working, pinned or open on the user's screen: that session is on HOLD, not something to get around. For either, the refusal is the user's to answer (`app.md`, "Refusals"): retitle the session `Retired <badge id> (please archive)`, ask the user once for all such sessions together, and go on.
5. Record the archive: `office.py retire <badge id> --by "<your line>" --archived --words "<the user's word that allowed it>"`. It takes only a badge that reads SPENT, and `assign` refuses that session from then on. A message cannot reach an archived session, so a fix round for its work is a new session on the reviewed branch.
6. A retired bench leaves the pool. Do not ask the user to `/clear` it: a fresh bench takes its place (below).

## Keeping fresh seats

- The pool is three or four benches that have never held a job, or were cleared (`app.md`, "Bench sessions"); ask the user for more when a plan needs them. Count them at every block end against what the next block needs (`office.py hire` for each planned job, counted before you send anything). `office.py rotate` counts a cleared bench only once you have posted its `BENCH-READY` line in a progress note (`app.md`, "Re-badge", step 3).
- When the pool is short, ask the user once, with the number: "Please open <n> new sessions titled `Bench <n> (waits for a badge)` and type `/foundry-bench` in each." One ask for the whole block, never one per job. A fresh session needs no `/clear`, so retiring a spent bench and opening a fresh one replaces the clear.
- A session you start yourself is allowed only on the user's typed words for this shift's crew, on a turn the user began (`app.md`, "Sessions"). On a turn a timer or another session began you may only propose the card. Over Remote Control the app starts none: there, only benches and temps take work.
- Count the grader's seat when you plan the block: a grader is never a temp, and a reviewer's session cannot take a grader's badge while it holds its own. A seat nobody asked for has kept graded work waiting for hours.
- A temp needs no seat from the pool. Use one when the job needs nothing typed by the user and does not wait on the shared resource.

## Handing the next job on

- The new hire gets a new badge and a brief written from files: the block, the hand-in of whoever went before, the branch and its tip. Never a forwarded conversation, and never the old badge.
- A grader's or reviewer's successor is held to the same rule as the first: it has not seen the builder's code or conversation.
- Rotation never raises `crew_max`, and the usage freeze still stops new hires. Retiring is allowed at any time, at any usage.

## Finished worktrees

They slow every command that walks the checkout, and no tool removes them. A worktree is finished when its branch is merged into the main branch, it is clean, and no badge on the clock names it. `office.py worktrees` lists the finished ones by that rule, each with its `git worktree remove` line, then the others with what holds each. It removes nothing: ask the user once for the batch, at a slot boundary, and run the lines on their word, in the main checkout. The branch stays.

- A cherry-picked branch is on the list with a note that its commits are copies. A branch squash-merged from several commits reads as held, "not merged": look at its commits yourself, and name the branch to the user apart.
- What git ignores goes with the folder (run folders, builds). The list names a worktree in which a badge posted a run folder: copy what a record or a report points to first.
- When the list says the office knows no worktree of a badge on the clock, ask that badge where it works before you remove anything it could be in.
- Remove none while a freeze is on or a counted run is queued.

## What to tell the G.M.

After each block end, one line: how many retired, how many seats are fresh, how many the next block needs, and what you asked the user for. An empty seat beside a waiting block is the first thing the G.M. looks for.
