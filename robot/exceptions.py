from robot_manager.exceptions import RobotException
from robot_manager.flow import RobotFlow

MAX_RETRIES = 3


class FlowException(RobotException):
    """Decides what the robot does after an exception.

    Arguments:
        robot: Robot instance
        message: Message sent to the user.
        next_action: "retry", "restart", "skip", "stop" or the name of a node of the flow.

    "retry" and "restart" are limited to MAX_RETRIES. Afterwards the execution fails.
    When next_action is the name of a node, that node must move on to the next item:
    going back to it does not count as a retry.
    """

    def send_log(self):
        raise NotImplementedError

    def process_exception(self):
        self.send_log()
        if self.next_action == "retry":
            self.retry(MAX_RETRIES - 1)
        elif self.next_action == "restart":
            self.restart(MAX_RETRIES - 1)
        elif self.next_action == "skip":
            self.skip()
            self.node.retry_times = 0
            # The skipped node returned nothing: do not reuse the data of a previous item.
            if self.robot.node:
                self.robot.node.args = None
        elif self.next_action == "stop":
            self.stop()
        else:
            self.go_to(self.next_action)

    def go_to(self, node_name):
        """Continue the flow in the given node, without data from the failed one."""
        target = RobotFlow.get_node(node_name)
        if target is None:
            raise ValueError(f"Invalid next_action: {node_name}")
        self.node.exception = None
        self.node.retry_times = 0
        target.args = None
        self.robot.node = target


class BusinessException(FlowException):
    """Raise it when the data or the business rules do not allow to continue."""

    def send_log(self):
        self.robot.log.business_exception(str(self.message))


class SystemException(FlowException):
    """Raise it when an application or the environment fails."""

    def send_log(self):
        self.robot.log.system_exception(str(self.message))
