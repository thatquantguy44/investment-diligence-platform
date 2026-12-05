## Change

Describe the problem and resulting behavior.

## Verification

- [ ] Report checks actually run and any remaining limitations.
- [ ] Update the current checkpoint and prepend an immutable entry in `docs/MASTER_HANDOFF.md` for every nonempty commit.
- [ ] Stage project changes, run `python3 scripts/handoff.py refresh-context`, and explicitly restage the master.
- [ ] Confirm `python3 scripts/handoff.py history --tip HEAD` passes for intermediate commits too.
- [ ] Keep specifications authoritative for contracts and local roadmaps subordinate to the master's priority order.
