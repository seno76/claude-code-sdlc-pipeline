#!/usr/bin/env python3
"""Объяснение статуса конвейера человеку простыми словами.

Использование:
  explain.py --level 1|2 [--state docs/pipeline-state.yaml] [--tasks tasks/]

Уровень 1 — статус в 1–3 фразах. Уровень 2 — схема Mermaid (≤ 8 блоков, 4 при сложности ≤ 2) с подсветкой
текущего шага и одной фразой под ней.
Читает docs/pipeline-state.yaml (простой парсер подмножества YAML: скаляры, списки в [] и через «- »,
один уровень вложенности) и frontmatter tasks/T-*.md. Без PyYAML.
Печатает file:line: message и exit 1, если state не читается или уровень неверный; иначе exit 0.
"""
import argparse
import os
import re
import sys

# ---------- мини-парсер YAML-подмножества ----------

def _scalar(v):
    v = v.strip()
    if v == "" or v in ("null", "~"):
        return None
    if v in ("true", "True"):
        return True
    if v in ("false", "False"):
        return False
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if re.fullmatch(r"-?\d+\.\d+", v):
        return float(v)
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    m = re.fullmatch(r"\[(.*)\]", v)
    if m:
        return [_scalar(x) for x in m.group(1).split(",") if x.strip()] if m.group(1).strip() else []
    return v


def parse_yaml(text):
    """Подмножество YAML: «ключ: значение», вложенные словари по отступу, списки [] и «- ». Без PyYAML."""
    root = {}
    lines = [l for l in text.replace("\r\n", "\n").split("\n")]
    stack = [(-1, root, None)]  # indent, dict, key-of-pending-list
    i = 0
    while i < len(lines):
        raw = lines[i]
        i += 1
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        line = re.sub(r"\s+#.*$", "", raw.rstrip())
        indent = len(line) - len(line.lstrip(" "))
        content = line.strip()
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        cur = stack[-1][1]
        if content.startswith("- "):
            # элемент списка: принадлежит последнему ключу с пустым значением
            key = stack[-1][2]
            if key is None:
                continue
            if not isinstance(cur.get(key), list):
                cur[key] = []
            cur[key].append(_scalar(content[2:]))
            continue
        m = re.match(r"^([^:]+):\s*(.*)$", content)
        if not m:
            continue
        key, val = m.group(1).strip(), m.group(2)
        if val == "":
            # либо вложенный словарь, либо список — смотрим следующую непустую строку
            j = i
            while j < len(lines) and not lines[j].strip():
                j += 1
            nxt = lines[j] if j < len(lines) else ""
            nxt_indent = len(nxt) - len(nxt.lstrip(" "))
            if nxt.strip().startswith("- ") and nxt_indent >= indent:
                cur[key] = []
                stack.append((indent, cur, key))
                # элементы списка могут быть на том же отступе, что и ключ
                stack[-1] = (indent - 1, cur, key)
            else:
                cur[key] = {}
                stack.append((indent, cur[key], None))
        else:
            cur[key] = _scalar(val)
    return root


# ---------- данные ----------

STATUS_WORDS = {
    "ready": "ждёт своей очереди",
    "in_progress": "в работе",
    "in_review": "написана, проверяется",
    "changes_requested": "вернули на доработку",
    "done": "готова и принята",
    "blocked": "застряла, нужна помощь",
    "superseded": "больше не нужна",
}

STAGES_FULL = [
    "Стоит ли делать", "Что есть у других", "Что должно уметь", "Как устроить внутри",
    "Пишем код", "Проверяем", "Сверяем с договорённостями", "Выпускаем",
]
STAGES_SHORT = ["Разбираемся, что нужно", "Выбираем, как делать", "Делаем и проверяем", "Выпускаем"]
# соответствие этапов 0–7 четырём блокам
SHORT_MAP = {0: 0, 1: 0, 2: 0, 3: 1, 4: 2, 5: 2, 6: 2, 7: 3}

STAGE_DOING = {
    0: "оцениваем, стоит ли это делать",
    1: "смотрим, что уже есть у других",
    2: "составляем список того, что должно уметь приложение",
    3: "решаем, как устроить приложение внутри, и делим работу на задачи",
    4: "пишем код по задачам из плана",
    5: "проверяем, что всё работает, автоматическими проверками и вручную",
    6: "сверяем результат с тем, что договаривались сделать",
    7: "выпускаем приложение для пользователей",
}

WAIT_WORDS = {
    "human_gate_0": "решить, делаем ли мы это приложение",
    "human_gate_2": "подтвердить выбор инструментов и список того, что должно уметь приложение",
    "human_gate_7": "разрешить выпуск для пользователей",
    "approval": "ваш ответ",
}


def load_tasks(tasks_dir):
    tasks = []
    if not tasks_dir or not os.path.isdir(tasks_dir):
        return tasks
    for name in sorted(os.listdir(tasks_dir)):
        if not re.match(r"T-\d+\.md$", name):
            continue
        with open(os.path.join(tasks_dir, name), encoding="utf-8") as fh:
            text = fh.read()
        lines = text.replace("\r\n", "\n").split("\n")
        fm = {}
        if lines and lines[0].strip() == "---":
            for l in lines[1:]:
                if l.strip() == "---":
                    break
                m = re.match(r"^([\w-]+):\s*(.*)$", l)
                if m:
                    fm[m.group(1)] = _scalar(m.group(2))
        tasks.append({
            "id": fm.get("id") or name[:-3],
            "title": str(fm.get("title") or "задача без названия"),
            "status": str(fm.get("status") or "ready"),
            "iteration": fm.get("iteration"),
            "review_rounds": fm.get("review_rounds") or 0,
        })
    return tasks


def humanize_title(title):
    """Убирает ID и технические скобки из названия задачи."""
    t = re.sub(r"\b[A-Z]{1,4}-\d+\b", "", title)
    t = re.sub(r"\s*[:—-]\s*$", "", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" :—-")
    return t[0].lower() + t[1:] if t else "задача"


def plural(n, one, few, many):
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


# ---------- уровни ----------

def waiting_phrase(state):
    w = state.get("waiting_for")
    if not w:
        return "От вас сейчас ничего не нужно."
    if isinstance(w, dict):
        kind = str(w.get("kind") or w.get("type") or "")
        question = w.get("question")
    else:
        kind, question = str(w), None
    if question:
        return f"От вас нужно: {question}"
    return f"От вас нужно: {WAIT_WORDS.get(kind, 'ваш ответ на заданный вопрос')}."


def level1(state, tasks):
    stage = int(state.get("stage", 0) or 0)
    iteration = state.get("iteration")
    cur_ids = state.get("current_tasks") or []
    if isinstance(cur_ids, str):
        cur_ids = [cur_ids]
    it_tasks = [t for t in tasks if iteration is None or t["iteration"] in (None, iteration)]
    done = [t for t in it_tasks if t["status"] == "done"]
    blocked = [t for t in it_tasks if t["status"] == "blocked"]
    active = [t for t in it_tasks if t["status"] in ("in_progress", "in_review", "changes_requested")]

    s1 = f"Сейчас {STAGE_DOING.get(stage, 'работаем')}."
    if stage in (4, 5) and it_tasks:
        parts = []
        for t in active[:3]:
            parts.append(f"{humanize_title(t['title'])} — {STATUS_WORDS.get(t['status'], t['status'])}")
        s1 = "Сейчас " + STAGE_DOING.get(stage, "работаем")
        if parts:
            s1 += ": " + "; ".join(parts)
        s1 += "."
        n, m = len(done), len(it_tasks)
        s2 = f"Готово {n} из {m} {plural(m, 'задачи', 'задач', 'задач')}."
        if blocked:
            s2 += " " + (f"Застряла: {humanize_title(blocked[0]['title'])}." if len(blocked) == 1
                         else f"Застряли {len(blocked)} задачи — нужна ваша помощь.")
    else:
        s2 = ""
        if blocked:
            s2 = f"Есть застрявшая работа: {humanize_title(blocked[0]['title'])}."
    s3 = waiting_phrase(state)
    return " ".join(x for x in (s1, s2, s3) if x)


def level2(state, tasks):
    stage = int(state.get("stage", 0) or 0)
    complexity = state.get("complexity")
    try:
        complexity = float(complexity) if complexity is not None else None
    except (TypeError, ValueError):
        complexity = None
    short = complexity is not None and complexity <= 2
    labels = STAGES_SHORT if short else STAGES_FULL
    current = SHORT_MAP.get(stage, 0) if short else min(max(stage, 0), 7)
    out = ["```mermaid", "flowchart LR"]
    for i, lab in enumerate(labels):
        out.append(f"  S{i}[\"{lab}\"]")
    out.append("  " + " --> ".join(f"S{i}" for i in range(len(labels))))
    out.append(f"  style S{current} fill:#ffd966,stroke:#7f6000,stroke-width:2px")
    out.append("```")
    caption = f"Мы на шаге «{labels[current]}»: {STAGE_DOING.get(stage, 'работаем')}."
    if state.get("waiting_for"):
        caption += " " + waiting_phrase(state)
    out.append(caption)
    return "\n".join(out)


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--level", type=int, required=True, choices=(1, 2))
    ap.add_argument("--state", default="docs/pipeline-state.yaml")
    ap.add_argument("--tasks", default="tasks")
    args = ap.parse_args()

    try:
        with open(args.state, encoding="utf-8") as fh:
            state = parse_yaml(fh.read())
    except OSError as exc:
        print(f"{args.state}:0: не удалось прочитать: {exc}")
        return 1
    if "stage" not in state:
        print(f"{args.state}:1: нет поля stage")
        return 1
    tasks = load_tasks(args.tasks)
    text = level1(state, tasks) if args.level == 1 else level2(state, tasks)

    # самопроверка ворот: ID, имена агентов/файлов
    leaked = re.findall(r"\b[A-Z]{1,4}-\d+\b", text)
    leaked += re.findall(r"\b(?:orchestrator|analyst|architect|implementer|reviewer|qa|acceptance|ops)\b", text)
    leaked += re.findall(r"\b[\w-]+\.(?:md|yaml|py|json)\b", text)
    print(text)
    if leaked:
        print(f"{args.state}:0: в ответ просочились технические имена: {sorted(set(leaked))}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
