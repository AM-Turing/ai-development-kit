#!/usr/bin/env python3
"""A gate started in the background must not make its tests deaf to Ctrl-C.

Run:  python3 -m unittest tests/test_sig_default.py -v
Why: a non-interactive shell that starts a program with `&` makes it ignore SIGINT and SIGQUIT, and every
program below it inherits that, so a test that sends Ctrl-C fails. Each script starts itself again once with
the normal ones. These tests start each script in the background the way its header says, with a small program
in the place of the tests that writes the signals it ignores.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

S = Path(__file__).resolve().parents[1] / "scripts"
REPORT = ("import os\n"
          "m=[l.split()[1] for l in open('/proc/self/status') if l.startswith('SigIgn')][0]\n"
          "open(os.environ['REPORT'],'a').write(m+'\\n')\n")
HUP, INT, QUIT = 0x1, 0x2, 0x4


def ignored(path: Path) -> int:
    return int(path.read_text().split()[-1], 16)


class SigDefault(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name)
        self.report = self.t / "report.txt"
        (self.t / "report.py").write_text(REPORT)
        (self.t / "tests").mkdir()
        (self.t / "tests" / "__init__.py").write_text("")
        (self.t / "tests" / "test_sig.py").write_text(
            "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n"
            f"        exec(open('{self.t}/report.py').read())\n")
        self.env = {**os.environ, "REPORT": str(self.report), "KIT_TZ": "America/New_York",
                    "GATE_LINT": "0", "GATE_RUNNER": "custom",
                    "GATE_TEST_CMD": f"python3 {self.t}/report.py"}
        for k in ("TEST_TMP_ROOT", "GATE_CONF", "FC_TEST_TMP_RUN", "TEST_GUARD", "MEMORY_SCOPE_FILE"):
            self.env.pop(k, None)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def background(self, command: str) -> int:
        """Start `command` with & from a non-interactive shell, as a header says; return the recorded pid."""
        out = subprocess.run(["bash", "-c", f"{command} > /dev/null 2>&1 < /dev/null & echo $!"],
                             capture_output=True, text=True, cwd=self.t, env=self.env, timeout=30)
        return int(out.stdout.strip())

    def wait_for(self, path: Path, secs: int = 60) -> None:
        end = time.time() + secs
        while time.time() < end and not (path.exists() and path.read_text().strip()):
            time.sleep(0.2)
        self.assertTrue(path.exists() and path.read_text().strip(), f"{path} never appeared")

    def check_default(self) -> None:
        mask = ignored(self.report)
        self.assertEqual(mask & (INT | QUIT), 0, f"SigIgn={mask:x}: INT or QUIT still ignored")

    def chain_stub(self, name: str) -> Path:
        stub = self.t / name
        stub.write_text(f'#!/bin/bash\npython3 {self.t}/report.py\necho "DONE exit=0" > "$1"\n')
        return stub

    def test_gate_chain_header_start(self) -> None:
        stub = self.chain_stub("stub_gate.sh")
        pid = self.background(f"setsid nohup bash {S}/gate_chain.sh {self.t}/res/gate.status {stub}")
        self.wait_for(self.report)
        self.check_default()
        self.wait_for(self.t / "res" / "gate.status.lock.owner")
        self.assertIn(f"pid {pid} ", (self.t / "res" / "gate.status.lock.owner").read_text(),
                      "the recorded process id must not change")

    def test_gate_chain_keeps_hup_ignored(self) -> None:
        stub = self.chain_stub("hup_gate.sh")
        self.background(f"setsid nohup bash {S}/gate_chain.sh {self.t}/res/gate.status {stub}")
        self.wait_for(self.report)
        self.assertEqual(ignored(self.report) & HUP, HUP, "nohup's SIGHUP setting must stay")

    def test_gate_chain_kill_lock_and_resume(self) -> None:
        slow = self.t / "slow_gate.sh"
        slow.write_text('#!/bin/bash\nsleep 300 &\nwait\n')
        pid = self.background(f"setsid nohup bash {S}/gate_chain.sh {self.t}/res/gate.status {slow}")
        owner = self.t / "res" / "gate.status.lock.owner"
        self.wait_for(owner)
        self.assertIn(f"pid {pid} ", owner.read_text())
        held = subprocess.run(["flock", "-n", f"{self.t}/res/gate.status.lock", "true"], timeout=10)
        self.assertNotEqual(held.returncode, 0, "the lock must still be held")
        subprocess.run(["kill", str(pid)], check=True)
        end = time.time() + 20
        while time.time() < end and Path(f"/proc/{pid}").exists():
            time.sleep(0.2)
        self.assertFalse(Path(f"/proc/{pid}").exists(), "kill with the recorded pid must end the run")
        ok = self.t / "ok_gate.sh"
        ok.write_text('#!/bin/bash\necho "DONE exit=0" > "$1"\n')
        r = subprocess.run(["bash", f"{S}/gate_chain.sh", "--resume", f"{self.t}/res/gate.status", str(ok)],
                           capture_output=True, text=True, cwd=self.t, env=self.env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ALL DONE", (self.t / "res" / "gate.status").read_text())

    def test_gate_sh_header_start(self) -> None:
        self.background(f"bash {S}/gate.sh {self.t}/res/gate.md")
        self.wait_for(self.report)
        self.check_default()

    def test_run_modules_header_start_and_alone(self) -> None:
        (self.t / "list.txt").write_text("test_sig\n")
        self.env.update(RUN_MODULES_NO_SETTINGS="1", PYTHONPATH="")
        self.background(f"{S}/run_modules.sh {self.t} {self.t}/list.txt {self.t}/run.log 1")
        self.wait_for(self.report)
        self.check_default()
        self.report.unlink()
        self.background(f"{S}/run_modules.sh --alone {self.t} test_sig {self.t}/alone.log 1")
        self.wait_for(self.report)
        self.check_default()

    def test_without_default_signal_it_says_so_and_goes_on(self) -> None:
        fake = self.t / "fakebin"
        fake.mkdir()
        (fake / "env").write_text(
            '#!/bin/bash\nfor a in "$@"; do case $a in --default-signal*) '
            'echo "env: unrecognized option" >&2; exit 125;; esac; done\nexec /usr/bin/env "$@"\n')
        (fake / "env").chmod(0o755)
        stub = self.t / "ok_gate.sh"
        stub.write_text('#!/bin/bash\necho "DONE exit=0" > "$1"\n')
        err = self.t / "err.txt"
        self.env["PATH"] = f"{fake}:{self.env['PATH']}"
        subprocess.run(["bash", "-c", f"bash {S}/gate_chain.sh {self.t}/res/s.status {stub} 2> {err} &\nwait"],
                       env=self.env, cwd=self.t, timeout=60)
        text = err.read_text()
        self.assertEqual(len([ln for ln in text.splitlines() if ln.strip()]), 1, text)
        self.assertIn("default-signal", text)
        self.assertIn("ALL DONE", (self.t / "res" / "s.status").read_text())


if __name__ == "__main__":
    unittest.main()
