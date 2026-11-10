# Project board

The project is tracked on a GitHub Projects board:
<https://github.com/users/Mirenlepee/projects/2>

The instructor follows our progress through the board and the commit history, so
the board must always show the product backlog, the backlog of each sprint and
the real status of every item.

## What is on the board

- **Every issue** of this repository (the issues *are* the product backlog).
- Each item shows its **Status**, **Assignees**, **Labels** (`priority:`, area),
  **Milestone** (the sprint) and the **linked pull request**.

| Milestone                                      | Dates           |
|------------------------------------------------|-----------------|
| Sprint 1 — Foundation and hardware             | 3 Nov → 17 Nov  |
| Sprint 2 — End-to-end functionality            | 17 Nov → 3 Dec  |
| Final MVP sprint — Stabilization and delivery  | 3 Dec → 11 Dec  |

## Status flow

| Status          | Meaning                                                      |
|-----------------|--------------------------------------------------------------|
| **Todo**        | Not started yet.                                             |
| **In Progress** | Someone is working on it right now (branch and/or open PR).  |
| **Done**        | Finished: the pull request is merged and the issue is closed. |

## Views

| View             | Layout | Use it to…                                                    |
|------------------|--------|---------------------------------------------------------------|
| **All items**    | Table  | See and filter everything.                                    |
| **Board by Status** | Board | Follow the Todo → In Progress → Done flow day to day.       |
| **Sprint backlog** | Table, grouped by Milestone | See the backlog of each sprint.            |
| **By assignee**  | Table, grouped by Assignees | See what each member is responsible for.      |

## Automations

The built-in project workflows are enabled so the board stays up to date with
little manual work:

- An issue that is **closed** moves to **Done**.
- A **pull request that is merged** moves its linked item to **Done**.
- A **pull request linked to an issue** updates the item through the
  *Pull request linked to issue* workflow.
- **Sub-issues** are added to the project automatically.
- **New issues** are added to the project automatically (*Auto-add to project*
  workflow for this repository).

The exact settings of each workflow can be checked in the project under
**⋯ → Workflows**.

## Working rules

1. **Start:** move your card to **In Progress** when you start working on it.
2. **Branch and commits:** follow [CONTRIBUTING.md](../CONTRIBUTING.md) (branch
   `<type>/<issue>-<slug>`, commits ending with `(#N)`).
3. **Pull request:** link it to the issue with `Closes #N` in the description
   (use `Refs #N` if it only covers part of the issue and say what is left).
4. **Review:** a teammate reviews the pull request before it is merged.
5. **Done:** when the pull request is merged, the issue closes and the card moves
   to **Done**. If it does not, move it by hand.
6. **Every issue** must have a milestone (sprint), a `priority:` label and a size
   in its description. If you create an issue, fill these in.
7. **Sprint Reviews** (17 Nov and 3 Dec): before each review, check that the
   board reflects reality — nobody should have stale cards in *In Progress*.
