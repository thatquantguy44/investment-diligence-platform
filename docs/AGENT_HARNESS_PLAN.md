# Pinned agent harness integration scope

Status: scoped on 2026-12-05; upstream payloads, installers, and pin enforcement
are not implemented. The root [AGENTS.md](../AGENTS.md) is usable now. Proposed
immutable revisions are recorded in
[dependencies.proposed.json](../.agents/dependencies.proposed.json).

## Evidence and selected candidates

| Source | Full commit | Observed plugin version | License |
| --- | --- | --- | --- |
| [Elephant-Goldfish Model](https://github.com/google/elephant-goldfish-model/commit/76a453e766cc4c1db443304fce8d93254bb95dbd) | `76a453e766cc4c1db443304fce8d93254bb95dbd` | `0.2.0` | Apache-2.0 |
| [Agent Skills](https://github.com/addyosmani/agent-skills/commit/57d90c8b288b6d87787e6451f24af6e095ef4488) | `57d90c8b288b6d87787e6451f24af6e095ef4488` | `0.6.19` | MIT |

These are verified commit/tree identities from the upstream GitHub API on the
scope date. Versions are descriptive; installation must use the full commit,
never a moving branch or unqualified marketplace install. A current branch tip
is a candidate for review, not evidence of compatibility with this project.

The existing `.agents/` package was imported by host commit
`7c2f0f2eef31cf0d09fdceaf6f7188de073b8899`; its Codex manifest reports `0.6.7`.
No original upstream commit was recorded. Of 188 tracked files, 70 path/blob
pairs match the candidate, 117 shared paths differ, one existing path
(`hooks/hooks.json`) is absent from the candidate, and 103 candidate files are
absent locally. This is an upgrade comparison, not proof of local modifications.
Preserve and audit the existing bundle before changing discovery paths.

EGM's [harness guide at the selected revision](https://github.com/google/elephant-goldfish-model/blob/76a453e766cc4c1db443304fce8d93254bb95dbd/docs/harnesses.md)
requires the complete plugin: its skills reference personas under `agents/`
and standards under `resources/document_standards/`. Goldfish review requires
fresh conversation contexts and artifact access. Existing installed desktop
plugin caches are host-managed; they are not project pins.

## Recommended layout and tradeoffs

Vendor complete tracked source snapshots under `.agents/vendor/`, preserving
upstream relative paths and license files. Keep project-owned integration
configuration outside those source roots:

```text
AGENTS.md                              project entry point (implemented)
.agents/
  dependencies.proposed.json           candidate pins (implemented)
  dependencies.lock.json               accepted pins + inventory (future)
  vendor/
    elephant-goldfish-model/            complete pinned upstream source
    agent-skills/                      complete pinned upstream source
  integration/                         project-owned adapters and routing
  skills/                              one intentional discovery surface
  legacy/agent-skills/                  audited pre-migration copy, if needed
docs/agent-reviews/                     EGM briefs, drafts, and reports
```

Ordinary tracked vendor files work in source archives and offline filesystem
mode without recursive Git setup. The cost is a larger host diff and an explicit
vendor-integrity check. Git submodules would provide compact commit pins, but
need recursive initialization, have separate dirty-state handling, and make
archives less self-contained. A subtree is another option but adds update
machinery without removing the need to audit runtime discovery. Prefer ordinary
vendoring for this repo's Git and filesystem checkpoint modes.

The proposed paths do not exist yet. A future import must preserve complete
source trees; do not overwrite the current `.agents/` bundle in place. Retain
the source URL, commit, Git tree, license, and deterministic per-file inventory
including modes and symlink targets. Verify downloaded source against actual
Git objects before import; do not invent archive digests. Keep patches in
project adapters or explicit reviewed patch files, with upstream files intact.

## Host interface and workflow composition

The root `AGENTS.md` supplies project context, commands, source controls, and the
checkpoint contract. It links skills instead of injecting the entire library.
For hosts lacking automatic `AGENTS.md` discovery, add small host-specific
adapters pointing to it; verify each host rather than claiming universal loading.

Use agent-skills for engineering implementation and verification. Use EGM for
design drafting and fresh-context review when requested or appropriate to the
task. Avoid two independent lifecycle routers or duplicate global session-start
hooks. Namespaces should remain `agent-skills` and `egm`. Resolve conflicts in
favor of the user's instructions, this project's requirements, and the canonical
handoff contract; document any upstream workflow adaptation.

Prefer each host's local full-plugin registration rooted at the pinned vendor
directory. For generic agents, generate a small index of canonical skill paths
and required capabilities. Decide whether `.agents/skills/` should expose
directory links only after checking real path resolution: EGM's sibling
`agents/` and `resources/` dependencies must resolve to the vendor root, not to
the existing agent-skills personas. Skill-only copying or blind symlink creation
is insufficient. Existing runtime plugin installs can differ from repo pins;
record the actual runtime path/version during smoke tests.

Set the future EGM artifact directory to `docs/agent-reviews/`. Existing numbered
spec directories keep the three-file convention; accepted EGM requirements must
be mapped into the relevant spec, not create a competing source of requirements.
After a bounded review or implementation slice, summarize status and priority
in the master and commit one complete checkpoint. Reviewer drafts do not bypass
hooks. A workflow without verified fresh-context tools must report its limits
and must not claim an independent Goldfish review.

## Implementation slices and acceptance criteria

1. **Audit and preserve the old import.** Capture its file inventory and source
   history, investigate `hooks/hooks.json`, and attempt to identify the original
   upstream revision. Keep unknown provenance explicit. Preserve behavior and
   existing hook policies before moving any paths.
2. **Import one dependency per commit.** Fetch the proposed full SHA into a
   temporary checkout, verify its Git tree, vendor the complete tracked tree,
   retain licenses/notices, and promote the verified metadata into a real lock.
   Include a file inventory so deletion, extra files, modes, and symlinks are
   checked. No automatic remote updates at session start or during normal tests.
3. **Implement offline pin verification.** Add a dependency-free command to
   compare the lock/inventory with vendor files and reject drift or incomplete
   packages. Verify a clean export without Git. Each intentional update changes
   one pin, its inventory, compatibility evidence, and the master checkpoint.
4. **Migrate discovery and route workflows.** Add one project-owned index and
   small host adapters, audit the legacy package before retiring duplicate
   entry points, and register complete local plugin roots only in selected
   hosts. Preserve the active author/commit-message/LFS/checkpoint hook chain.
5. **Verify packages and real hosts.** Run upstream static checks in isolated
   temporary checkouts using each pinned source's own configuration. EGM's
   [test guide](https://github.com/google/elephant-goldfish-model/blob/76a453e766cc4c1db443304fce8d93254bb95dbd/TESTING.md)
   documents `pytest tests/unit` with its test dependencies. Agent-skills ships
   Node validation and test scripts; discover their exact invocation from the
   pinned workflows before running. Then prove skill discovery, sibling resource
   access, fresh reviewer isolation with a parent-only sentinel, artifact writes,
   and the complete checkpoint commit in each selected host. Native CLI tests
   and upstream package tests have not been run during this scope.
6. **Extend CI and documentation boundaries.** Keep host Markdown/link checks
   scoped to project-owned documents, validate vendor integrity separately, and
   run upstream checks in their own roots. The current docs validator traverses
   `.agents/`; full vendoring can expose upstream fixtures and relative-link
   conventions. Add regression coverage for that boundary before import. Keep
   the existing full-history `handoff` check and ordinary project tests.

Done means both imports reproduce from immutable commits, offline verification
rejects drift, the preserved legacy behavior has an explicit migration result,
selected agents resolve complete resources and one project entry point, and
tests plus a real checkpoint flow pass. Candidate SHAs alone do not satisfy it.

## Current verification and pickup

The handoff implementation passed 156 tests, including 27 checkpoint tests;
all 53 reachable commits passed history validation after the first commit.
That evidence is carried forward for this documentation-only scope. Upstream
metadata, manifests, trees, READMEs, and EGM harness/test guidance were inspected
for this scope; upstream package tests and native plugin installations were not.
Staged project docs are validated separately from an unrelated untracked
`docs/specs/_templates/` directory whose links currently fail the worktree check.

Next pickup: audit the existing `0.6.7` import and its hook configuration, then
implement the first verified vendor import and offline lock checker. The root
entry point and proposed pins are ready for that work.
