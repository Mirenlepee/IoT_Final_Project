# Contributing

This project follows SCRUM and is managed entirely on GitHub: issues are the
backlog, milestones are the sprints, and the
[project board](https://github.com/users/Mirenlepee/projects/2) shows the status
of every item. These rules keep the history readable and make everyone's
contribution visible.

## Workflow in short

1. Pick an issue assigned to you (or assign yourself one) and move its card to
   **In Progress** on the board.
2. Create a branch from an up-to-date `main`.
3. Commit early and often, from your own GitHub account.
4. Open a pull request against `main` that references the issue.
5. A teammate reviews it; once approved, it is merged and the card moves to
   **Done**.

Never push directly to `main`.

## Branches

Branch from `main` and name the branch `<type>/<issue>-<short-slug>`:

| Type      | Use for                                      | Example                                  |
|-----------|----------------------------------------------|------------------------------------------|
| `feature` | New functionality                            | `feature/17-sensor-daemon-mqtt`          |
| `fix`     | Bug fixes                                    | `fix/47-lux-calibration-offset`          |
| `docs`    | Documentation only                           | `docs/3-product-backlog`                 |
| `chore`   | Tooling, structure, configuration, cleanup   | `chore/1-repo-structure-conventions`     |

Keep branches short-lived and focused on a single issue.

## Commits

- Write in English, in the imperative, starting with a lowercase verb, and end
  with the issue number: `add sensor abstraction with simulated mode (#14)`.
- Make small, focused commits. Regular commits from every member throughout the
  sprints are expected, not one big commit in the last week.
- Commit from **your own** GitHub account and identity
  (`git config user.name` / `user.email` must match your GitHub account).
- If you work in pairs on one computer, credit your partner with a
  `Co-authored-by:` trailer, separated from the message by a blank line:

  ```text
  add LED and buzzer actuator tests (#10)

  Co-authored-by: Name Surname <their-github-email@example.com>
  ```

## Pull requests

- **Base branch:** `main`.
- **Title:** same style as a commit message, ending with the issue number.
- **Description:** a short summary of what and why, plus the issue reference:
  - `Closes #N` when the PR completes the issue.
  - `Refs #N` when it only covers part of it (say what is left).
- **Checks:** the CI (lint and tests) must be green. Run the same commands
  before you push: see [Checks in the README](README.md#checks).
- **Review:** at least one teammate must review and approve before merging. Do
  not merge your own PR without a review.
- Keep PRs small enough to review in a few minutes. Describe how you tested the
  change (for hardware, on the Raspberry Pi or in simulated mode).
- Delete the branch after merging.

## Project board

- Move your card to **In Progress** when you start working on it.
- Link the pull request to the issue with `Closes #N`; the board automations move
  the card to **Done** when the issue is closed.
- Every issue must have a milestone (sprint), a `priority:` label and a size.

## Secrets and configuration

The repository is private, but the whole team and the instructor can read it, and it may be
made public later. **Never commit passwords, tokens or API keys.**

- Keep secrets in a local `.env` file (already listed in `.gitignore`).
- Document every variable in `.env.example` with a placeholder value.
- If a secret is committed by mistake, tell the team immediately: it must be
  revoked, not just deleted from the latest commit.
- The development defaults that appear in `deploy/docker-compose.yml` and in
  `backend/app/config.py` (`admin`, `adminadmin`, `nature-guess-dev-token`) are
  public. Replace them in `.env` on every machine that other people can reach, the
  Raspberry Pi included. `deploy/install.sh` refuses to start the services while the
  `change-me` placeholders are still in place.

### Scanning for secrets

Before a release, scan the whole history and the working tree with
[gitleaks](https://github.com/gitleaks/gitleaks) (`brew install gitleaks`):

```bash
gitleaks git . --redact     # every commit of every branch
gitleaks dir . --redact     # the files on disk, `.env` included
```

Last audit (6 December 2026, issue #46): gitleaks 8.30.1 scanned 71 commits and
the working tree and found no leaks. No `.env`, `.pem` or `.db` file has ever been
committed.

## Code style

- Python: follow PEP 8, use clear names, and add docstrings and comments that
  explain the *why* of non-obvious code (code quality is part of the evaluation).
- Keep hardware access behind small, well-named functions so it can be replaced by
  a simulated mode when no Raspberry Pi is available.

## Deadlines

Commits made after the release tag of **11 December 2026** are not considered
for the evaluation.
