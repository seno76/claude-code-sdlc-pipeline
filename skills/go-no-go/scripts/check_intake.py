#!/usr/bin/env python3
"""Проверка полноты docs/00-intake.md перед человеческими воротами этапа 0.

Использование: check_intake.py <путь к 00-intake.md>
Ошибки (exit 1):
  - отсутствует один из разделов: Problem, Market, Risks, Estimate, Decision,
    Success metric, Failure criterion;
  - в Market < 3 аналогов с http(s)-ссылкой;
  - в Risks < 5 строк с ID R-NNN;
  - в Estimate нет интервала вида «N – M» (два числа через дефис/тире);
  - в Decision нет явного «Decision: GO | NO-GO | NARROW».
Предупреждения (не влияют на exit): упоминания технологий стека (стоп-слова).
Печатает file:line: message.
"""
import re
import sys

REQUIRED_SECTIONS = [
    "Problem",
    "Market",
    "Risks",
    "Estimate",
    "Decision",
    "Success metric",
    "Failure criterion",
]

STACK_STOPWORDS = [
    r"\bGo\b", r"\bGolang\b", r"\bPython\b", r"\bJava\b", r"\bKotlin\b", r"\bRust\b",
    r"\bC\+\+\b", r"\bC#\b", r"\bTypeScript\b", r"\bJavaScript\b", r"\bNode\.?js\b",
    r"\bPostgres(?:QL)?\b", r"\bMySQL\b", r"\bMongoDB?\b", r"\bRedis\b", r"\bSQLite\b",
    r"\bClickHouse\b", r"\bKafka\b", r"\bRabbitMQ\b",
    r"\bReact\b", r"\bVue\b", r"\bAngular\b", r"\bSvelte\b", r"\bNext\.?js\b", r"\bFlutter\b",
    r"\bDocker\b", r"\bKubernetes\b", r"\bk8s\b", r"\bTerraform\b", r"\bAnsible\b", r"\bnginx\b",
    r"\bAWS\b", r"\bGCP\b", r"\bAzure\b", r"\bYandex Cloud\b",
    r"\bREST\b", r"\bGraphQL\b", r"\bgRPC\b", r"\bWebSocket\b",
    r"микросервис", r"монолит", r"\bAPI\b", r"бэкенд", r"фронтенд", r"backend", r"frontend",
    r"база данных", r"\bБД\b", r"фреймворк", r"библиотек",
]
STACK_RE = [re.compile(p, re.IGNORECASE if not p.startswith(r"\bGo") else 0) for p in STACK_STOPWORDS]

HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
RISK_ID_RE = re.compile(r"^\|\s*R-\d{3}\s*\|")
HTTP_RE = re.compile(r"https?://\S+")
INTERVAL_RE = re.compile(r"\d+(?:[.,]\d+)?\s*[-–—]\s*\d+(?:[.,]\d+)?")
DECISION_RE = re.compile(r"^\s*\**Decision\**\s*:\s*\**\s*(GO|NO-GO|NARROW)\b", re.IGNORECASE)


def split_sections(lines):
    """Возвращает {имя раздела: (line_start, [строки])} по заголовкам ## уровня."""
    sections = {}
    current = None
    for n, line in enumerate(lines, 1):
        m = HEADING_RE.match(line)
        if m and len(m.group(1)) == 2:
            current = m.group(2).strip()
            sections[current] = (n, [])
            continue
        if current is not None:
            sections[current][1].append((n, line))
    return sections


def find_section(sections, name):
    for key, val in sections.items():
        if key.lower().startswith(name.lower()):
            return val
    return None


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    path = sys.argv[1]
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError as e:
        print(f"{path}:0: не удалось открыть файл: {e}")
        return 1

    errors, warnings = [], []
    sections = split_sections(lines)

    for name in REQUIRED_SECTIONS:
        sec = find_section(sections, name)
        if sec is None:
            errors.append(f"{path}:0: отсутствует раздел «## {name}»")
            continue
        start, body = sec
        meaningful = [l for _, l in body if l.strip() and not l.strip().startswith("<!--")]
        if not meaningful:
            errors.append(f"{path}:{start}: раздел «{name}» пуст")

    # Market: >= 3 аналога со ссылками
    sec = find_section(sections, "Market")
    if sec:
        start, body = sec
        with_links = 0
        for n, l in body:
            if l.strip().startswith("|") and not re.match(r"^\s*\|?\s*:?-{3,}", l) and HTTP_RE.search(l):
                with_links += 1
        if with_links < 3:
            errors.append(f"{path}:{start}: в Market {with_links} аналогов с http-ссылкой, требуется не менее 3")

    # Risks: >= 5 строк R-NNN
    sec = find_section(sections, "Risks")
    if sec:
        start, body = sec
        risk_rows = sum(1 for _, l in body if RISK_ID_RE.match(l.strip()))
        if risk_rows < 5:
            errors.append(f"{path}:{start}: в Risks {risk_rows} рисков с ID R-NNN, требуется не менее 5")

    # Estimate: интервал
    sec = find_section(sections, "Estimate")
    if sec:
        start, body = sec
        has_interval = any(
            INTERVAL_RE.search(l) and re.search(r"интервал|±|от\s", l, re.IGNORECASE)
            for _, l in body
        )
        if not has_interval:
            errors.append(f"{path}:{start}: в Estimate нет интервала оценки (строка вида «Интервал …: N – M»)")

    # Decision: явное решение
    sec = find_section(sections, "Decision")
    if sec:
        start, body = sec
        decisions = [(n, DECISION_RE.match(l)) for n, l in body if "|" not in l]  # «GO | NO-GO | NARROW» — плейсхолдер
        decisions = [(n, m) for n, m in decisions if m]
        if not decisions:
            errors.append(f"{path}:{start}: в Decision нет явной строки «Decision: GO | NO-GO | NARROW»")
        elif len(decisions) > 1:
            errors.append(f"{path}:{decisions[1][0]}: несколько строк Decision, должна быть одна")

    # Success metric: одна North Star
    sec = find_section(sections, "Success metric")
    if sec:
        start, body = sec
        ns = [n for n, l in body if re.match(r"^\s*\**North Star\**\s*:", l, re.IGNORECASE)]
        if not ns:
            errors.append(f"{path}:{start}: в Success metric нет строки «North Star: …»")
        elif len(ns) > 1:
            errors.append(f"{path}:{ns[1]}: несколько North Star, должна быть ровно одна")

    # Стоп-слова стека — предупреждения
    in_comment = False
    for n, line in enumerate(lines, 1):
        stripped = line.strip()
        if "<!--" in stripped:
            in_comment = "-->" not in stripped
            continue
        if in_comment:
            in_comment = "-->" not in stripped
            continue
        for rx in STACK_RE:
            m = rx.search(line)
            if m:
                warnings.append(f"{path}:{n}: предупреждение: упоминание технологии «{m.group(0)}» — на этапе 0 стек не обсуждается")

    for e in errors:
        print(e)
    for w in warnings:
        print(w)
    if errors:
        print(f"Ошибок: {len(errors)}, предупреждений: {len(warnings)}")
        return 1
    print(f"OK: intake полный, предупреждений: {len(warnings)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
