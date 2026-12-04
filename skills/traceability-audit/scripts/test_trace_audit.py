#!/usr/bin/env python3
"""Тесты trace_audit.py (stdlib unittest, без зависимостей).

Запуск: python3 skills/traceability-audit/scripts/test_trace_audit.py (из корня плагина)
"""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import trace_audit

HERE = Path(__file__).resolve().parent
TEMPLATES = HERE.parent / "assets"

SRS_ITER = """# SRS

| ID | Итерация | Требование | Тип | Источник | Приоритет | Обоснование | Верификация |
|----|----|----|----|----|----|----|----|
| FR-001 | 1 | Снимок | FR | человек: Must 1 | Must | — | test |
| FR-002 | 2 | Пометки | FR | человек: Must 5 | Should | — | test |
| FR-003 | 2 | Пауза | FR | человек: approvals | Must | — | test |
| FR-004 | — | Редактор | FR | человек: Won't | Won't | — | — |

| ID | Итерация | Характеристика | Требование | Условия измерения | Источник | Приоритет | Верификация |
|----|----|----|----|----|----|----|----|
| NFR-001a | 1 | Производительность | Звук в пределах 45 мс | стенд | человек | Must | test |

## Сводка (не таблица определений)

| CR | Что | Приоритет | Итерация | Требования |
|----|----|----|----|----|
| CR-001 | пометки | Must | 1 | FR-002 |
"""

CSV_HEADER = "req_id,story_id,task_id,test_id,module\n"


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = trace_audit.main(["trace_audit.py", *map(str, args)])
    return code, out.getvalue()


class DefaultBehaviour(unittest.TestCase):
    """Без --iteration — прежнее поведение на образцах скилла."""

    def test_good_sample_exit_0(self):
        code, out = run(TEMPLATES / "02-traceability.good.csv", TEMPLATES / "02-requirements.sample.md")
        self.assertEqual(code, 0)
        self.assertIn("Must без test_id: 0", out)
        self.assertNotIn("Итерация", out)

    def test_bad_sample_exit_1(self):
        code, out = run(TEMPLATES / "02-traceability.bad.csv", TEMPLATES / "02-requirements.sample.md")
        self.assertEqual(code, 1)
        self.assertIn("[ERROR]", out)

    def test_wrong_arg_count_exit_2(self):
        code, _ = run(TEMPLATES / "02-traceability.good.csv")
        self.assertEqual(code, 2)


class IterationFilter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.srs = d / "srs.md"
        self.srs.write_text(SRS_ITER, encoding="utf-8")
        self.csv = d / "trace.csv"

    def tearDown(self):
        self.tmp.cleanup()

    def write_csv(self, body):
        self.csv.write_text(CSV_HEADER + body, encoding="utf-8")

    def test_only_iteration_1_requirements_are_checked(self):
        # FR-003 (Must, итерация 2) без теста не мешает итерации 1.
        self.write_csv("FR-001,US-001,T-001,test_a,app\nNFR-001a,US-001,T-001,test_b,app\nFR-003,US-002,,,\n")
        code, out = run(self.csv, self.srs, "--iteration", "1")
        self.assertEqual(code, 0, out)
        self.assertIn("Требований всего: 2; Must: 2; Must без test_id: 0", out)
        self.assertNotIn("FR-003", out.split("| req_id |")[0])

    def test_iteration_1_must_gap_fails(self):
        self.write_csv("FR-001,US-001,T-001,,app\nNFR-001a,US-001,T-001,test_b,app\n")
        code, out = run(self.csv, self.srs, "--iteration", "1")
        self.assertEqual(code, 1)
        self.assertIn("FR-001 (Must) без test_id [ERROR]", out)

    def test_suffixed_id_is_a_requirement_not_a_stray_csv_row(self):
        self.write_csv("FR-001,US-001,T-001,test_a,app\n")
        code, out = run(self.csv, self.srs, "--iteration", "1")
        self.assertEqual(code, 1)
        self.assertIn("NFR-001a (Must) нет строки в CSV; без task_id; без test_id", out)
        self.assertNotIn("отсутствует в SRS", out)

    def test_priority_comes_from_priority_column_not_source(self):
        # FR-002: «человек: Must 5» в источнике, приоритет Should — пробел только WARN.
        self.write_csv("FR-003,US-002,T-002,test_c,app\n")
        code, out = run(self.csv, self.srs, "--iteration", "2")
        self.assertEqual(code, 0, out)
        self.assertIn("FR-002 (Should) нет строки в CSV; без task_id; без test_id [WARN]", out)
        self.assertIn("Требований всего: 2; Must: 1;", out)

    def test_dash_iteration_belongs_to_no_iteration(self):
        self.write_csv("")
        for n in ("1", "2"):
            _, out = run(self.csv, self.srs, "--iteration", n)
            self.assertNotIn("FR-004", out)

    def test_csv_row_of_other_iteration_is_not_reported_missing(self):
        self.write_csv("FR-001,US-001,T-001,test_a,app\nNFR-001a,US-001,T-001,test_b,app\nFR-002,US-002,,,\n")
        _, out = run(self.csv, self.srs, "--iteration", "1")
        self.assertNotIn("отсутствует в SRS", out)

    def test_csv_row_unknown_to_srs_is_still_reported(self):
        self.write_csv("FR-001,US-001,T-001,test_a,app\nNFR-001a,US-001,T-001,test_b,app\nFR-777,US-009,,x,\n")
        _, out = run(self.csv, self.srs, "--iteration", "1")
        self.assertIn("FR-777 отсутствует в SRS", out)

    def test_bad_iteration_value_exit_2(self):
        self.write_csv("")
        # «²» и «١» — isdigit() True, но не ASCII-число.
        for extra in (["--iteration"], ["--iteration", "x"], ["--iteration", "²"], ["--iteration", "١"],
                      ["--iteration", "-1"]):
            code, _ = run(self.csv, self.srs, *extra)
            self.assertEqual(code, 2)

    def test_iteration_without_requirements_exit_1(self):
        self.write_csv("FR-001,US-001,T-001,test_a,app\n")
        code, out = run(self.csv, self.srs, "--iteration", "3")
        self.assertEqual(code, 1)
        self.assertIn("нет требований итерации 3 в столбце «Итерация»", out)
        self.assertNotIn("Требований всего", out)

    def test_srs_without_iteration_column_exit_1(self):
        self.write_csv("")
        code, out = run(self.csv, TEMPLATES / "02-requirements.sample.md", "--iteration", "1")
        self.assertEqual(code, 1)
        self.assertIn("нет таблиц требований со столбцом «Итерация»", out)


if __name__ == "__main__":
    unittest.main()
