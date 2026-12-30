#!/usr/bin/env python3
"""Puts our commits on top of the newest main when the bench step "nachziehen" reports a conflict.
Where both sides changed the same lines, main wins. Every block of ours that got lost that way is listed
at the end, so that it can be put back by hand. Run the step "nachziehen" first: it fetches the newest main."""
import re
import subprocess
import sys
import time
from pathlib import Path

SIDE = Path(__file__).resolve().parent.parent
MARK = SIDE.parent / "eingang" / "basis.txt"


def call(*args, side=SIDE):
    return subprocess.run(["git", "-c", "gc.auto=0", "-c", "core.editor=true", "-c", "core.quotepath=false", "-C", str(side), *args],
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def git(*args, side=SIDE):
    r = call(*args, side=side)
    if r.returncode:
        sys.exit("git %s: %s" % (args[0], r.stderr.decode("utf-8", "replace")[-600:]))
    return r.stdout.decode("utf-8", "replace")


def busy():
    return any((SIDE / ".git" / name).exists() for name in ("rebase-merge", "rebase-apply"))


old_base, old = MARK.read_text().strip(), git("rev-parse", "HEAD").strip()
new_base = git("rev-parse", "refs/remotes/github/main", side=SIDE.parent / "base").strip()
if new_base == old_base:
    sys.exit("Nothing to do: already on main %s. The step nachziehen fetches a newer one." % old_base[:10])
if git("status", "--porcelain", "-uno").strip():
    sys.exit("paket1 has unsaved changes. Run the step commit first.")
git("branch", "-f", time.strftime("vor-umzug-%m%d-%H%M%S"))

r = call("rebase", "-q", "-Xours", "--committer-date-is-author-date", "--onto", new_base, old_base)
for _ in range(400):  # what -Xours cannot decide: files that main deleted, moved or replaced
    if not busy():
        break
    for name in git("diff", "--name-only", "--diff-filter=U", "-z").split("\0")[:-1]:
        if call("cat-file", "-e", "HEAD:" + name).returncode == 0:
            git("checkout", "HEAD", "--", name)
        else:
            call("rm", "-q", "-f", "--", name)
    r = call("rebase", "--skip" if call("diff", "--cached", "--quiet", "HEAD").returncode == 0 else "--continue")
if busy() or git("merge-base", "HEAD", new_base).strip() != new_base:
    call("rebase", "--abort")
    git("checkout", "-q", "-f", "--detach", old)
    sys.exit("Did not work, everything is as before: " + r.stderr.decode("utf-8", "replace")[-600:])

new = git("rev-parse", "HEAD").strip()
MARK.write_text(new_base + "\n")
print("Moved %s to %s, main %s to %s" % (old[:10], new[:10], old_base[:10], new_base[:10]))

lost = 0
for name in git("diff", "--name-only", "-z", old_base, old).split("\0")[:-1]:
    patch = git("diff", "-U3", old_base, old, "--", name)
    now = call("show", new + ":" + name)
    if "\nBinary files " in patch:
        if call("diff", "--quiet", old, new, "--", name).returncode:
            print("\n=== %s: binary file, main's version is in place now" % name)
        continue
    if now.returncode:
        if "\ndeleted file" not in patch:
            print("\n=== %s: main has deleted or moved this file" % name)
        continue
    have = {ln.strip() for ln in now.stdout.decode("utf-8", "replace").split("\n")}
    for hunk in re.split(r"(?m)^(?=@@ )", patch)[1:]:
        lines = hunk.rstrip("\n").split("\n")
        plus = [ln[1:].strip() for ln in lines if ln.startswith("+") and len(ln.strip()) > 4]
        minus = [ln[1:].strip() for ln in lines if ln.startswith("-") and len(ln.strip()) > 4]
        gone = [ln for ln in plus if ln not in have]
        if gone or (minus and not plus and all(ln in have for ln in minus)):
            lost += 1
            print("\n=== %s: %d of %d new lines are missing" % (name, len(gone), len(plus)))
            print("\n".join(lines[:90]))
print("\n%d blocks to put back by hand" % lost)
