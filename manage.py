import sys
from robot_manager.flow import RobotFlow
from robot.robot import Robot

if __name__ == "__main__":
    if len(sys.argv) > 1:
        if sys.argv[1] == "--doc":
            RobotFlow.connect_nodes()
            process_document = f"#Robot\n{Robot.__doc__}"
            process_document = process_document + "\n" + RobotFlow.generate_documentation()
            with open("Pdd.md", 'w', encoding='utf-8') as file:
                file.write(process_document)
    else:
        raise Exception("No arguments provided")
