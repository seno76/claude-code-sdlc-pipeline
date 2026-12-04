#!/usr/bin/env python3
"""Проверка docs/ux/flows.md.

Использование: check_flows.py <path/to/flows.md>
Печатает проблемы в формате file:line: message. exit 1 при ошибках, exit 0 иначе.

Проверяет:
- есть раздел «## Реестр экранов» с таблицей, у каждого экрана SCR-NN перечислены состояния
  default, loading, empty, error (или «н/п: причина»);
- каждый узел SCR-NN в mermaid-диаграммах есть в реестре;
- у каждого раздела «## FLOW-NN» есть подразделы «### Счастливый путь», «### Ошибки и отклонения»,
  «### Покрытие», причём в «Счастливый путь» есть блок mermaid, а «Ошибки» содержит хотя бы одну строку;
- есть раздел «## Сквозные правила» с ≥ 4 пунктами.
"""
import re
import sys

REQUIRED_STATES = ("default", "loading", "empty", "error")


def main(path: str) -> int:
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError as exc:
        print(f"{path}:0: не удалось прочитать файл: {exc}")
        return 1

    problems = []

    def err(line_no, msg):
        problems.append(f"{path}:{line_no}: {msg}")

    # --- разбиение на разделы второго уровня ---
    sections = []  # (title, start_line_index)
    for i, line in enumerate(lines):
        if line.startswith("## "):
            sections.append((line[3:].strip(), i))
    if not sections:
        err(1, "нет разделов второго уровня")
        return finish(problems)

    def section_body(idx):
        start = sections[idx][1] + 1
        end = sections[idx + 1][1] if idx + 1 < len(sections) else len(lines)
        return start, end

    # --- реестр экранов ---
    registry = {}
    reg_idx = next((i for i, (t, _) in enumerate(sections) if t.startswith("Реестр экранов")), None)
    if reg_idx is None:
        err(1, "нет раздела «## Реестр экранов»")
    else:
        start, end = section_body(reg_idx)
        for i in range(start, end):
            line = lines[i]
            m = re.match(r"^\|\s*(SCR-\d+)\s*\|", line)
            if not m:
                continue
            scr = m.group(1)
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 5:
                err(i + 1, f"{scr}: в строке реестра меньше 5 столбцов")
                continue
            states = cells[4]
            registry[scr] = i + 1
            for st in REQUIRED_STATES:
                if not re.search(rf"\b{st}\b", states):
                    err(i + 1, f"{scr}: не указано состояние «{st}» (или «{st} (н/п: причина)»)")
            for m2 in re.finditer(r"н/п(?!:\s*\S)", states):
                err(i + 1, f"{scr}: «н/п» без причины")
        if not registry:
            err(sections[reg_idx][1] + 1, "реестр экранов пуст (нет строк SCR-NN)")

    # --- потоки ---
    flow_indices = [i for i, (t, _) in enumerate(sections) if re.match(r"FLOW-\d+", t)]
    if not flow_indices:
        err(1, "нет ни одного раздела «## FLOW-NN»")
    for fi in flow_indices:
        title, head = sections[fi]
        start, end = section_body(fi)
        body = lines[start:end]
        subs = {}
        for j, line in enumerate(body):
            if line.startswith("### "):
                subs[line[4:].strip()] = start + j
        for need in ("Счастливый путь", "Ошибки и отклонения", "Покрытие"):
            if not any(s.startswith(need) for s in subs):
                err(head + 1, f"{title}: нет подраздела «### {need}»")
        # mermaid в счастливом пути
        in_mermaid = False
        has_mermaid = False
        for j, line in enumerate(body):
            if line.strip().startswith("```mermaid"):
                in_mermaid = True
                has_mermaid = True
                continue
            if in_mermaid and line.strip().startswith("```"):
                in_mermaid = False
                continue
            if in_mermaid:
                for node in re.findall(r"SCR-\d+", line):
                    if registry and node not in registry:
                        err(start + j + 1, f"{title}: узел {node} отсутствует в реестре экранов")
        if not has_mermaid:
            err(head + 1, f"{title}: в разделе нет блока ```mermaid")
        # таблица ошибок
        err_sub = next((s for s in subs if s.startswith("Ошибки и отклонения")), None)
        if err_sub is not None:
            s0 = subs[err_sub] + 1
            s1 = min([v for v in subs.values() if v > subs[err_sub]] + [end])
            rows = [k for k in range(s0, s1) if re.match(r"^\|\s*SCR-\d+", lines[k])]
            if not rows:
                err(subs[err_sub] + 1, f"{title}: таблица ошибок без строк (ожидается хотя бы одна строка SCR-NN)")
            for k in rows:
                cells = [c.strip() for c in lines[k].strip().strip("|").split("|")]
                if len(cells) < 5 or not cells[4] or cells[4] == "—":
                    err(k + 1, f"{title}: строка ошибки без FR/NFR-ID в последнем столбце")
                if len(cells) >= 3 and re.search(r"произошла ошибка|что-то пошло не так|показать ошибку", cells[2], re.I):
                    err(k + 1, f"{title}: текст ошибки не называет причину и действие")
        # покрытие
        cov_sub = next((s for s in subs if s.startswith("Покрытие")), None)
        if cov_sub is not None:
            s0 = subs[cov_sub] + 1
            s1 = min([v for v in subs.values() if v > subs[cov_sub]] + [end])
            text = "\n".join(lines[s0:s1])
            if not re.search(r"US-\d+", text):
                err(subs[cov_sub] + 1, f"{title}: в «Покрытие» нет ни одной истории US-NNN")

    # --- сквозные правила ---
    cross_idx = next((i for i, (t, _) in enumerate(sections) if t.startswith("Сквозные правила")), None)
    if cross_idx is None:
        err(1, "нет раздела «## Сквозные правила»")
    else:
        start, end = section_body(cross_idx)
        bullets = [l for l in lines[start:end] if re.match(r"^\s*[-*]\s+\S", l)]
        if len(bullets) < 4:
            err(sections[cross_idx][1] + 1, f"в «Сквозные правила» {len(bullets)} пунктов, нужно ≥ 4")

    return finish(problems)


def finish(problems):
    for p in problems:
        print(p)
    if problems:
        print(f"Найдено проблем: {len(problems)}")
        return 1
    print("OK: flows.md прошёл проверку")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: check_flows.py <flows.md>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
