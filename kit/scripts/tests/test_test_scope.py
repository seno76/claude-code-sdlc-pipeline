#!/usr/bin/env python3
"""Тесты scripts/test_scope.py: в прогон «по задаче» попадают только тесты задачи ветки и изменённые веткой файлы.

  python3 scripts/run_clean.py exec --skill tdd-cycle -- python3 -m unittest scripts/tests/test_test_scope.py

Каждый тест — во временном git-репозитории с копией scripts/test_scope.py; каталог удаляется после теста.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]


class TestScope(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Path(tempfile.mkdtemp(prefix="scope-test-"))
        self.addCleanup(shutil.rmtree, self.repo, True)
        self.g("init", "-q", "-b", "master")
        self.g("config", "user.email", "t@example.invalid")
        self.g("config", "user.name", "t")
        (self.repo / "scripts").mkdir()
        shutil.copy2(SCRIPTS / "test_scope.py", self.repo / "scripts/test_scope.py")
        self.write("tests/test_a.py", "def t001_a():\n    pass\n")
        self.write("tests/b.test.ts", "test('t002_b', () => {});\n")
        self.write("tests/README.md", "t003_ не код\n")
        self.commit("base")

    def g(self, *args: str) -> str:
        r = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def write(self, rel: str, text: str) -> None:
        p = self.repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def commit(self, msg: str) -> None:
        self.g("add", "-A")
        self.g("commit", "-q", "-m", msg)

    def scope(self, *args: str) -> list[str]:
        r = subprocess.run([sys.executable, "scripts/test_scope.py", *args], cwd=self.repo, capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stderr)
        return [ln for ln in r.stdout.splitlines() if ln]

    def test_no_task_branch_selects_nothing(self) -> None:
        self.assertEqual(self.scope(), [])
        self.assertEqual(self.scope("--unit"), [])

    def test_task_branch_selects_own_tests_any_language(self) -> None:
        self.g("switch", "-q", "-c", "feat/T-002-b")
        self.assertEqual(self.scope(), ["tests/b.test.ts"])
        self.assertEqual(self.scope("--unit"), ["t002_"])

    def test_changed_test_file_is_selected_but_not_docs(self) -> None:
        self.g("switch", "-q", "-c", "feat/T-009-x")
        self.write("tests/test_a.py", "def t001_a():\n    assert True\n")
        self.write("tests/README.md", "правка\n")
        self.assertEqual(self.scope(), ["tests/test_a.py"])


if __name__ == "__main__":
    unittest.main()
