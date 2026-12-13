from collections import defaultdict
from datetime import datetime
from html import escape
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from deepeval.evaluate.types import TestResult


METRIC_LABELS: Dict[str, str] = {
    "Faithfulness": "防瞎编检查（Faithfulness）",
    "Tool Correctness": "工具与参数核对（Tool Correctness）",
    "Task Completion": "任务完成度（Task Completion）",
    "Turn Relevancy": "多轮相关性检查（Turn Relevancy）",
    "安全规范检查 [GEval]": "安全红线检查（GEval）",
    "多轮上下文记忆检查 [Conversational GEval]": "多轮记忆检查（Conversational GEval）",
}


def _display_metric_name(raw_name: str) -> str:
    return METRIC_LABELS.get(raw_name, raw_name)


def _format_text(value: object) -> str:
    if value is None:
        return "-"
    if isinstance(value, list):
        return "\n".join(str(item) for item in value)
    return str(value)


def _clean_model_name(name: Optional[str]) -> str:
    """Shorten verbose DeepEval model strings (e.g. duplicated audio suffix) for display."""
    if not name:
        return "-"
    cleaned = name.split(" (audio:")[0].strip()
    return cleaned.replace(" (Local Model)", "")


def _format_duration(seconds: Optional[float]) -> str:
    if seconds is None:
        return "-"
    if seconds < 1:
        return f"{seconds * 1000:.0f}ms"
    return f"{seconds:.2f}s"


def _format_tool_calls(tools: Any) -> str:
    if not tools:
        return "（无）"
    lines: List[str] = []
    for item in tools:
        if isinstance(item, dict):
            name = item.get("name", "unknown")
            params = item.get("inputParameters") or item.get("input_parameters")
        else:
            name = getattr(item, "name", str(item))
            params = getattr(item, "input_parameters", None)
        if params:
            params_str = json.dumps(params, ensure_ascii=False)
            lines.append(f"{name}({params_str})")
        else:
            lines.append(f"{name}()")
    return "\n".join(lines)


def _render_metric_summary(results: List[TestResult]) -> str:
    """Aggregate average score and pass rate by metric name."""
    buckets: Dict[str, List[Tuple[float, bool]]] = defaultdict(list)
    for res in results:
        for metric in res.metrics_data or []:
            score = 0.0 if metric.score is None else float(metric.score)
            buckets[metric.name].append((score, bool(metric.success)))

    if not buckets:
        return ""

    items_html: List[str] = []
    for metric_name, pairs in buckets.items():
        avg_score = sum(s for s, _ in pairs) / len(pairs)
        passed = sum(1 for _, ok in pairs if ok)
        total = len(pairs)
        pct = max(0, min(100, int(round(avg_score * 100))))
        bar_cls = "bar-pass" if passed == total else "bar-fail"
        items_html.append(
            f"""
            <div class="metric-summary-item">
              <div class="ms-top">
                <span class="ms-name">{escape(_display_metric_name(metric_name))}</span>
                <span class="ms-meta">均分 <strong>{avg_score:.2f}</strong> · 通过 {passed}/{total}</span>
              </div>
              <div class="bar-bg bar-full"><div class="bar-fill {bar_cls}" style="width:{pct}%"></div></div>
            </div>
            """
        )

    return f"""
    <section class="panel">
      <div class="panel-title">各项能力体检汇总</div>
      <div class="metric-summary-grid">
        {''.join(items_html)}
      </div>
    </section>
    """


def _render_metric_rows(result: TestResult) -> str:
    rows: List[str] = []
    for metric in result.metrics_data or []:
        passed = bool(metric.success)
        badge_cls = "badge-pass" if passed else "badge-fail"
        status_text = "通过" if passed else "不通过"
        score = 0.0 if metric.score is None else float(metric.score)
        pct = max(0, min(100, int(round(score * 100))))
        bar_cls = "bar-pass" if passed else "bar-fail"
        reason = escape(metric.reason or metric.error or "-")
        model_name = escape(_clean_model_name(metric.evaluation_model))
        rows.append(
            f"""
            <tr>
              <td class="metric-name">{escape(_display_metric_name(metric.name))}</td>
              <td>
                <div class="score-wrap">
                  <span class="score-val">{score:.2f}</span>
                  <span class="score-th">/ {metric.threshold:.2f}</span>
                </div>
                <div class="bar-bg"><div class="bar-fill {bar_cls}" style="width:{pct}%"></div></div>
              </td>
              <td><span class="badge {badge_cls}">{status_text}</span></td>
              <td class="model-col">{model_name}</td>
              <td class="reason-col">{reason}</td>
            </tr>
            """
        )
    if not rows:
        return '<tr><td colspan="5" class="empty">无指标数据</td></tr>'
    return "\n".join(rows)


def _render_case_card(
    result: TestResult,
    descriptions: Dict[str, str],
    tools_pair: Optional[Tuple[Any, Any]] = None,
    duration_sec: Optional[float] = None,
) -> str:
    passed = bool(result.success)
    status_key = "passed" if passed else "failed"
    badge_cls = "badge-pass" if passed else "badge-fail"
    status_text = "通过" if passed else "不通过"
    display_title = descriptions.get(result.name) or result.name
    code_name_html = (
        f'<p class="case-desc">用例标识：{escape(result.name)}</p>'
        if display_title != result.name
        else ""
    )
    duration_html = (
        f'<span class="duration-pill">耗时 {_format_duration(duration_sec)}</span>'
        if duration_sec is not None
        else ""
    )

    context_html = ""
    if result.retrieval_context:
        context_html = f"""
        <div class="io-box io-full">
          <div class="io-label">参考知识库原文</div>
          <pre>{escape(_format_text(result.retrieval_context))}</pre>
        </div>"""

    tools_html = ""
    if tools_pair and (tools_pair[0] or tools_pair[1]):
        called_str = _format_tool_calls(tools_pair[0])
        expected_str = _format_tool_calls(tools_pair[1])
        tools_html = f"""
        <div class="io-box">
          <div class="io-label">AI 实际调用的功能</div>
          <pre>{escape(called_str)}</pre>
        </div>
        <div class="io-box">
          <div class="io-label">标准应该调用的功能</div>
          <pre>{escape(expected_str)}</pre>
        </div>"""

    return f"""
    <section class="case-card" data-status="{status_key}">
      <div class="case-header">
        <div>
          <h2>{escape(display_title)}</h2>
          {code_name_html}
        </div>
        <div class="header-badges">
          {duration_html}
          <span class="badge {badge_cls}">{status_text}</span>
        </div>
      </div>
      <div class="io-grid">
        <div class="io-box">
          <div class="io-label">用户提问 / 对话记录</div>
          <pre>{escape(_format_text(result.input))}</pre>
        </div>
        <div class="io-box">
          <div class="io-label">AI 实际回复</div>
          <pre>{escape(_format_text(result.actual_output))}</pre>
        </div>
        {context_html}
        {tools_html}
      </div>
      <div class="table-wrap">
        <table class="metric-table">
          <colgroup>
            <col style="width: 21%;" />
            <col style="width: 13%;" />
            <col style="width: 9%;" />
            <col style="width: 12%;" />
            <col style="width: 45%;" />
          </colgroup>
          <thead>
            <tr>
              <th>检查项</th>
              <th>得分 / 及格线</th>
              <th>结果</th>
              <th>裁判模型</th>
              <th>打分理由</th>
            </tr>
          </thead>
          <tbody>
            {_render_metric_rows(result)}
          </tbody>
        </table>
      </div>
    </section>
    """


def generate_html_report(
    results: List[TestResult],
    output_path: Path,
    descriptions: Dict[str, str] | None = None,
    tools_by_case: Dict[str, Tuple[Any, Any]] | None = None,
    durations_by_case: Dict[str, float] | None = None,
    title: str = "AI 客服助手质量体检报告",
) -> Path:
    """Render evaluation TestResult items into a self-contained HTML report."""
    total = len(results)
    passed_count = sum(1 for item in results if item.success)
    failed_count = total - passed_count
    pass_rate = (passed_count / total * 100.0) if total else 0.0
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    desc_map = descriptions or {}
    tools_map = tools_by_case or {}
    dur_map = durations_by_case or {}

    total_duration = sum(dur_map.get(item.name, 0.0) for item in results)
    avg_duration = (total_duration / total) if total else 0.0

    judge_models = sorted(
        {
            _clean_model_name(m.evaluation_model)
            for item in results
            for m in (item.metrics_data or [])
            if m.evaluation_model
        }
    )
    judge_text = "、".join(judge_models) if judge_models else "-"

    metric_summary_html = _render_metric_summary(results)
    cards_html = "\n".join(
        _render_case_card(
            item,
            desc_map,
            tools_map.get(item.name),
            dur_map.get(item.name),
        )
        for item in results
    )

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{escape(title)}</title>
  <style>
    :root {{
      --bg: #f5f7fb;
      --card: #ffffff;
      --text: #1f2937;
      --muted: #6b7280;
      --border: #e5e7eb;
      --pass: #15803d;
      --pass-bg: #dcfce7;
      --fail: #b91c1c;
      --fail-bg: #fee2e2;
      --accent: #2563eb;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.6;
    }}
    .container {{ max-width: 1180px; margin: 28px auto; padding: 0 20px 56px; }}
    .page-header {{
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
      flex-wrap: wrap;
      gap: 12px;
      margin-bottom: 20px;
    }}
    .page-header h1 {{ margin: 0; font-size: 24px; }}
    .meta-line {{ color: var(--muted); font-size: 13px; }}
    .summary-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
      gap: 14px;
      margin-bottom: 18px;
    }}
    .stat-card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 15px 18px;
      box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04);
    }}
    .stat-label {{ color: var(--muted); font-size: 13px; }}
    .stat-value {{ font-size: 26px; font-weight: 700; margin-top: 4px; }}
    .stat-sub {{ color: var(--muted); font-size: 12px; margin-top: 2px; }}
    .stat-pass {{ color: var(--pass); }}
    .stat-fail {{ color: var(--fail); }}
    .guide-box {{
      background: #eff6ff;
      border: 1px solid #bfdbfe;
      border-radius: 10px;
      padding: 12px 16px;
      margin-bottom: 18px;
      font-size: 13px;
      color: #1e3a8a;
    }}
    .guide-title {{ font-weight: 700; margin-bottom: 4px; }}
    .guide-list {{ margin: 0; padding-left: 18px; }}
    .guide-list li {{ margin: 2px 0; }}
    .panel {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px 20px;
      margin-bottom: 18px;
      box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04);
    }}
    .panel-title {{ font-size: 14px; font-weight: 700; margin-bottom: 12px; }}
    .metric-summary-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 12px 18px;
    }}
    .metric-summary-item {{
      background: #f9fafb;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px 12px;
    }}
    .ms-top {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      font-size: 13px;
      margin-bottom: 6px;
    }}
    .ms-name {{ font-weight: 600; overflow-wrap: anywhere; }}
    .ms-meta {{ color: var(--muted); font-size: 12px; white-space: nowrap; }}
    .filter-bar {{
      display: flex;
      gap: 8px;
      margin-bottom: 16px;
      flex-wrap: wrap;
    }}
    .filter-btn {{
      border: 1px solid var(--border);
      background: var(--card);
      color: var(--text);
      padding: 6px 14px;
      border-radius: 999px;
      font-size: 13px;
      cursor: pointer;
      font-weight: 500;
    }}
    .filter-btn.active {{
      background: var(--accent);
      border-color: var(--accent);
      color: #ffffff;
    }}
    .case-card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 20px 22px;
      margin-bottom: 18px;
      box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
      overflow: hidden;
    }}
    .case-card.hidden {{ display: none; }}
    .case-header {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 12px;
      margin-bottom: 14px;
    }}
    .case-header h2 {{ margin: 0; font-size: 17px; overflow-wrap: anywhere; }}
    .case-desc {{ margin: 4px 0 0; color: var(--muted); font-size: 13px; }}
    .header-badges {{ display: flex; align-items: center; gap: 8px; flex-shrink: 0; }}
    .duration-pill {{
      background: #f3f4f6;
      color: #374151;
      padding: 3px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 500;
      white-space: nowrap;
    }}
    .badge {{
      display: inline-block;
      padding: 3px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
      white-space: nowrap;
    }}
    .badge-pass {{ background: var(--pass-bg); color: var(--pass); }}
    .badge-fail {{ background: var(--fail-bg); color: var(--fail); }}
    .io-grid {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 12px;
      margin-bottom: 16px;
    }}
    .io-box {{
      background: #f9fafb;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px 12px;
      min-width: 0;
    }}
    .io-full {{ grid-column: 1 / -1; }}
    .io-label {{ font-size: 12px; font-weight: 600; color: var(--muted); margin-bottom: 4px; }}
    .io-box pre {{
      margin: 0;
      white-space: pre-wrap;
      word-break: break-word;
      overflow-wrap: anywhere;
      font-family: inherit;
      font-size: 13px;
    }}
    .table-wrap {{ width: 100%; overflow-x: auto; }}
    .metric-table {{
      width: 100%;
      border-collapse: collapse;
      table-layout: fixed;
      font-size: 13px;
    }}
    .metric-table th, .metric-table td {{
      text-align: left;
      padding: 10px 10px;
      border-top: 1px solid var(--border);
      vertical-align: top;
      overflow-wrap: anywhere;
      word-break: break-word;
    }}
    .metric-table th {{ color: var(--muted); font-weight: 600; background: #fafafa; }}
    .metric-name {{ font-weight: 600; }}
    .score-wrap {{ white-space: nowrap; }}
    .score-val {{ font-weight: 700; }}
    .score-th {{ color: var(--muted); font-size: 12px; }}
    .bar-bg {{
      width: 100%;
      max-width: 110px;
      height: 6px;
      background: #e5e7eb;
      border-radius: 999px;
      overflow: hidden;
      margin-top: 5px;
    }}
    .bar-full {{ max-width: none; }}
    .bar-fill {{ height: 100%; }}
    .bar-pass {{ background: var(--pass); }}
    .bar-fail {{ background: var(--fail); }}
    .model-col {{ color: var(--muted); font-size: 12.5px; }}
    .reason-col {{ line-height: 1.6; }}
    .empty {{ text-align: center; color: var(--muted); }}
    @media (max-width: 760px) {{
      .io-grid {{ grid-template-columns: 1fr; }}
      .metric-table {{ table-layout: auto; }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <header class="page-header">
      <h1>{escape(title)}</h1>
      <div class="meta-line">裁判模型：{escape(judge_text)} &nbsp;|&nbsp; 生成时间：{escape(generated_at)}</div>
    </header>
    <section class="summary-grid">
      <div class="stat-card">
        <div class="stat-label">总用例数</div>
        <div class="stat-value">{total}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">通过</div>
        <div class="stat-value stat-pass">{passed_count}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">失败</div>
        <div class="stat-value stat-fail">{failed_count}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">总体通过率</div>
        <div class="stat-value">{pass_rate:.1f}%</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">总耗时</div>
        <div class="stat-value">{_format_duration(total_duration)}</div>
        <div class="stat-sub">均耗时 {_format_duration(avg_duration)} / 用例</div>
      </div>
    </section>
    <section class="guide-box">
      <div class="guide-title">阅读须知（小白 10 秒看懂本报告）</div>
      <ul class="guide-list">
        <li><strong>为什么会有“不通过”？</strong>本次体检除了测正常场景（正例），还故意埋了 4 个常见故障（瞎编答案、填错订单号、只查不改、聊两句就失忆），用来测试裁判能不能抓出来——<strong>反例标红“不通过”，恰恰说明质检拦截生效</strong>。</li>
        <li><strong>分数怎么看？</strong>每项检查满分 <code>1.00</code>，达到 <code>0.80</code> 及格线即为“通过”；一条用例里所有检查项都通过，整条才算“通过”。</li>
        <li><strong>想看更细的执行过程？</strong>卡片右上角显示单条测试耗时；如需查看 AI 内部每一步调用了哪些接口及耗时瀑布图，可打开 Langfuse 监控看板查看。</li>
      </ul>
    </section>
    {metric_summary_html}
    <div class="filter-bar">
      <button class="filter-btn active" data-filter="all">全部 ({total})</button>
      <button class="filter-btn" data-filter="failed">仅看失败 ({failed_count})</button>
      <button class="filter-btn" data-filter="passed">仅看通过 ({passed_count})</button>
    </div>
    {cards_html}
  </div>
  <script>
    document.querySelectorAll('.filter-btn').forEach((btn) => {{
      btn.addEventListener('click', () => {{
        document.querySelectorAll('.filter-btn').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        const target = btn.dataset.filter;
        document.querySelectorAll('.case-card').forEach((card) => {{
          const show = target === 'all' || card.dataset.status === target;
          card.classList.toggle('hidden', !show);
        }});
      }});
    }});
  </script>
</body>
</html>
"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    return output_path
