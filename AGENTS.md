# Working in investment-diligence-platform

This is the project entry point for any coding agent. If your host does not
discover `AGENTS.md`, load this file explicitly before changing the repository.

## Start here

1. Read the current checkpoint, ordered `Next up`, and newest history entry in
   [docs/MASTER_HANDOFF.md](docs/MASTER_HANDOFF.md).
2. Read [the agent workflow](docs/CONTRIBUTING_AGENT_WORKFLOW.md) and the relevant
   spec's `HANDOFF.md`, `ROADMAP.md`, and specification under `docs/specs/`.
3. Inspect `git status --short`, the current branch, relevant implementation,
   and its tests. Preserve other people's staged, unstaged, and untracked work.
4. Load the relevant skills for the task, then implement and verify a bounded
   change. Treat the user's current request as the scope of authorized work.

The master owns current state and project order. Specs own requirements and
contracts. [MASTER_ROADMAP](docs/MASTER_ROADMAP.md) and local handoffs defer to
the master's order. Historical checkpoint entries are immutable.

## Project boundary and map

Python 3.11+ library and CLI, using Pydantic contracts, YAML configuration, and
pytest. Local storage is the default; PostgreSQL and Dagster are optional.
Published manifests are the boundary to downstream research systems.

| Path | Responsibility |
| --- | --- |
| `src/diligence_pipelines/cli.py` | CLI entry point |
| `src/diligence_pipelines/sources/` | Bounded public-source adapters |
| `src/diligence_pipelines/contracts/` | Shared record contracts |
| `src/diligence_pipelines/storage/` | Local/PostgreSQL persistence and migrations |
| `src/diligence_pipelines/quality/` | Publication gates |
| `config/` | Safe templates, manifests, and source policies |
| `tests/` | Deterministic tests and synthetic fixtures |
| `docs/pipelines/`, `docs/sources/`, `docs/specs/` | Operating details and requirements |
| `scripts/handoff.py` | Dependency-free checkpoint tooling |
| `.agents/skills/` | Existing engineering workflow skills |
| `prompts/` | Source task prompts; read the one relevant to the task |

## Commands

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e '.[dev]'
PYTHONPATH=src python3 -m pytest -q
PYTHONPATH=src python3 -m diligence_pipelines.cli validate-manifests
PYTHONPATH=src python3 -m diligence_pipelines.cli validate-docs
git diff --check
```

Use a focused pytest selection during implementation, then the full suite for
behavior changes. Report the actual command and cause when a check cannot run;
localhost HTTP fixtures need loopback access. The repo has no configured
formatter, static type-check gate, or rendered documentation build. Do not
invent successful checks. No live source, database, deployment, or scheduler
validation is implied by passing fixture tests.

## Commit and handoff contract

Activate hooks once per clone with `python3 scripts/handoff.py install-hooks`.
The installer chains existing executable hooks and preserves author and
commit-message policies. Keep the configured human author; do not add agent
coauthor trailers or bypass hooks to make a commit succeed.

Every nonempty commit, including docs/config/tooling, must update the master's
five current fields and prepend a dated checkpoint with those same fields.
Highest priority must equal item 1 in `Next up`. Review verification claims and
explain inactive pickups. Then:

1. Stage only the intended project paths and master handoff.
2. Run `python3 scripts/handoff.py refresh-context`.
3. Explicitly restage `docs/MASTER_HANDOFF.md`; refresh never stages files.
4. Run `python3 scripts/handoff.py check` and `git diff --cached --check`.
5. Commit one logical change, then validate its outgoing history with
   `python3 scripts/handoff.py history --base <known-base-sha> --tip HEAD`.

The base must exist locally; omit `--base` to validate all reachable history.
Fetch unknown history or unshallow the clone instead of bypassing validation.
See [HANDOFF_WORKFLOW](docs/HANDOFF_WORKFLOW.md) for merge/squash transport,
recovery, and explicit filesystem checkpoints when Git is unavailable.

## Skills and integration status

Current skills live at `.agents/skills/<name>/SKILL.md`; read the applicable
file and its required references. Use Git workflow for branches/commits,
incremental implementation and testing for behavior changes, debugging for
failures, and code review before merge. Load only relevant skills.

The existing `.agents/AGENTS.md` explicitly describes developing the upstream
agent-skills package; its upstream repo map is not this project's repo map.
The proposed EGM and agent-skills pins are recorded in
[.agents/dependencies.proposed.json](.agents/dependencies.proposed.json).
They are **not installed or enforced**. Follow the
[integration scope](docs/AGENT_HARNESS_PLAN.md) before migrating the existing
bundle. Keep upstream license notices and complete runtime resources intact.
Do not register competing global skill routers or run upstream hook installers
as a side effect of reading a skill.

EGM design review needs verified fresh-context subagents and explicit review
artifacts. Check the host's actual tools and preserve the isolation required by
the selected workflow; never label same-context critique as independent review.

## Data and operating rules

- Preserve immutable raw captures, source references, and point-in-time facts.
- Unknown timestamps stay null; name similarity remains an unreviewed candidate.
- Failed quality gates block publication. Never import downstream QuantSmith code.
- Keep real credentials in ignored `config/variables.yaml` or the approved
  runtime mechanism; update only safe defaults in `config/variables_example.yaml`.
- Keep raw data, signed URLs, credentials, local state, and build outputs out of Git.
- Respect source terms, bounded access, reviewer approvals, migration records,
  and existing scheduler restrictions. Read Spec 0004 before USPTO operations.
- Keep each numbered spec folder to one spec, `HANDOFF.md`, and `ROADMAP.md`;
  put supporting documentation elsewhere under `docs/`.
