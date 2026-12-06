# Releasing v1.0

Steps for the person who publishes the release (#48). Commits after the tag of
**11 December 2026** are not evaluated, so nothing is pushed to `main` after step 6.

1. **Feature freeze.** Agree on it in the team chat. From here on only bug fixes.
2. **Merge every pending pull request into `main`**, each one reviewed by a teammate
   and with green checks. The branches of Sara depend on each other, so merge them in
   this order (each one is based on the previous, GitHub moves the base by itself when
   the previous is merged):
   `chore/46-secrets-audit` (independent) · `feature/34-spots-map` ·
   `feature/42-accessibility-pass` · `chore/45-code-quality` ·
   `docs/44-readme-and-wiki` · `chore/47-e2e-qa` · `chore/48-release-v1.0`.
3. **Check the dependencies of the issue are closed:** #43 (OpenAPI), #44, #46, #47.
   If #35 or #37 are still open, they stay listed in the release notes as limitations.
4. **Re-read [`release-notes-v1.0.md`](release-notes-v1.0.md)** against the board: the
   limitations and the test counts must be true on the day.
5. **Check `main`** on a clean copy:
   ```bash
   git switch main && git pull
   ruff check . && python -m pytest backend station/tests
   ```
   and `python backend/scripts/smoke_test.py` against the running system.
6. **Tag and publish:**
   ```bash
   git tag -a v1.0 -m "Nature Guess v1.0"
   git push origin v1.0
   gh release create v1.0 --title "Nature Guess v1.0" --notes-file docs/release-notes-v1.0.md --verify-tag
   ```
7. **Check it:** the release page opens, the source archive downloads and has a
   working `README.md`, and `git show v1.0` is the commit you meant.
8. Go on with the ALUD submission (#49) from that tag: `git archive --format=zip`
   builds the zip from exactly what was tagged.

The repository is **private**, and that is enough for the grading: the instructor is a
collaborator with write access (#46), so the repository does not have to be made public.
If the team decides to do it anyway, it is a setting only the owner can change: *Settings →
General → Danger Zone → Change visibility*. Do it **after** the secrets scan is clean (see
[CONTRIBUTING](../CONTRIBUTING.md#scanning-for-secrets)).
