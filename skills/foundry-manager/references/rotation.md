# Rotation: retiring spent sessions and keeping fresh seats

Read this when sessions pile up, when a hire has no session to go to, or before a large round of hiring. A long push makes dozens of sessions. Finished ones cost little while idle, but each keeps a worktree, the app's list grows past what the user can read, and a session near the end of its context does worse work than a fresh one.

One session holds one badge. So a job needs either a bench (an idle session cleared and re-badged, `app.md`) or a new session. Rotation is how you keep enough of both without losing anyone's work.

## A session is spent only when you have checked all six yourself

1. Its badge is clocked out (`office.py roster`).
2. Its hand-in is filed and you have read it (`<office>/handins/<id>.md`).
3. Its branch is merged, or named in a hand-off with what is left on it.
4. Its worktree is clean (`git -C <its worktree> status --porcelain` prints nothing).
5. It owns no background job, no counted run and no place in the queue, and no freeze is on (`office.py round`, `rq.py status`).
6. Nothing waits on an answer from it or to it.

An employee's own word that it is done is not one of the six.

## Never retired

- The founder's session, your own, and any other lead's.
- A session the user opened, unless the user says so.
- A session with uncommitted work, a background job, or one that worked in the main checkout while a freeze is on.

## What the app does (check `app.md` first: these change)

- Archiving a session **removes its worktree**. Uncommitted files there are lost. That is why check 4 comes before anything else you do.
- A message cannot reach an archived session, and auto mode refuses restoring one. A fix round for its work is a new session on the reviewed branch.
- The app refuses to archive a session that is working, pinned or on the user's screen. Treat that as "hold", not as something to work around.
- You cannot read another session's context fullness. Ask the employee to say it in its progress note ("context about N%"), and plan its relief before it runs out, not after.
- Archiving is done on the user's word. Ask once, for the whole list, with the six checks shown for each: "these N are spent by the six checks; archive them?" Record the answer as a decision if it is to stand for later rounds.

## Keeping seats

- Ask the user for new sessions in one request per block ("three benches for the next block"), not one at a time as each hire stalls.
- A graded job needs a session of its own: a grader is never a temp, and a reviewer's session cannot take a grader's badge while it holds its own. Count the grader's seat when you plan the block, or the graded work waits hours for a session nobody asked for.
- The next hire into a retired session's place gets a new badge and a brief written from files, never from what the old session remembered.

## Worktrees

Finished worktrees are not removed by anything and slow every command that walks the checkout. A worktree is finished when its branch is merged into the main branch, it is clean, and no badge on the clock names it. List them (`git worktree list`), check each by the rule above, and remove them with the user's word (`git worktree remove <path>`), a batch at a slot boundary.

## At a slot change

Arm every round timer for the slot at clock-in, and arm it again after a temp dies or a notification fails: timers end with the session that made them, and a missing round timer has cost a whole night. A slot's manager that is the same session as the last one still clocks out, is appointed again and clocks in, so the record shows two managers.
