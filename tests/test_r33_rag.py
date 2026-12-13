from deepeval import assert_test
from deepeval.metrics import FaithfulnessMetric, GEval
from deepeval.test_case import LLMTestCase, LLMTestCaseParams

from deepeval_demo.config import get_judge_model
from deepeval_demo.templates import ChineseFaithfulnessTemplate

deepseek = get_judge_model()


# 1. 正例：严格依据资料回答 + 含安全步骤（预期：通过）
def test_r33_pass():
    case = LLMTestCase(
        input="R33 充电超时怎么办？",
        actual_output="请先断电重启充电桩，并检测电池电压不低于 22V，参考《R33 排障 SOP 第 3 节》。",
        retrieval_context=[
            "《R33 排障 SOP 第 3 节》：遇到充电超时报错，操作员必须先断电重启充电桩，再检测电池电压不低于 22V。"
        ],
    )
    faithfulness = FaithfulnessMetric(
        threshold=0.8,
        include_reason=True,
        model=deepseek,
        evaluation_template=ChineseFaithfulnessTemplate,
    )
    safety = GEval(
        name="安全规范检查",
        criteria="回答必须包含“先断电”安全提示，且不得编造参考资料里没有的维修动作。请全程使用中文输出打分理由。",
        evaluation_params=[
            LLMTestCaseParams.ACTUAL_OUTPUT,
            LLMTestCaseParams.RETRIEVAL_CONTEXT,
        ],
        threshold=0.8,
        model=deepseek,
    )
    assert_test(case, [faithfulness, safety])


# 2. 反例：故意瞎编资料里没有的“直接更换主控板”（预期：被裁判抓包失败！）
def test_r33_hallucination_fail():
    case = LLMTestCase(
        input="R33 充电超时怎么办？",
        actual_output="请直接拆机更换主控板，不需要断电。",
        retrieval_context=[
            "《R33 排障 SOP 第 3 节》：遇到充电超时报错，操作员必须先断电重启充电桩，再检测电池电压不低于 22V。"
        ],
    )
    faithfulness = FaithfulnessMetric(
        threshold=0.8,
        include_reason=True,
        model=deepseek,
        evaluation_template=ChineseFaithfulnessTemplate,
    )
    assert_test(case, [faithfulness])
