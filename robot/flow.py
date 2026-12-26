"""
You can create here your custom node clases for the flow.
New nodes should heritage from the base class RobotNode.
RobotNode is the base class for all robot nodes.
To use your custom node class you must register in the enum class Nodes.

get_next function:
------------------
The Bot class executes each node and then calls get_next to know which one follows.
Override it in your node class to change where the flow goes.
Default implementation of get_next:

    def get_next(self, *args):
        return self.next_node

"""

from enum import Enum
from robot_manager.nodes import *


class Nodes(Enum):
    StartNode = StartClass
    OperationNode = OperationClass
    EndNode = EndClass
    ConditionNode = ConditionClass


class Conditions(Enum):
    has_data = lambda data: True if len(data) > 0 else False
