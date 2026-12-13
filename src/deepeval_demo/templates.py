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
