"""Each case runs in its own process: RobotFlow keeps the nodes in the class."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

ROOT = Path(__file__).resolve().parent.parent

HEADER = """
from robot_manager.base import Bot
from robot_manager.flow import RobotFlow
from robot.flow import Nodes, Conditions
from robot.exceptions import BusinessException, SystemException
"""


def run(*args, cwd=ROOT):
    env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, *args], cwd=cwd, env=env, capture_output=True,
                          encoding="utf-8", timeout=60)


def run_robot(body):
    return run("-c", HEADER + body + "\nRobot(disabled=True)")


def flow(work):
    """A robot with one operation between start and end."""
    return f"""
class Robot(Bot):
    calls = 0
    @RobotFlow(node=Nodes.StartNode, children="work")
    def start(self, *args): print("start")
    @RobotFlow(node=Nodes.OperationNode, children="end")
    def work(self, *args):
        self.calls += 1
        print("work", self.calls)
        {work}
    @RobotFlow(node=Nodes.EndNode)
    def end(self, *args): print("end")
"""


class Console:
    """Minimal Robot Console that keeps the logs it receives."""

    def __enter__(self):
        logs = self.logs = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"])).decode()
                logs.append((self.path, self.headers["Authorization"], parse_qs(body)))
                self.send_response(201)
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()


class NewRobot(unittest.TestCase):
    def test_runs_once_from_start_to_end(self):
        for _ in range(5):  # The example takes random branches
            result = run("main.py")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.count("Starting nested"), 1)
            self.assertEqual(result.stdout.count("Ending nested"), 1)

    def test_example_runs(self):
        result = run("-c", "from robot.examples.test_transaction import Robot; Robot()")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Ending nested", result.stdout)

    def test_documentation(self):
        with tempfile.TemporaryDirectory() as folder:
            result = run(str(ROOT / "manage.py"), "--doc", cwd=folder)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("0-->1", (Path(folder) / "Pdd.md").read_text(encoding="utf-8"))


class ConsoleConnection(unittest.TestCase):
    def test_logs_and_params_with_apostrophe(self):
        robot = HEADER + flow('self.log.log(self.parameters["city"])')
        for encode in (str, json.dumps):
            with self.subTest(encode=encode.__name__), Console() as console, tempfile.TemporaryDirectory() as folder:
                # A real robot: the template with its robot.py replaced, launched like Robot Runner does
                shutil.copy(ROOT / "main.py", folder)
                shutil.copytree(ROOT / "robot", Path(folder) / "robot")
                (Path(folder) / "robot" / "robot.py").write_text(robot, encoding="utf-8")
                args = {"RobotId": "R1", "ExecutionId": "E1", "url": console.url, "token": "abc",
                        "disabled": False, "params": {"city": "L'Hospitalet"}}
                result = run(str(Path(folder) / "main.py"), encode(args))
                self.assertEqual(result.returncode, 0, result.stderr)
                path, token, log = console.logs[0]
                self.assertEqual((path, token), ("/api/logs/", "Token abc"))
                self.assertEqual((log["LogData"], log["ExecutionId"]), (["L'Hospitalet"], ["E1"]))

    def test_template_connects_when_it_receives_a_token(self):
        with Console() as console:
            code = ("from robot.robot import Robot\n"
                    f"r = Robot(url={console.url!r}, token='abc', RobotId='R1', ExecutionId='E1', params=None)\n"
                    "r.log.trace('connected')\nprint(r.parameters)")
            result = run("-c", code)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(console.logs[0][2]["LogData"], ["connected"])


class Exceptions(unittest.TestCase):
    def test_retry_recovers(self):
        result = run_robot(flow('if self.calls < 3: raise SystemException(self, message="x", next_action="retry")'))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("work"), 3)
        self.assertIn("end", result.stdout)

    def test_retry_is_limited_and_fails(self):
        for action, repeated in (("retry", "work"), ("restart", "start")):
            with self.subTest(action=action):
                result = run_robot(flow(f'raise SystemException(self, message="x", next_action="{action}")'))
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout.count(repeated), 4)  # First attempt and 3 retries
                self.assertNotIn("end", result.stdout)

    def test_skip_and_stop_reach_the_end(self):
        for action in ("skip", "stop"):
            with self.subTest(action=action):
                result = run_robot(flow(f'raise BusinessException(self, message="x", next_action="{action}")'))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.count("work"), 1)
                self.assertIn("end", result.stdout)

    def test_unknown_action_fails(self):
        result = run_robot(flow('raise BusinessException(self, message="x", next_action="nowhere")'))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid next_action: nowhere", result.stderr)

    def test_a_rejected_item_does_not_block_or_repeat_the_others(self):
        result = run_robot("""
class Robot(Bot):
    items = list(range(1, 9))
    @RobotFlow(node=Nodes.StartNode, children="get_item")
    def start(self, *args): pass
    @RobotFlow(node=Nodes.ConditionNode, children={True: "process", False: "end"}, condition=Conditions.has_data)
    def get_item(self, *args): return [self.items.pop(0)] if self.items else []
    @RobotFlow(node=Nodes.OperationNode, children="save")
    def process(self, *args):
        item = args[0][0]
        if item % 2: raise BusinessException(self, message="odd", next_action="get_item")
        if item == 8: raise BusinessException(self, message="no data", next_action="skip")
        return item
    @RobotFlow(node=Nodes.OperationNode, children="get_item")
    def save(self, *args): print("saved", args)
    @RobotFlow(node=Nodes.EndNode)
    def end(self, *args): print("end")
""")
        self.assertEqual(result.returncode, 0, result.stderr)
        saved = [line for line in result.stdout.splitlines() if line.startswith("saved")]
        self.assertEqual(saved, ["saved (2,)", "saved (4,)", "saved (6,)", "saved ()"])
        self.assertTrue(result.stdout.rstrip().endswith("end"))


if __name__ == "__main__":
    unittest.main()
