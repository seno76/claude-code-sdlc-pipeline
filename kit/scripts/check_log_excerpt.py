#!/usr/bin/env python3
"""check_log_excerpt.py — выдержка из полного лога check.sh для агента при падении.

  python3 scripts/check_log_excerpt.py <лог> <шаг> [--lines 40]

Берёт раздел упавшего шага (после строки `==> <шаг>`), из него — по приоритету:
  1. блоки диагностики компилятора/линтера в формате `error: …` / `error[CODE]: …` / `path:line:col: error …`
     целиком, до пустой строки;
  2. провалы тестов: раздел упавших тестов раннера — например, pytest (`= FAILURES =` … `short test summary`),
     Rust/cargo test (`failures:` … `test result: FAILED`), go test (`--- FAIL` … `FAIL`);
  3. иначе последние N строк раздела.
Блок не обрезается посередине: первый блок выводится целиком даже длиннее N, следующие — пока влезают.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

DIAG = re.compile(r"^(error(\[[A-Z]+\d+\])?: |\S+:\d+:\d+: (fatal )?error)")
TAIL_NOISE = re.compile(r"^(error: could not compile|error: aborting due to|warning: build failed|"
                        r"warning: `[^`]+` \((lib|bin)[^)]*\) generated)")

# начало и конец раздела упавших тестов — примеры для разных раннеров (pytest, cargo test, go test, jest)
FAIL_START = re.compile(r"^(=+ FAILURES =+|failures:|--- FAIL|FAIL |● )")
FAIL_END = re.compile(r"^(=+ short test summary|=+ \d+ failed|test result: FAILED|FAIL\s*$|Tests:\s+\d+ failed)")


def section(lines: list[str], step: str) -> list[str]:
    start = 0
    for i, ln in enumerate(lines):
        if ln.rstrip() == f"==> {step}":
            start = i + 1   # последний заголовок шага — шаг упал на нём
    rest = lines[start:]
    for i, ln in enumerate(rest):
        if ln.startswith("==> "):
            return rest[:i]
    return rest


def diag_blocks(lines: list[str]) -> list[list[str]]:
    """Диагностика компилятора/линтера: от `error…: ` до пустой строки (ею завершается каждый блок)."""
    blocks, cur = [], None
    for ln in lines:
        if DIAG.match(ln) and not TAIL_NOISE.match(ln):
            if cur:
                blocks.append(cur)
            cur = [ln]
        elif cur is not None:
            if ln.strip() == "":
                blocks.append(cur)
                cur = None
            else:
                cur.append(ln)
    if cur:
        blocks.append(cur)
    return blocks


def test_failures(lines: list[str]) -> list[str]:
    """Раздел упавших тестов: от начала (FAIL_START) до итоговой строки (FAIL_END) включительно."""
    first = next((i for i, ln in enumerate(lines) if FAIL_START.match(ln.rstrip())), None)
    if first is None:
        return []
    end = next((i for i in range(first + 1, len(lines)) if FAIL_END.match(lines[i])), len(lines) - 1)
    return lines[first:end + 1]


def fit(blocks: list[list[str]], limit: int) -> list[str]:
    out: list[str] = []
    for i, b in enumerate(blocks):
        if out and len(out) + len(b) > limit:
            out.append(f"… ещё блоков: {len(blocks) - i} (полностью — в логе)")
            break
        out += b + [""]
    return out


def excerpt(text: str, step: str, limit: int = 40) -> list[str]:
    lines = text.splitlines()
    sec = section(lines, step) or lines
    blocks = diag_blocks(sec)
    if blocks:
        return fit(blocks, limit)
    fails = test_failures(sec)
    if fails:
        if len(fails) > limit * 2:   # длинный вывод тестов: начало раздела и список упавших в конце
            tail = fails[-limit // 2:]
            return fails[:limit // 2] + ["…"] + tail
        return fails
    sec = [ln for ln in sec if ln.strip()]
    return sec[-limit:]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log")
    ap.add_argument("step")
    ap.add_argument("--lines", type=int, default=40)
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    try:
        text = Path(a.log).read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        print(f"(лог не прочитан: {e})")
        return 0
    print("\n".join(excerpt(text, a.step, a.lines)).rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
