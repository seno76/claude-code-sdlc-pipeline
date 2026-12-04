#!/usr/bin/env python3
"""Проверка стиля документа.

Использование:
    doc_style_check.py <file.md> [<file.md>…]

Проверки:
  ERROR  абзац > 3 предложений (абзац — непустые строки подряд вне ```-блоков, не таблица, не заголовок,
         не список; пункт списка проверяется отдельно как абзац);
  ERROR  нет блока ```mermaid в файлах, чьё имя соответствует docs/03-*.md или docs/04-plan.md
         (по пути или по имени файла, если каталог не docs/);
  WARN   раздел `##` > 60 строк без таблицы и без диаграммы;
  WARN   первая фраза раздела — «введение» («В этом разделе», «Рассмотрим», «Ниже», «Данный документ», «Здесь описан»).
Печатает `file:line: message`; exit 1 при ERROR, exit 0 иначе.
"""
import re
import sys
from pathlib import Path

SENT_END = re.compile(r"(?<![A-ZА-Я]\.)(?<!\d\.)(?<!т\.д\.)(?<!т\.е\.)(?<!т\.п\.)[.!?](?=\s+[A-ZА-ЯЁ«\"(0-9]|\s*$)")
INTRO = re.compile(r"^\s*(в (этом|данном) разделе|рассмотрим|ниже (описан|приведен|представлен)|данный документ|"
                   r"здесь (описан|приведен)|этот раздел|в разделе описан)", re.IGNORECASE)
MERMAID_REQUIRED = re.compile(r"(^|/)(docs/)?(03-[^/]*\.md|04-plan\.md)$")
MAX_SENTENCES = 3
MAX_SECTION_LINES = 60
ABBREV = re.compile(r"\b(т\.\s?д|т\.\s?е|т\.\s?п|напр|см|рис|табл|стр|п|пп|гл|ч|мин|сек|ч\.|e\.g|i\.e|etc|vs)\.$", re.IGNORECASE)


def count_sentences(text: str) -> int:
    # убираем инлайн-код и ссылки, чтобы точки в путях/версиях не считались
    t = re.sub(r"`[^`]*`", "X", text)
    t = re.sub(r"\([^)]*\)", "", t)
    t = re.sub(r"\b\d+[.,]\d+\b", "N", t)         # 1.5, 2,4
    t = re.sub(r"\b(v?\d+\.)+\d+\b", "V", t)       # версии 1.2.3
    t = re.sub(r"\b[\w-]+\.(md|py|go|ts|js|yaml|yml|csv|json|txt|sh)\b", "F", t)
    t = re.sub(r"\b(FR|NFR|US|T|ADR|CR|R|F|TD|UD|ESC)-\d{3}\b", "ID", t)
    t = re.sub(r"\b[A-ZА-Я]\.\s", "A ", t)          # инициалы
    t = re.sub(r"\b(т\.\s?д|т\.\s?е|т\.\s?п|напр|см|рис|табл|стр)\.", "abbr", t, flags=re.IGNORECASE)
    parts = [p for p in re.split(r"[.!?]+(?:\s+|$)", t.strip()) if p.strip()]
    return len(parts)


def check(path: Path) -> int:
    errors = 0
    lines = path.read_text(encoding="utf-8").splitlines()
    in_code = False
    in_front = False
    has_mermaid = False
    paragraph = []  # [(line_no, text)]
    sections = []   # [(start_line, title, has_struct, nlines, first_text)]
    cur = None

    def flush_par():
        nonlocal errors
        if not paragraph:
            return
        text = " ".join(t for _, t in paragraph)
        n = count_sentences(text)
        if n > MAX_SENTENCES:
            print(f"{path}:{paragraph[0][0]}: абзац из {n} предложений (лимит {MAX_SENTENCES}) [ERROR]")
            errors += 1
        paragraph.clear()

    def close_section():
        if cur:
            sections.append(cur)

    for i, raw in enumerate(lines, 1):
        s = raw.rstrip()
        if i == 1 and s.strip() == "---":
            in_front = True
            continue
        if in_front:
            if s.strip() == "---":
                in_front = False
            continue
        if s.strip().startswith("```"):
            flush_par()
            if not in_code and "mermaid" in s:
                has_mermaid = True
                if cur:
                    cur["struct"] = True
            in_code = not in_code
            if cur:
                cur["n"] += 1
            continue
        if in_code:
            if cur:
                cur["n"] += 1
            continue
        if s.startswith("## "):
            flush_par()
            close_section()
            cur = {"start": i, "title": s[3:].strip(), "struct": False, "n": 0, "first": None}
            continue
        if cur:
            cur["n"] += 1
        if not s.strip():
            flush_par()
            continue
        if s.startswith("#"):
            flush_par()
            continue
        if s.lstrip().startswith("|"):
            flush_par()
            if cur:
                cur["struct"] = True
            continue
        if re.match(r"^\s*([-*+]|\d+[.)])\s+", s):
            flush_par()
            paragraph.append((i, re.sub(r"^\s*([-*+]|\d+[.)])\s+", "", s)))
            if cur and cur["first"] is None:
                cur["first"] = (i, paragraph[-1][1])
            flush_par()
            continue
        paragraph.append((i, s.strip()))
        if cur and cur["first"] is None:
            cur["first"] = (i, s.strip())
    flush_par()
    close_section()

    for sec in sections:
        if sec["first"] and INTRO.match(sec["first"][1]):
            print(f"{path}:{sec['first'][0]}: раздел «{sec['title']}» начинается с введения, а не с вывода [WARN]")
        if sec["n"] > MAX_SECTION_LINES and not sec["struct"]:
            print(f"{path}:{sec['start']}: раздел «{sec['title']}» {sec['n']} строк без таблицы/диаграммы [WARN]")

    if MERMAID_REQUIRED.search(path.as_posix()) and not has_mermaid:
        print(f"{path}:1: в {path.name} обязателен блок ```mermaid (архитектура/план) [ERROR]")
        errors += 1
    return errors


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    total = 0
    for a in argv[1:]:
        p = Path(a)
        if not p.is_file():
            print(f"{p}:0: файл не найден [ERROR]")
            total += 1
            continue
        total += check(p)
    print(f"\nОшибок: {total}")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
