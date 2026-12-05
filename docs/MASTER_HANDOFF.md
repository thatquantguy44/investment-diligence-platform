# Master Handoff — Investment Diligence Pipelines

This is the canonical project state and priority order. Read the current
checkpoint and newest entry before work. Specifications own requirements;
local handoffs and roadmaps defer to this document for project ordering.

The existing pipelines remain at their recorded pilot/prototype boundaries.
The more recent Spec 0004 handoff records USPTO download failures and source
throttling; its conditional retry and disabled schedule remain in force.
Prior live-source evidence is carried forward, not reverified in this task.

## Current checkpoint

Work performed: Committed handoff enforcement as c448a4f, added root AGENTS.md, and scoped pinned EGM and agent-skills vendoring with verified upstream commit/tree candidates.
Stopping point: The project agent entry point and proposed dependency pins are documented; vendor imports and pin enforcement are not implemented.
Highest priority: Audit the existing agent-skills import before pinned vendoring
Next pickup: Follow docs/AGENT_HARNESS_PLAN.md to inventory the existing 0.6.7 bundle and hook configuration, then implement a verified vendor import and offline lock checker.
Verification: Carried forward 156 passing tests and 53 validated commits from the handoff slice. Proposed dependency JSON, 133 staged Markdown documents, 2 local anchors, and staged whitespace checks passed; upstream package tests and native plugin installs were not run.

## Next up

1. Audit the existing agent-skills import before pinned vendoring
2. Resume Spec 0004 acceptance only within its recorded source-recovery and analyst-approval conditions
3. Continue the domain backlog in MASTER_ROADMAP after agent harness setup

<!-- handoff:context:start -->
{
  "changed_paths": [
    ".agents/dependencies.proposed.json",
    "AGENTS.md",
    "README.md",
    "docs/AGENT_HARNESS_PLAN.md",
    "docs/MASTER_ROADMAP.md"
  ],
  "mode": "git",
  "prior_head": "c448a4f411a0c13b711d55854890a00f1c6ca4f4",
  "project_digest": "ea3e37d45030639925d794cdc92c08c8b879dc35e9f50c434255ea8dfe6aba76",
  "recent_commits": [
    "c448a4f411a0c13b711d55854890a00f1c6ca4f4 feat: enforce canonical handoff checkpoints in Git and filesystem modes",
    "be684b9a32dda8deeb7af8a147f4de05ca2e4f77 fix: guard signed USPTO artifact redirects",
    "6546c591f1f48a6b0ba0e4ab9ffd8937928d6389 feat: apply provisional USPTO freshness policy",
    "34df91ddf3ff4feb09b72ff8ed3c4463e0c66301 feat: bind USPTO refreshes to reviewed evidence",
    "2aebfdef5e796b9e9bc9921203ad04fe5525f51d Merge pull request #9 from thatquantguy44/feature/dagster-operations"
  ],
  "reviewed_digest": "63775a8425e10a5a70f317d09850b51ba82e2c4105358d094cbb945170e8c55a",
  "version": 1
}
<!-- handoff:context:end -->

## Pre-policy project reference

The following original handoff is retained verbatim as carried-forward context.
Its priorities and validation counts are historical; use the current checkpoint
above and newer spec handoffs for the current state.

<details>
<summary>Original handoff before checkpoint enforcement</summary>

# Master Handoff — Investment Diligence Pipelines

## Purpose

This repository is the upstream data-pipeline boundary for investment diligence. It owns public-source acquisition, raw capture, normalization, entity resolution, provenance, quality checks, and versioned data products. Downstream QuantSmith-style research agents consume those products but are not dependencies of this repository.

## What is working now

Pipeline `01_entity_graph` has a lightweight real path:

1. Fetch one SEC EDGAR `submissions/CIK##########.json` document.
2. Store the response as an immutable, content-addressed raw capture.
3. Normalize the SEC CIK, company name, jurisdiction, tickers, and exchanges into the shared `Entity` contract.
4. Run schema, identifier, and source-reference quality gates.
5. Publish an entity record and product manifest to local storage or PostgreSQL.

The local fixture path remains the deterministic test path. `run 01_entity_graph --facts-only` additionally publishes SEC XBRL `financial_facts` (point-in-time, restatements retained) and annual `financial_metrics` (R&D and capex intensity, operating margin, revenue growth); see [`docs/pipelines/01_entity_graph.md`](pipelines/01_entity_graph.md#company-financials-sec-xbrl). Ownership relationships (Form 4, 13D/G, 13F) are not implemented yet.

Pipeline `04_public_awards` (pilot) pulls a bounded USAspending contract or
grant search (date window plus NAICS/PSC/keyword filter), fetches modification
history for the top awards, and publishes `awards`, `award_events`,
`recipient_entities`, `technology_program_tags`, `recipient_concentration`, and
quarterly `obligation_trends`, with de-obligation and new-entrant flags.
Obligation, outlay, and announced amounts stay separate. Recipient-to-entity
matches against a Pipeline 01 entities file are unreviewed candidates. See
[`docs/pipelines/04_public_awards.md`](pipelines/04_public_awards.md).

Pipeline `05_multilingual_events` (prototype) pulls one bounded GDELT DOC
article list, deduplicates URLs and syndicated copies, and extracts headline
event candidates with a rule-based extractor. Every candidate carries an exact
evidence span that a quality gate re-checks; nothing is promoted to a verified
event. Five `--sector` query presets mirror the Pipeline 04 sectors, and
`--entities` accepts Pipeline 04 recipients to link award recipients to news.
`--extractor llm` swaps in an opt-in local-LLM extractor under the same
evidence gates. It publishes `source_documents`, `event_candidates`,
`entity_event_edges`, and `event_signal_counts`. See
[`docs/pipelines/05_multilingual_events.md`](pipelines/05_multilingual_events.md).

## PostgreSQL target and configurability

The intended local backend is the PostgreSQL service used by `macro_medallion`:

| Setting | Default |
| --- | --- |
| Backend | `local` |
| Host | `localhost` |
| Port | `55432` |
| Database | `IDP` |
| User | `postgres` |
| Password | empty; inject at runtime |

Switch the backend with `DILIGENCE_STORAGE_BACKEND=postgres`. Override individual values with `DILIGENCE_POSTGRES_HOST`, `DILIGENCE_POSTGRES_PORT`, `DILIGENCE_POSTGRES_DB`, `DILIGENCE_POSTGRES_USER`, and `DILIGENCE_POSTGRES_PASSWORD`, or provide `DILIGENCE_POSTGRES_DSN`. The code does not depend on `macro_medallion` and does not assume that its database name or credentials are permanent.

The adapter creates a `diligence` schema in the configured database:

- `diligence.raw_captures`: append-only source payloads and retrieval metadata.
- `diligence.entities`: normalized entity records keyed by entity and run.
- `diligence.product_manifests`: product identity, contract version, materialization, quality, and lineage.
- `diligence.patent_index`: searchable USPTO ODP bulk-release snapshot.
- Pipeline 01 financials: `diligence.financial_facts` and `diligence.financial_metrics`, keyed by `(record_id, run_id)`.
- `diligence.patent_catalog`: deduplicated canonical patent view keyed by
  `patent_id`.
- `diligence.patent_records`: run-scoped Pipeline 02 evidence keyed by
  `(patent_id, run_id)`.
- Pipeline 04: `diligence.awards`, `award_events`, `recipient_entities`,
  `technology_program_tags`, `recipient_concentration`, `obligation_trends`, keyed by
  `(record_id, run_id)`.
- Pipeline 05: `diligence.source_documents`, `event_candidates`,
  `entity_event_edges`, `event_signal_counts`, keyed by `(record_id, run_id)`.

## Local variables and secrets

Store local runtime values in `config/variables.yaml`. This file is ignored by Git and is the intended place for the local PostgreSQL password and identifying SEC user agent. Create it from the tracked template:

```bash
cp config/variables_example.yaml config/variables.yaml
```

Keep `config/variables_example.yaml` synchronized with the names and safe defaults required by the application. Never copy real passwords, API keys, or private connection strings into the example file. Environment variables override YAML values, and `DILIGENCE_VARIABLES_FILE` can select a different local variables file.

## How to test

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
python -m pytest -q
python -m diligence_pipelines.cli validate-manifests
python -m diligence_pipelines.cli run 01_entity_graph --input tests/fixtures/entity_graph.jsonl
```

To test the real SEC path:

```bash
SEC_USER_AGENT='investment-diligence-pipelines/0.1 you@example.com' \
python -m diligence_pipelines.cli run 01_entity_graph --cik 320193
```

To test PostgreSQL after installing the optional driver and confirming that the `IDP` database is running:

```bash
pip install -e '.[postgres]'
export DILIGENCE_STORAGE_BACKEND=postgres
export DILIGENCE_POSTGRES_HOST=localhost
export DILIGENCE_POSTGRES_PORT=55432
export DILIGENCE_POSTGRES_DB=IDP
export DILIGENCE_POSTGRES_USER=postgres
export DILIGENCE_POSTGRES_PASSWORD='your-password'
SEC_USER_AGENT='investment-diligence-pipelines/0.1 you@example.com' \
python -m diligence_pipelines.cli run 01_entity_graph --cik 320193
```

## Important operating boundaries

- SEC requests require an identifying `User-Agent` and bounded request volume.
- Raw source data is never committed to Git.
- A name-similarity match is only an unreviewed candidate; it is not ownership confirmation.
- Unknown timestamps stay null. `first_seen_at` is the local system retrieval time only when the pipeline has observed the record.
- Failed quality gates block publication.
- Production secrets belong in the approved runtime secret mechanism, not `.env`, manifests, or logs.

## Recommended next work

1. Operationalize the completed USPTO index and catalog: schedule approved
   refreshes and add stale-source and failed-refresh alerts.
2. Use the PostgreSQL migration registry for all future schema changes; the
   patent-catalog materialization audit table is the initial applied migration.
3. For Pipeline 03, validate the selected USA (`842`) semiconductors and
   microelectronics basket (`8541`, `8542`) against the live API, record the
   returned HS vintage and coverage, then obtain reviewer sign-off before
   publishing a live product.
4. Load and validate Comtrade primary/secondary keys without exposing them;
   preview access currently works anonymously.
5. Add migrations before the PostgreSQL schema is used outside local development.
6. Keep Spec 0003 (WIFO/CNIPA) at placeholder status until a concrete dataset
   and diligence question are selected.
7. Run `validate-usaspending` and `validate-gdelt` against the live APIs from a
   machine with outbound access; the live connectors are only tested against
   mocked responses so far.
8. Five Pipeline 04 defense/technology sector presets are selected in
   [`config/award_sectors.yaml`](../config/award_sectors.yaml); run the
   validation loop in the
   [approval worksheet](pipelines/04_public_awards.md#approval-worksheet-sector-filter)
   and record reviewer sign-off before broader live pulls.
9. Pipeline 05: a local-LLM extractor (`--extractor llm`) and an evaluation
   command (`evaluate-event-extractor`) are built but untested against a real
   model. Label a few hundred real GDELT headlines, run the evaluation with
   `--compare-rules` and a `--min-f1` gate, and only then consider switching.
   The analyst review step that promotes candidates to verified events is still
   to be designed.

## Current validation result

The repository’s local test suite passes with 82 tests. Pipelines 04 and 05
publish from their synthetic fixtures to local storage and to a scratch
PostgreSQL 16 `IDP` database (all ten new tables populated). Their live
USAspending and GDELT paths were not run because the development sandbox had
no outbound access to those hosts. Manifest and
documentation validation pass. Pipeline 03 live preview validation returned
two USA lithium-ion battery records for 2024 with zero configured-HS-code
missingness; no data was written by the validation command. The full USPTO
release ingestion should be checked before running the catalog materialization
step above.

</details>

## Checkpoint history

<!-- handoff:history -->
### 2026-12-05T16:39:09Z | harness-integration-scope

Work performed: Committed handoff enforcement as c448a4f, added root AGENTS.md, and scoped pinned EGM and agent-skills vendoring with verified upstream commit/tree candidates.
Stopping point: The project agent entry point and proposed dependency pins are documented; vendor imports and pin enforcement are not implemented.
Highest priority: Audit the existing agent-skills import before pinned vendoring
Next pickup: Follow docs/AGENT_HARNESS_PLAN.md to inventory the existing 0.6.7 bundle and hook configuration, then implement a verified vendor import and offline lock checker.
Verification: Carried forward 156 passing tests and 53 validated commits from the handoff slice. Proposed dependency JSON, 133 staged Markdown documents, 2 local anchors, and staged whitespace checks passed; upstream package tests and native plugin installs were not run.

### 2026-12-05T16:33:24Z | handoff-bootstrap

Work performed: Implemented canonical Git and filesystem checkpoint tooling, hook chaining, history validation, tests, and contributor documentation.
Stopping point: Checkpoint enforcement is verified and ready for its first commit; upstream integration scoping follows this checkpoint.
Highest priority: Scope pinned EGM and agent-skills integration
Next pickup: Commit the verified handoff system, then inspect upstream sources and design the root agent interface.
Verification: 156 tests passed (27 handoff tests); 5 manifests, 131 staged Markdown documents, 2 local anchors, and whitespace checks passed. Worktree docs have 3 broken links in unrelated untracked templates; no strict documentation build is configured. No live source checks were run.
