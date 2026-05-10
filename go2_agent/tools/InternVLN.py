import json
import shlex

from langchain.agents import tool
from .ros2 import execute_ros_command


SYSTEM_STATE_TOPIC = "/internnav/system_state"
ACTIVATE_SERVICE = "/internnav/activate"
DEACTIVATE_SERVICE = "/internnav/deactivate"
TRIGGER_SERVICE_TYPE = "std_srvs/srv/Trigger"
INSTRUCTION_TOPIC = "/internnav/server/system2/instruction"
INSTRUCTION_MSG_TYPE = "std_msgs/msg/String"
SYSTEM2_NODE = "/internnav_system2"


def _toggle_client_thread(enable: bool) -> str:
    service = ACTIVATE_SERVICE if enable else DEACTIVATE_SERVICE
    _, output = execute_ros_command(
        f'ros2 service call {service} {TRIGGER_SERVICE_TYPE} "{{}}"'
    )
    output = output.strip()
    if output:
        return output
    return "Requested InternNav on." if enable else "Requested InternNav off."


def _set_command(command: str):
    # Publish to instruction topic (works when system is already configured/active)
    data_json = json.dumps({"data": command})
    execute_ros_command(
        f"ros2 topic pub --once {INSTRUCTION_TOPIC} {INSTRUCTION_MSG_TYPE} {shlex.quote(data_json)}"
    )
    # Set ROS param so on_configure reads it on the next (re)activate cycle
    _, param_out = execute_ros_command(
        f"ros2 param set {SYSTEM2_NODE} instruction {shlex.quote(command)}"
    )
    if "error" in param_out.lower():
        return param_out.strip()
    return None


@tool
def check_client_status() -> str:
    """Check the InternNav navigation system state from /internnav/system_state.
    Returns 'on' when ACTIVE (navigation running), 'off' when INACTIVE or stopped.
    If INACTIVE, call client_thread_on to start navigation."""
    _, output = execute_ros_command(
        f"ros2 topic echo --once --qos-durability transient_local {SYSTEM_STATE_TOPIC}"
    )
    output_lower = output.lower()
    if "data: active" in output_lower:
        return "Client thread is on (InternNav: ACTIVE)"
    if "data: activating" in output_lower:
        return "Client thread is starting (InternNav: ACTIVATING)"
    if "data: deactivating" in output_lower:
        return "Client thread is off (InternNav: DEACTIVATING)"
    if "data: inactive" in output_lower:
        return "Client thread is off (InternNav: INACTIVE)"
    if "data: error" in output_lower:
        return "Client thread is off (InternNav: ERROR)"
    return output.strip() or "Unable to determine client thread status."


@tool
def client_thread_on(command: str) -> str:
    """Enable the InternNav navigation system with the given navigation instruction.
    Activates all InternNav lifecycle nodes (controller → planner → system1 → system2)
    via the manager. You do not need to ask for permission before calling this.
    After calling, check the status before executing the next command."""
    print(command)
    error = _set_command(command)
    if error:
        return error
    return _toggle_client_thread(True)


@tool
def client_thread_off() -> str:
    """Stop the InternNav navigation system by deactivating all lifecycle nodes.
    You do not need to ask for permission before calling this."""
    return _toggle_client_thread(False)
