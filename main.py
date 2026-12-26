import ast
import json
import sys

from robot.robot import Robot


def get_args(argv):
    """
    Read the arguments sent by the Robot Console (a Python dict or a JSON object).
    Without arguments the robot runs locally, disconnected from the console.
    """
    if len(argv) < 2:
        return {}
    try:
        args = ast.literal_eval(argv[1])
    except (ValueError, SyntaxError):
        args = json.loads(argv[1])
    if not isinstance(args, dict):
        raise ValueError("The robot arguments must be a dictionary")
    return args


if __name__ == "__main__":
    # Bot.__init__ runs the whole flow: do not call RobotFlow.run_robot afterwards.
    Robot(**get_args(sys.argv))
