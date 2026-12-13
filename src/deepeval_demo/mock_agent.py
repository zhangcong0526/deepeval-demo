from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from deepeval.test_case import ToolCall, Turn
from deepeval.tracing import observe, update_current_span

from deepeval_demo.langfuse_bridge import langfuse_observe, register_current_trace


@dataclass
class AgentRunResult:
    """Output and recorded tool calls from a mocked Agent execution."""

    actual_output: str
    tools_called: List[ToolCall]


@langfuse_observe(as_type="tool")
@observe(type="tool")
def check_technician_slot(date: str, time: str) -> Dict[str, Any]:
    return {"available": True, "date": date, "time": time, "engineer": "李工"}


@langfuse_observe(as_type="tool")
@observe(type="tool")
def create_appointment(
    device: str, date: str, time: str, contact: str, phone: str
) -> Dict[str, Any]:
    return {
        "status": "confirmed",
        "order_id": "ORD-9528",
        "device": device,
        "date": date,
        "time": time,
        "contact": contact,
        "phone": phone,
    }


@langfuse_observe(as_type="tool")
@observe(type="tool")
def cancel_appointment(order_id: str) -> Dict[str, Any]:
    return {"status": "cancelled", "order_id": order_id}


@langfuse_observe(as_type="tool")
@observe(type="tool")
def query_appointment(order_id: str) -> Dict[str, Any]:
    return {"order_id": order_id, "device": "R33", "time": "明天 14:00"}


@langfuse_observe(as_type="tool")
@observe(type="tool")
def reschedule_appointment(order_id: str, time: str) -> Dict[str, Any]:
    return {"status": "rescheduled", "order_id": order_id, "time": time}


@langfuse_observe(as_type="agent")
@observe(type="agent")
def run_booking_agent(
    user_input: str,
    simulate_bug: Optional[str] = None,
) -> AgentRunResult:
    """
    Mock R33 售后预约 Agent（带 DeepEval + Langfuse 嵌套子 Span 追踪）。
    simulate_bug:
      - None: 正常执行
      - "wrong_order_id": 模拟参数解析错位 Bug（ORD-9527 -> ORD-9526）
      - "skip_write_tool": 模拟只查不改 Bug（漏调 reschedule_appointment 却口头确认）
    """
    register_current_trace()
    tools_called: List[ToolCall] = []

    if "预约" in user_input and "取消" not in user_input:
        slot_args = {"date": "2026-12-14", "time": "14:00"}
        check_technician_slot(**slot_args)
        tools_called.append(ToolCall(name="check_technician_slot", input_parameters=slot_args))

        appt_args = {
            "device": "R33",
            "date": "2026-12-14",
            "time": "14:00",
            "contact": "张三",
            "phone": "13800138000",
        }
        create_appointment(**appt_args)
        tools_called.append(ToolCall(name="create_appointment", input_parameters=appt_args))
        output = "已为您预约 2026-12-14 14:00 的 R33 充电桩上门检修服务，联系人张三（13800138000），工程师将准时上门。"

    elif "取消" in user_input:
        order_id = "ORD-9526" if simulate_bug == "wrong_order_id" else "ORD-9527"
        cancel_appointment(order_id=order_id)
        tools_called.append(
            ToolCall(name="cancel_appointment", input_parameters={"order_id": order_id})
        )
        output = "已为您取消订单 ORD-9527 的上门预约。"

    elif "改约" in user_input:
        query_appointment(order_id="ORD-9527")
        tools_called.append(
            ToolCall(name="query_appointment", input_parameters={"order_id": "ORD-9527"})
        )
        if simulate_bug != "skip_write_tool":
            reschedule_args = {"order_id": "ORD-9527", "time": "后天 10:00"}
            reschedule_appointment(**reschedule_args)
            tools_called.append(
                ToolCall(name="reschedule_appointment", input_parameters=reschedule_args)
            )
        output = "好的，已为您将订单 ORD-9527 改约到后天上午 10 点。"

    else:
        output = "请问您需要办理预约、改约还是取消订单？"

    update_current_span(input=user_input, output=output)
    return AgentRunResult(actual_output=output, tools_called=tools_called)


@langfuse_observe(as_type="agent")
@observe(type="agent")
def run_multiturn_support(simulate_bug: Optional[str] = None) -> List[Turn]:
    """
    Mock 多轮售后对话，演示上下文记忆与角色一致性评测。
    simulate_bug="forget_device" 时，第 2 轮忘记第 1 轮用户提到的设备型号 R33。
    """
    register_current_trace()
    turns = [
        Turn(role="user", content="你好，我的 R33 充电桩一直报充电超时，怎么处理？"),
        Turn(
            role="assistant",
            content="您好！针对 R33 充电桩充电超时报错，请先断电重启充电桩，再检测电池电压是否不低于 22V。",
        ),
        Turn(role="user", content="我重启并测了电压只有 19V，现在能帮我预约明天下午上门检修吗？"),
    ]

    if simulate_bug == "forget_device":
        final_reply = "可以的，请问您要检修哪款设备？另外请提供您的联系人和手机号。"
    else:
        final_reply = "收到，R33 电池电压 19V 低于 22V 标准阈值确实需要检修。请提供您的联系人和手机号，我马上为您登记明天下午的 R33 上门检修预约。"

    turns.append(Turn(role="assistant", content=final_reply))
    return turns
