#!/usr/bin/env python3
"""Тесты отметки зелёного check.sh и хука коммита: проверка пропускается только для проверенного дерева.

  python3 scripts/run_clean.py exec --skill self-check -- python3 -m unittest scripts/tests/test_check_stamp.py

Каждый тест — во временном git-репозитории: настоящий хук плагина hooks/pre-commit-check.sh и scripts/check_stamp.py,
вместо check.sh — заглушка, которая отмечает свой запуск в файле. Проверяется главное: хук не пропускает check для
дерева, которое check не видел (правка после прогона, файл не в индексе, правка во время прогона, другой режим/цель).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from run_clean import resolve_cmd  # noqa: E402  bash Git for Windows, не WSL

# хук — в плагине (kit/../hooks) или в проекте (.claude/hooks), если его туда скопировали
HOOK = next((c for c in (SCRIPTS.parents[1] / "hooks" / "pre-commit-check.sh",
                         SCRIPTS.parent / ".claude" / "hooks" / "pre-commit-check.sh") if c.is_file()), None)
TARGET = "default"
FAKE_CHECK = '#!/usr/bin/env bash\necho ran >> "$CHECK_MARKER"\nexit "${FAKE_RC:-0}"\n'


@unittest.skipIf(HOOK is None, "hooks/pre-commit-check.sh не найден")
class CheckStampHook(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Path(tempfile.mkdtemp(prefix="stamp-test-"))
        self.marker = self.repo.parent / f"{self.repo.name}.marker"
        self.g("init", "-q")
        (self.repo / ".gitignore").write_text(".pipeline-cache/\n__pycache__/\n", encoding="utf-8")
        for rel, src in ((".claude/hooks/pre-commit-check.sh", HOOK), ("scripts/check_stamp.py", SCRIPTS / "check_stamp.py")):
            (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, self.repo / rel)
        chk = self.repo / ".claude/skills/stack-profile/scripts/check.sh"
        chk.parent.mkdir(parents=True)
        chk.write_text(FAKE_CHECK, encoding="utf-8", newline="\n")
        chk.chmod(0o755)
        self.write("src/lib.rs", "pub fn a() {}\n")
        self.write("docs/notes.md", "x\n")
        self.g("add", "-A")
        self.g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

    def tearDown(self) -> None:
        shutil.rmtree(self.repo, ignore_errors=True)
        self.marker.unlink(missing_ok=True)

    # -------------------------------------------------------------- помощники
    def g(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True,
                              text=True).stdout

    def write(self, rel: str, text: str) -> None:
        p = self.repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")

    def stamp(self, *args: str) -> subprocess.CompletedProcess:
        env = {k: v for k, v in os.environ.items() if k != "GIT_INDEX_FILE"}
        return subprocess.run([sys.executable, "scripts/check_stamp.py", *args], cwd=self.repo, env=env,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")

    def green_check(self, mode: str = "fast", target: str = TARGET) -> None:
        """Как check.sh: отпечаток в начале прогона, отметка в конце зелёного."""
        fp = self.stamp("fingerprint").stdout.strip()
        self.assertEqual(len(fp), 64)
        self.stamp("record", "--mode", mode, "--target", target, "--fp", fp)

    def hook_runs_check(self) -> bool:
        """Запустить хук на `git -C <repo> commit`; True — хук вызвал check.sh."""
        self.marker.unlink(missing_ok=True)
        payload = json.dumps({"tool_input": {"command": f'git -C "{self.repo.as_posix()}" commit -m x'},
                              "cwd": str(self.repo)})
        env = dict(os.environ, CHECK_MARKER=str(self.marker), CLAUDE_PROJECT_DIR=str(self.repo))
        env.pop("CHECK_TARGET", None)
        p = subprocess.run(resolve_cmd(["bash", str(self.repo / ".claude/hooks/pre-commit-check.sh")]),
                           input=payload, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        self.assertIn(p.returncode, (0, 2), p.stderr)
        return self.marker.exists()

    def stage_code_change(self) -> None:
        self.write("src/lib.rs", "pub fn a() {}\npub fn b() {}\n")
        self.g("add", "src/lib.rs")

    # -------------------------------------------------------------- тесты
    def test_no_stamp_runs_check(self) -> None:
        self.stage_code_change()
        self.assertTrue(self.hook_runs_check(), "без отметки check обязан выполняться")

    def test_same_tree_skips_check(self) -> None:
        self.stage_code_change()
        self.green_check()
        self.assertEqual(self.stamp("match", "--target", TARGET).returncode, 0)
        self.assertFalse(self.hook_runs_check(), "дерево проверено — повтор не нужен")

    def test_new_files_staged_after_check_skip(self) -> None:
        # проверка видела новый тест-файл в рабочей копии; агент добавил его в индекс — то же дерево
        self.write("tests/t1.rs", "#[test] fn t() {}\n")
        self.write("src/lib.rs", "pub fn c() {}\n")
        self.green_check()
        self.g("add", "-A")
        self.assertFalse(self.hook_runs_check())

    def test_edit_after_check_runs_check(self) -> None:
        self.stage_code_change()
        self.green_check()
        self.write("src/lib.rs", "pub fn a() {}\npub fn b() { todo!() }\n")
        self.g("add", "src/lib.rs")
        self.assertTrue(self.hook_runs_check(), "правка после зелёного прогона — дерево не проверялось")

    def test_unstaged_edit_after_check_runs_check(self) -> None:
        # индекс совпадает с проверенным, но рабочая копия — нет (commit -a закоммитил бы непроверенное)
        self.stage_code_change()
        self.green_check()
        self.write("src/lib.rs", "broken")
        self.assertTrue(self.hook_runs_check())

    def test_checked_file_missing_from_index_skips(self) -> None:
        # коммит части проверенного дерева (как test→feat) — файл, которого нет в индексе, остаётся
        # как в HEAD; рабочая копия == проверенное дерево, повтор не нужен
        self.write("src/extra.rs", "pub fn e() {}\n")
        self.stage_code_change()
        self.green_check()
        self.assertFalse(self.hook_runs_check())

    # ------------------------------------------- раздельные коммиты test→feat
    def checked_tests_and_code(self) -> None:
        self.write("tests/t1.rs", "#[test] fn t() {}\n")
        self.write("src/lib.rs", "pub fn a() {}\npub fn t1() {}\n")
        self.green_check()

    def test_partial_index_same_worktree_matches(self) -> None:
        self.checked_tests_and_code()
        self.g("add", "tests/t1.rs")   # коммит test(...) — только тесты
        self.assertEqual(self.stamp("match", "--target", TARGET).returncode, 0)
        self.assertFalse(self.hook_runs_check())
        self.g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "test")
        self.g("add", "-A")             # затем feat(...) — остальное
        self.assertFalse(self.hook_runs_check())

    def test_partial_index_worktree_changed_runs_check(self) -> None:
        self.checked_tests_and_code()
        self.g("add", "tests/t1.rs")
        self.write("src/lib.rs", "pub fn a() {}\npub fn t1() { todo!() }\n")
        self.assertEqual(self.stamp("match", "--target", TARGET).returncode, 1)
        self.assertTrue(self.hook_runs_check())

    def test_index_version_not_checked_runs_check(self) -> None:
        # в индексе версия файла, которой нет ни в проверенном дереве, ни в HEAD, хотя рабочая копия вернулась
        self.checked_tests_and_code()
        self.write("src/lib.rs", "pub fn broken(\n")
        self.g("add", "src/lib.rs")
        self.write("src/lib.rs", "pub fn a() {}\npub fn t1() {}\n")
        self.assertEqual(self.stamp("match", "--target", TARGET).returncode, 1)
        self.assertTrue(self.hook_runs_check())

    def test_staged_deletion_of_checked_file_runs_check(self) -> None:
        self.checked_tests_and_code()
        self.g("rm", "-q", "--cached", "src/lib.rs")   # в коммит уйдёт удаление, а проверка видела файл
        self.assertEqual(self.stamp("match", "--target", TARGET).returncode, 1)

    def drop_listing(self) -> None:
        p = Path(self.g("rev-parse", "--path-format=absolute", "--git-path", "check-stamp.json").strip())
        data = json.loads(p.read_text(encoding="utf-8"))
        data.pop("listing")
        p.write_text(json.dumps(data), encoding="utf-8")

    def test_old_stamp_without_listing_partial_index_runs_check(self) -> None:
        self.checked_tests_and_code()
        self.drop_listing()
        self.g("add", "tests/t1.rs")
        self.assertEqual(self.stamp("match", "--target", TARGET).returncode, 1)

    def test_old_stamp_without_listing_full_index_matches(self) -> None:
        self.checked_tests_and_code()
        self.drop_listing()
        self.g("add", "-A")
        self.assertEqual(self.stamp("match", "--target", TARGET).returncode, 0)

    # ------------------------------------------- *.md в tests/ и коммит слияния
    def test_md_in_tests_is_not_code(self) -> None:
        self.write("tests/fixtures/INDEX.md", "| файл | что |\n")
        self.g("add", "-A")
        self.assertFalse(self.hook_runs_check(), "реестр фикстур — не код")

    def test_md_in_tests_after_check_still_matches(self) -> None:
        self.stage_code_change()
        self.green_check()
        self.write("tests/fixtures/INDEX.md", "| файл | что |\n")
        self.g("add", "-A")
        self.assertEqual(self.stamp("match", "--target", TARGET).returncode, 0)

    def commit_all(self, msg: str) -> None:
        self.g("add", "-A")
        self.g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", msg)

    def start_merge(self, branch_files: dict, main_files: dict) -> None:
        """Ветка feat/T-001 с branch_files, master с main_files, затем `git merge --no-commit` (конфликт допустим)."""
        main = self.g("rev-parse", "--abbrev-ref", "HEAD").strip()
        self.g("checkout", "-qb", "feat/T-001")
        for rel, text in branch_files.items():
            self.write(rel, text)
        self.commit_all("feat")
        self.g("checkout", "-q", main)
        for rel, text in main_files.items():
            self.write(rel, text)
        self.commit_all("main")
        subprocess.run(["git", "-C", str(self.repo), "merge", "--no-commit", "--no-ff", "-q", "feat/T-001"],
                       capture_output=True)
        self.assertTrue((self.repo / ".git" / "MERGE_HEAD").exists())

    def test_clean_merge_skips_check(self) -> None:
        self.start_merge({"src/lib.rs": "pub fn a() {}\npub fn b() {}\n"}, {"docs/notes.md": "z\n"})
        self.assertFalse(self.hook_runs_check(), "код ветки проверен у автора и runner — слияние не собираем")

    def test_merge_with_docs_conflict_only_skips_check(self) -> None:
        self.start_merge({"src/lib.rs": "pub fn a() {}\npub fn b() {}\n", "docs/notes.md": "branch\n"},
                         {"docs/notes.md": "main\n"})
        self.write("docs/notes.md", "resolved\n")
        self.g("add", "docs/notes.md")
        self.assertFalse(self.hook_runs_check(), "конфликт в документах — не повод собирать")

    def test_merge_code_conflict_resolved_by_hand_runs_check(self) -> None:
        self.start_merge({"src/lib.rs": "pub fn branch() {}\n"}, {"src/lib.rs": "pub fn main() {}\n"})
        self.write("src/lib.rs", "pub fn branch() {}\npub fn main() {}\n")
        self.g("add", "src/lib.rs")
        self.assertTrue(self.hook_runs_check(), "ручное разрешение конфликта в коде не проверялось")

    def test_clean_merge_with_extra_code_in_index_runs_check(self) -> None:
        self.start_merge({"src/lib.rs": "pub fn a() {}\npub fn b() {}\n"}, {"docs/notes.md": "z\n"})
        self.write("src/extra.rs", "pub fn e() {}\n")
        self.g("add", "src/extra.rs")
        self.assertTrue(self.hook_runs_check(), "посторонний код в коммите слияния")

    def test_clean_merge_with_unstaged_code_edit_runs_check(self) -> None:
        self.start_merge({"src/lib.rs": "pub fn a() {}\npub fn b() {}\n"}, {"docs/notes.md": "z\n"})
        self.write("src/lib.rs", "broken")
        self.assertTrue(self.hook_runs_check())

    def test_build_paths_file_extends_code(self) -> None:
        # профиль стека объявил docs/ux входом сборки (тесты читают оттуда документы) — правка влияет на сборку
        self.write("docs/ux/design.md", "# v2\n")
        self.g("add", "-A")
        self.assertFalse(self.hook_runs_check(), "без build_paths.txt docs/ux — не код")
        self.write(".claude/skills/stack-profile/build_paths.txt", "# вход сборки\nsrc\ntests\ndocs/ux\n")
        self.assertTrue(self.hook_runs_check())

    def test_partial_stage_runs_check(self) -> None:
        self.write("src/lib.rs", "pub fn a() {}\n// v2\n")
        self.green_check()
        self.write("src/other.rs", "x")
        self.g("add", "src/lib.rs")
        self.assertTrue(self.hook_runs_check())

    def test_change_during_run_writes_no_stamp(self) -> None:
        self.stage_code_change()
        fp = self.stamp("fingerprint").stdout.strip()
        self.write("src/lib.rs", "pub fn changed_while_building() {}\n")   # агент правил, пока шла сборка
        self.g("add", "src/lib.rs")
        self.stamp("record", "--mode", "fast", "--target", TARGET, "--fp", fp)
        self.assertNotEqual(self.stamp("match", "--target", TARGET).returncode, 0)
        self.assertTrue(self.hook_runs_check())

    def test_scope_mode_is_not_a_fast_check(self) -> None:
        self.stage_code_change()
        self.green_check(mode="scope")
        self.assertTrue(self.hook_runs_check(), "режим «по задаче» гоняет не все модульные тесты")

    def test_full_mode_counts(self) -> None:
        self.stage_code_change()
        self.green_check(mode="full")
        self.assertFalse(self.hook_runs_check())

    def test_other_target_runs_check(self) -> None:
        self.stage_code_change()
        self.green_check(target="other-target")
        self.assertTrue(self.hook_runs_check())

    def test_docs_edit_after_check_still_skips(self) -> None:
        # статус задачи и документы не входят в сборку — их правка не требует повторной проверки кода
        self.stage_code_change()
        self.green_check()
        self.write("docs/notes.md", "y\n")
        self.g("add", "docs/notes.md")
        self.assertFalse(self.hook_runs_check())

    def test_failed_check_clears_stamp(self) -> None:
        self.stage_code_change()
        self.green_check()
        self.stamp("clear")
        self.assertTrue(self.hook_runs_check())

    def test_old_stamp_runs_check(self) -> None:
        self.stage_code_change()
        self.green_check()
        p = Path(self.g("rev-parse", "--path-format=absolute", "--git-path", "check-stamp.json").strip())
        data = json.loads(p.read_text(encoding="utf-8"))
        data["time"] = time.time() - 25 * 3600
        p.write_text(json.dumps(data), encoding="utf-8")
        self.assertTrue(self.hook_runs_check())

    def test_corrupt_stamp_runs_check(self) -> None:
        self.stage_code_change()
        self.green_check()
        p = Path(self.g("rev-parse", "--path-format=absolute", "--git-path", "check-stamp.json").strip())
        p.write_text("{not json", encoding="utf-8")
        self.assertTrue(self.hook_runs_check())

    def test_real_index_untouched(self) -> None:
        self.write("src/new.rs", "x")   # неотслеживаемый: отпечаток рабочей копии не должен добавить его в индекс
        before = self.g("ls-files", "-s")
        self.stamp("fingerprint")
        self.assertEqual(self.g("ls-files", "-s"), before)
        self.assertIn("src/new.rs", self.g("status", "--porcelain"))


if __name__ == "__main__":
    unittest.main()
