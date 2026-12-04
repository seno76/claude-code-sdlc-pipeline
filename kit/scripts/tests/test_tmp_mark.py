#!/usr/bin/env python3
"""Тесты scripts/tmp_mark.py и проверки временного в diff_guard.

  python3 scripts/run_clean.py exec --skill self-check -- python3 -m unittest scripts/tests/test_tmp_mark.py

Всё создаётся во временном каталоге теста (TMP прогона) и удаляется в tearDown.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import tmp_mark as tm  # noqa: E402  # импорт после sys.path.insert: тестируемый скрипт

# diff_guard.py — в скиллах: проекта (.claude/skills) или плагина (kit/../skills)
DIFF_GUARD = next((c for c in (SCRIPTS.parent / ".claude" / "skills" / "self-check" / "scripts" / "diff_guard.py",
                               SCRIPTS.parents[1] / "skills" / "self-check" / "scripts" / "diff_guard.py")
                   if c.is_file()), None)
T = tm.TOKEN


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   check=True, capture_output=True)


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.d = Path(tempfile.mkdtemp(prefix="tm-test-"))
        self.log: list[str] = []

    def tearDown(self) -> None:
        shutil.rmtree(self.d, ignore_errors=True)

    def new(self, name: str, task: str = "T-901", until: str = "task", **kw) -> Path:
        return tm.new(self.d / name, task, until, kw.pop("purpose", "проба"), **kw)


class Marking(Base):
    def test_name_suffix_before_last_extension(self) -> None:
        self.assertEqual(tm.marked_name("probe.rs"), "probe.agtmp.rs")
        self.assertEqual(tm.marked_name("a.tar.gz"), "a.tar.agtmp.gz")
        self.assertEqual(tm.marked_name("noext"), "noext.agtmp")
        self.assertEqual(tm.marked_name(".gitignore"), ".gitignore.agtmp")
        self.assertEqual(tm.marked_name("x.agtmp.rs"), "x.agtmp.rs")
        self.assertEqual(tm.marked_name("data", is_dir=True), "data.agtmp")

    def test_marker_comment_by_type(self) -> None:
        cases = {"a.rs": "// ", "b.py": "# ", "c.md": "<!-- ", "e.css": "/* ", "f.bat": "REM ", "h.sql": "-- ",
                 "run.log": "", ".gitignore": "# ", "s.yaml": "# "}
        for name, prefix in cases.items():
            p = self.new(name, regen="make x")
            first = p.read_text(encoding="utf-8").splitlines()[0]
            self.assertTrue(first.startswith(prefix + T + " task=T-901 until=task"), (name, first))
            fl = tm.read_marker(p)
            self.assertEqual((fl["task"], fl["until"], fl["purpose"], fl["regen"]), ("T-901", "task", "проба", "make x"))

    def test_json_key_binary_and_dir(self) -> None:
        j = self.new("d.json")
        self.assertEqual(json.loads(j.read_text(encoding="utf-8"))[tm.JSON_KEY].split()[0], "task=T-901")
        self.assertEqual(tm.read_marker(j)["until"], "task")
        png = self.new("g.png")
        self.assertEqual(png.name, "g.agtmp.png")
        self.assertEqual(png.stat().st_size, 0, "бинарный — только имя")
        dd = tm.new(self.d / "data", "T-901", "test", "каталог", is_dir=True)
        self.assertEqual(dd.name, "data.agtmp")
        self.assertEqual(tm.dir_marker(dd)["until"], "test")

    def test_quotes_in_purpose_roundtrip(self) -> None:
        p = self.new("q.rs", purpose='кавычки "внутри" и \\ слэш')
        self.assertEqual(tm.read_marker(p)["purpose"], 'кавычки "внутри" и \\ слэш')

    def test_new_refuses_bad_input(self) -> None:
        with self.assertRaises(ValueError):
            tm.new(self.d / "a.rs", "T-901", "task", "  ")
        with self.assertRaises(ValueError):
            tm.new(self.d / "a.rs", "901", "task", "p")
        with self.assertRaises(ValueError):
            tm.new(self.d / "a.rs", "T-901", "later", "p")
        self.new("a.rs")
        with self.assertRaises(FileExistsError):
            self.new("a.rs")

    def test_marker_only_after_shebang_and_not_deeper(self) -> None:
        (self.d / "s.sh").write_text(f'#!/bin/sh\n# {T} task=T-901 until=test purpose="p"\n', encoding="utf-8")
        (self.d / "deep.sh").write_text(f'#!/bin/sh\n\n# {T} task=T-901 until=test\n', encoding="utf-8")
        (self.d / "doc.md").write_text(f"# {T} — что это\n", encoding="utf-8")   # слово без полей — не маркер
        self.assertIsNotNone(tm.read_marker(self.d / "s.sh"))
        self.assertIsNone(tm.read_marker(self.d / "deep.sh"))
        self.assertIsNone(tm.read_marker(self.d / "doc.md"))


class Selection(Base):
    def test_task_rule_name_only_belongs_to_task_worktree(self) -> None:
        wt = self.d / "T-902"
        wt.mkdir()
        (wt / "clip.agtmp.mp4").touch()                 # только имя, в worktree задачи
        (self.d / "other.agtmp.png").touch()            # только имя, чужой корень
        self.new("mine.rs", task="T-902")
        self.new("theirs.rs", task="T-903")
        names = {i.path.name for i in tm.collect([self.d, wt], task="T-902")}
        self.assertEqual(names, {"clip.agtmp.mp4", "mine.agtmp.rs"})

    def test_task_worktree_found_by_branch_not_dir_name(self) -> None:
        main = self.d / "main"
        main.mkdir()
        git(main, "init", "-q", "-b", "master")
        (main / "a.txt").write_text("a\n", encoding="utf-8")
        git(main, "add", ".")
        git(main, "commit", "-qm", "init")
        wt = main / ".claude" / "worktrees" / "agent-x"
        git(main, "worktree", "add", "-q", "-b", "feat/T-909", str(wt))
        (wt / "clip.agtmp.mp4").touch()          # только имя — принадлежит задаче по ветке worktree
        self.assertIn(wt.resolve(), [p.resolve() for p in tm.task_worktrees(main, "T-909")])
        rc = tm.clean("T-909", roots=tm.default_roots("T-909", start=main), journal_root=self.d, log=self.log.append)
        self.assertEqual(rc, 0, self.log)
        self.assertFalse((wt / "clip.agtmp.mp4").exists(), self.log)
        git(main, "worktree", "remove", "--force", str(wt))

    def test_task_number_in_name_needs_case_and_bounds(self) -> None:
        self.assertTrue(tm.task_in_name("myapp-T-183-1.agtmp", "T-183"))
        self.assertTrue(tm.task_in_name("x.T-183", "T-183"))
        self.assertFalse(tm.task_in_name("myapp-test-12345-0", "T-123"))
        self.assertFalse(tm.task_in_name("myapp-T-1830", "T-183"))
        self.assertFalse(tm.task_in_name("xT-183", "T-183"))
        self.assertFalse(tm.task_in_name("t-183", "T-183"))

    def test_junction_is_not_followed(self) -> None:
        if os.name != "nt":
            self.skipTest("junction — только Windows")
        outside = self.d / "outside"
        outside.mkdir()
        (outside / "x.agtmp.rs").touch()
        root = self.d / "root"
        root.mkdir()
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(root / "j"), str(outside)], capture_output=True)
        if r.returncode:
            self.skipTest("mklink /J недоступен")
        try:
            self.assertEqual(tm.collect([root]), [])
        finally:
            os.rmdir(root / "j")

    def test_until_filter_and_pruned_dirs(self) -> None:
        self.new("a.rs", until="test")
        self.new("b.rs", until="task")
        for d in ("target", "node_modules", ".git"):
            (self.d / d).mkdir()
            (self.d / d / "x.agtmp.rs").touch()
        self.assertEqual({i.path.name for i in tm.collect([self.d], until="test")}, {"a.agtmp.rs"})
        self.assertEqual(len(tm.collect([self.d], until="task")), 2)

    def test_clean_deletes_all_task_items_journals_and_warns_without_purpose(self) -> None:
        wt = self.d / "T-904"
        wt.mkdir()
        (wt / "nopurpose.agtmp.bin").touch()
        tm.new(wt / "t.rs", "T-904", "test", "забытое после теста", regen="make test-x")
        tm.new(wt / "keep.rs", "T-905", "task", "чужое")
        rc = tm.clean("T-904", until="task", roots=[wt], journal_root=self.d, log=self.log.append)
        self.assertEqual(rc, 0, self.log)
        self.assertEqual(sorted(p.name for p in wt.iterdir()), ["keep.agtmp.rs"])
        self.assertTrue(any("purpose не указан" in m for m in self.log), self.log)
        self.assertIn("TMP-CLEAN: OK", self.log[-1])
        j = (self.d / "tests" / "reports" / "T-904-tmp-cleanup.log").read_text(encoding="utf-8")
        self.assertIn("purpose: не указан", j)
        self.assertIn("regen: make test-x", j)

    def test_clean_fails_on_tracked_marked_file(self) -> None:
        git(self.d, "init", "-q")
        self.new("leak.rs", task="T-906")
        git(self.d, "add", ".")
        git(self.d, "commit", "-qm", "x")
        rc = tm.clean("T-906", roots=[self.d], journal_root=self.d, log=self.log.append)
        self.assertEqual(rc, 1)
        self.assertTrue(self.log[-1].startswith("TMP-CLEAN: FAIL"), self.log)
        self.assertTrue((self.d / "leak.agtmp.rs").exists())

    def test_system_temp_by_task_name_or_marker(self) -> None:
        old = os.environ.get("PIPELINE_REAL_TEMP")
        os.environ["PIPELINE_REAL_TEMP"] = str(self.d)
        old_globs, tm.SYSTEM_GLOBS = tm.SYSTEM_GLOBS, ["myapp-*"]   # как PIPELINE_SYSTEM_TEMP_GLOBS=myapp-*
        try:
            (self.d / "myapp-T-907-1").mkdir()
            tm.new(self.d / "x", "T-907", "test", "p", is_dir=True)
            (self.d / "myapp-other").mkdir()
            (self.d / "unrelated.tmp").touch()
            got = {i.path.name for i in tm.collect([], task="T-907", system_temp=True)}
            self.assertEqual(got, {"myapp-T-907-1", "x.agtmp"})
            self.assertEqual(len(tm.collect([], system_temp=True)), 3)
        finally:
            tm.SYSTEM_GLOBS = old_globs
            if old is None:
                os.environ.pop("PIPELINE_REAL_TEMP", None)
            else:
                os.environ["PIPELINE_REAL_TEMP"] = old


class Promote(Base):
    def test_promote_strips_suffix_and_marker(self) -> None:
        p = self.new("f.py")
        p.write_text(p.read_text(encoding="utf-8") + "print(1)\n", encoding="utf-8")
        dst = tm.promote(p, str(self.d / "fx") + "/")
        self.assertEqual(dst.name, "f.py")
        self.assertEqual(dst.read_text(encoding="utf-8"), "print(1)\n")
        self.assertFalse(p.exists())
        j = self.new("d.json")
        dst = tm.promote(j, self.d / "fx" / "dd.agtmp.json")
        self.assertEqual(dst.name, "dd.json")
        self.assertEqual(json.loads(dst.read_text(encoding="utf-8")), {})

    def test_promote_refuses_unmarked(self) -> None:
        (self.d / "plain.txt").write_text("x", encoding="utf-8")
        with self.assertRaises(ValueError):
            tm.promote(self.d / "plain.txt", self.d / "fx" / "")


@unittest.skipIf(DIFF_GUARD is None, "diff_guard.py не найден (скилл self-check не установлен)")
class DiffGuardTmp(Base):
    def test_refuses_agtmp_path_and_marker_line(self) -> None:
        r = self.d / "repo"
        r.mkdir()
        git(r, "init", "-q", "-b", "main")
        (r / "a.txt").write_text("a\n", encoding="utf-8")
        git(r, "add", ".")
        git(r, "commit", "-qm", "init")
        git(r, "checkout", "-qb", "feat")
        task = self.d / "T-908.md"
        task.write_text("## Файлы\n- `*`\n", encoding="utf-8")

        def guard() -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, str(DIFF_GUARD), str(task), "--base", "main", "--root", str(r)],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace")
        (r / "ok.rs").write_text("fn x() {}\n", encoding="utf-8")
        git(r, "add", ".")
        git(r, "commit", "-qm", "ok")
        self.assertEqual(guard().returncode, 0, guard().stdout)
        (r / "x.agtmp.rs").write_text("// x\n", encoding="utf-8")
        (r / "leak.py").write_text(f"# {T} task=T-908 until=test\n", encoding="utf-8")
        (r / "CLAUDE.md").write_text(f"правило: {T}\n", encoding="utf-8")   # файл соглашения — исключение
        git(r, "add", ".")
        git(r, "commit", "-qm", "leak")
        res = guard()
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("x.agtmp.rs:0:", res.stdout)
        self.assertIn("leak.py:1:", res.stdout)
        self.assertNotIn("CLAUDE.md", res.stdout)


if __name__ == "__main__":
    unittest.main()
