#!/usr/bin/env python3
"""Тесты правила «эпик → история → задача»: check_task.py и check_epics.py.

  python3 scripts/run_clean.py exec --skill self-check -- python3 -m unittest scripts/tests/test_epic_story.py

Данные — во временном каталоге `epic-test-*.agtmp` (until=test), удаляется в tearDown.
"""
from __future__ import annotations

import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve()
# скиллы: проекта (.claude/skills) или плагина (kit/../skills)
SKILLS = next((c for c in (_HERE.parents[2] / ".claude" / "skills", _HERE.parents[3] / "skills")
               if (c / "task-spec" / "scripts" / "check_task.py").is_file()), None)
if SKILLS is None:
    raise unittest.SkipTest("скиллы task-spec/user-stories не найдены")


def load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, SKILLS / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ct = load("check_task", "task-spec/scripts/check_task.py")
ce = load("check_epics", "user-stories/scripts/check_epics.py")

STORY = """---
id: US-050
title: t
epic: {epic}
status: {status}
---
# US-050: t
### Сценарий 1: ok
### Сценарий 2: отказ
"""


def task(tid: str, extra: str = "", closes: str = "Закрывает: US-050 сц. 1, 2", est: str = "1") -> str:
    return f"""---
id: {tid}
status: ready
owner: implementer
requirements: [FR-001]
depends_on: []
branch: feat/{tid}
pr: null
review_rounds: 0
started: null
finished: null
estimate_h: {est}
progress: 0
{extra}---
# {tid}: проба

## Цель
FR-001: проба.

## Контракт
- нет изменений контракта

## Файлы
- src/a.py (изменить)

## Приёмка
{closes}
Сценарий: отказ на пустом вводе
  Given пусто
  When запуск
  Then ошибка «пусто»

## Не входит
- всё остальное (T-001)

## Зависит от
- нет

## Questions
- нет

## MCP-инструменты
- нет
"""


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.d = Path(tempfile.mkdtemp(prefix="epic-test-", suffix=".agtmp"))
        self.st = self.d / "docs" / "02-stories"
        self.ep = self.d / "docs" / "02-epics"
        self.tasks = self.d / "tasks"
        for p in (self.st, self.ep, self.tasks):
            p.mkdir(parents=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.d, ignore_errors=True)

    def story(self, sid: str = "US-050", epic: str = "EP-01", status: str = "ready") -> None:
        (self.st / f"{sid}.md").write_text(STORY.format(epic=epic, status=status).replace("US-050", sid), encoding="utf-8")

    def epic(self, eid: str, stories: str) -> None:
        (self.ep / f"{eid}.md").write_text(f"---\nid: {eid}\ntitle: e\nstories: {stories}\n---\n# {eid}\n", encoding="utf-8")

    def check_task(self, tid: str, text: str) -> tuple[list[str], list[str]]:
        p = self.tasks / f"{tid}.md"
        p.write_text(text, encoding="utf-8")
        warnings: list[str] = []
        return ct.check_file(str(p), None, str(self.st), warnings), warnings


class TaskStory(Base):
    def test_new_task_without_story_is_error(self) -> None:
        errors, _ = self.check_task("T-189", task("T-189"))
        self.assertTrue(any("story: US-NNN" in e for e in errors), errors)

    def test_legacy_task_without_story_only_warns(self) -> None:
        old, ct.LEGACY_LAST = ct.LEGACY_LAST, 188   # задачи до правила «эпик → история → задача»
        self.addCleanup(setattr, ct, "LEGACY_LAST", old)
        errors, warnings = self.check_task("T-188", task("T-188"))
        self.assertEqual(errors, [])
        self.assertTrue(any("предупреждение" in w and "story" in w for w in warnings), warnings)

    def test_new_task_with_story_epic_and_closes_passes(self) -> None:
        self.story()
        errors, warnings = self.check_task("T-190", task("T-190", "story: US-050\nepic: EP-01\n"))
        self.assertEqual((errors, warnings), ([], []))

    def test_missing_closes_line_is_error(self) -> None:
        self.story()
        errors, _ = self.check_task("T-190", task("T-190", "story: US-050\nepic: EP-01\n", closes=""))
        self.assertTrue(any("Закрывает" in e for e in errors), errors)

    def test_unknown_scenario_number_and_foreign_story(self) -> None:
        self.story()
        errors, _ = self.check_task("T-190", task("T-190", "story: US-050\nepic: EP-01\n", closes="Закрывает: US-050 сц. 1, 7"))
        self.assertTrue(any("[7]" in e for e in errors), errors)
        errors, _ = self.check_task("T-191", task("T-191", "story: US-050\nepic: EP-01\n", closes="Закрывает: US-051 сц. 1"))
        self.assertTrue(any("не история задачи" in e for e in errors), errors)

    def test_closes_does_not_swallow_next_line_numbers(self) -> None:
        self.story()
        errors, _ = self.check_task("T-190", task("T-190", "story: US-050\nepic: EP-01\n", closes="Закрывает: US-050 сц. 1\n9 строк ниже"))
        self.assertEqual(errors, [])

    def test_epic_mismatch_bad_ids_and_missing_story(self) -> None:
        self.story()
        errors, _ = self.check_task("T-190", task("T-190", "story: US-050\nepic: EP-02\n"))
        self.assertTrue(any("не совпадает" in e for e in errors), errors)
        errors, _ = self.check_task("T-191", task("T-191", "story: US-50\nepic: EP-01\n"))
        self.assertTrue(any("не вида US-NNN" in e for e in errors), errors)
        errors, _ = self.check_task("T-192", task("T-192", "story: US-099\n", closes="Закрывает: US-099 сц. 1"))
        self.assertTrue(any("не найдена" in e for e in errors), errors)

    def test_big_estimate_warns_not_fails(self) -> None:
        self.story()
        errors, warnings = self.check_task("T-190", task("T-190", "story: US-050\nepic: EP-01\n", est="3"))
        self.assertEqual(errors, [])
        self.assertTrue(any("дроби" in w for w in warnings), warnings)


class Epics(Base):
    def test_consistent_passes(self) -> None:
        self.story("US-050", "EP-01")
        self.story("US-051", "EP-02")
        self.epic("EP-01", "[US-050]")
        (self.ep / "EP-02.md").write_text("---\nid: EP-02\nstories:\n  - US-051\n---\n", encoding="utf-8")
        self.assertEqual(ce.check(self.ep, self.st), [])

    def test_story_in_no_epic_or_two_epics(self) -> None:
        self.story("US-050", "EP-01")
        self.story("US-051", "EP-01")
        self.epic("EP-01", "[US-050]")
        self.epic("EP-02", "[US-050]")
        errs = ce.check(self.ep, self.st)
        self.assertTrue(any("US-051" in e and "ни в один" in e for e in errs), errs)
        self.assertTrue(any("несколько эпиков" in e for e in errs), errs)

    def test_field_mismatch_missing_field_and_unknown_story(self) -> None:
        self.story("US-050", "EP-02")
        (self.st / "US-051.md").write_text("---\nid: US-051\nstatus: ready\n---\n", encoding="utf-8")
        self.epic("EP-01", "[US-050, US-051, US-077]")
        errs = ce.check(self.ep, self.st)
        self.assertTrue(any("перечислена в EP-01" in e for e in errs), errs)
        self.assertTrue(any("нет поля `epic" in e for e in errs), errs)
        self.assertTrue(any("US-077 не найдена" in e for e in errs), errs)

    def test_superseded_story_may_be_outside_epics(self) -> None:
        self.story("US-050", "EP-01", status="superseded")
        self.story("US-051", "EP-01")
        self.epic("EP-01", "[US-051]")
        self.assertEqual(ce.check(self.ep, self.st), [])

    def test_no_epics_dir_is_not_required(self) -> None:
        shutil.rmtree(self.ep)
        import subprocess
        import sys
        p = subprocess.run([sys.executable, str(SKILLS / "user-stories/scripts/check_epics.py"), str(self.ep), str(self.st)],
                           capture_output=True)
        self.assertEqual(p.returncode, 0)


if __name__ == "__main__":
    unittest.main()
