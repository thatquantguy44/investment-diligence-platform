# Canonical handoff workflow

`docs/MASTER_HANDOFF.md` owns current status, completed work, stopping point,
verification, ordered priorities, and the next actionable pickup. Start by
reading its current checkpoint and newest history entry. Humans own the prose
and priorities. Specifications own requirements and contracts. Local handoffs
and roadmaps defer to the master's project ordering.

The checker enforces integrity, freshness, and consistency. Humans remain
responsible for truthful summaries, verification claims, and priority decisions.

## Modes

Run commands at the project root with Python 3.11 or newer; no third-party
packages are needed. Auto mode selects Git when Git is available and this is a
valid repository, otherwise filesystem mode. Damaged or inaccessible Git
metadata requires recovery or an explicit `--mode filesystem` selection;
validation errors never trigger a fallback. Use filesystem mode for an export
without Git, including a machine where Git is unavailable. It does not satisfy
Git commit, push, or CI requirements.

## Write a checkpoint

Maintain exactly one `## Current checkpoint` section with five single-line
fields: `Work performed`, `Stopping point`, `Highest priority`, `Next pickup`,
and `Verification`. Use meaningful sentences; empty values and template
placeholders fail. An inactive pickup needs an explanation, for example
`Next pickup: No active work remains; wait for the next scoped request.`

Maintain a numbered `## Next up` list starting at 1 with no gaps. The highest
priority field must equal the complete title of item 1. Priorities may remain
unchanged; explain that reaffirmation in work performed or stopping point.

Under `## Checkpoint history`, immediately after the history marker, prepend
an entry with header `### YYYY-MM-DDTHH:MM:SSZ | unique-id` (UTC timestamp) and
the same five fields as current state. Existing entries must remain byte-for-byte
intact and in their prior relative order. Correct mistakes in a new entry.
Use a timestamp at least as recent as the previous entry and a unique ID.
Keep generated context above history, between the context markers.

## Git commands

Activate hooks once per clone, then follow this order for every nonempty
commit (code, tests, configuration, tooling, or documentation):

```bash
python3 scripts/handoff.py install-hooks
# Edit the current checkpoint, Next up, and prepend a complete entry.
git add <intended-project-files> docs/MASTER_HANDOFF.md
python3 scripts/handoff.py refresh-context
git add docs/MASTER_HANDOFF.md
python3 scripts/handoff.py check
git diff --cached --check
git commit -m 'type: describe the change'
python3 scripts/handoff.py history --tip HEAD
```

Use actual paths in place of the example `git add` argument. Refresh reads the
index and actual Git objects. It records the real prior HEAD, recent commits,
changed project paths, a staged project snapshot digest, and a reviewed prose
digest. The master is excluded from the project digest to avoid circular
hashes; its reviewed content is hashed separately. File paths, Git modes, and
blob/object identities contribute to the project digest. The containing
commit cannot include its own SHA: use `git log -- docs/MASTER_HANDOFF.md` to
identify the enclosing checkpoint, and record actual preceding commits.

Refresh updates only generated context, never stages files, and refuses to
overwrite unstaged handoff prose. Stage reviewed prose first, or save it
separately and reapply it. Unstaged project changes do not affect validation;
partial staging is supported. Staging more content after refresh makes the
context stale: refresh and explicitly restage the master again. Genuinely empty
commits need no invented entry.

Hook installation saves the active hook directory in repository-local
`handoff.previousHooksPath`, writes wrappers under the Git metadata directory's
`handoff-hooks`, and changes only this clone's `core.hooksPath`. Existing
executable hooks, including author, commit-message, and LFS checks, run first
and retain their arguments, exit failures, and push input. Installation is
idempotent. Hooks added to the prior directory later require reinstalling the
wrappers. To restore the prior hook configuration, set local `core.hooksPath`
to the saved `handoff.previousHooksPath` value. Do not remove existing checks.

## History and recovery

Pre-push checks every outgoing branch commit for every pushed branch ref.
New branches validate all reachable history, skipping legitimate commits
predating `.handoff.json`. Root commits are supported. Deletions and tag-only
updates introduce no branch commits and are skipped. Force updates must retain
every published checkpoint entry; a rewind that discards them fails. Unknown
remote objects require fetching the exact remote history. Shallow clones require
`git fetch --unshallow`. Missing history is never guessed.

Run the equivalent explicitly with:

```bash
python3 scripts/handoff.py history --base <known-base-sha> --tip HEAD
```

An invalid intermediate commit must itself be repaired before publication;
adding a valid tip does not excuse it. For unpushed work, edit/rebase the
offending commits, regenerate context, and review the resulting history. Do
not rewrite published history merely to silence validation.

Merge and squash may carry a complete checkpoint and unchanged project
snapshot. When its recorded prior HEAD differs from the integration parent,
an existing ref-reachable source commit must prove the identical complete tree
and the recorded first parent; that source checkpoint is validated too. Its
source branch and prior commit must remain available so context can be
recomputed from actual objects. When integration changes any project content,
prepend a new entry, refresh, and restage. Merges must retain entries from
every parent; combine divergent ledgers without editing individual entries,
keep dates ordered, and prepend the integration checkpoint. Fetch missing
source-branch refs and objects before validating a transported squash snapshot.

The version-1 policy is immutable after adoption. Changing the canonical path
or exclusions needs an explicit policy migration implementation, never a
silent reset. Restore accidental policy changes from accepted history.

## Filesystem commands and recovery

The filesystem snapshot uses `.handoff.json` inclusion/exclusion rules,
relative paths, content hashes, file/link types, and executable bits. It never
follows symlinks and fails on unreadable included directories/files. Generated `.handoff-state`, Git metadata, dependencies, build
outputs, local runtime data, and documented local secrets are excluded. Git
mode instead validates every tracked/staged path, including ignored files
that were explicitly staged.

```bash
python3 scripts/handoff.py --mode filesystem init
# After editing project files and writing a new complete checkpoint:
python3 scripts/handoff.py --mode filesystem refresh-context
python3 scripts/handoff.py --mode filesystem check
python3 scripts/handoff.py --mode filesystem checkpoint
```

`init` explicitly accepts the first reviewed baseline and generates its
machine context. It refuses to overwrite any existing baseline, including a
damaged one. `check` is read-only: unchanged content passes, changed content
requires a complete new checkpoint with current context. A valid pending
checkpoint passes without advancing the baseline. `checkpoint` alone advances
an existing baseline. Unchanged checkpoints are no-ops, with no fabricated work.

`.handoff-state/baseline.json` is a versioned, checksummed envelope containing
the accepted file snapshot, checkpoint ID/timestamp, policy, and accepted
master snapshot. The old accepted handoff remains available throughout
validation of its successor. A writer lock prevents concurrent checkpoint
commands, files are rechecked before acceptance, and a flushed temporary file
is atomically replaced. Failed validation/replacement retains the previous
baseline; temporary files are cleaned up. Keep a backup of accepted state.

Missing/damaged/incompatible state is an error. Restore a verified backup of
the envelope and matching project files. If no backup exists, an operator
must explicitly move the damaged state aside, investigate and document the
lost continuity, then initialize a new baseline; this cannot prove lost history.
A stale `.handoff-state/lock` requires confirming no writer is active before
explicit removal. External editors are not locked; filesystem operations are
validated at command time, not continuously, and a change after acceptance
will be caught by the next check.

## Verification and CI

Run the repository checks listed in [the agent workflow](CONTRIBUTING_AGENT_WORKFLOW.md).
`python3 -m pytest tests/test_handoff.py -q` exercises disposable real Git repos,
hook processes, filesystem exports without Git, and failure recovery. The
existing `validate-docs` command validates local document links and spec layout;
there is no configured rendered documentation site or strict site build here.

GitHub Actions `quality` retains the existing validation job and adds a
full-history `handoff` job for push and pull-request events. Administrators
should require the **handoff** check in branch protection alongside the existing
**validate** check. Branch protection is not changed automatically. Local
hooks require activation and can be bypassed; CI catches invalid outgoing
intermediate commits when it runs. CI does not prevent a remote force update
before it happens, and repository administrators must protect published refs.
This task runs CI-equivalent commands locally; a remote CI result is separate.
