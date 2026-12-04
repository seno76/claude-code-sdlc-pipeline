#!/usr/bin/env python3
"""Проверка docs/03-complexity.md.

Использование: check_complexity.py <путь к 03-complexity.md>
Проверяет:
  - таблица «Измерения» содержит все 8 измерений в заданном порядке;
  - у каждого — оценка 1–5 и непустое обоснование со ссылкой на FR/NFR/US-ID
    либо пометкой «допущение»;
  - в документе нет упоминаний технологий (стоп-слова);
  - есть разделы «Целевые свойства системы», «Общий балл сложности», «Следствие для конвейера»;
  - общий балл — число 1–5, следствие согласовано с баллом.
Вывод: file:line: message. exit 1 при ошибках, иначе exit 0.
"""
import re
import sys

DIMENSIONS = [
    "Объём данных и характер доступа",
    "Нагрузка и пики",
    "Требования к задержке",
    "Связность домена",
    "Интеграции и их надёжность",
    "Офлайн/мобильность",
    "Изменчивость требований",
    "Горизонт жизни",
]

STOPWORDS = [
    # языки
    "python", "golang", r"\bgo\b", r"\bjava\b", "kotlin", "rust", "c#", "dotnet", ".net", "typescript",
    "javascript", "node.js", "nodejs", "php", "ruby", "scala", "elixir", "swift", "dart",
    # фреймворки
    "django", "fastapi", "flask", "spring", "rails", "laravel", "express", "nestjs", "gin", "chi",
    "fiber", "echo", "react", "vue", "angular", "svelte", "next.js", "nuxt", "flutter",
    # хранилища и очереди
    "postgres", "postgresql", "mysql", "mariadb", "sqlite", "mongodb", "mongo", "redis", "cassandra",
    "clickhouse", "elasticsearch", "opensearch", "kafka", "rabbitmq", "nats", "dynamodb", "cockroach",
    "scylla", "neo4j", "memcached", "etcd", "s3", "minio",
    # инфраструктура и облака
    "kubernetes", "k8s", "docker", "terraform", "ansible", "nginx", "envoy", "istio", "aws", "gcp",
    "azure", "yandex cloud", "selectel", "heroku", "vercel", "cloudflare", "lambda", "serverless",
    # протоколы и форматы как решения
    "grpc", "graphql", "rest api", "websocket", "protobuf", "mqtt", "amqp",
    # паттерны-решения
    "микросервис", "microservice", "монолит", "monolith", "cqrs", "event sourcing", "кэш", "cache",
    "горизонтальное масштабирование", "шардирование", "sharding", "репликац",
]

REQ_ID = re.compile(r"\b(FR|NFR|US|Q)-\d{2,}\b|допущение|docs/00-intake\.md", re.IGNORECASE)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: check_complexity.py <03-complexity.md>")
        return 2
    path = sys.argv[1]
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError as e:
        print(f"{path}:0: cannot read: {e}")
        return 1

    errors = []
    found = {}
    for i, line in enumerate(lines, 1):
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3:
            continue
        name = cells[0]
        if name in DIMENSIONS:
            found[name] = (i, cells[1], cells[2])

    for idx, dim in enumerate(DIMENSIONS):
        if dim not in found:
            errors.append(f"{path}:0: измерение «{dim}» отсутствует в таблице")
            continue
        ln, score, reason = found[dim]
        if not re.fullmatch(r"[1-5]", score):
            errors.append(f"{path}:{ln}: «{dim}»: оценка должна быть целым числом 1–5, получено «{score}»")
        if len(reason) < 15:
            errors.append(f"{path}:{ln}: «{dim}»: обоснование пустое или слишком короткое")
        elif not REQ_ID.search(reason):
            errors.append(f"{path}:{ln}: «{dim}»: обоснование без ссылки на FR/NFR/US-ID и без пометки «допущение»")

    # порядок измерений
    order = [found[d][0] for d in DIMENSIONS if d in found]
    if order != sorted(order):
        errors.append(f"{path}:{order[0]}: измерения идут не в заданном порядке")

    # стоп-слова: латинские термины — по границам слова, кириллические — как подстроки
    patterns = []
    for sw in STOPWORDS:
        if sw.startswith("\\b"):
            patterns.append((sw.replace("\\b", ""), re.compile(sw)))
        elif re.search(r"[а-яё]", sw):
            patterns.append((sw, re.compile(re.escape(sw))))
        else:
            patterns.append((sw, re.compile(r"(?<![a-z0-9])" + re.escape(sw) + r"(?![a-z0-9])")))
    for i, line in enumerate(lines, 1):
        low = line.lower()
        for label, rx in patterns:
            if rx.search(low):
                errors.append(f"{path}:{i}: упоминание технологии «{label}» — профиль описывает задачу, не решение")

    text = "\n".join(lines)
    for section in ("## Измерения", "## Целевые свойства системы", "## Общий балл сложности", "## Следствие для конвейера"):
        if section not in text:
            errors.append(f"{path}:0: отсутствует раздел «{section}»")

    m = re.search(r"## Общий балл сложности\s*\n+\s*\**\s*([1-5])\s*\**", text)
    if not m:
        errors.append(f"{path}:0: общий балл сложности не найден или не число 1–5")
    else:
        score = int(m.group(1))
        tail = text.split("## Следствие для конвейера", 1)[-1]
        if score <= 2 and "сворачиваются" not in tail:
            errors.append(f"{path}:0: балл {score} ≤ 2, но следствие не говорит о свёртке этапов 0–2")
        if score >= 3 and "полный цикл" not in tail:
            errors.append(f"{path}:0: балл {score} ≥ 3, но следствие не говорит о полном цикле этапов 0–2")

    for e in errors:
        print(e)
    if errors:
        print(f"{len(errors)} problem(s)")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
