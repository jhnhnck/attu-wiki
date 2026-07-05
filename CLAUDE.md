# CLAUDE.md

attu-wiki-dev: MediaWiki deployment and configuration for the [Attu Project](https://attuproject.org) wiki (docker, certs, extensions, LocalSettings). `trunk` tracks what's deployed at `/srv/services/attu-wiki-prod`; `dev` is the local integration branch for ongoing work.

## background-job worktree lifecycle

Background jobs are required to isolate small changes in a `.claude/worktrees/` worktree before editing. Once a job's change is committed there:

1. Fast-forward-merge (or rebase then fast-forward) **that job's own branch** into local `dev` automatically — no need to ask, this is a small, local, reversible step.
2. Remove that worktree and delete its branch once merged.
3. Do **not** `git push` or open a PR — commit/merge locally and stop there. The user pushes/PRs themselves when ready.

This does not extend to other, older worktrees left behind by a different job — cleaning those up is a manual/reviewed action, not an automatic sweep. Never `git worktree remove --force`; if removal is refused, inspect `git status` in that worktree first — it may hold real uncommitted work.

## hard rules

1. No `git push` or prod deploy without explicit ask.
2. No committed secrets.
