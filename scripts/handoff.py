#!/usr/bin/env python3
"""Canonical checkpoint enforcement. Python 3.11+, standard library only."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile


POLICY = ".handoff.json"
STATE = ".handoff-state"
START = "<!-- handoff:context:start -->"
END = "<!-- handoff:context:end -->"
HISTORY = "<!-- handoff:history -->\n"
FIELDS = ("Work performed", "Stopping point", "Highest priority", "Next pickup", "Verification")


class Invalid(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Invalid(message)


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()


def digest(value):
    return hashlib.sha256(value).hexdigest()


def load_json(value):
    try:
        return json.loads(value)
    except (ValueError, UnicodeError) as exc:
        raise Invalid("Damaged JSON; restore the original policy/state or recover explicitly.") from exc


def policy(value):
    config = load_json(value)
    require(isinstance(config, dict) and config.get("version") == 1, "Unsupported handoff policy version.")
    require(config.get("master") == "docs/MASTER_HANDOFF.md", "The canonical master path must remain docs/MASTER_HANDOFF.md.")
    rules = config.get("filesystem", {})
    require(all(isinstance(rules.get(key), list) and all(isinstance(x, str) for x in rules[key])
                for key in ("include", "exclude")), "Filesystem inclusion/exclusion rules are required.")
    return config


def section(text, title):
    pattern = rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)"
    matches = re.findall(pattern, text, re.M | re.S)
    require(len(matches) == 1, f"Require exactly one '## {title}' section.")
    return matches[0]


def fields(text):
    result = {}
    for name in FIELDS:
        matches = re.findall(rf"^{name}:([^\n]*)$", text, re.M)
        require(len(matches) == 1, f"Require exactly one meaningful '{name}:' field per checkpoint.")
        value = matches[0].strip()
        require(len(value) >= 12 and not re.search(r"\b(TODO|TBD|FIXME|PLACEHOLDER)\b|<[^>]+>|\[insert", value, re.I),
                f"'{name}' is empty, too short, or contains a template placeholder.")
        result[name] = value
    return result


def parse(text):
    require(text.count(START) == text.count(END) == text.count(HISTORY) == 1,
            "Require one machine context block and one checkpoint history marker.")
    before, rest = text.split(START)
    generated, after = rest.split(END)
    require(START not in after and HISTORY in after, "Machine context must precede history.")
    for title in ("Current checkpoint", "Next up"):
        section(text, title)  # Check global uniqueness, including below context.
    current = fields(section(before, "Current checkpoint"))
    priorities = re.findall(r"^(\d+)\. ([^\n]+)$", section(before, "Next up"), re.M)
    require(priorities and [int(x[0]) for x in priorities] == list(range(1, len(priorities) + 1)),
            "'Next up' must be an ordered list starting at 1 without gaps.")
    require(current["Highest priority"] == priorities[0][1].strip(), "Highest priority must equal the title of Next up item 1.")
    section(text, "Checkpoint history")
    ledger = text.split(HISTORY, 1)[1]
    entries = re.split(r"(?=^### )", ledger, flags=re.M)
    require(not entries[0].strip(), "Checkpoint history must start with a dated entry.")
    entries = entries[1:]
    require(entries, "Prepend a complete dated checkpoint entry.")
    ids = set()
    previous_date = None
    for entry in entries:
        header = re.match(r"### (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) \| ([\w.-]+)\n", entry)
        require(header, "Entry header must be '### YYYY-MM-DDTHH:MM:SSZ | unique-id'.")
        try:
            date = datetime.strptime(header[1], "%Y-%m-%dT%H:%M:%SZ")
        except ValueError as exc:
            raise Invalid("Invalid checkpoint timestamp.") from exc
        require(previous_date is None or date <= previous_date, "Checkpoint history must be newest first.")
        require(header[2] not in ids, "Checkpoint IDs must be unique.")
        ids.add(header[2])
        previous_date = date
        fields(entry)
    require(current == fields(entries[0]), "Current checkpoint fields must agree with the newest entry.")
    context = load_json(generated)
    reviewed = digest((before + START + END + after).encode())
    return {"ledger": ledger, "entries": entries, "context": context, "reviewed": reviewed}


def preserve(old, new, require_new=True):
    if old and HISTORY in old:
        old_ledger = old.split(HISTORY, 1)[1]
        old_entries = re.split(r"(?=^### )", old_ledger, flags=re.M)[1:]
        cursor = 0
        for entry in old_entries:
            try:
                cursor = new["entries"].index(entry, cursor) + 1
            except ValueError as exc:
                raise Invalid("Historical entries changed or disappeared; restore them verbatim and prepend a correction.") from exc
        if require_new:
            require(new["entries"][0] not in old_entries, "Prepend a new checkpoint for this project change.")


def refresh_text(text, context):
    before, rest = text.split(START)
    _, after = rest.split(END)
    return before + START + "\n" + json.dumps(context, indent=2, sort_keys=True) + "\n" + END + after


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".handoff-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        if path.exists():
            os.chmod(temporary, path.stat().st_mode & 0o777)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class Git:
    def __init__(self, root):
        self.root = root

    def run(self, *args, optional=False):
        result = subprocess.run(["git", *args], cwd=self.root, capture_output=True)
        if result.returncode and not optional:
            raise Invalid(f"git {' '.join(args)} failed: {result.stderr.decode(errors='replace').strip()}. Fetch missing history before retrying.")
        return result.stdout if result.returncode == 0 else None

    def object(self, ref, path):
        return self.run("show", f"{ref}:{path}", optional=True) if ref else None

    def parents(self, ref):
        return self.run("show", "-s", "--format=%P", ref).decode().split()

    def head(self):
        result = self.run("rev-parse", "--verify", "HEAD", optional=True)
        return result.decode().strip() if result else None

    def snapshot(self, ref, master):
        rows = []
        for record in self.run("ls-tree", "-rz", "--full-tree", ref).split(b"\0"):
            if record:
                metadata, path = record.split(b"\t", 1)
                if path.decode() != master:
                    rows.append([path.decode(), metadata.decode()])
        return digest(encoded(rows))

    def context(self, tree, base, master, parsed):
        if base:
            self.run("cat-file", "-e", base + "^{commit}")
        recent = self.run("log", "-5", "--format=%H %s", base).decode().splitlines() if base else []
        paths = self.run("diff-tree", "--no-commit-id", "--name-only", "-r", "-z", base, tree) if base else self.run("ls-tree", "-rz", "--name-only", tree)
        return {"version": 1, "mode": "git", "prior_head": base, "recent_commits": recent,
                "changed_paths": [x.decode() for x in paths.split(b"\0") if x and x.decode() != master],
                "project_digest": self.snapshot(tree, master), "reviewed_digest": parsed["reviewed"]}

    def validate(self, tree, parents, refresh=False):
        raw = self.object(tree, POLICY)
        old_policies = [self.object(parent, POLICY) for parent in parents]
        if raw is None:
            require(not any(old_policies), "Handoff policy was removed; restore .handoff.json.")
            return None  # Legitimate history predating policy adoption.
        config = policy(raw)
        require(all(old is None or old == raw for old in old_policies), "Policy changed; versioned policy migration requires a separate implementation.")
        master = config["master"]
        value = self.object(tree, master)
        require(value is not None, "Canonical master is missing from the staged tree.")
        text = value.decode()
        if len(parents) == 1 and self.run("rev-parse", parents[0] + "^{tree}").strip() == tree.encode():
            return None  # Genuinely empty commit: no invented work.
        parsed = parse(text)
        # Carrying the exact master and project snapshot needs no invented checkpoint.
        transported = any(self.object(parent, master) == value and self.snapshot(parent, master) == self.snapshot(tree, master)
                          for parent in parents)
        for parent in parents:
            old = self.object(parent, master)
            preserve(old.decode() if old else None, parsed, require_new=not transported)
        if refresh:
            return self.context(tree, parents[0] if parents else None, master, parsed)
        context = parsed["context"]
        require(isinstance(context, dict) and context.get("mode") == "git", "Generate Git context with refresh-context and explicitly restage the master.")
        recorded_base = context.get("prior_head")
        require(recorded_base is None or isinstance(recorded_base, str) and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", recorded_base),
                "Prior HEAD must be an actual commit object ID, or null for a root checkpoint.")
        actual_base = parents[0] if parents else None
        if recorded_base != actual_base:
            source_found = False
            for source in self.run("log", "--all", "--full-history", "--format=%H", "--", master).decode().split():
                source_parents = self.parents(source)
                if (source_parents[0] if source_parents else None) != recorded_base:
                    continue
                source_tree = self.run("rev-parse", source + "^{tree}").decode().strip()
                if source_tree == tree:
                    self.validate(source_tree, source_parents)
                    source_found = True
                    break
            require(source_found, "Prior HEAD changed and no identical reviewed source commit proves transport. Fetch the source branch, or prepend a checkpoint and refresh context against the current HEAD.")
        # A squash/merge can transport a reviewed snapshot with an earlier real base.
        # Recompute all fields from that base and the actual new tree, never trust hashes alone.
        require(context == self.context(tree, recorded_base, master, parsed),
                "Stale checkpoint context; stage project changes, run refresh-context, then restage the master.")
        return context

    def staged(self, refresh=False):
        tree = self.run("write-tree").decode().strip()
        parents = [self.head()] if self.head() else []
        merge_file = self.run("rev-parse", "--git-path", "MERGE_HEAD").decode().strip()
        merge_path = self.root / merge_file
        if merge_path.exists():
            parents += merge_path.read_text().split()
        require(self.object(tree, POLICY), "Stage .handoff.json to bootstrap checkpoint enforcement.")
        context = self.validate(tree, parents, refresh)
        if refresh and context:
            master = policy(self.object(tree, POLICY))["master"]
            path = self.root / master
            working = path.read_text()
            require(parse(working)["reviewed"] == parse(self.object(tree, master).decode())["reviewed"],
                    "Master has unstaged prose; stage the reviewed prose or preserve it separately before refresh. Nothing was overwritten.")
            atomic(path, refresh_text(working, context).encode())
            print(f"Refreshed generated Git context only. Explicitly stage {master} before committing.")

    def history(self, tip, base=None):
        require(self.run("rev-parse", "--is-shallow-repository").strip() == b"false",
                "Shallow history cannot be verified; git fetch --unshallow, then retry.")
        self.run("cat-file", "-e", tip + "^{commit}")
        if base and set(base) != {"0"}:
            self.run("cat-file", "-e", base + "^{commit}")
            old_config = self.object(base, POLICY)
            if old_config:
                master = policy(old_config)["master"]
                new = self.object(tip, master)
                require(new, "Update discards published handoff history.")
                preserve(self.object(base, master).decode(), parse(new.decode()), require_new=False)
        else:
            base = None
        args = ["rev-list", "--reverse", "--topo-order", tip]
        if base:
            args += ["--not", base]
        commits = self.run(*args).decode().split()
        for commit in commits:
            try:
                self.validate(self.run("rev-parse", commit + "^{tree}").decode().strip(), self.parents(commit))
            except Invalid as exc:
                raise Invalid(f"Commit {commit}: {exc} Repair the offending unpushed commit; a later checkpoint cannot excuse it.") from exc
        print(f"Git history: validated {len(commits)} commit(s), including intermediate checkpoints.")

    def pre_push(self, data):
        for line in data.splitlines():
            require(len(line.split()) == 4, "Malformed pre-push ref update.")
            local_ref, local, remote_ref, remote = line.split()
            if set(local) == {"0"} or not remote_ref.startswith("refs/heads/"):
                continue  # Deletions and tags do not introduce branch commits.
            self.history(local, remote)


def filesystem_snapshot(root, config):
    rules = config["filesystem"]

    def excluded(relative):
        return any(fnmatch.fnmatch(relative.as_posix(), pattern) or
                   any(fnmatch.fnmatch(part, pattern) for part in relative.parts)
                   for pattern in rules["exclude"] + [STATE, ".git"])

    def unreadable(error):
        raise error

    result = {}
    for current, directories, names in os.walk(root, followlinks=False, onerror=unreadable):
        directory = Path(current)
        directories[:] = sorted(name for name in directories if not excluded((directory / name).relative_to(root)))
        # Directory symlinks are recorded as links, never followed outside the project.
        links = [name for name in directories if (directory / name).is_symlink()]
        directories[:] = [name for name in directories if name not in links]
        for name in sorted(names + links):
            path = directory / name
            relative = path.relative_to(root)
            if excluded(relative) or relative.as_posix() == config["master"]:
                continue
            if not any(fnmatch.fnmatch(relative.as_posix(), pattern) for pattern in rules["include"]):
                continue
            data = os.readlink(path).encode() if path.is_symlink() else path.read_bytes()
            result[relative.as_posix()] = {"sha256": digest(data), "kind": "link" if path.is_symlink() else "file",
                                          "executable": bool(path.lstat().st_mode & 0o111)}
    return result


@contextmanager
def state_lock(root):
    directory = root / STATE
    directory.mkdir(exist_ok=True)
    lock = directory / "lock"
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise Invalid("Filesystem checkpoint is locked. After confirming no writer is active, remove .handoff-state/lock explicitly.") from exc
    try:
        yield
    finally:
        lock.rmdir()


def baseline(root):
    path = root / STATE / "baseline.json"
    require(path.exists(), "No accepted filesystem baseline. Run init, or restore .handoff-state from backup; never silently reset it.")
    envelope = load_json(path.read_bytes())
    require(isinstance(envelope, dict) and envelope.get("version") == 1, "Unsupported or damaged filesystem baseline.")
    state = envelope.get("state")
    require(isinstance(state, dict) and envelope.get("sha256") == digest(encoded(state)), "Damaged baseline checksum; restore a verified backup explicitly.")
    require(all(key in state for key in ("id", "timestamp", "snapshot", "handoff", "policy")), "Incomplete baseline; restore a verified backup explicitly.")
    parse(state["handoff"])
    return state


def filesystem(root, command):
    config_bytes = (root / POLICY).read_bytes()
    config = policy(config_bytes)
    path = root / config["master"]
    text = path.read_text()
    parsed = parse(text)
    snapshot = filesystem_snapshot(root, config)
    state_path = root / STATE / "baseline.json"
    if command == "init":
        require(not state_path.exists(), "Baseline already exists; init cannot reset accepted history, including damaged state.")
        old = None
    else:
        old = baseline(root)
        require(old["policy"] == config_bytes.decode(), "Filesystem policy changed; restore the accepted configuration before checkpointing.")
        if old["snapshot"] == snapshot and old["handoff"] == text:
            print(f"Filesystem mode: unchanged accepted checkpoint {old['id']} (no new work fabricated).")
            return
        preserve(old["handoff"], parsed)
    changed = sorted(key for key in set(snapshot) | set(old["snapshot"] if old else {})
                     if not old or snapshot.get(key) != old["snapshot"].get(key))
    context = {"version": 1, "mode": "filesystem", "baseline_id": old["id"] if old else None,
               "baseline_timestamp": old["timestamp"] if old else None, "changed_paths": changed,
               "project_digest": digest(encoded(snapshot)), "reviewed_digest": parsed["reviewed"]}
    if command in ("refresh-context", "init"):
        text = refresh_text(text, context)
        atomic(path, text.encode())
        print("Refreshed machine-owned filesystem context only.")
        if command == "refresh-context":
            return
    else:
        require(parsed["context"] == context, "Stale filesystem context; run refresh-context after reviewing changes, then checkpoint.")
    if command == "check":
        print("Filesystem mode: pending checkpoint is complete; baseline remains unchanged until checkpoint.")
        return
    require(filesystem_snapshot(root, config) == snapshot and path.read_text() == text,
            "Files changed during checkpoint; refresh context and retry. Accepted baseline was preserved.")
    identity = re.match(r"### ([^|]+) \| ([\w.-]+)", parsed["entries"][0])
    state = {"id": identity[2], "timestamp": identity[1].strip(), "snapshot": snapshot,
             "handoff": text, "policy": config_bytes.decode()}
    # One atomic envelope contains both the baseline and previous accepted handoff.
    atomic(state_path, encoded({"version": 1, "state": state, "sha256": digest(encoded(state))}) + b"\n")
    print(f"Filesystem mode: accepted checkpoint {state['id']} at {state['timestamp']}; this is not a Git commit or CI result.")


def install_hooks(git):
    current = git.run("config", "--get", "core.hooksPath", optional=True)
    destination = Path(git.run("rev-parse", "--git-path", "handoff-hooks").decode().strip())
    if not destination.is_absolute():
        destination = git.root / destination
    destination = destination.resolve()
    previous = git.run("config", "--local", "--get", "handoff.previousHooksPath", optional=True)
    if current and Path(current.decode().strip()).resolve() == destination:
        require(previous, "Hook chain configuration is damaged; restore handoff.previousHooksPath explicitly.")
        original = Path(previous.decode().strip())
    else:
        original = Path(current.decode().strip()).expanduser() if current else Path(git.run("rev-parse", "--git-path", "hooks").decode().strip())
        if not original.is_absolute():
            original = git.root / original
        original = original.resolve()
        git.run("config", "--local", "handoff.previousHooksPath", str(original))
    destination.mkdir(exist_ok=True)
    names = {"pre-commit", "pre-push"}
    if original.exists():
        names |= {p.name for p in original.iterdir() if p.is_file() and os.access(p, os.X_OK) and not p.name.endswith(".sample")}
    for name in sorted(names):
        wrapper = destination / name
        command = [sys.executable, str(git.root / "scripts/handoff.py"), "--root", str(git.root), "hook", name]
        atomic(wrapper, ("#!/bin/sh\nexec " + shlex.join(command) + ' "$@"\n').encode())
        wrapper.chmod(0o755)
    git.run("config", "--local", "core.hooksPath", str(destination))
    print(f"Activated repository-local hooks; preserved all existing executable hooks from {original}.")


def hook(git, args):
    data = sys.stdin.buffer.read() if args[0] == "pre-push" else None
    previous = git.run("config", "--local", "--get", "handoff.previousHooksPath")
    original = Path(previous.decode().strip()) / args[0]
    if original.is_file() and os.access(original, os.X_OK):
        result = subprocess.run([str(original), *args[1:]], cwd=git.root, input=data)
        require(result.returncode == 0, f"Existing {args[0]} hook rejected the operation (exit {result.returncode}); its policy was preserved.")
    if args[0] == "pre-commit":
        git.staged()
    elif args[0] == "pre-push":
        git.pre_push(data.decode())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--mode", choices=("auto", "git", "filesystem"), default="auto")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "refresh-context", "init", "checkpoint", "install-hooks", "pre-push"):
        commands.add_parser(name)
    history = commands.add_parser("history")
    history.add_argument("--base")
    history.add_argument("--tip", default="HEAD")
    hooks = commands.add_parser("hook")
    hooks.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        git = Git(root)
        available = shutil.which("git") is not None
        valid = available and git.run("rev-parse", "--show-toplevel", optional=True)
        if args.mode == "auto":
            require(valid or not (root / ".git").exists(), "Git metadata exists but Git is unavailable or broken; recover Git or explicitly select --mode filesystem.")
        mode = args.mode if args.mode != "auto" else ("git" if valid else "filesystem")
        if mode == "filesystem":
            require(args.command in ("init", "check", "refresh-context", "checkpoint"), "This command requires Git mode.")
            if args.command == "check":
                filesystem(root, args.command)
            else:
                with state_lock(root):
                    filesystem(root, args.command)
        else:
            require(valid, "Git mode requires a valid repository and Git executable; no automatic fallback was performed.")
            require(Path(valid.decode().strip()).resolve() == root, "Run at the repository root or pass --root explicitly.")
            if args.command in ("check", "refresh-context"):
                git.staged(refresh=args.command == "refresh-context")
            elif args.command == "install-hooks":
                install_hooks(git)
            elif args.command == "hook":
                hook(git, args.arguments)
            elif args.command == "history":
                git.history(args.tip, args.base)
            elif args.command == "pre-push":
                git.pre_push(sys.stdin.read())
            else:
                raise Invalid("Git mode checkpoints are real git commits; use refresh-context, restage, then git commit.")
        return 0
    except (Invalid, OSError, UnicodeError, TypeError, KeyError) as exc:
        print(f"handoff: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
