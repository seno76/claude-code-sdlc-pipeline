#!/usr/bin/env python3
"""Проверяет данные BPMN-схемы процесса (process-data.js) до показа человеку.

Использование: python3 check_process_map.py <путь к process-data.js>
Exit 0 и «PROCESS-MAP: OK» — схема связна и у каждого шага есть вход, выход и пример.
"""
import json
import re
import sys
from collections import defaultdict, deque

# Длина подписей: задача 164 px шириной, 13.5 px полужирный — больше ~20 символов вылезает за рамку.
MAX_TITLE = 20
MAX_SUB = 24
# Больше 12 шагов на одной схеме не читаются с одного экрана — дели на подпроцессы.
MAX_TASKS = 12
TYPES = {"start", "task", "gateway", "end"}


def load(path):
    try:
        text = open(path, encoding="utf-8").read()
    except OSError as e:
        sys.exit(f"не открыть {path}: {e}")
    m = re.search(r"window\.PROCESS\s*=\s*(\{.*\})\s*;?\s*$", text, re.S)
    if not m:
        sys.exit("файл должен содержать «window.PROCESS = {…};»")
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError as e:
        sys.exit(f"данные — не JSON: {e}")


def check(p):
    err, warn = [], []
    for k in ("title", "lead", "date", "input", "output", "lanes", "nodes", "flows"):
        if not p.get(k):
            err.append(f"нет поля «{k}»")
    if err:
        return err, warn
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", p["date"]):
        err.append("date — в виде ГГГГ-ММ-ДД: на какую дату схема верна")
    lanes = {l["id"] for l in p["lanes"]}
    for l in p["lanes"]:
        # Ниже 150 px стрелка возврата и её подпись не помещаются над узлом.
        if l.get("h", 160) < 150:
            err.append(f"дорожка {l['id']}: h < 150 — стрелке возврата не хватит места")
    files = {f["id"]: f for f in p.get("files", [])}
    nodes = {}
    cells = {}
    for n in p["nodes"]:
        nid = n.get("id")
        if nid in nodes:
            err.append(f"узел {nid}: id повторяется")
        nodes[nid] = n
        if n.get("type") not in TYPES:
            err.append(f"узел {nid}: type не из {sorted(TYPES)}")
        if n.get("lane") not in lanes:
            err.append(f"узел {nid}: нет дорожки «{n.get('lane')}»")
        if not isinstance(n.get("col"), (int, float)):
            err.append(f"узел {nid}: col должен быть числом")
        cell = (n.get("lane"), n.get("col"))
        if cell in cells:
            err.append(f"узлы {cells[cell]} и {nid} в одной клетке {cell}")
        cells[cell] = nid
        if n.get("type") == "task":
            if len(n.get("title", "")) > MAX_TITLE:
                err.append(f"узел {nid}: title длиннее {MAX_TITLE} символов — вылезет из рамки")
            if len(n.get("sub", "")) > MAX_SUB:
                err.append(f"узел {nid}: sub длиннее {MAX_SUB} символов")
            for k in ("who", "does"):
                if not n.get(k):
                    err.append(f"узел {nid}: нет «{k}»")
            if not n.get("in") and not n.get("out"):
                err.append(f"узел {nid}: ни входа, ни выхода")
            for it in n.get("out", []):
                if not it.get("file") and not it.get("ex"):
                    err.append(f"узел {nid}: выход «{it.get('n')}» без примера (ex) и без файла")
        for it in n.get("in", []) + n.get("out", []):
            if it.get("file") and it["file"] not in files:
                err.append(f"узел {nid}: файла «{it['file']}» нет в files")
    tasks = [n for n in nodes.values() if n.get("type") == "task"]
    # Дорожка — исполнитель: меньше двух — нечего показывать, больше пяти — схема не читается с экрана.
    if not 2 <= len(lanes) <= 5:
        err.append(f"дорожек {len(lanes)}: нужно 2–5")
    for lane in lanes - {n.get("lane") for n in nodes.values()}:
        err.append(f"дорожка {lane}: пустая")
    if tasks and not any(n.get("core") for n in tasks):
        err.append("нет основного шага (core: true)")
    numbered = []
    for n in tasks:
        m = re.match(r"(\d+)\s", n.get("title", ""))
        if not m:
            err.append(f"узел {n.get('id')}: title начинается с номера шага «N Глагол…»")
        else:
            numbered.append((int(m.group(1)), n.get("col", 0), n.get("id")))
    numbered.sort()
    for (n1, c1, a), (n2, c2, b) in zip(numbered, numbered[1:]):
        if n1 == n2:
            err.append(f"шаги {a} и {b}: одинаковый номер {n1}")
        if isinstance(c1, (int, float)) and isinstance(c2, (int, float)) and c2 < c1:
            err.append(f"шаг {n2} ({b}) левее шага {n1} ({a}): номер растёт слева направо")
    if len(tasks) > MAX_TASKS:
        err.append(f"{len(tasks)} шагов > {MAX_TASKS}: раздели на подпроцессы")
    starts = [i for i, n in nodes.items() if n.get("type") == "start"]
    ends = [i for i, n in nodes.items() if n.get("type") == "end"]
    if len(starts) != 1:
        err.append(f"начало должно быть одно, найдено {len(starts)}")
    if not ends:
        err.append("нет результата (type end)")

    out, inc = defaultdict(list), defaultdict(list)
    for f in p["flows"]:
        a, b = f.get("from"), f.get("to")
        if a not in nodes or b not in nodes:
            err.append(f"стрелка {a}→{b}: узла нет")
            continue
        out[a].append(f)
        inc[b].append(f)
        na, nb = nodes[a], nodes[b]
        forward = not f.get("back") and nb["col"] > na["col"]
        if forward and na["lane"] == nb["lane"]:
            between = [i for (lane, col), i in cells.items()
                       if lane == na["lane"] and na["col"] < col < nb["col"]]
            if between:
                err.append(f"стрелка {a}→{b} пройдёт сквозь {between}: сдвинь узлы или дорожку")
        if not f.get("back") and nb["col"] <= na["col"]:
            warn.append(f"стрелка {a}→{b} идёт влево — пометь back: true, если это возврат")
    cols = [n["col"] for n in nodes.values() if isinstance(n.get("col"), (int, float))]
    if len(starts) == 1 and cols and nodes[starts[0]].get("col") != min(cols):
        err.append("начало должно стоять в самой левой колонке")
    for i, n in nodes.items():
        if n.get("type") == "end":
            for f in inc[i]:
                if not f.get("back") and nodes[f["from"]]["col"] >= n["col"]:
                    err.append(f"результат {i} должен стоять правее {f['from']}")
        if n.get("type") == "gateway":
            for f in out[i]:
                if not f.get("back") and nodes[f["to"]]["col"] <= n["col"]:
                    err.append(f"развилка {i}: ветка «{f.get('label')}» должна идти вправо или быть back: true")
    for i, n in nodes.items():
        t = n.get("type")
        if t != "end" and not out[i]:
            err.append(f"узел {i}: тупик — нет исходящей стрелки")
        if t != "start" and not inc[i]:
            err.append(f"узел {i}: в него не ведёт ни одна стрелка")
        if t == "gateway":
            if len(out[i]) < 2:
                err.append(f"развилка {i}: меньше двух веток")
            if any(not f.get("label") for f in out[i]):
                err.append(f"развилка {i}: у каждой ветки должна быть подпись")
            if not n.get("title"):
                err.append(f"развилка {i}: нет вопроса (title)")

    def reach(src, adj):
        seen, q = {src}, deque([src])
        while q:
            for f in adj[q.popleft()]:
                nxt = f["to"] if adj is out else f["from"]
                if nxt not in seen:
                    seen.add(nxt)
                    q.append(nxt)
        return seen

    if len(starts) == 1:
        lost = set(nodes) - reach(starts[0], out)
        if lost:
            err.append(f"от начала не дойти до: {sorted(lost)}")
    if ends:
        back = set()
        for e in ends:
            back |= reach(e, inc)
        stuck = set(nodes) - back
        if stuck:
            err.append(f"из этих узлов не дойти до результата: {sorted(stuck)}")

    used = {it["file"] for n in nodes.values() for it in n.get("in", []) + n.get("out", []) if it.get("file")}
    for fid, f in files.items():
        if fid not in used:
            err.append(f"файл {fid}: ни один шаг его не читает и не пишет")
        for k in ("name", "format"):
            if not f.get(k):
                err.append(f"файл {fid}: нет «{k}»")
        if not isinstance(f.get("col"), (int, float)):
            err.append(f"файл {fid}: col должен быть числом")
        rows = f.get("fields") or []
        if not rows:
            err.append(f"файл {fid}: нет шаблона fields")
        elif any(len(r) != 4 for r in rows):
            err.append(f"файл {fid}: строка fields — [поле, тип, пример, что значит]")
    cols = sorted((f["col"], i) for i, f in files.items() if isinstance(f.get("col"), (int, float)))
    for (c1, a), (c2, b) in zip(cols, cols[1:]):
        # Подпись файла ~100 px, шаг колонки 200 px: ближе 0.5 колонки подписи слипаются.
        if c2 - c1 < 0.5:
            err.append(f"файлы {a} и {b} ближе 0.5 колонки — подписи наложатся")
    return err, warn


def main():
    # Консоль Windows по умолчанию не UTF-8 — без этого сообщения превращаются в «???».
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    err, warn = check(load(sys.argv[1]))
    for w in warn:
        print("WARN", w)
    for e in err:
        print("FAIL", e)
    if err:
        print(f"PROCESS-MAP: FAIL ({len(err)})")
        sys.exit(1)
    print("PROCESS-MAP: OK")


if __name__ == "__main__":
    main()
