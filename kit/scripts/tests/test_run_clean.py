#!/usr/bin/env python3
"""Тесты scripts/run_clean.py: кэш сборки постоянный, остальное правило «диск после = до» в силе.

  python3 scripts/run_clean.py exec --skill self-check -- python3 -m unittest scripts/tests/test_run_clean.py

Каждый тест — во временном git-репозитории (TMP прогона), run_clean запускается в нём отдельным процессом.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RUN_CLEAN = Path(__file__).resolve().parents[1] / "run_clean.py"
MB = 2**20


def write(path: str, size: int = 10) -> str:
    """Команда для прогона: создать файл заданного размера."""
    return f"import pathlib; p = pathlib.Path({path!r}); p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b'x' * {size})"


class RunCleanCache(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Path(tempfile.mkdtemp(prefix="rc-test-"))
        g = ["git", "-C", str(self.repo)]
        subprocess.run([*g, "init", "-q"], check=True)
        (self.repo / ".gitignore").write_text("/target/\n.pipeline-cache/\n__pycache__/\n.pipeline-tmp/\n*.log\n", encoding="utf-8")
        (self.repo / ".pipeline-cache" / "tools").mkdir(parents=True)
        subprocess.run([*g, "add", ".gitignore"], check=True)
        subprocess.run([*g, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"], check=True)
        self.ctd = self.repo / ".pipeline-cache" / "build-agent"

    def tearDown(self) -> None:
        shutil.rmtree(self.repo, ignore_errors=True)

    def run_clean(self, code: str, target: Path | None = None) -> tuple[int, str]:
        env = {k: v for k, v in os.environ.items() if not k.startswith("PIPELINE_RUN_")}
        env.pop("PIPELINE_BUILD_DIR", None)
        if target:
            env["PIPELINE_BUILD_DIR"] = str(target)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PIPELINE_ROOT"] = str(self.repo)   # телеметрия — во временный репозиторий
        p = subprocess.run([sys.executable, str(RUN_CLEAN), "exec", "--skill", "t", "--", sys.executable, "-c", code],
                           cwd=self.repo, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr

    def test_build_cache_is_kept_and_not_counted(self) -> None:
        # 60 МБ в каталоге сборки — больше допуска 50 МБ: прирост засчитался бы, если бы кэш считался
        code = "; ".join([write(str(self.ctd / "debug" / "big.bin"), 60 * MB),
                          write(str(self.repo / "target" / "debug" / "a.o")),
                          write(str(self.repo / ".pipeline-cache" / "build" / "b.o"))])
        rc, out = self.run_clean(code, self.ctd)
        self.assertEqual(rc, 0, out)
        self.assertIn("CLEAN: OK", out)
        self.assertIn("кэш сборки=", out)
        self.assertTrue((self.ctd / "debug" / "big.bin").exists(), "кэш PIPELINE_BUILD_DIR удалён")
        self.assertTrue((self.repo / "target" / "debug" / "a.o").exists(), "target/ рабочей области удалён")
        self.assertTrue((self.repo / ".pipeline-cache" / "build" / "b.o").exists(), ".pipeline-cache/build удалён")
        self.assertEqual(self.owner_lines(self.ctd), [str(self.repo)])
        # второй прогон в тот же кэш: прежнее остаётся, новое тоже, CLEAN: OK, владелец не дублируется
        rc, out = self.run_clean(write(str(self.ctd / "debug" / "incr.o")), self.ctd)
        self.assertEqual(rc, 0, out)
        self.assertTrue((self.ctd / "debug" / "big.bin").exists() and (self.ctd / "debug" / "incr.o").exists())
        self.assertEqual(self.owner_lines(self.ctd), [str(self.repo)])

    @staticmethod
    def owner_lines(p: Path) -> list[str]:
        return [l for l in (p / ".run-clean-owner").read_text(encoding="utf-8").splitlines() if l]

    def test_target_dir_outside_whitelist_is_not_cache(self) -> None:
        # PIPELINE_BUILD_DIR=src и «.»: не кэш — мусор ловится, метку владельца туда не пишем
        (self.repo / "src").mkdir()
        for ctd, junk in ((self.repo / "src", self.repo / "src" / "junk.o"), (self.repo, self.repo / "junk.o")):
            with self.subTest(ctd=ctd.name):
                rc, out = self.run_clean(write(str(junk), 60 * MB), ctd)
                self.assertEqual(rc, 3, out)
                self.assertIn("вне белого списка", out)
                self.assertIn(f"ОСТАЛОСЬ {junk.relative_to(self.repo).as_posix()}", out)
                self.assertNotIn("кэш сборки=", out)
                self.assertFalse((ctd / ".run-clean-owner").exists(), "метка владельца записана вне кэша")
                junk.unlink()

    def test_target_dir_outside_whitelist_in_tmp_is_checked_deep(self) -> None:
        # .pipeline-cache/gif-build — не кэш: новое внутри существующего каталога удаляется (игнорируемое), как раньше
        ctd = self.repo / ".pipeline-cache" / "gif-build"
        (ctd / "old").mkdir(parents=True)
        rc, out = self.run_clean(write(str(ctd / "new.o")), ctd)
        self.assertEqual(rc, 0, out)
        self.assertFalse((ctd / "new.o").exists(), out)
        self.assertTrue((ctd / "old").exists())
        self.assertFalse((ctd / ".run-clean-owner").exists())

    def test_root_level_target_star_is_not_cache(self) -> None:
        # в корне кэш — только шаблоны BUILD_CACHE (target); target-x в корне — посторонний путь
        rc, out = self.run_clean(write(str(self.repo / "target-x" / "a.o")))
        self.assertEqual(rc, 3, out)
        self.assertIn("ОСТАЛОСЬ target-x", out)

    def test_build_cache_override_by_env(self) -> None:
        # PIPELINE_BUILD_CACHE заменяет список: out/ — кэш, target/ — уже нет
        old = os.environ.get("PIPELINE_BUILD_CACHE")
        os.environ["PIPELINE_BUILD_CACHE"] = "out, node_modules/.cache"
        try:
            rc, out = self.run_clean(write(str(self.repo / "out" / "a.o")))
            self.assertEqual(rc, 0, out)
            self.assertTrue((self.repo / "out" / "a.o").exists(), out)
            rc, out = self.run_clean(write(str(self.repo / "target" / "x.o")))
            self.assertFalse((self.repo / "target" / "x.o").exists(), "target/ вне списка — игнорируемое удаляется")
        finally:
            if old is None:
                os.environ.pop("PIPELINE_BUILD_CACHE", None)
            else:
                os.environ["PIPELINE_BUILD_CACHE"] = old

    def test_stray_files_still_caught(self) -> None:
        code = "; ".join([write(str(self.ctd / "x.o")),
                          write(str(self.repo / ".pipeline-cache" / "stray.log")),     # игнорируемое — удаляется
                          write(str(self.repo / ".pipeline-cache" / "buildish" / "y")),  # не кэш по имени
                          write(str(self.repo / "new_file.txt"))])                       # неигнорируемое — нарушение
        rc, out = self.run_clean(code, self.ctd)
        self.assertEqual(rc, 3, out)
        self.assertIn("CLEAN: FAIL", out)
        self.assertIn("ОСТАЛОСЬ new_file.txt", out)
        self.assertFalse((self.repo / ".pipeline-cache" / "stray.log").exists(), "посторонний файл не удалён")
        self.assertFalse((self.repo / ".pipeline-cache" / "buildish").exists(), "посторонний каталог не удалён")
        self.assertTrue((self.ctd / "x.o").exists(), "кэш удалён вместе с посторонним")
        self.assertNotIn("build-agent", "\n".join(l for l in out.splitlines() if "удалено" in l or "ОСТАЛОСЬ" in l))

    def test_stray_volume_still_counted(self) -> None:
        # рост существующего игнорируемого файла вне кэша сверх допуска — по-прежнему FAIL
        big = self.repo / "grow.log"
        big.write_bytes(b"")
        rc, out = self.run_clean(write(str(big), 60 * MB), self.ctd)
        self.assertEqual(rc, 3, out)
        self.assertIn("CLEAN: FAIL", out)

    def make_cache(self, name: str, owners: list[str] | None) -> Path:
        d = self.repo / ".pipeline-cache" / name
        (d / "debug").mkdir(parents=True)
        (d / "debug" / "z.o").write_bytes(b"z")
        if owners is not None:
            (d / ".run-clean-owner").write_text("".join(f"{o}\n" for o in owners), encoding="utf-8")
        return d

    def test_cache_without_live_owners_is_pruned(self) -> None:
        dead1, dead2 = str(self.repo / "no-such-wt-1"), str(self.repo / "no-such-wt-2")
        gone = self.make_cache("build-hook-dead", [dead1, dead2])        # все владельцы удалены — удалить
        shared = self.make_cache("build-run", [str(self.repo), dead1])  # последний дописан мёртвый, живой есть — оставить
        common = self.make_cache("build", [dead1])                        # общий .pipeline-cache/build — никогда
        legacy = self.make_cache("build-old", None)                        # без метки — не трогаем
        rc, out = self.run_clean("pass")
        self.assertEqual(rc, 0, out)
        self.assertFalse(gone.exists(), out)
        self.assertTrue(shared.exists() and common.exists() and legacy.exists(), out)

    def test_prune_rechecks_owners_before_rm(self) -> None:
        # за время подсчёта размера новый прогон дописал себя во владельцы — каталог не удаляется
        import importlib.util
        spec = importlib.util.spec_from_file_location("run_clean_under_test", RUN_CLEAN)
        rc_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rc_mod)
        d = self.make_cache("build-hook-race", [str(self.repo / "no-such-wt")])
        real_size = rc_mod.dir_size

        def size_and_join(p: Path) -> int:
            rc_mod.add_owner(d, self.repo)
            return real_size(p)
        rc_mod.dir_size = size_and_join
        rc_mod.prune_orphan_caches(self.repo)
        self.assertTrue(d.exists(), "кэш удалён, хотя перед удалением появился живой владелец")
        rc_mod.dir_size = real_size
        (d / ".run-clean-owner").write_text(str(self.repo / "no-such-wt") + "\n", encoding="utf-8")
        rc_mod.prune_orphan_caches(self.repo)
        self.assertFalse(d.exists(), "кэш без живых владельцев не удалён")

    # ---------------------------------------------------------------- тёплый кэш и логи
    def test_master_cache_never_pruned(self) -> None:
        # тёплый кэш основной ветки для засева задач: даже с мёртвыми владельцами sweep его не удаляет
        master = self.make_cache("build-master", [str(self.repo / "no-such-wt")])
        rc, out = self.run_clean("pass")
        self.assertEqual(rc, 0, out)
        self.assertTrue(master.exists(), out)

    def test_check_logs_dir_survives(self) -> None:
        # полные логи check.sh в .pipeline-cache/logs — не «новый мусор»: остаются после прогона, CLEAN: OK
        log = self.repo / ".pipeline-cache" / "logs" / "check-fast-1.log"
        rc, out = self.run_clean(write(str(log), 1000))
        self.assertEqual(rc, 0, out)
        self.assertTrue(log.exists(), out)

    def test_quiet_prints_only_clean_line_on_success(self) -> None:
        env = {k: v for k, v in os.environ.items() if not k.startswith("PIPELINE_RUN_")}
        env.pop("PIPELINE_BUILD_DIR", None)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PIPELINE_ROOT"] = str(self.repo)   # телеметрия — во временный репозиторий
        code = write(str(self.repo / ".pipeline-cache" / "junk.o"))   # игнорируемое — удаляется молча
        p = subprocess.run([sys.executable, str(RUN_CLEAN), "exec", "--skill", "t", "--quiet", "--",
                            sys.executable, "-c", code], cwd=self.repo, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        self.assertEqual(p.returncode, 0, p.stdout)
        lines = [l for l in p.stdout.splitlines() if l.strip()]
        self.assertEqual(len(lines), 1, p.stdout)
        self.assertTrue(lines[0].startswith("CLEAN: OK"), p.stdout)
        # нарушение печатается и в тихом режиме
        code = write(str(self.repo / "new_file.txt"))
        p = subprocess.run([sys.executable, str(RUN_CLEAN), "exec", "--skill", "t", "--quiet", "--",
                            sys.executable, "-c", code], cwd=self.repo, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        self.assertEqual(p.returncode, 3, p.stdout)
        self.assertIn("ОСТАЛОСЬ new_file.txt", p.stdout)
        self.assertIn("CLEAN: FAIL", p.stdout)


class RunCleanMarked(unittest.TestCase):
    """Помеченное until=test и временное тестов в системном TEMP удаляется после прогона."""

    def setUp(self) -> None:
        RunCleanCache.setUp(self)
        self.systemp = self.repo.parent / (self.repo.name + "-systemp")
        self.systemp.mkdir()

    def tearDown(self) -> None:
        shutil.rmtree(self.systemp, ignore_errors=True)
        RunCleanCache.tearDown(self)

    def run_clean(self, code: str, target: Path | None = None) -> tuple[int, str]:
        old = os.environ.get("TEMP")
        os.environ["TEMP"] = str(self.systemp)   # «настоящий» TEMP прогона — каталог теста
        os.environ.pop("PIPELINE_REAL_TEMP", None)
        try:
            return RunCleanCache.run_clean(self, code, target)
        finally:
            if old is not None:
                os.environ["TEMP"] = old

    def test_marked_test_tail_and_system_temp_are_removed(self) -> None:
        token = "AGENT" + "-TMP"
        code = "; ".join([
            "import os, pathlib",
            "p = pathlib.Path('probe/data.agtmp.txt'); p.parent.mkdir(); "
            f"p.write_text('{token} task=T-999 until=test purpose=\"t\"\\n')",
            "t = pathlib.Path(os.environ['PIPELINE_REAL_TEMP']); (t / 'myapp-x.agtmp').mkdir()",
            "(t / 'other-new.tmp').write_text('x')",
        ])
        rc, out = self.run_clean(code)
        self.assertEqual(rc, 0, out)
        self.assertIn("CLEAN: OK", out)
        self.assertFalse((self.repo / "probe").exists(), out)
        self.assertFalse((self.systemp / "myapp-x.agtmp").exists(), out)
        self.assertTrue((self.systemp / "other-new.tmp").exists(), "непомеченное в TEMP не трогаем")
        self.assertIn("предупреждение", out)

    def test_marked_task_file_is_kept_without_violation(self) -> None:
        token = "AGENT" + "-TMP"
        code = "; ".join([
            "import os, pathlib",
            f"pathlib.Path('n.agtmp.txt').write_text('{token} task=T-999 until=task purpose=\"t\"\\n')",
            "d = pathlib.Path(os.environ['PIPELINE_REAL_TEMP']) / 'keep.agtmp'; d.mkdir()",
            f"(d / '{token}').write_text('{token} task=T-999 until=task purpose=\"t\"\\n')",
        ])
        rc, out = self.run_clean(code)
        self.assertEqual(rc, 0, out)
        self.assertIn("CLEAN: OK", out)
        self.assertIn("until=task", out)
        self.assertTrue((self.repo / "n.agtmp.txt").exists(), "until=task удаляет закрытие задачи, не прогон")
        self.assertTrue((self.systemp / "keep.agtmp").exists(), "until=task в TEMP не удаляется прогоном")


if __name__ == "__main__":
    unittest.main()
