from pathlib import Path
from typing import Any, Dict, List, Tuple

import pytest
from deepeval.evaluate.types import TestResult
from deepeval.test_run import global_test_run_manager
from deepeval.test_run.cache import global_test_run_cache_manager

from deepeval_demo.langfuse_bridge import push_result_to_langfuse
from deepeval_demo.report import generate_html_report
from deepeval_demo.templates import localize_tool_correctness_reason

# 避免 Windows 下缺少 pywin32 时 portalocker 写磁盘缓存报错
global_test_run_cache_manager.cache_test_case = lambda *args, **kwargs: None

_CASE_DURATIONS: Dict[str, float] = {}

_CASE_TITLES: Dict[str, str] = {
    "test_r33_pass": "【知识库问答】严格按 SOP 回答并提示先断电（正例）",
    "test_r33_hallucination_fail": "【知识库问答】瞎编维修动作抓包测试（反例）",
    "test_agent_booking_pass": "【预约助手】正常预约上门检修（正例）",
    "test_agent_wrong_param_fail": "【预约助手】订单号传错抓包测试（反例）",
    "test_agent_missing_tool_fail": "【预约助手】漏调改约接口却口头敷衍（反例）",
    "test_multiturn_support_pass": "【多轮对话】跨轮记住设备型号 R33（正例）",
    "test_multiturn_forget_context_fail": "【多轮对话】第二轮失忆反问设备型号（反例）",
}


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    """Record exact execution duration (in seconds) for each test case."""
    outcome = yield
    report = outcome.get_result()
    if report.when == "call":
        _CASE_DURATIONS[item.name] = float(report.duration)


def _format_turns(turns: list) -> tuple[str, str]:
    """Extract readable conversation transcript and last assistant reply."""
    lines = [f"[{t.role}] {t.content}" for t in turns]
    last_assistant = next(
        (t.content for t in reversed(turns) if getattr(t, "role", "") == "assistant"),
        "",
    )
    return "\n".join(lines), last_assistant


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Automatically generate local HTML report (and optional Langfuse scores) after `deepeval test run`."""
    test_run = global_test_run_manager.get_test_run()
    if not test_run:
        return

    results: List[TestResult] = []
    tools_by_case: Dict[str, Tuple[Any, Any]] = {}
    for case in test_run.test_cases or []:
        for metric in case.metrics_data or []:
            if metric.name == "Tool Correctness":
                metric.reason = localize_tool_correctness_reason(metric.reason)
        if case.tools_called or case.expected_tools:
            tools_by_case[case.name] = (case.tools_called, case.expected_tools)
        results.append(
            TestResult(
                name=case.name,
                success=bool(case.success),
                metrics_data=case.metrics_data,
                conversational=False,
                input=case.input,
                actual_output=case.actual_output,
                expected_output=case.expected_output,
                context=case.context,
                retrieval_context=case.retrieval_context,
                metadata=case.metadata,
                classifications=case.classifications,
            )
        )

    for conv in test_run.conversational_test_cases or []:
        transcript, last_reply = _format_turns(conv.turns or [])
        results.append(
            TestResult(
                name=conv.name,
                success=bool(conv.success),
                metrics_data=conv.metrics_data,
                conversational=True,
                input=transcript,
                actual_output=last_reply,
                turns=conv.turns,
                metadata=conv.metadata,
                classifications=conv.classifications,
            )
        )

    if not results:
        return

    output_path = Path("reports/eval_report.html")
    saved = generate_html_report(
        results=results,
        output_path=output_path,
        descriptions=_CASE_TITLES,
        tools_by_case=tools_by_case,
        durations_by_case=_CASE_DURATIONS,
        title="AI 客服助手质量体检报告",
    )
    print(f"\nHTML 报告已自动生成：{saved.resolve()}")

    pushed = sum(1 for item in results if push_result_to_langfuse(item) is not None)
    if pushed:
        print(f"Langfuse 已同步 {pushed} 条评测记录与打分")
