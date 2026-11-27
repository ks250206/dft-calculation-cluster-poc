"""Exercise the boundary between the Cockpit user and the Slurm reservation helper."""
import io
import json
import os
from pathlib import Path
import pwd
import runpy
import subprocess
import time
import unittest
from unittest.mock import patch

reserve = runpy.run_path(str(Path(__file__).resolve().parents[1] / "monitor/reserve"))["main"]


class ReservationTest(unittest.TestCase):
    def invoke(self, data):
        stdin = io.TextIOWrapper(io.BytesIO(json.dumps(data).encode()))
        with patch.dict(os.environ, SUDO_UID=str(os.getuid())), patch("sys.stdin", stdin):
            return reserve()

    def test_create_uses_callers_identity(self):
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, "", "")) as run:
            result = self.invoke(dict(action="create", user="another-user", node="worker2",
                                      start=int(time.time()) + 600, minutes=15))
        self.assertTrue(result["name"].startswith(f"dft-u{os.getuid()}-"))
        self.assertIn("Users=" + pwd.getpwuid(os.getuid()).pw_name, run.call_args.args[0])

    def test_another_uid_cannot_cancel(self):
        other = f"dft-u{os.getuid() + 1}-0123456789abcdef"
        with patch("subprocess.run") as run, self.assertRaises(ValueError):
            self.invoke(dict(action="remove", name=other))
        run.assert_not_called()

    def test_only_the_selected_node_can_be_reserved(self):
        with patch("subprocess.run") as run, self.assertRaises(ValueError):
            self.invoke(dict(action="create", node="ALL", start=int(time.time()) + 600, minutes=10))
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
