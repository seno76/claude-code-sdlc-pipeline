#!/usr/bin/env python3
"""DAG задач: циклы, пересечение файлов параллельных ready-задач, критический путь, mermaid.

Использование: dep_graph.py <tasks/> [--all]
  --all  включать done/superseded задачи в граф (по умолчанию они остаются узлами, но
         считаются завершёнными и не участвуют в проверке пересечений).
Читает frontmatter (id, status, depends_on, estimate_h) и раздел «## Файлы» каждого tasks/T-*.md.
Ошибки — `file:line: message`, exit 1. Иначе печатает критический путь, параллельные ready-задачи
и mermaid-граф для docs/04-plan.md, exit 0.
"""
import os
import re
import sys

DONE = {"done", "superseded"}
INTEGRATION_POINT_RE = re.compile(r"точка интеграции", re.I)


def parse_list(val):
    val = val.strip()
    if val in ("", "[]", "null", "~"):
        return []
    if val.startswith("[") and val.endswith("]"):
        return [x.strip().strip("'\"") for x in val[1:-1].split(",") if x.strip()]
    return [val.strip("'\"")]


def parse_task(path):
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    if not lines or lines[0].strip() != "---":
        return None, [f"{path}:1: нет frontmatter"]
    fm, end, errors = {}, None, []
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
        m = re.match(r"^([a-z_]+):\s*(.*)$", lines[i])
        if m:
            fm[m.group(1)] = (m.group(2).strip(), i + 1)
    if end is None:
        return None, [f"{path}:1: frontmatter не закрыт"]
    files, in_files, files_line = [], False, 0
    for i in range(end + 1, len(lines)):
        l = lines[i]
        if l.startswith("## "):
            in_files = l.strip() == "## Файлы"
            if in_files:
                files_line = i + 1
            continue
        if in_files and re.match(r"^\s*[-*]\s+\S", l):
            item = re.sub(r"^\s*[-*]\s+", "", l).strip()
            if INTEGRATION_POINT_RE.search(item):
                continue
            p = item.split("(")[0].split(":")[0].strip()
            if p:
                files.append(p)
    tid = fm.get("id", ("", 0))[0]
    if not re.match(r"^T-\d{3,}$", tid):
        errors.append(f"{path}:{fm.get('id', ('', 1))[1]}: id «{tid}» не вида T-NNN")
    try:
        est = float(fm.get("estimate_h", ("0", 0))[0])
    except ValueError:
        est = 0.0
        errors.append(f"{path}:{fm['estimate_h'][1]}: estimate_h не число")
    task = {
        "id": tid,
        "path": path,
        "status": fm.get("status", ("", 0))[0],
        "deps": parse_list(fm.get("depends_on", ("[]", 0))[0]),
        "deps_line": fm.get("depends_on", ("", 1))[1],
        "est": est,
        "files": files,
        "files_line": files_line or 1,
    }
    return task, errors


def find_cycle(tasks):
    """Возвращает список id цикла или None (DFS с цветами)."""
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {t: WHITE for t in tasks}
    stack = []

    def dfs(u):
        color[u] = GRAY
        stack.append(u)
        for v in tasks[u]["deps"]:
            if v not in tasks:
                continue
            if color[v] == GRAY:
                return stack[stack.index(v):] + [v]
            if color[v] == WHITE:
                c = dfs(v)
                if c:
                    return c
        stack.pop()
        color[u] = BLACK
        return None

    for t in sorted(tasks):
        if color[t] == WHITE:
            c = dfs(t)
            if c:
                return c
    return None


def topo(tasks):
    indeg = {t: 0 for t in tasks}
    children = {t: [] for t in tasks}
    for t, d in tasks.items():
        for dep in d["deps"]:
            if dep in tasks:
                indeg[t] += 1
                children[dep].append(t)
    order, q = [], sorted(t for t, n in indeg.items() if n == 0)
    while q:
        u = q.pop(0)
        order.append(u)
        for v in sorted(children[u]):
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    return order, children


def critical_path(tasks, order):
    dist, prev = {}, {}
    for t in order:
        best, bp = 0.0, None
        for dep in tasks[t]["deps"]:
            if dep in tasks and dist.get(dep, 0) > best:
                best, bp = dist[dep], dep
        dist[t] = best + tasks[t]["est"]
        prev[t] = bp
    if not dist:
        return [], 0.0
    end = max(dist, key=lambda k: (dist[k], k))
    path = []
    while end:
        path.append(end)
        end = prev[end]
    return list(reversed(path)), dist[path[0]] if path else 0.0


def waves(tasks, order):
    level = {}
    for t in order:
        level[t] = 1 + max((level[d] for d in tasks[t]["deps"] if d in tasks), default=0)
    out = {}
    for t, lv in level.items():
        out.setdefault(lv, []).append(t)
    return [sorted(out[k]) for k in sorted(out)]


def main():
    args = sys.argv[1:]
    show_all = "--all" in args
    args = [a for a in args if a != "--all"]
    if len(args) != 1 or not os.path.isdir(args[0]):
        print("usage: dep_graph.py <tasks/> [--all]")
        return 2
    tdir = args[0]
    tasks, errors = {}, []
    for n in sorted(os.listdir(tdir)):
        if re.match(r"^T-\d{3,}.*\.md$", n):
            t, errs = parse_task(os.path.join(tdir, n))
            errors += errs
            if t and t["id"]:
                if t["id"] in tasks:
                    errors.append(f"{t['path']}:1: дубликат id {t['id']} (также в {tasks[t['id']]['path']})")
                tasks[t["id"]] = t
    if not tasks:
        print(f"{tdir}:0: нет задач T-NNN*.md")
        return 1

    for t in tasks.values():
        for d in t["deps"]:
            if d not in tasks:
                errors.append(f"{t['path']}:{t['deps_line']}: depends_on ссылается на несуществующую задачу {d}")
            elif d == t["id"]:
                errors.append(f"{t['path']}:{t['deps_line']}: задача зависит от себя")
        if t["status"] in DONE:
            for d in t["deps"]:
                if d in tasks and tasks[d]["status"] not in DONE:
                    errors.append(f"{t['path']}:{t['deps_line']}: {t['id']} done, но зависимость {d} в статусе {tasks[d]['status']}")

    cycle = find_cycle(tasks)
    if cycle:
        first = tasks[cycle[0]]
        errors.append(f"{first['path']}:{first['deps_line']}: цикл зависимостей: {' → '.join(cycle)}")
        for e in errors:
            print(e)
        print(f"{len(errors)} problem(s)")
        return 1

    order, children = topo(tasks)

    # параллельные ready-задачи: ready и все deps done
    ready_now = sorted(
        t for t, d in tasks.items()
        if d["status"] == "ready" and all(tasks[x]["status"] in DONE for x in d["deps"] if x in tasks)
    )
    # задачи, которые могут идти параллельно (нет пути между ними) среди не-done: проверка пересечения файлов
    ancestors = {}
    for t in order:
        anc = set()
        for d in tasks[t]["deps"]:
            if d in tasks:
                anc.add(d)
                anc |= ancestors[d]
        ancestors[t] = anc
    active = [t for t in order if tasks[t]["status"] not in DONE]
    for i, a in enumerate(active):
        for b in active[i + 1:]:
            if b in ancestors[a] or a in ancestors[b]:
                continue
            common = sorted(set(tasks[a]["files"]) & set(tasks[b]["files"]))
            if common:
                errors.append(
                    f"{tasks[a]['path']}:{tasks[a]['files_line']}: {a} и {b} могут идти параллельно, но пересекаются по файлам: {', '.join(common)} — добавь depends_on или разнеси по файлам"
                )

    for e in errors:
        print(e)
    if errors:
        print(f"{len(errors)} problem(s)")
        return 1

    cp, hours = critical_path(tasks, order)
    print(f"Critical path: {' → '.join(cp)} ({hours:g} h)")
    print(f"Parallel ready now: {', '.join(ready_now) if ready_now else '(none)'}")
    wv = waves(tasks, order)
    for i, w in enumerate(wv, 1):
        mx = max(tasks[t]["est"] for t in w)
        print(f"Wave {i}: {', '.join(w)} (max {mx:g} h)")

    cpset = set(cp)
    print()
    print("```mermaid")
    print("flowchart LR")
    for t in order:
        d = tasks[t]
        if not show_all and d["status"] in DONE:
            label = f"{t} ✓"
        else:
            label = f"{t}: {d['est']:g}h"
        print(f'  {t.replace("-", "_")}["{label}"]')
    for t in order:
        for dep in tasks[t]["deps"]:
            if dep in tasks:
                print(f"  {dep.replace('-', '_')} --> {t.replace('-', '_')}")
    print("  classDef critical fill:#f9d,stroke:#c36,stroke-width:2px;")
    print("  classDef done fill:#ddd,stroke:#999;")
    if cp:
        print(f"  class {','.join(t.replace('-', '_') for t in cp)} critical;")
    done_nodes = [t.replace("-", "_") for t in order if tasks[t]["status"] in DONE]
    if done_nodes:
        print(f"  class {','.join(done_nodes)} done;")
    print("```")
    return 0


if __name__ == "__main__":
    sys.exit(main())
