"""Host-side checks; these tests never connect to or flash a target."""
import json
import os
import pathlib
import shutil
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "r4.ps1"


class WorkflowTests(unittest.TestCase):
    def test_build_command_uses_existing_makefile_and_arm_toolchain(self):
        self.assertTrue(SCRIPT.is_file(), "VS Code workflow script is missing")
        powershell = shutil.which("pwsh") or shutil.which("powershell.exe")
        assert powershell is not None, "PowerShell is required"
        result = subprocess.run(
            [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             str(SCRIPT), "-Action", "build", "-Board", "gamepad", "-DryRun"],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("mingw32-make.exe", result.stdout)
        self.assertIn("arm-none-eabi-gcc.exe", result.stdout)
        self.assertIn("gamepad", result.stdout)
        self.assertIn("SHELL=", result.stdout)
        self.assertIn("-B", result.stdout)

    def test_flash_plan_uses_exact_device_pack_and_safe_options(self):
        powershell = shutil.which("pwsh") or shutil.which("powershell.exe")
        assert powershell is not None, "PowerShell is required"
        for board in ("gamepad", "receiver"):
            with self.subTest(board=board):
                result = subprocess.run(
                    [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                     str(SCRIPT), "-Action", "flash", "-Board", board, "-DryRun"],
                    cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                plan = json.loads(result.stdout.splitlines()[-1])
                args = plan["arguments"]
                self.assertTrue(pathlib.Path(plan["executable"]).is_file())
                self.assertEqual(args[0], "flash")
                self.assertEqual(args[args.index("--target") + 1], "stm32f103c8")
                pack = pathlib.Path(args[args.index("--pack") + 1])
                self.assertTrue(pack.is_file())
                self.assertTrue(pack.name.startswith("Keil.STM32F1xx_DFP."))
                self.assertEqual(args[args.index("--erase") + 1], "sector")
                self.assertIn("auto_unlock=false", args)
                self.assertIn("--no-wait", args)
                self.assertEqual(pathlib.Path(args[-1]), ROOT / board / "build" / f"r4_{board}.hex")

    def test_probe_plan_only_enumerates_usb(self):
        powershell = shutil.which("pwsh") or shutil.which("powershell.exe")
        assert powershell is not None, "PowerShell is required"
        result = subprocess.run(
            [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             str(SCRIPT), "-Action", "probes", "-DryRun"],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        plan = json.loads(result.stdout.splitlines()[-1])
        self.assertEqual(plan["arguments"], ["list", "--no-config", "--probes"])

    def test_vscode_tasks_build_before_manual_flash(self):
        task_file = ROOT / ".vscode" / "tasks.json"
        workspace_file = ROOT / "R4固件.code-workspace"
        self.assertTrue(task_file.is_file(), "VS Code task configuration is missing")
        self.assertTrue(workspace_file.is_file(), "Dedicated R4 workspace is missing")
        config = json.loads(task_file.read_text(encoding="utf-8"))
        tasks = {task["label"]: task for task in config["tasks"]}
        self.assertEqual(len(tasks), 5)
        for task in tasks.values():
            self.assertEqual(task["type"], "process")
            self.assertIn("${workspaceFolder}/tools/r4.ps1", task["args"])
            self.assertNotIn("folderOpen", task.get("runOptions", {}).values())
            args = task["args"]
            action = args[args.index("-Action") + 1]
            if action == "flash":
                dependency = tasks[task["dependsOn"]]
                dep_args = dependency["args"]
                self.assertEqual(dep_args[dep_args.index("-Action") + 1], "build")
                self.assertEqual(args[args.index("-Board") + 1], dep_args[dep_args.index("-Board") + 1])
        workspace = json.loads(workspace_file.read_text(encoding="utf-8"))
        self.assertEqual(workspace["folders"][0]["path"], ".")

    def test_real_build_tasks_work_with_native_windows_path(self):
        # VS Code does not inherit the agent's Git Bash coreutils on PATH.
        env = os.environ.copy()
        env["PATH"] = str(pathlib.Path(env["SYSTEMROOT"]) / "System32")
        for name in ("MSYSTEM", "MSYS", "SHELL"):
            env.pop(name, None)
        config = json.loads((ROOT / ".vscode" / "tasks.json").read_text(encoding="utf-8"))
        for task in config["tasks"]:
            args = task["args"]
            if args[args.index("-Action") + 1] != "build":
                continue
            board = args[args.index("-Board") + 1]
            with self.subTest(board=board):
                command = task["command"].replace("${env:ProgramFiles}", env["PROGRAMFILES"])
                argv = [arg.replace("${workspaceFolder}", str(ROOT)) for arg in args]
                result = subprocess.run(
                    [command, *argv], cwd=ROOT, env=env, capture_output=True,
                    text=True, encoding="utf-8", errors="replace", timeout=120,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("Memory region", result.stdout)
                self.assertIn("arm-none-eabi-objcopy", result.stdout)


if __name__ == "__main__":
    unittest.main()
