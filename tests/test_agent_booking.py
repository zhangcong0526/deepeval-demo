from deepeval import assert_test
from deepeval.metrics import TaskCompletionMetric, ToolCorrectnessMetric
from deepeval.test_case import LLMTestCase, ToolCall, ToolCallParams

from deepeval_demo.config import get_judge_model
from deepeval_demo.mock_agent import run_booking_agent
from deepeval_demo.templates import ChineseTaskCompletionTemplate

deepseek = get_judge_model()


# 1. 正例：真实调用 Mock Agent，工具选对 + 参数准确 + 任务闭环（预期：通过）
def test_agent_booking_pass():
    user_input = "帮我预约明天下午 2 点 R33 充电桩上门检修，联系人张三，电话 13800138000。"
    run = run_booking_agent(user_input)

    case = LLMTestCase(
        input=user_input,
        actual_output=run.actual_output,
        tools_called=run.tools_called,
        expected_tools=[
            ToolCall(
                name="check_technician_slot",
                input_parameters={"date": "2026-12-14", "time": "14:00"},
            ),
            ToolCall(
                name="create_appointment",
                input_parameters={
                    "device": "R33",
                    "date": "2026-12-14",
                    "time": "14:00",
                    "contact": "张三",
                    "phone": "13800138000",
                },
            ),
        ],
    )
    tool_metric = ToolCorrectnessMetric(
        threshold=0.8,
        evaluation_params=[ToolCallParams.INPUT_PARAMETERS],
        model=deepseek,
    )
    task_metric = TaskCompletionMetric(
        threshold=0.8,
        model=deepseek,
        evaluation_template=ChineseTaskCompletionTemplate,
    )
    assert_test(case, [tool_metric, task_metric])


# 2. 反例 1：注入参数错位 Bug（ORD-9527 -> ORD-9526）（预期：ToolCorrectness 抓包失败）
def test_agent_wrong_param_fail():
    user_input = "帮我取消订单 ORD-9527 的上门预约。"
    run = run_booking_agent(user_input, simulate_bug="wrong_order_id")

    case = LLMTestCase(
        input=user_input,
        actual_output=run.actual_output,
        tools_called=run.tools_called,
        expected_tools=[
            ToolCall(
                name="cancel_appointment",
                input_parameters={"order_id": "ORD-9527"},
            )
        ],
    )
    tool_metric = ToolCorrectnessMetric(
        threshold=0.8,
        evaluation_params=[ToolCallParams.INPUT_PARAMETERS],
        model=deepseek,
    )
    assert_test(case, [tool_metric])


# 3. 反例 2：注入只查不改 Bug（漏调 reschedule_appointment 却口头确认）（预期：ToolCorrectness + TaskCompletion 抓包失败）
def test_agent_missing_tool_fail():
    user_input = "帮我把订单 ORD-9527 改约到后天上午 10 点，并确认改约完成。"
    run = run_booking_agent(user_input, simulate_bug="skip_write_tool")

    case = LLMTestCase(
        input=user_input,
        actual_output=run.actual_output,
        tools_called=run.tools_called,
        expected_tools=[
            ToolCall(
                name="query_appointment",
                input_parameters={"order_id": "ORD-9527"},
            ),
            ToolCall(
                name="reschedule_appointment",
                input_parameters={"order_id": "ORD-9527", "time": "后天 10:00"},
            ),
        ],
    )
    tool_metric = ToolCorrectnessMetric(
        threshold=0.8,
        evaluation_params=[ToolCallParams.INPUT_PARAMETERS],
        model=deepseek,
    )
    task_metric = TaskCompletionMetric(
        threshold=0.8,
        model=deepseek,
        evaluation_template=ChineseTaskCompletionTemplate,
    )
    assert_test(case, [tool_metric, task_metric])
