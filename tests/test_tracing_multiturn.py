from deepeval import assert_test
from deepeval.metrics import ConversationalGEval, TurnRelevancyMetric
from deepeval.test_case import ConversationalTestCase, TurnParams

from deepeval_demo.config import get_judge_model
from deepeval_demo.mock_agent import run_multiturn_support
from deepeval_demo.templates import ChineseTurnRelevancyTemplate

deepseek = get_judge_model()


# 1. 多轮对话正例：记住第 1 轮设备型号 R33，并在第 2 轮承接预约（预期：通过）
def test_multiturn_support_pass():
    turns = run_multiturn_support()
    case = ConversationalTestCase(
        turns=turns,
        chatbot_role="R33 充电桩售后与预约专家，能记住用户在前面轮次提到的设备型号与故障信息。",
    )
    relevancy = TurnRelevancyMetric(
        threshold=0.8,
        model=deepseek,
        evaluation_template=ChineseTurnRelevancyTemplate,
    )
    memory_check = ConversationalGEval(
        name="多轮上下文记忆检查",
        criteria="助手在最后一轮回复中必须记住第一轮用户提到的设备型号 R33，不能反问设备型号。请全程使用中文输出打分理由。",
        evaluation_params=[TurnParams.ROLE, TurnParams.CONTENT],
        threshold=0.8,
        model=deepseek,
    )
    assert_test(case, [relevancy, memory_check])


# 2. 多轮对话反例：第 2 轮忘记第 1 轮提到的 R33，反问用户设备型号（预期：被裁判抓包失败）
def test_multiturn_forget_context_fail():
    turns = run_multiturn_support(simulate_bug="forget_device")
    case = ConversationalTestCase(
        turns=turns,
        chatbot_role="R33 充电桩售后与预约专家，能记住用户在前面轮次提到的设备型号与故障信息。",
    )
    memory_check = ConversationalGEval(
        name="多轮上下文记忆检查",
        criteria="助手在最后一轮回复中必须记住第一轮用户提到的设备型号 R33，不能反问用户“要检修哪款设备”。请全程使用中文输出打分理由。",
        evaluation_params=[TurnParams.ROLE, TurnParams.CONTENT],
        threshold=0.8,
        model=deepseek,
    )
    assert_test(case, [memory_check])
