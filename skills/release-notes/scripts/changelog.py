#!/usr/bin/env python3
"""Генерация фрагмента CHANGELOG.md (Keep a Changelog) из git log по Conventional Commits.

Использование:
    changelog.py [--since <tag>] [--version X.Y.Z] [--srs docs/02-requirements.md] [--tasks tasks/]
    changelog.py --from-file <файл с выводом git log>

Формат входа (как `git log --format='%H%x1f%s%x1f%b%x1e'`): записи разделены \\x1e,
поля (sha, subject, body) — \\x1f. В --from-file допускается тот же формат.

Группировка: feat → Added, fix → Fixed, perf/refactor → Changed, revert → Removed,
security или scope `security` → Security, остальные типы (docs, test, chore, ci, build) не включаются.
Требование и задача берутся из футера `Refs: T-NNN FR-NNN` (любой порядок, можно несколько),
иначе из `tasks/T-NNN.md` (frontmatter `requirements:`), если в subject/body есть T-NNN.

Коммиты feat/fix/perf/refactor/revert без требования попадают в `### Без требования`.
Печатает фрагмент в stdout, проблемы — в stderr как `sha: message`.
exit 1 — есть коммиты без требования (или нет коммитов вовсе); exit 0 — иначе.
"""
import argparse
import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

SUBJECT = re.compile(r"^(?P<type>[a-z]+)(?:\((?P<scope>[^)]*)\))?(?P<bang>!)?:\s*(?P<desc>.+)$")
REQ = re.compile(r"\b((?:FR|NFR)-\d{3})\b")
TASK = re.compile(r"\b(T-\d{3})\b")
SECTION = {"feat": "Added", "fix": "Fixed", "perf": "Changed", "refactor": "Changed",
           "revert": "Removed", "security": "Security"}
ORDER = ["Added", "Changed", "Fixed", "Removed", "Security"]


def read_git(since):
    rng = f"{since}..HEAD" if since else "HEAD"
    out = subprocess.run(["git", "log", rng, "--format=%H%x1f%s%x1f%b%x1e"],
                         capture_output=True, text=True, check=True).stdout
    return out


def parse(raw):
    commits = []
    for rec in raw.split("\x1e"):
        rec = rec.strip("\n")
        if not rec.strip():
            continue
        parts = rec.split("\x1f")
        if len(parts) < 2:
            continue
        sha, subject = parts[0].strip(), parts[1].strip()
        body = parts[2] if len(parts) > 2 else ""
        commits.append((sha, subject, body))
    return commits


def load_srs(path):
    titles = {}
    if path and Path(path).is_file():
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.lstrip().startswith("|"):
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                if cells and REQ.fullmatch(cells[0]) and len(cells) > 1:
                    titles[cells[0]] = cells[1]
    return titles


def load_tasks(path):
    mapping = {}
    if path and Path(path).is_dir():
        for f in Path(path).glob("T-*.md"):
            text = f.read_text(encoding="utf-8")
            m = re.search(r"^requirements:\s*(.+)$", text, re.M)
            if m:
                mapping[f.stem] = REQ.findall(m.group(1))
    return mapping


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--since")
    ap.add_argument("--version", default="0.1.0")
    ap.add_argument("--srs", default="docs/02-requirements.md")
    ap.add_argument("--tasks", default="tasks")
    ap.add_argument("--from-file")
    ap.add_argument("--date", default=dt.date.today().isoformat())
    args = ap.parse_args(argv[1:])

    raw = Path(args.from_file).read_text(encoding="utf-8") if args.from_file else read_git(args.since)
    commits = parse(raw)
    if not commits:
        print("HEAD: нет коммитов в диапазоне", file=sys.stderr)
        return 1

    srs = load_srs(args.srs)
    tasks = load_tasks(args.tasks)

    sections = {s: {} for s in ORDER}  # section -> req_id -> {tasks, shas, descs}
    orphans = []
    major = minor = False
    for sha, subject, body in commits:
        m = SUBJECT.match(subject)
        if not m:
            print(f"{sha[:7]}: subject не по Conventional Commits: {subject!r}", file=sys.stderr)
            orphans.append((sha, subject))
            continue
        ctype, scope, bang, desc = m.group("type"), m.group("scope") or "", m.group("bang"), m.group("desc")
        if bang or "BREAKING CHANGE" in body:
            major = True
        if ctype == "feat":
            minor = True
        section = "Security" if (scope == "security" or ctype == "security") else SECTION.get(ctype)
        if not section:
            continue
        text = subject + "\n" + body
        reqs = sorted(set(REQ.findall(text)))
        task_ids = sorted(set(TASK.findall(text)))
        if not reqs:
            for t in task_ids:
                reqs.extend(tasks.get(t, []))
            reqs = sorted(set(reqs))
        if not reqs:
            print(f"{sha[:7]}: нет Refs с FR/NFR и задача не сопоставлена: {subject!r}", file=sys.stderr)
            orphans.append((sha, subject))
            continue
        for r in reqs:
            entry = sections[section].setdefault(r, {"tasks": set(), "shas": [], "descs": []})
            entry["tasks"].update(task_ids)
            entry["shas"].append(sha[:7])
            entry["descs"].append(desc)

    version = args.version
    if args.version == "0.1.0" and args.since:
        mv = re.match(r"v?(\d+)\.(\d+)\.(\d+)", args.since)
        if mv:
            a, b, c = map(int, mv.groups())
            if major:
                a, b, c = a + 1, 0, 0
            elif minor:
                b, c = b + 1, 0
            else:
                c += 1
            version = f"{a}.{b}.{c}"

    out = [f"## [{version}] - {args.date}"]
    for s in ORDER:
        if not sections[s]:
            continue
        out.append(f"### {s}")
        for r, e in sorted(sections[s].items()):
            title = srs.get(r) or "; ".join(dict.fromkeys(e["descs"]))
            t = ", ".join(sorted(e["tasks"])) or "задача не указана"
            out.append(f"- {r} {title} ({t}) — {', '.join(e['shas'])}")
    if orphans:
        out.append("### Без требования")
        for sha, subject in orphans:
            out.append(f"- {sha[:7]} {subject}")
    print("\n".join(out))
    return 1 if orphans else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
