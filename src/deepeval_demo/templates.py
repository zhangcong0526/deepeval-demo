import re
from typing import Dict, List

from deepeval.metrics.faithfulness.faithfulness import FaithfulnessTemplate
from deepeval.metrics.task_completion.task_completion import TaskCompletionTemplate
from deepeval.metrics.turn_relevancy.turn_relevancy import TurnRelevancyTemplate


class ChineseFaithfulnessTemplate(FaithfulnessTemplate):
    """Force FaithfulnessMetric reason output in Simplified Chinese."""

    @staticmethod
    def generate_reason(
        contradictions: List[str], score: str, multimodal: bool = False
    ) -> str:
        base_prompt = FaithfulnessTemplate.generate_reason(
            contradictions=contradictions, score=score, multimodal=multimodal
        )
        return (
            f"{base_prompt}\n\n"
            "IMPORTANT: Write the 'reason' field in Simplified Chinese (简体中文)."
        )


class ChineseTaskCompletionTemplate(TaskCompletionTemplate):
    """Force TaskCompletionMetric reason output in Simplified Chinese."""

    @staticmethod
    def generate_verdict(task: str, actual_outcome: str) -> str:
        base_prompt = TaskCompletionTemplate.generate_verdict(
            task=task, actual_outcome=actual_outcome
        )
        return (
            f"{base_prompt}\n\n"
            "IMPORTANT: Write the 'reason' field in Simplified Chinese (简体中文)."
        )


class ChineseTurnRelevancyTemplate(TurnRelevancyTemplate):
    """Force TurnRelevancyMetric reason output in Simplified Chinese."""

    @staticmethod
    def generate_reason(score: float, irrelevancies: List[Dict[str, str]]) -> str:
        base_prompt = TurnRelevancyTemplate.generate_reason(
            score=score, irrelevancies=irrelevancies
        )
        return (
            f"{base_prompt}\n\n"
            "IMPORTANT: Write the 'reason' field in Simplified Chinese (简体中文)."
        )


def localize_tool_correctness_reason(reason: str | None) -> str | None:
    """
    Translate deterministic English reason strings from ToolCorrectnessMetric
    into concise Simplified Chinese without extra LLM calls.
    """
    if not reason or "Tool Calling Reason:" not in reason:
        return reason

    # 剥离外层方括号与无意义的 Tool Selection Reason 占位英文
    text = reason.strip().strip("[]").strip()
    calling_part = text.split("Tool Selection Reason:")[0].replace("Tool Calling Reason:", "").strip()

    all_match = re.search(r"All expected tools (\[.*?\]) were called", calling_part)
    if all_match:
        return f"全部预期工具 {all_match.group(1)} 均已正确调用，入参核对完全一致。"

    param_match = re.search(
        r"different input parameters for (\[.*?\]); expected (\[.*?\]), called (\[.*?\])",
        calling_part,
    )
    if param_match:
        return (
            f"工具入参不匹配：{param_match.group(1)} 的实际传参与预期不一致"
            f"（预期 {param_match.group(2)}，实际调用 {param_match.group(3)}），"
            "请核对上方“AI 实际调用的功能”与“标准应该调用的功能”对比。"
        )

    missing_match = re.search(
        r"missing tools (\[.*?\]); expected (\[.*?\]), called (\[.*?\])",
        calling_part,
    )
    if missing_match:
        return (
            f"漏调关键工具：缺少 {missing_match.group(1)}"
            f"（预期调用 {missing_match.group(2)}，实际仅调用 {missing_match.group(3)}）。"
        )

    extra_match = re.search(
        r"unexpected tools (\[.*?\]); expected (\[.*?\]), called (\[.*?\])",
        calling_part,
    )
    if extra_match:
        return (
            f"多余工具调用：多调用了 {extra_match.group(1)}"
            f"（预期调用 {extra_match.group(2)}，实际调用 {extra_match.group(3)}）。"
        )

    return calling_part
