# Langfuse 链路追踪与打分回传讲义（完整口播面试版）

> **阅读说明**：这是一份**完全自包含**的讲义——本项目里关于 Langfuse 的完整源码（Agent 嵌套埋点 + 桥接回传 + 优雅降级）全部贴齐并加了逐行中文注释，**你只看这篇文档，不用翻源码，就能把 Langfuse 的基本盘、SDK v5 核心 API、瀑布图原理和面试追问全讲透**。

---

## 一、先讲清楚定位：有了 DeepEval，为什么还要接 Langfuse？

面试官最爱问：“DeepEval 和 Langfuse 都是做大模型工程的，你俩放一起不是功能重叠吗？”

直接甩出这句黄金口播：
> **“完全不重叠，他俩是黄金搭档：DeepEval 是‘阅卷老师’（负责离线自动化测试、CI 门禁、算专业指标），Langfuse 是‘行车记录仪 + 历史成绩单’（负责全链路可观测性、耗时瀑布图、Token 成本统计、以及长期版本对比）。而且 Langfuse 是 MIT 开源的，企业生产环境可以直接内网私有化部署，数据不出域。”**

### 两者端到端协作时序图

```mermaid
sequenceDiagram
    participant P as Pytest 测试用例
    participant A as Mock Agent (@langfuse_observe)
    participant T as 业务工具 (@langfuse_observe)
    participant D as DeepEval + DeepSeek裁判
    participant L as Langfuse 服务端 (Cloud / 内网 Docker)

    P->>A: 1. 调用 run_booking_agent(user_input)
    A->>L: 2. 开启父 Span (as_type="agent")，自动生成唯一 trace_id
    A->>A: 3. register_current_trace() 把 trace_id 绑定到当前用例名
    A->>T: 4. 调用 check_technician_slot() 与 create_appointment()
    T->>L: 5. 自动嵌套上报子 Span (as_type="tool")，记录入参/出参/耗时
    A-->>P: 6. 返回 actual_output 与 tools_called
    P->>D: 7. assert_test() 计算 ToolCorrectness / TaskCompletion 分数与中文理由
    D-->>P: 8. 返回 score + reason
    P->>L: 9. pytest_sessionfinish 按 trace_id 调用 create_score() 挂回分数
    P->>L: 10. client.flush() 强刷后台异步队列，确保进程退出前数据不丢
```

---

### 高频英文术语大白话对照表（先扫一眼，后面代码零障碍）

| 英文术语 / API | 中文大白话解释 | 一句话记住干嘛用的 |
| :--- | :--- | :--- |
| `Trace` / `trace_id` | **整次请求链路 / 唯一流水号** | 一次完整用户请求的总运单号，用来把所有子步骤和打分绑在一起 |
| `Span` / `Observation` | **单个执行步骤节点** | 请求里的某一步（如 Agent 入口、调某个工具、查知识库），父子嵌套形成耗时瀑布图 |
| `Generation` | **大模型生成节点** | 专门记录调用 LLM API 的节点，除了耗时还能自动统计 Token 和费用 |
| `Score` | **评估打分标签** | 贴在某条 Trace 上的成绩（指标名 `name` + 得分 `value` + 中文理由 `comment`） |
| `@observe(as_type=...)` | **自动埋点装饰器** | 加在函数头上就能自动记录入参、出参、耗时和父子嵌套关系；`as_type` 标明是 `agent` 还是 `tool` |
| `get_client()` | **获取 Langfuse 客户端** | Langfuse SDK v5 的统一入口，自动读取 `.env` 里的三个环境变量 |
| `get_current_trace_id()` | **拿当前活跃流水号** | 在 Agent 运行期间取出当前瀑布图的 `trace_id`，方便测试完回挂分数 |
| `create_score()` | **按流水号挂回分数** | 把 DeepEval 事后算出的分数和理由，精准贴回之前那条瀑布图 Trace |
| `start_as_current_observation()` | **手动开启一段 Span** | 没有 `@observe` 装饰器时（如纯 RAG 用例），用 `with` 语句手动建一条 Trace |
| `score_current_trace()` | **给当前 Trace 打分** | 在 `with` 块内部直接给当前正在记录的 Trace 贴分数 |
| `flush()` | **强刷后台上报队列** | Pytest 结束前必调！把内存异步队列里的最后几条 Trace/Score 立刻发出去防丢数 |
| `Datasets` / `Experiments` | **黄金测试集 / 版本对比实验** | 存线上 Bad Case 并对 Prompt v1/v2 做 A/B 回归对比 |
| `Human annotation` | **人工标注队列** | 测试/业务人工抽检打分，用来校准 LLM 裁判本身准不准 |

---

## 二、Langfuse 平台基本盘全景图（面试必知）

打开 Langfuse 左侧菜单栏，其实就围绕 **4 大支柱** 运转，面试官问“你们用 Langfuse 都看什么”，按这 4 块答滴水不漏：

```mermaid
flowchart LR
    LF["Langfuse 四大支柱"]
    LF --> P1["1. Observability 可观测性"]
    LF --> P2["2. Evaluation 评测打分"]
    LF --> P3["3. Context / Prompt 管理"]
    LF --> P4["4. Dashboards 监控看板"]

    P1 --> P1a["瀑布图 Tracing / 多轮会话 Sessions / 用户统计 Users"]
    P2 --> P2a["打分 Scores / 测试集 Datasets / 对比实验 Experiments / 人工标注 Human Annotation"]
    P3 --> P3a["提示词版本 Prompts / 在线调试沙盒 Playground"]
    P4 --> P4a["工具监控 Agent Dashboard / 费用与延迟 Cost & Latency"]
```

### AI 测试工程师视角：左侧菜单三档优先级速查

| 重要度 | 对应菜单 | AI 测试怎么用 / 面试怎么答 |
| :--- | :--- | :--- |
| **核心必懂（主战场）** | **Tracing / Scores** | 已实操跑通：看嵌套子 Span 瀑布图、入参/出参、耗时，以及 DeepEval 回传的中文打分 |
| | **Datasets / Experiments** | **版本回归核心**：把线上 Bad Case 沉淀进 `Datasets`（黄金测试集），用 `Experiments` 并排对比 Prompt v1 vs v2 的分数、耗时与成本，决定能否放行上线 |
| | **Human annotation** | **校准裁判核心**：用人工标注队列抽检线上 Trace 或争议 Case，做“人机一致性校验”，防止 LLM 裁判本身打分跑偏 |
| | **Evaluators** | 在线实时抽检（如对线上 10% 流量自动跑规则），与本地 DeepEval（离线 CI 门禁）形成互补 |
| **了解概念（面试加分）** | **Sessions / Prompts / Playground / Dashboards / Alerts** | `Sessions` 串多轮对话；`Prompts` 核对线上生效版本；`Playground` 复现 Bug；`Dashboards/Alerts` 盯 P95 延迟、Token 费用与异常告警 |
| **偏研发/运营（不必深挖）** | **Skills / Users / Topics / AI Gateway** | `Skills` 是研发侧 Agent 技能版本库；`Users/Topics` 偏运营分析；`AI Gateway` 偏基础设施路由与限流 |

---

## 三、核心数据模型图解：Trace、Span、Generation、Score 是啥关系？

面试被问到 Langfuse 数据模型，脑子里直接浮现这张树状图：

```mermaid
flowchart TD
    TR["Trace (整次请求总流水号: trace_id)"]
    TR --> S1["父 Span: run_booking_agent (as_type='agent')"]
    S1 --> S2["子 Span 1: check_technician_slot (as_type='tool')"]
    S1 --> S3["子 Span 2: create_appointment (as_type='tool')"]
    S1 --> G1["子 Generation (真实业务中调用 LLM 的节点，自动计 Token 与费用)"]
    TR -.-> SC1["Score 1: Tool Correctness = 1.0"]
    TR -.-> SC2["Score 2: Task Completion = 1.0 (comment=中文裁判理由)"]
```

- **Trace（链路）**：一次完整的用户请求（好比快递总运单号），拥有全局唯一的 `trace_id`。
- **Span（跨度/节点）**：请求里的一个具体执行步骤（比如 Agent 调度、工具调用、RAG 检索）。函数嵌套调用时，Langfuse 基于 OpenTelemetry 自动把它们画成**耗时瀑布图**。
- **Generation（生成节点）**：专门用来记录大模型 API 调用的特殊 Span，除了输入输出和耗时，还会自动统计 `prompt_tokens`、`completion_tokens` 和美元成本。
- **Score（打分）**：贴在某条 `trace_id`（或某个具体 `observation_id`）上的评估结果，包含指标名 `name`、分值 `value` 和文字理由 `comment`。

---

## 四、接入配置：3 个环境变量与常见坑

在 `.env` 里配好这 3 行，Langfuse Python SDK v5 启动时会自动读取：

```dotenv
# 1. 项目公钥：告诉 SDK 数据上报到哪个 Project
LANGFUSE_PUBLIC_KEY=pk-lf-你的公钥

# 2. 项目私钥：接口鉴权用，创建时只显示一次，严禁提交到 Git
LANGFUSE_SECRET_KEY=sk-lf-你的私钥

# 3. 服务端地址（注意区分地区与私有部署！）
#    - 欧洲云端: https://cloud.langfuse.com
#    - 美国云端: https://us.cloud.langfuse.com
#    - 企业内网 Docker 部署: http://你的内网IP:3000
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

> **版本避坑提醒（面试加分！）**：Langfuse SDK **v5** 底层全面转向了 OpenTelemetry：
> - 环境变量从旧版 `LANGFUSE_HOST` 统一为 `LANGFUSE_BASE_URL`；
> - 写法从旧版 `client.trace()` / v3 的 `start_as_current_span()` 升级为 `client.start_as_current_observation(as_type="span", ...)` 和 `client.score_current_trace(...)`。

---

## 五、完整核心代码 + 逐行中文注释（不用翻源码，直接看懂）

本项目一共只有两个文件涉及 Langfuse：**`langfuse_bridge.py`（桥接与打分回传）** 和 **`mock_agent.py`（嵌套子 Span 埋点）**。

### 1. 桥接层完整代码（`src/deepeval_demo/langfuse_bridge.py`）

这段代码干了 3 件非常漂亮的工程设计：
1. **优雅降级**：没装 `langfuse` 或没配 Key 时自动空转，绝不阻断本地测试；
2. **`trace_id` 精准绑定**：把 Agent 运行时产生的 `trace_id` 记下来，等 DeepEval 算完分再挂回同一条瀑布图；
3. **双模式兜底 + `flush()`**：有嵌套 Trace 就直接 `create_score` 挂载；纯 RAG 用例没走 Agent，就自动新建一条 Trace 再打分；最后强刷队列防丢数。

```python
import os
from typing import Callable, Dict, Optional, TypeVar

from deepeval.evaluate.types import TestResult

F = TypeVar("F", bound=Callable)

# 内存映射表：{ "test_agent_booking_pass": "6b2c...trace_id..." }
# 用来把“Agent 执行阶段产生的 trace_id”和“测试结束阶段 DeepEval 算出的分数”关联起来
_CASE_TRACE_IDS: Dict[str, str] = {}


def is_langfuse_configured() -> bool:
    """检查环境变量里是否同时配了公钥和私钥；没配就优雅跳过，不影响本地跑测试。"""
    return bool(
        os.environ.get("LANGFUSE_PUBLIC_KEY")
        and os.environ.get("LANGFUSE_SECRET_KEY")
    )


def _current_pytest_name() -> Optional[str]:
    """
    从 Pytest 自动注入的环境变量 PYTEST_CURRENT_TEST 中提取当前测试函数名。
    例如 'tests/test_agent_booking.py::test_agent_booking_pass (call)'
    提取后得到 'test_agent_booking_pass'。
    """
    current = os.environ.get("PYTEST_CURRENT_TEST", "")
    if "::" not in current:
        return None
    return current.split("::")[-1].split(" ")[0]


def langfuse_observe(as_type: str = "span", name: Optional[str] = None):
    """
    对 Langfuse 官方 @observe 装饰器的安全封装：
    - as_type 可选: "agent" / "tool" / "generation" / "retriever" / "span"
    - 如果运行环境没装 langfuse 包，自动退化为透传装饰器（原函数原样返回），零侵入！
    """
    try:
        from langfuse import observe as _lf_observe  # type: ignore[import-not-found]
    except ImportError:
        return lambda func: func

    return _lf_observe(as_type=as_type, name=name)


def register_current_trace() -> Optional[str]:
    """
    在 @langfuse_observe(as_type="agent") 函数内部调用：
    取出当前正在执行的 Langfuse trace_id，登记到 _CASE_TRACE_IDS 字典里。
    """
    if not is_langfuse_configured():
        return None
    try:
        from langfuse import get_client  # type: ignore[import-not-found]
    except ImportError:
        return None

    # Langfuse v5 核心 API：获取当前 OpenTelemetry 上下文中的活跃 trace_id
    trace_id = get_client().get_current_trace_id()
    test_name = _current_pytest_name()
    if trace_id and test_name:
        _CASE_TRACE_IDS[test_name] = trace_id
    return trace_id


def push_result_to_langfuse(result: TestResult) -> Optional[str]:
    """
    在 pytest_sessionfinish 中被调用，把 DeepEval 的测试结果和得分同步到 Langfuse。
    """
    if not is_langfuse_configured():
        return None

    try:
        from langfuse import get_client  # type: ignore[import-not-found]
    except ImportError:
        return None

    client = get_client()

    # 情况 A：Agent / 多轮用例，执行时已经生成了带子 Span 瀑布图的 trace_id
    existing_trace_id = _CASE_TRACE_IDS.get(result.name)
    if existing_trace_id:
        for metric in result.metrics_data or []:
            if metric.score is None:
                continue
            # 直接把 DeepEval 的每个指标分数和中文理由，挂回到原来的 trace_id 上！
            client.create_score(
                trace_id=existing_trace_id,
                name=metric.name,            # 例如 "Tool Correctness" / "Task Completion"
                value=float(metric.score),   # 0.0 ~ 1.0 浮点得分
                comment=metric.reason or "", # DeepSeek 输出的中文裁判理由
            )
        # 【必写！】强制刷出后台异步发送队列，防止 Pytest 进程退出导致数据丢失
        client.flush()
        return existing_trace_id

    # 情况 B：纯 RAG 用例（没有经过 mock_agent），直接用 v5 API 新建一条 Trace 并打分
    with client.start_as_current_observation(
        as_type="span",
        name=f"deepeval:{result.name}",
        input=result.input,
        output=result.actual_output,
    ) as span:
        for metric in result.metrics_data or []:
            if metric.score is None:
                continue
            # 在上下文管理器内直接给当前 Trace 打分
            client.score_current_trace(
                name=metric.name,
                value=float(metric.score),
                comment=metric.reason or "",
            )
        trace_id = span.trace_id

    client.flush()
    return trace_id
```

#### 运行验证控制台打印效果（未配 Key 降级 vs 已配 Key 同步）

```text
# 1. 未在 .env 配置 Langfuse Key 时（静默降级，不报错、不阻断测试）：
$ uv run python -c "from deepeval_demo.langfuse_bridge import is_langfuse_configured; print('Langfuse 已启用:', is_langfuse_configured())"
Langfuse 已启用: False

# 2. 已在 .env 配好 Key 并跑完 tests/ 后（自动回挂分数并强刷队列）：
Running teardown with pytest sessionfinish...
HTML 报告已自动生成：D:\AICode\deepeval-demo\reports\eval_report.html
Langfuse 已同步 7 条评测记录与打分
```

---

### 2. Agent 嵌套子 Span 埋点完整代码（`src/deepeval_demo/mock_agent.py`）

看下面这段代码你就能明白：**怎么用最少的代码，在 Langfuse 里画出“父节点 Agent → 多个子节点 Tool”的耗时瀑布图**。

```python
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from deepeval.test_case import ToolCall, Turn
from deepeval.tracing import observe, update_current_span

from deepeval_demo.langfuse_bridge import langfuse_observe, register_current_trace


@dataclass
class AgentRunResult:
    """封装 Agent 的最终回复和实际调用的工具清单，供 DeepEval 断言使用。"""

    actual_output: str
    tools_called: List[ToolCall]


# ---------- 下面 5 个是业务工具，每个都标为 as_type="tool" ----------
# 当它们在 run_booking_agent 内部被调用时，Langfuse 会自动把它们嵌套为子 Span！

@langfuse_observe(as_type="tool")
@observe(type="tool")
def check_technician_slot(date: str, time: str) -> Dict[str, Any]:
    """工具 1：查询工程师排班空档"""
    return {"available": True, "date": date, "time": time, "engineer": "李工"}


@langfuse_observe(as_type="tool")
@observe(type="tool")
def create_appointment(
    device: str, date: str, time: str, contact: str, phone: str
) -> Dict[str, Any]:
    """工具 2：创建上门检修预约单"""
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
    """工具 3：取消预约单"""
    return {"status": "cancelled", "order_id": order_id}


@langfuse_observe(as_type="tool")
@observe(type="tool")
def query_appointment(order_id: str) -> Dict[str, Any]:
    """工具 4：查询预约单详情（只读）"""
    return {"order_id": order_id, "device": "R33", "time": "明天 14:00"}


@langfuse_observe(as_type="tool")
@observe(type="tool")
def reschedule_appointment(order_id: str, time: str) -> Dict[str, Any]:
    """工具 5：修改预约时间（写入）"""
    return {"status": "rescheduled", "order_id": order_id, "time": time}


# ---------- 父节点：Agent 入口，标为 as_type="agent" ----------

@langfuse_observe(as_type="agent")
@observe(type="agent")
def run_booking_agent(
    user_input: str,
    simulate_bug: Optional[str] = None,
) -> AgentRunResult:
    """
    Mock R33 售后预约 Agent：
    - 正常调用不花业务模型 API 费用，但完整复现了工具调用与嵌套链路追踪；
    - simulate_bug="wrong_order_id"  -> 模拟参数解析错位（ORD-9527 传成 ORD-9526）
    - simulate_bug="skip_write_tool" -> 模拟只查不改（漏调写入工具却口头确认成功）
    """
    # 第 1 步：把当前父 Span 的 trace_id 登记下来，方便稍后挂载 DeepEval 打分
    register_current_trace()
    tools_called: List[ToolCall] = []

    if "预约" in user_input and "取消" not in user_input:
        # 子 Span 1：查排班
        slot_args = {"date": "2026-12-14", "time": "14:00"}
        check_technician_slot(**slot_args)
        tools_called.append(ToolCall(name="check_technician_slot", input_parameters=slot_args))

        # 子 Span 2：建预约单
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
        # 故意注入 Bug：用户说 ORD-9527，Bug 模式下传成 ORD-9526
        order_id = "ORD-9526" if simulate_bug == "wrong_order_id" else "ORD-9527"
        cancel_appointment(order_id=order_id)
        tools_called.append(
            ToolCall(name="cancel_appointment", input_parameters={"order_id": order_id})
        )
        output = "已为您取消订单 ORD-9527 的上门预约。"

    elif "改约" in user_input:
        # 先查订单
        query_appointment(order_id="ORD-9527")
        tools_called.append(
            ToolCall(name="query_appointment", input_parameters={"order_id": "ORD-9527"})
        )
        # 故意注入 Bug：skip_write_tool 模式下跳过真正的改约写入工具，但依然口头回复“已改约”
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
```

### 运行后控制台日志与 Langfuse 上报结构效果

执行 `uv run deepeval test run tests/` 后，控制台真实打印如下：

```text
.FF.F.F
Running teardown with pytest sessionfinish...

HTML 报告已自动生成：D:\AICode\deepeval-demo\reports\eval_report.html
Langfuse 已同步 7 条评测记录与打分

✓ Evaluation completed 🎉! (time taken: 15.01s | token cost: None)
» Test Results (7 total tests):
   » Pass Rate: 42.86% | Passed: 3 | Failed: 4
```

同期上报到 Langfuse 看板的单条嵌套 Trace 结构示意（以 `test_agent_wrong_param_fail` 为例）：

```text
Trace: run_booking_agent  (trace_id: 9f4a...c1e2)
├── [agent] run_booking_agent
│   ├── Input:  "帮我取消订单 ORD-9527 的上门预约。"
│   ├── Output: "已为您取消订单 ORD-9527 的上门预约。"
│   └── [tool] cancel_appointment  (耗时: 1ms)
│       ├── Input:  {"order_id": "ORD-9526"}   <-- 一眼看出传错了订单号！
│       └── Output: {"status": "cancelled", "order_id": "ORD-9526"}
└── Scores (DeepEval 回挂):
    └── Tool Correctness = 0.00  (comment: 工具入参不匹配 ORD-9526 != ORD-9527)
```

---

## 六、面试高频问题与参考答案（直接背）

### Q1：有了 DeepEval，为什么还要接入 Langfuse？两者定位有什么区别？
- **【参考答案】**：两者是互补的黄金搭档，完全不重叠。DeepEval 专注**离线评测与 CI 门禁**（算幻觉、工具参数、多轮记忆等专业指标），跑完 Pytest 就结束；Langfuse 专注**全链路可观测性与长期历史看板**（记录每次请求的树状耗时瀑布图、Token 成本、历史分数曲线），两者结合才是完整的 LLMOps 体系。
- **【一句话结论】**：DeepEval 当“阅卷老师”把关质量，Langfuse 当“行车记录仪 + 成绩单”追踪链路与趋势。

### Q2：接了 Langfuse 会不会拖慢线上接口响应时间？
- **【参考答案】**：不会。Langfuse SDK 底层基于 OpenTelemetry 异步批处理队列，完全不阻塞业务主线程，由后台线程定期批量上报；只有在 Pytest 这类跑完即退出的短生命周期脚本里，才需要在末尾显式调用 `client.flush()`，把内存队列里剩余的 Trace 和 Score 强刷出去防止丢数。
- **【一句话结论】**：线上异步批量上报零阻塞，短脚本末尾必须 `client.flush()` 防丢数。

### Q3：如何把 DeepEval 事后算出的分数，精准挂回到 Agent 执行时的那条瀑布图上？
- **【参考答案】**：分三步实现：① 给 Agent 入口加 `@langfuse_observe(as_type="agent")`，给每个工具加 `@langfuse_observe(as_type="tool")`，自动形成嵌套子 Span 瀑布图；② 在 Agent 运行期间调用 `get_client().get_current_trace_id()` 拿到当前活跃 `trace_id`，绑定到当前 Pytest 用例名；③ 测试结束后在 `pytest_sessionfinish` 里按该 `trace_id` 调用 `client.create_score(...)` 把分数和中文理由挂回同一条 Trace。
- **【一句话结论】**：执行期登记 `trace_id`，评测后按 `trace_id` 调用 `create_score()` 精准回挂。

### Q4：企业数据保密不能传海外云，Langfuse 怎么落地？
- **【参考答案】**：Langfuse 是 MIT 协议完全开源的。Demo 阶段用 Langfuse Cloud 免费 Hobby 版快速验通；企业生产直接用官方 `docker compose` 或 Helm Chart **私有化部署在公司内网**。业务代码一行不用改，只需把 `.env` 里的 `LANGFUSE_BASE_URL` 改成内网地址（如 `http://langfuse.internal:3000`）即可。
- **【一句话结论】**：MIT 开源可内网 Docker/K8s 私有部署，切换环境只改 `.env` 一行 URL。

### Q5：线上真实流量怎么用 Langfuse + DeepEval 形成持续优化闭环？
- **【参考答案】**：经典 4 步 LLMOps 闭环：① 线上请求用 Langfuse `@observe` 全量记录 Trace 瀑布图；② 定时任务按采样率或差评标签拉取线上异常 Trace；③ 喂给 DeepEval 跑 `Faithfulness` / `GEval` / `ToolCorrectness` 离线打分，并回写到 Langfuse；④ 把抓出来的典型 Bad Case 沉淀成 **Golden Dataset**，合入 `tests/` 回归集防止复发。
- **【一句话结论】**：线上录 Trace → 离线跑 DeepEval 打分回传 → Bad Case 沉淀进回归集。

### Q6：Langfuse SDK v5 升级踩过什么坑？
- **【参考答案】**：Langfuse v5 彻底切换到了 OpenTelemetry 架构，旧教程里的 `client.trace()` 和 v3 的 `start_as_current_span()` 在 v5 中均已废弃，必须改用 `client.start_as_current_observation(as_type="span", ...)` 和 `client.score_current_trace(...)`；环境变量也从旧版 `LANGFUSE_HOST` 统一成了 `LANGFUSE_BASE_URL`。
- **【一句话结论】**：v5 用 `start_as_current_observation` + `score_current_trace` + `LANGFUSE_BASE_URL`。

### Q7：怎么验证 LLM 裁判本身准不准？以及怎么对比两版 Prompt 的回归效果？
- **【参考答案】**：这两个场景正好对应 Langfuse Evaluation 里的两块王牌能力：① 用 **Human annotation（人工标注队列）** 抽样几十条典型 Case 让测试/业务同学人工打分，和 DeepEval 自动打分算一致率（对齐校准裁判 Prompt）；② 把沉淀下来的黄金 Case 存进 **Datasets**，用 **Experiments** 分别跑 Prompt v1 和 v2，直接横向对比通过率、均分、P95 耗时和 Token 成本，有数据支撑再放行上线。
- **【一句话结论】**：用 `Human annotation` 校准裁判准确度，用 `Datasets + Experiments` 做版本 A/B 回归放行。

---

## 七、Langfuse 看板实测现象与演示效果举例

跑完 `uv run deepeval test run tests/` 后，终端会打印 `Langfuse 已同步 7 条评测记录与打分`，打开 Langfuse 控制台能看到以下真实效果（面试可直接按这个顺序口述演示）：

1. **Tracing 页面（树状耗时瀑布图）**：
   - 列表中出现 `run_booking_agent`、`run_multiturn_support` 和 `deepeval:test_r33_*` 共 7 条最新 Trace；
   - 点开预约正例 `run_booking_agent`，左侧树状图清晰展示 **父节点 `run_booking_agent (agent)` → 子节点 `check_technician_slot (tool)` + `create_appointment (tool)`** 的嵌套瀑布流，每个子 Span 点开都能看到精确入参 JSON、返回值 JSON 和毫秒级耗时；
   - 点开取消订单反例，在 `cancel_appointment` 子 Span 的 `Input` 里能直接抓到错误参数 `{"order_id": "ORD-9526"}`。
2. **Scores 页面 & Trace 右侧评分栏（分数与链路合一）**：
   - 不用切页面，在同一条 `run_booking_agent` Trace 右侧就能看到挂载回来的 `Tool Correctness = 0.0`、`Task Completion = 0.6` 等分值标签，以及 DeepSeek 输出的完整简体中文 `comment`；
   - 在左侧 **Evaluation → Scores** 列表页可按指标名筛选、查看每次迭代的历史分数变化趋势。

---

## 八、收官总结结论（面试 1 分钟总结口播稿）

> “总结一下我们接入 Langfuse 的核心结论：
> 1. **零侵入埋点**：通过封装 `@langfuse_observe(as_type="agent"/"tool")`，既在 Langfuse 里自动生成了 Agent → Tool 的嵌套耗时瀑布图，又做了未配置 Key 时的优雅降级，不影响本地离线跑测；
> 2. **打分精准回挂**：通过 `get_current_trace_id()` + `create_score()` 把 DeepEval 算出的分值和中文理由直接贴回同一条瀑布图 Trace，末尾用 `flush()` 保证短脚本不丢数；
> 3. **可演示、可落地**：面试演示时 30 秒就能在 Tracing 看清工具入参 Bug 瀑布图、在 Scores 看清指标全局表现；上生产时改一行 `LANGFUSE_BASE_URL` 即可无缝切换企业内网私有化部署。”

---

## 九、面试必背速记卡（每章一句话，考前 30 秒扫一遍）

| 章节 | 面试必须记住的核心一句话 |
| :--- | :--- |
| **第一章（定位）** | DeepEval 是“阅卷老师”（离线门禁），Langfuse 是“行车记录仪 + 成绩单”（全链路可观测与历史看板），两者互补且 Langfuse 支持内网私有化。 |
| **第二章（平台基本盘）** | AI 测试重点盯 4 块：**Tracing/Scores**（排错看分）、**Datasets/Experiments**（版本 A/B 回归）、**Human annotation**（人工校准裁判）、**Evaluators**（线上抽检）。 |
| **第三章（数据模型）** | 一次请求 = 1 条 `Trace`（`trace_id`），内部嵌套多个 `Span`（步骤）和 `Generation`（LLM 计费节点），评估结果作为 `Score` 贴在 `trace_id` 上。 |
| **第四章（接入与版本）** | `.env` 只需 3 行：`LANGFUSE_PUBLIC_KEY`、`LANGFUSE_SECRET_KEY`、`LANGFUSE_BASE_URL`（v5 已废弃旧版 `LANGFUSE_HOST` 和 `client.trace()`）。 |
| **第五章（核心 API）** | 父子函数加 `@observe(as_type="agent"/"tool")` 自动画瀑布图；`get_current_trace_id()` 登记流水号；`create_score()` 挂回分数；短脚本末尾**必调 `flush()`** 防丢数。 |
| **第六章（高频追问）** | 异步队列上报不拖慢线上接口；MIT 开源可 Docker/K8s 内网部署；线上闭环 = 录 Trace → 离线 DeepEval 打分回传 → Bad Case 进 Golden Dataset。 |
| **第七章（实测演示）** | 30 秒演示路径：Tracing 展开 `run_booking_agent` 瀑布图看错单号 `ORD-9526` 入参，右侧直接看回挂的 DeepEval 中文打分与理由。 |
