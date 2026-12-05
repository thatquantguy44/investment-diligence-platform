"""Exercise checkpoint boundaries with real repositories and hook processes."""
import json
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/handoff.py"
FIELDS = (
    "Work performed: Implemented the bounded fixture change.\n"
    "Stopping point: Fixture change is ready for review.\n"
    "Highest priority: Review the fixture change\n"
    "Next pickup: Inspect the fixture diff and run the fixture checks.\n"
    "Verification: Checked the fixture manually; live sources were not run.\n"
)


def run(root, *args, ok=True, env=None, input=None):
    result = subprocess.run(args, cwd=root, env=env, input=input, text=True, capture_output=True)
    if ok:
        assert result.returncode == 0, result.stdout + result.stderr
    else:
        assert result.returncode != 0, result.stdout + result.stderr
    return result


def git(root, *args, **kwargs):
    return run(root, "git", *args, **kwargs)


def cli(root, *args, **kwargs):
    return run(root, sys.executable, str(SCRIPT), "--root", str(root), *args, **kwargs)


def entry(root, identity="fixture-1", fields=FIELDS):
    master = root / "docs/MASTER_HANDOFF.md"
    history = ""
    if master.exists() and "<!-- handoff:history -->\n" in master.read_text():
        history = master.read_text().split("<!-- handoff:history -->\n", 1)[1]
    master.parent.mkdir(exist_ok=True)
    master.write_text(
        "# Master Handoff\n\n## Current checkpoint\n\n" + fields
        + "\n## Next up\n\n1. Review the fixture change\n\n"
        + "<!-- handoff:context:start -->\n{}\n<!-- handoff:context:end -->\n\n"
        + "## Checkpoint history\n\n<!-- handoff:history -->\n"
        + f"### 2026-12-05T17:00:00Z | {identity}\n\n" + fields + "\n" + history
    )


@pytest.fixture
def repo(tmp_path, monkeypatch):
    # Isolate the real user's author and LFS hooks from disposable test repos.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    git(tmp_path, "init", "-b", "main")
    git(tmp_path, "config", "user.name", "Fixture Author")
    git(tmp_path, "config", "user.email", "fixture@example.test")
    (tmp_path / "prior-hooks").mkdir()
    git(tmp_path, "config", "core.hooksPath", str(tmp_path / "prior-hooks"))
    (tmp_path / "old.txt").write_text("pre-policy history\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "pre-policy fixture")
    shutil.copy(ROOT / ".handoff.json", tmp_path)
    (tmp_path / "scripts").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts/handoff.py")
    entry(tmp_path)
    return tmp_path


def checkpoint(repo, identity="fixture-1"):
    if f"| {identity}\n" not in (repo / "docs/MASTER_HANDOFF.md").read_text():
        entry(repo, identity)
    git(repo, "add", ".")
    cli(repo, "refresh-context")
    git(repo, "add", "docs/MASTER_HANDOFF.md")
    cli(repo, "check")
    git(repo, "commit", "-m", identity)
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def test_real_hook_partial_staging_and_refresh(repo):
    cli(repo, "install-hooks")
    checkpoint(repo)
    (repo / "old.txt").write_text("staged change\n")
    git(repo, "add", "old.txt")
    git(repo, "commit", "-m", "missing checkpoint", ok=False)
    entry(repo, "fixture-2")
    git(repo, "add", "docs/MASTER_HANDOFF.md")
    cli(repo, "refresh-context")
    # Refresh never stages, and later unstaged prose survives.
    cli(repo, "check", ok=False)
    git(repo, "add", "docs/MASTER_HANDOFF.md")
    master = repo / "docs/MASTER_HANDOFF.md"
    master.write_text(master.read_text().replace("Fixture change is ready", "Unstaged prose is ready", 1))
    (repo / "old.txt").write_text("unstaged change\n")
    cli(repo, "check")
    git(repo, "commit", "-m", "valid staged checkpoint")
    assert "Unstaged prose" in master.read_text()


@pytest.mark.parametrize("replacement", ["", "TODO", "TBD", "<describe work>"])
def test_rejects_empty_and_placeholder_fields(repo, replacement):
    entry(repo, fields=FIELDS.replace("Implemented the bounded fixture change.", replacement))
    git(repo, "add", ".")
    cli(repo, "refresh-context", ok=False)


@pytest.mark.parametrize("mutation", ["priority", "pickup", "duplicate", "late-duplicate", "history", "stale"])
def test_rejects_inconsistent_and_rewritten_checkpoints(repo, mutation):
    checkpoint(repo)
    entry(repo, "fixture-2")
    master = repo / "docs/MASTER_HANDOFF.md"
    text = master.read_text()
    if mutation == "priority":
        text = text.replace("1. Review the fixture change", "1. Ship something else")
    elif mutation == "pickup":
        text = text.replace("Next pickup: Inspect", "Next pickup: Rework", 1)
    elif mutation == "duplicate":
        text = text.replace("## Current checkpoint", "## Current checkpoint\n\n## Current checkpoint")
    elif mutation == "late-duplicate":
        text = text.replace("## Checkpoint history", "## Current checkpoint\n\n" + FIELDS + "\n## Checkpoint history")
    elif mutation == "history":
        text = text.replace("fixture-1", "rewritten-fixture")
    master.write_text(text)
    git(repo, "add", ".")
    if mutation == "stale":
        cli(repo, "refresh-context")
        git(repo, "add", "docs/MASTER_HANDOFF.md")
        (repo / "late.txt").write_text("late staged content")
        git(repo, "add", "late.txt")
        cli(repo, "check", ok=False)
    else:
        cli(repo, "refresh-context", ok=False)


def test_existing_hooks_are_preserved(repo):
    prior = repo / "prior-hooks/pre-commit"
    prior.write_text("#!/bin/sh\nprintf preserved > hook-ran\nexit 23\n")
    prior.chmod(0o755)
    cli(repo, "install-hooks")
    cli(repo, "install-hooks")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "rejected by existing policy", ok=False)
    assert (repo / "hook-ran").read_text() == "preserved"


def test_bypassed_intermediate_commit_and_multiple_push_refs(repo, tmp_path):
    good = checkpoint(repo)
    (repo / "bad.txt").write_text("bypassed checkpoint")
    git(repo, "add", "bad.txt")
    git(repo, "commit", "-m", "invalid intermediate")
    checkpoint(repo, "fixture-2")
    tip = git(repo, "rev-parse", "HEAD").stdout.strip()
    cli(repo, "history", "--base", good, "--tip", tip, ok=False)
    zeros = "0" * 40
    data = f"refs/heads/good {good} refs/heads/good {zeros}\nrefs/heads/bad {tip} refs/heads/bad {zeros}\n"
    cli(repo, "pre-push", input=data, ok=False)


def test_force_rewind_unknown_remote_and_tag_deletion(repo):
    first = checkpoint(repo)
    second = checkpoint(repo, "fixture-2")
    cli(repo, "history", "--base", second, "--tip", first, ok=False)
    cli(repo, "history", "--base", "f" * 40, "--tip", second, ok=False)
    zeros = "0" * 40
    cli(repo, "pre-push", input=f"(delete) {zeros} refs/heads/old {second}\nrefs/tags/v1 {second} refs/tags/v1 {zeros}\n")


def test_root_empty_commit_and_shallow_history(repo, tmp_path):
    git(repo, "checkout", "--orphan", "root-policy")
    first = checkpoint(repo)
    cli(repo, "history", "--tip", first)
    cli(repo, "install-hooks")
    git(repo, "commit", "--allow-empty", "-m", "empty checkpoint requires no fictional work")
    cli(repo, "history", "--tip", "HEAD")
    shallow = tmp_path / "shallow-clone"
    git(repo, "clone", "--depth=1", "--no-local", str(repo), str(shallow))
    cli(shallow, "history", "--tip", "HEAD", ok=False)


def test_unchanged_merge_and_squash_transport(repo):
    checkpoint(repo)
    git(repo, "branch", "integration")
    git(repo, "switch", "-c", "feature")
    checkpoint(repo, "feature-entry")
    git(repo, "switch", "integration")
    git(repo, "merge", "--no-ff", "feature", "-m", "transport complete checkpoint")
    cli(repo, "history", "--tip", "HEAD")
    git(repo, "switch", "main")
    git(repo, "merge", "--squash", "feature")
    cli(repo, "check")
    git(repo, "commit", "-m", "transport squash checkpoint")
    cli(repo, "history", "--tip", "HEAD")


def test_integration_changes_need_fresh_context(repo):
    checkpoint(repo)
    git(repo, "branch", "target")
    git(repo, "switch", "-c", "feature")
    checkpoint(repo, "feature-entry")
    git(repo, "switch", "target")
    (repo / "integrated.txt").write_text("integration changes project snapshot")
    git(repo, "add", "integrated.txt")
    git(repo, "merge", "--squash", "feature")
    cli(repo, "check", ok=False)
    checkpoint(repo, "integration-entry")
    cli(repo, "history", "--tip", "HEAD")


def test_divergent_merge_preserves_both_parent_histories(repo):
    checkpoint(repo)
    git(repo, "branch", "right")
    checkpoint(repo, "left-entry")
    left = (repo / "docs/MASTER_HANDOFF.md").read_text()
    git(repo, "switch", "right")
    checkpoint(repo, "right-entry")
    right = (repo / "docs/MASTER_HANDOFF.md").read_text()
    git(repo, "merge", "--no-ff", "--no-commit", "main", ok=False)
    master = repo / "docs/MASTER_HANDOFF.md"
    master.write_text(right)
    entry(repo, "integration-entry")
    first_header = "### 2026-12-05T17:00:00Z | fixture-1\n"
    left_entry = left.split("<!-- handoff:history -->\n")[1].split(first_header)[0]
    master.write_text(master.read_text().replace(first_header, left_entry + first_header))
    checkpoint(repo, "integration-entry")
    cli(repo, "history", "--tip", "HEAD")


def test_policy_removal_and_unstaged_prose_are_rejected(repo):
    checkpoint(repo)
    (repo / ".handoff.json").unlink()
    git(repo, "add", "-u")
    cli(repo, "check", ok=False)
    git(repo, "restore", "--staged", "--worktree", ".handoff.json")
    entry(repo, "fixture-2")
    git(repo, "add", "docs/MASTER_HANDOFF.md")
    master = repo / "docs/MASTER_HANDOFF.md"
    master.write_text(master.read_text().replace("Fixture change is ready", "Unstaged prose is ready", 1))
    before = master.read_bytes()
    cli(repo, "refresh-context", ok=False)
    assert master.read_bytes() == before


def test_changed_head_requires_refresh_without_a_transport_source(repo):
    first = checkpoint(repo)
    entry(repo, "fixture-2")
    git(repo, "add", "docs/MASTER_HANDOFF.md")
    cli(repo, "refresh-context")
    git(repo, "add", "docs/MASTER_HANDOFF.md")
    tree = git(repo, "rev-parse", "HEAD^{tree}").stdout.strip()
    advanced = git(repo, "commit-tree", tree, "-p", first, input="advance HEAD independently\n").stdout.strip()
    git(repo, "update-ref", "HEAD", advanced, first)
    cli(repo, "check", ok=False)
    cli(repo, "refresh-context")
    git(repo, "add", "docs/MASTER_HANDOFF.md")
    cli(repo, "check")


def test_actual_pre_push_hook_rejects_bypassed_commit(repo, tmp_path):
    checkpoint(repo)
    bare = tmp_path / "remote.git"
    git(repo, "init", "--bare", str(bare))
    git(repo, "remote", "add", "local-fixture", str(bare))
    # Verify the old pre-push sees the same ref input as the new checker.
    previous = repo / "prior-hooks/pre-push"
    previous.write_text("#!/bin/sh\ncat > previous-push-input\n")
    previous.chmod(0o755)
    cli(repo, "install-hooks")
    git(repo, "push", "local-fixture", "main")
    assert "refs/heads/main" in (repo / "previous-push-input").read_text()
    (repo / "bad.txt").write_text("missing checkpoint")
    git(repo, "add", "bad.txt")
    git(repo, "-c", "core.hooksPath=prior-hooks", "commit", "-m", "bypassed intermediate")
    result = git(repo, "push", "local-fixture", "main", ok=False)
    assert "Prepend a new checkpoint" in result.stderr


def test_multiple_refs_processes_valid_then_invalid_branch(repo, tmp_path):
    good = checkpoint(repo)
    git(repo, "branch", "good", good)
    (repo / "bad.txt").write_text("missing checkpoint")
    git(repo, "add", "bad.txt")
    git(repo, "commit", "-m", "bypassed intermediate")
    bare = tmp_path / "multiple.git"
    git(repo, "init", "--bare", str(bare))
    cli(repo, "install-hooks")
    git(repo, "push", str(bare), "good", "main", ok=False)
    assert not git(repo, "--git-dir", str(bare), "for-each-ref").stdout.strip()


def test_filesystem_without_git_and_baseline_recovery(tmp_path):
    shutil.copy(ROOT / ".handoff.json", tmp_path)
    entry(tmp_path)
    env = dict(os.environ, PATH="/git-is-unavailable")
    cli(tmp_path, "--mode", "filesystem", "init", env=env)
    baseline = tmp_path / ".handoff-state/baseline.json"
    accepted = baseline.read_bytes()
    cli(tmp_path, "--mode", "filesystem", "check", env=env)
    assert baseline.read_bytes() == accepted
    (tmp_path / "new.txt").write_text("one")
    cli(tmp_path, "--mode", "filesystem", "check", env=env, ok=False)
    entry(tmp_path, "fixture-2")
    cli(tmp_path, "--mode", "filesystem", "refresh-context", env=env)
    (tmp_path / "new.txt").write_text("two")
    cli(tmp_path, "--mode", "filesystem", "checkpoint", env=env, ok=False)
    assert baseline.read_bytes() == accepted
    cli(tmp_path, "--mode", "filesystem", "refresh-context", env=env)
    cli(tmp_path, "--mode", "filesystem", "checkpoint", env=env)
    assert json.loads(baseline.read_text())["version"] == 1
    (tmp_path / ".data").mkdir()
    (tmp_path / ".data/ignored").write_text("excluded")
    cli(tmp_path, "--mode", "filesystem", "check", env=env)
    (tmp_path / "new.txt").rename(tmp_path / "renamed.txt")
    cli(tmp_path, "--mode", "filesystem", "check", env=env, ok=False)
    entry(tmp_path, "fixture-3")
    cli(tmp_path, "--mode", "filesystem", "refresh-context", env=env)
    cli(tmp_path, "--mode", "filesystem", "checkpoint", env=env)
    (tmp_path / "renamed.txt").unlink()
    entry(tmp_path, "fixture-4")
    cli(tmp_path, "--mode", "filesystem", "refresh-context", env=env)
    cli(tmp_path, "--mode", "filesystem", "checkpoint", env=env)
    baseline.write_text("damaged")
    cli(tmp_path, "--mode", "filesystem", "check", env=env, ok=False)
    cli(tmp_path, "--mode", "filesystem", "init", env=env, ok=False)


def test_filesystem_inclusion_history_and_readonly_check(tmp_path):
    config = json.loads((ROOT / ".handoff.json").read_text())
    config["filesystem"]["include"] = ["*.txt", "docs/**", ".handoff.json"]
    (tmp_path / ".handoff.json").write_text(json.dumps(config))
    (tmp_path / "tracked.txt").write_text("baseline")
    entry(tmp_path)
    cli(tmp_path, "--mode", "filesystem", "check", ok=False)
    assert not (tmp_path / ".handoff-state").exists()
    cli(tmp_path, "--mode", "filesystem", "init")
    (tmp_path / "excluded.bin").write_bytes(b"not included")
    cli(tmp_path, "--mode", "filesystem", "check")
    state = tmp_path / ".handoff-state/baseline.json"
    before = state.stat().st_mtime_ns, state.read_bytes()
    entry(tmp_path, "fixture-2")
    master = tmp_path / "docs/MASTER_HANDOFF.md"
    master.write_text(master.read_text().replace("fixture-1", "rewritten"))
    cli(tmp_path, "--mode", "filesystem", "refresh-context", ok=False)
    assert (state.stat().st_mtime_ns, state.read_bytes()) == before
    assert not (tmp_path / ".handoff-state/lock").exists()


def test_failed_atomic_acceptance_preserves_baseline(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("handoff", SCRIPT)
    handoff = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(handoff)
    shutil.copy(ROOT / ".handoff.json", tmp_path)
    entry(tmp_path)
    handoff.filesystem(tmp_path, "init")
    path = tmp_path / ".handoff-state/baseline.json"
    before = path.read_bytes()
    entry(tmp_path, "fixture-2")
    (tmp_path / "changed.txt").write_text("change")
    handoff.filesystem(tmp_path, "refresh-context")

    def fail_replace(source, target):
        raise OSError("simulated interrupted replacement")

    with monkeypatch.context() as patch:
        patch.setattr(handoff.os, "replace", fail_replace)
        with pytest.raises(OSError, match="interrupted"):
            with handoff.state_lock(tmp_path):
                handoff.filesystem(tmp_path, "checkpoint")
    assert path.read_bytes() == before
    assert sorted(p.name for p in path.parent.iterdir()) == ["baseline.json"]
    handoff.filesystem(tmp_path, "checkpoint")


def test_auto_mode_does_not_bypass_broken_git(tmp_path):
    shutil.copy(ROOT / ".handoff.json", tmp_path)
    entry(tmp_path)
    (tmp_path / ".git").mkdir()
    env = dict(os.environ, PATH="/git-is-unavailable")
    cli(tmp_path, "init", env=env, ok=False)
    assert not (tmp_path / ".handoff-state").exists()


def test_filesystem_unreadable_directories_fail_closed(tmp_path):
    spec = importlib.util.spec_from_file_location("handoff", SCRIPT)
    handoff = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(handoff)
    config = json.loads((ROOT / ".handoff.json").read_text())
    blocked = tmp_path / "unreadable"
    blocked.mkdir()
    (blocked / "hidden.txt").write_text("included project content")
    blocked.chmod(0)
    try:
        with pytest.raises(PermissionError):
            handoff.filesystem_snapshot(tmp_path, config)
    finally:
        blocked.chmod(0o700)
