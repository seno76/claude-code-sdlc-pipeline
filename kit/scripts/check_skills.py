#!/usr/bin/env python3
"""Проверка всех скиллов на формат Agent Skills и правила конвейера.

  python3 scripts/check_skills.py [КАТАЛОГ]

КАТАЛОГ — папка со скиллами (в ней подпапки <скилл>/SKILL.md). По умолчанию — .claude/skills проекта, если есть,
иначе skills/ плагина (при запуске из kit/scripts — ../../skills). Пример для репозитория плагина:
  python3 kit/scripts/check_skills.py skills
"""
import os, re, subprocess, sys
from pathlib import Path
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
HERE = Path(__file__).resolve().parent


def skills_dir() -> Path:
    if len(sys.argv) > 1:
        return Path(sys.argv[1]).resolve()
    for c in (HERE.parent / ".claude" / "skills", HERE.parents[1] / "skills"):
        if c.is_dir():
            return c
    sys.exit("check_skills: каталог скиллов не найден — передайте путь аргументом")


def executable(f: Path) -> bool:
    """Бит исполнения: по индексу git (на Windows файловая система его не хранит), иначе — по файлу."""
    out = subprocess.run(["git", "-C", str(f.parent), "ls-files", "-s", "--", f.name],
                         capture_output=True, text=True).stdout.split()
    if out:
        return out[0] == "100755"
    return os.name == "nt" or bool(f.stat().st_mode & 0o111)


SKILLS = skills_dir()
if not SKILLS.is_dir():
    sys.exit(f"check_skills: {SKILLS} — не каталог")
REQ = ["Когда применять", "Вход", "Выход", "Шаги", "Запрещено", "Разрешено", "Так / не так|Так/не так|Так и не так", "Ворота"]
ORDER = ["Когда применять", "Вход", "Выход", "Шаги", "Очистка (обязательно)", "Запрещено", "Разрешено",
         "Желательно", "Так / не так", "Ворота", "Ссылки"]
errs = 0
for sk in sorted(p for p in SKILLS.iterdir() if p.is_dir()):
    f = sk / "SKILL.md"
    if not f.exists():
        print(f"{sk.name}: нет SKILL.md"); errs += 1; continue
    t = f.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", t, re.S)
    if not m:
        print(f"{sk.name}: нет frontmatter"); errs += 1; continue
    fm, body = m.group(1), m.group(2)
    name = re.search(r"^name:\s*(.+)$", fm, re.M)
    desc = re.search(r"^description:\s*(.+)$", fm, re.M)
    # --- требования Anthropic: спецификация Agent Skills и best practices (docs/skill-style.md) ---
    nm = name.group(1).strip() if name else ""
    if nm != sk.name:
        print(f"{sk.name}: name ≠ папка"); errs += 1
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", nm) or len(nm) > 64:
        print(f"{sk.name}: name — только a-z0-9 и одиночные дефисы, ≤ 64 символа"); errs += 1
    if "anthropic" in nm or "claude" in nm:
        print(f"{sk.name}: name содержит зарезервированное слово"); errs += 1
    if not desc:
        print(f"{sk.name}: нет description"); errs += 1
    else:
        raw = desc.group(1).strip()
        d = raw.strip("'\"")
        if not re.fullmatch(r'"(?:[^"\\]|\\.)*"', raw):
            print(f"{sk.name}: description — не одна строка в двойных кавычках (невалидный YAML)"); errs += 1
        if len(d) > 1024: print(f"{sk.name}: description > 1024"); errs += 1
        elif not 250 <= len(d) <= 900: print(f"{sk.name}: description {len(d)} символов, по стандарту 250–900"); errs += 1
        if re.search(r"<[A-Za-z/]", d): print(f"{sk.name}: description содержит XML/HTML-тег"); errs += 1
        # 1) что делает — третье лицо: первое слово — глагол «Пишет», «Проверяет», «Строит»
        if not re.match(r"[А-ЯЁ][а-яё]+(ет|ит|ют|ят|ёт)\b", d):
            print(f"{sk.name}: description начинается не с глагола в 3-м лице («Пишет…», «Проверяет…»)"); errs += 1
        i_use, i_not = d.find("Используй, когда"), d.find("Не используй для")
        if i_use < 0: print(f"{sk.name}: description без «Используй, когда …»"); errs += 1
        if i_not < 0: print(f"{sk.name}: description без «Не используй для …»"); errs += 1
        if 0 <= i_not < i_use: print(f"{sk.name}: description — «Не используй для» раньше «Используй, когда»"); errs += 1
        if not re.search(r"триггеры: «", d, re.I): print(f"{sk.name}: description без «триггеры: «…»»"); errs += 1
    for k in ("version", "stage", "agents"):
        mk = re.search(rf"^\s+{k}:\s*(.*)$", fm, re.M)
        if not mk: print(f"{sk.name}: нет metadata.{k}"); errs += 1
        elif not re.fullmatch(r'"[^"]*"', mk.group(1).strip()):
            print(f"{sk.name}: metadata.{k} — не строка в кавычках (по спецификации значения metadata — строки)"); errs += 1
    ver = re.search(r"^\s+version:\s*\"?([^\"\s]+)", fm, re.M)
    if ver and not re.fullmatch(r"\d+\.\d+\.\d+", ver.group(1)): print(f"{sk.name}: version не SemVer"); errs += 1
    first = next((ln for ln in body.splitlines() if ln.strip()), "")
    if not first.startswith("# "): print(f"{sk.name}: тело не начинается с заголовка «# …»"); errs += 1
    for r in REQ:
        if not re.search(rf"^##\s+({r})", body, re.M): print(f"{sk.name}: нет раздела {r}"); errs += 1
    order = [s for s in re.findall(r"^##\s+(.+?)\s*$", body, re.M) if s in ORDER]
    if order != sorted(order, key=ORDER.index): print(f"{sk.name}: порядок разделов не по стандарту"); errs += 1
    if (sk / "templates").exists():
        print(f"{sk.name}: папка templates/ — по спецификации шаблоны лежат в assets/"); errs += 1
    for ref in sorted((sk / "references").rglob("*.md")) if (sk / "references").exists() else []:
        lines = ref.read_text(encoding="utf-8").splitlines()
        if len(lines) > 100 and not any(re.match(r"#+\s*(Содержание|Оглавление)", ln) for ln in lines[:15]):
            print(f"{sk.name}: {ref.relative_to(sk).as_posix()} > 100 строк без оглавления в начале"); errs += 1
    if "\\" in "".join(re.findall(r"`([^`]*(?:scripts|references|assets)[^`]*)`", body)):
        print(f"{sk.name}: путь к файлу скилла с обратным слэшем"); errs += 1
    n = len(body.splitlines())
    if n > 500: print(f"{sk.name}: тело {n} строк > 500"); errs += 1
    for ref in re.findall(r"\]\((references/[^)]+|scripts/[^)]+|assets/[^)]+)\)", body):
        if not (sk / ref).exists(): print(f"{sk.name}: битая ссылка {ref}"); errs += 1
    for s in (sk / "scripts").glob("*") if (sk / "scripts").exists() else []:
        if s.is_file() and not executable(s): print(f"{sk.name}: {s.name} не исполняемый"); errs += 1
print(f"скиллов: {sum(1 for p in SKILLS.iterdir() if p.is_dir())}, ошибок: {errs}")
sys.exit(1 if errs else 0)
