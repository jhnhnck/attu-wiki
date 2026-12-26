# attu-wiki-dev

MediaWiki deployment and configuration for the [Attu Project](https://attuproject.org): Docker, certificates, extensions, and LocalSettings. `trunk` tracks the deployment at `/srv/services/attu-wiki-prod`; `dev` is the local integration branch.

Read [notes/agents.md](notes/agents.md) for architecture, operational constraints, conventions, and component references. This file is the Codex entrypoint and supplies project overrides for global skills. `CLAUDE.md` remains the Claude entrypoint.

## execution and commits

- no push or production deployment without an explicit request
- no Discord interactions without an explicit request
- keep sensitive information out of Git and all plan files, including ignored local plans, logs and attachments. Never put credentials, tokens, personal data or raw production dumps in files for staging, commit messages or planning notes. Use placeholders and sanitized examples. Keep `.env` and bot credentials local.
- commit completed task changes at logical boundaries without asking for commit, staging, message, or grouping approval; preserve unrelated edits
- use the global `commit-style` skill and [local message conventions](notes/style/commit_style.md); keep unrelated linting and formatting separate
- ordinary interactive work may use the current checkout; the worktree requirement below applies to background jobs
- check the current time at conversation start; after 12:30 AM Eastern, suggest a natural stopping point before continuing

## background-job worktree lifecycle

Background jobs must isolate small changes in a `.claude/worktrees/` worktree before editing. This existing ignored directory is shared by both agent workflows.

1. commit the job's change in its worktree
2. fast-forward that job's own branch into local `dev` automatically; rebase the job branch first if needed, preserving unrelated work
3. remove that worktree and delete its branch after the merge
4. stop locally; the user handles pushes and PRs unless explicitly requested

Do not sweep older worktrees from other jobs. Never use `git worktree remove --force`; if removal fails, inspect that worktree's status for uncommitted work.

## shared skills and wiki helpers

Reuse global skills; do not recreate project copies or expect a local skill with the same name to override them.

| skill | project configuration |
|---|---|
| `attu-wiki` | read through `wiki <subcommand> [args]`; inspect `--help` for supported operations |
| `current-year` | explicitly run `uv run scripts/misc/current_year.py`; successful output is the integer year in PC; do not assume skill loading executes it |
| `wikitext` | syntax reference for `wiki/Template/*.txt` and requested wiki drafts; use its bundled `reference.md` for extended syntax; Lua modules live in `wiki/Module/` |
| planning skills | use the plan paths and execution policy below |

The `wiki` command is installed on the host PATH from the sibling `../wiki-script` project and uses its own virtual environment. It is not bundled in this repository or its containers. Run repository Python helpers from the repository root through `uv run`. The project targets Python 3.13 and declares dependencies in `pyproject.toml` and `uv.lock`.

- production API: `https://attuproject.org/api.php`; development API: `https://dev.attuproject.org/api.php`; `/w/api.php` is not the endpoint
- wiki reads default to production; put `--wiki dev` before the subcommand for development
- use the helper's identifying User-Agent; anonymous reads require no login
- `attu-wiki` stays read-only; for a requested development wiki edit, use `wiki --wiki dev edit ...` and inspect its help first; authentication is automatic and may access the local Compose stack
- the helper permits edits only on development; this is not permission to edit production
- Meta is namespace 1, with `Talk` retained as an alias; label its content as author commentary
- use the configured epoch helper for ages and current-year claims; update its snapshot only from an authoritative announcement supplied by the user
- this deployment repository has no default lore island or category and no separate lore notes corpus; do not import another project's defaults or numeral policy

## plans and reference notes

Keep plans local and never force-add them to Git. The ignored directory for new multi-phase plans is `.claude/plans/<slug>/`, shared with the existing Claude workflow. Keep `plan.md`, `pre-mortem.md`, `log.md`, and `bugs.md` together. Resume existing plans in place without duplicating or renaming them.

Plan status does not authorize deployment. Keep verified, committed, merged, and deployed states distinct; require actual output or operator confirmation for remote checks.

`notes/plans/wiki-root-reorg.md` is a legacy local plan in an ignored directory; preserve it in place. New plans use the canonical directory above. The backlog remains [notes/to-do.md](notes/to-do.md).

For reference notes, follow [notes/.meta.md](notes/.meta.md). Its purpose line, flat sections, sibling links, and metadata footer are self-contained conventions; no `reference-notes` skill dependency is required.

## completion checks

- instructions and documentation: inspect the diff, check changed local references, and walk representative skill and project-override cases; no unrelated application suite is required
- Python changes: use the Ruff configuration in `pyproject.toml`; run `ruff check` and `ruff format --check` on changed scripts, and `basedpyright` when typing behavior changes and the tool is available
- zsh changes: use the global `zsh-style` skill and `zsh -n` on changed scripts
- Docker, scheduler, and deployment changes: use the global `docker-commands` skill and inspect the actual Compose files, Dockerfile, dispatcher, and crontab before selecting validation commands
- maintenance scripts must run as `www-data` via `sudo --preserve-env -u www-data`; development tasks simulate by default except `task:run-jobs`
- upstream sources in `repos/` must not be edited directly; use build-time patches; edit the NovaDiscord host checkout rather than its read-only container mount
- report executed checks and remaining gaps; do not run live deployments, certificate renewal, wiki edits, or notification tasks merely to validate instructions

## runtime configuration

The existing `.claude/settings.json` and local settings remain Claude configuration. Their permission allowlists, output style, and coauthor setting are not Codex runtime configuration. Repository instructions do not enforce tool permissions. No Codex permission rules, hooks, MCP connections, or scheduled tasks are installed by this migration; use the session's actual permissions and tools.
