import os
from typing import Callable, Dict, Optional, TypeVar

from deepeval.evaluate.types import TestResult

F = TypeVar("F", bound=Callable)
_CASE_TRACE_IDS: Dict[str, str] = {}


def is_langfuse_configured() -> bool:
    """Return True when Langfuse credentials are present in environment."""
    return bool(
        os.environ.get("LANGFUSE_PUBLIC_KEY")
        and os.environ.get("LANGFUSE_SECRET_KEY")
    )


def _current_pytest_name() -> Optional[str]:
    current = os.environ.get("PYTEST_CURRENT_TEST", "")
    if "::" not in current:
        return None
    return current.split("::")[-1].split(" ")[0]


def langfuse_observe(as_type: str = "span", name: Optional[str] = None):
    """Wrap a function with Langfuse @observe when SDK is installed; no-op otherwise."""
    try:
        from langfuse import observe as _lf_observe  # type: ignore[import-not-found]
    except ImportError:
        return lambda func: func

    return _lf_observe(as_type=as_type, name=name)


def register_current_trace() -> Optional[str]:
    """Bind the active Langfuse trace_id to the running pytest test case name."""
    if not is_langfuse_configured():
        return None
    try:
        from langfuse import get_client  # type: ignore[import-not-found]
    except ImportError:
        return None

    trace_id = get_client().get_current_trace_id()
    test_name = _current_pytest_name()
    if trace_id and test_name:
        _CASE_TRACE_IDS[test_name] = trace_id
    return trace_id


def push_result_to_langfuse(result: TestResult) -> Optional[str]:
    """
    Attach DeepEval metric scores to the existing nested Langfuse trace (for Agent/multi-turn),
    or create a new trace span (for standalone RAG cases).
    """
    if not is_langfuse_configured():
        return None

    try:
        from langfuse import get_client  # type: ignore[import-not-found]
    except ImportError:
        return None

    client = get_client()
    existing_trace_id = _CASE_TRACE_IDS.get(result.name)

    if existing_trace_id:
        for metric in result.metrics_data or []:
            if metric.score is None:
                continue
            client.create_score(
                trace_id=existing_trace_id,
                name=metric.name,
                value=float(metric.score),
                comment=metric.reason or "",
            )
        client.flush()
        return existing_trace_id

    with client.start_as_current_observation(
        as_type="span",
        name=f"deepeval:{result.name}",
        input=result.input,
        output=result.actual_output,
    ) as span:
        for metric in result.metrics_data or []:
            if metric.score is None:
                continue
            client.score_current_trace(
                name=metric.name,
                value=float(metric.score),
                comment=metric.reason or "",
            )
        trace_id = span.trace_id
    client.flush()
    return trace_id
