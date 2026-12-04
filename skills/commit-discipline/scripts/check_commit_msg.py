#!/usr/bin/env python3
"""Проверка сообщения коммита по Conventional Commits 1.0 и правилам конвейера.

Использование: check_commit_msg.py <file-with-commit-message>
Печатает проблемы в формате file:line: message. Exit 1, если есть проблемы.
"""
import re
import sys

TYPES = "feat|fix|test|refactor|docs|chore|ci|perf|build"
HEADER_RE = re.compile(
    rf"^(?P<type>{TYPES})\((?P<scope>[a-z0-9][a-z0-9_-]*)\)(?P<bang>!?): (?P<desc>\S.*)$"
)
TASK_RE = re.compile(r"\bT-\d{3}\b")
# инфраструктура конвейера без задачи ссылается на решение человека: `Ref: approvals №NN`
APPROVAL_RE = re.compile(r"\bapprovals №\d+")
REQ_RE = re.compile(r"^Req:\s*((?:N?FR-\d{3})(?:\s*,\s*N?FR-\d{3})*)\s*$")
REQ_REQUIRED = {"feat", "fix", "test"}
MAX_HEADER = 72


def check(path: str) -> list[str]:
    problems: list[str] = []
    try:
        with open(path, encoding="utf-8") as fh:
            raw = fh.read()
    except OSError as exc:
        return [f"{path}:0: не удалось прочитать файл: {exc}"]

    # Отбрасываем комментарии git и хвостовые пустые строки.
    lines = [ln.rstrip("\n") for ln in raw.splitlines() if not ln.startswith("#")]
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines or not lines[0].strip():
        return [f"{path}:1: пустое сообщение коммита"]

    header = lines[0]
    if len(header) > MAX_HEADER:
        problems.append(f"{path}:1: заголовок длиннее {MAX_HEADER} символов ({len(header)})")
    if header.rstrip().endswith("."):
        problems.append(f"{path}:1: заголовок не должен заканчиваться точкой")

    m = HEADER_RE.match(header)
    ctype = None
    if not m:
        if re.match(rf"^({TYPES})(\(|:|!)", header):
            if re.match(rf"^({TYPES})(!?): ", header):
                problems.append(f"{path}:1: отсутствует scope — нужен формат type(scope): описание")
            elif re.match(rf"^({TYPES})\(\*?\)", header):
                problems.append(f"{path}:1: scope пустой или '*' — укажи модуль из stack-profile")
            else:
                problems.append(f"{path}:1: заголовок не соответствует type(scope): описание")
        else:
            problems.append(
                f"{path}:1: неизвестный тип или нарушен формат; допустимые типы: {TYPES.replace('|', ', ')}"
            )
    else:
        ctype = m.group("type")
        if m.group("scope") == "*":
            problems.append(f"{path}:1: scope '*' запрещён")

    if len(lines) > 1 and lines[1].strip():
        problems.append(f"{path}:2: между заголовком и телом должна быть пустая строка")

    full_text = "\n".join(lines)
    if not TASK_RE.search(full_text) and not APPROVAL_RE.search(full_text):
        problems.append(f"{path}:1: нет ссылки на задачу вида T-NNN или решение человека `Ref: approvals №NN`")

    has_req = False
    bad_req_line = None
    for idx, ln in enumerate(lines[1:], start=2):
        if ln.startswith("Req:"):
            if REQ_RE.match(ln):
                has_req = True
            else:
                bad_req_line = idx
    if bad_req_line is not None:
        problems.append(f"{path}:{bad_req_line}: строка Req: должна содержать FR-NNN/NFR-NNN через запятую")
    if ctype in REQ_REQUIRED and not has_req:
        problems.append(f"{path}:1: для типа {ctype} обязательна строка 'Req: FR-NNN' в теле")

    if m and m.group("bang") and "BREAKING CHANGE:" not in full_text:
        problems.append(f"{path}:1: '!' в заголовке требует футер 'BREAKING CHANGE: ...'")

    return problems


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: check_commit_msg.py <file>", file=sys.stderr)
        return 2
    problems = check(argv[1])
    for p in problems:
        print(p)
    if problems:
        return 1
    print(f"{argv[1]}: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
