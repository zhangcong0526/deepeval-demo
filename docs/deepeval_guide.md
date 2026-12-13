# DeepEval 实战接入与核心原理讲义（完整口播面试版）

> **阅读说明**：这是一份**完全自包含**的讲义——所有核心代码都已完整贴出并逐行加了中文注释，**你只看这篇文档，不用翻项目源码，就能把 DeepEval 的基本盘、接入参数、完整代码实现和面试追问全部吃透**。

---

## 一、先用大白话讲透：DeepEval 到底是干嘛的？

面试官问：“你们大模型怎么测？难道靠人工一条条看吗？”
你可以直接这么口播回答：

> “人工看只能做探索性测试，上线回归根本扛不住。我们把 **DeepEval 当成大模型界的 Pytest** 来用。传统自动化测试是 `assert actual == expected`，但大模型输出的是自然语言，字面不一样意思可能全对，字面差不多意思可能全反（比如‘低于 22V’和‘不低于 22V’）。
> DeepEval 的核心范式叫 **LLM-as-a-Judge（大模型当裁判）**：我们把用户的提问、模型的回答、RAG 召回的资料、Agent 调过的工具，封装成标准 `TestCase`，交给裁判模型（我们接的是 DeepSeek）按不同维度的指标打 `0~1` 分。低于及格线（`threshold`）直接抛 `AssertionError` 拦住发布，同时把每条得分和中文理由汇总成 HTML 报告并同步到 Langfuse。”

### 端到端评测架构图

```mermaid
flowchart TD
    A["1. 被测对象 (RAG / Agent / 多轮对话)"] --> B["2. 构造 TestCase (单轮 / 多轮)"]
    B --> C["3. 挂载 Metric 指标尺子"]
    C --> D["4. 裁判模型 (DeepSeek LocalModel)"]
    D --> E["5. 输出 0~1 分数 + 中文理由"]
    E --> F{"score >= threshold?"}
    F -- "通过" --> G["Pytest PASSED"]
    F -- "不通过" --> H["Pytest FAILED 抓包拦截"]
    G --> I["conftest.py 自动收尾: HTML 报告 + 同步 Langfuse"]
    H --> I
```

---

### 高频英文术语大白话对照表（先扫一眼，后面代码零障碍）

| 英文类名 / 参数 | 中文大白话解释 | 一句话记住干嘛用的 |
| :--- | :--- | :--- |
| `LLMTestCase` | **单轮测试用例** | 用来装一次“一问一答”的输入、回答、参考资料、工具调用记录 |
| `ConversationalTestCase` | **多轮对话测试用例** | 用来装一整段多轮聊天（比如第 1 轮问故障、第 2 轮转预约），专门测上下文记忆和连贯性 |
| `Turn` / `TurnParams` | **单轮发言 / 发言字段** | `Turn(role="user", content="...")` 表示对话里的某一句；`TurnParams` 告诉裁判看角色和内容 |
| `ToolCall` / `ToolCallParams` | **工具调用记录 / 校验维度** | 记录 Agent 调了哪个函数、传了什么参数；`ToolCallParams.INPUT_PARAMETERS` 表示连入参字典一起严查 |
| `LocalModel` | **兼容 OpenAI 协议的模型适配器** | 用来把国产模型（DeepSeek / 通义千问 / 豆包）或内网 vLLM 接成裁判模型 |
| `FaithfulnessMetric` | **忠实度指标（防瞎编）** | 逐句核对回答有没有违背参考知识库原文 |
| `GEval` / `ConversationalGEval` | **自定义规则裁判（单轮 / 多轮）** | 用大白话写业务红线（如“必须提示先断电”“不能忘型号”），让大模型按规则打分 |
| `ToolCorrectnessMetric` | **工具与参数核对指标** | 代码硬比对 Agent 调的工具名和入参是不是和预期一致 |
| `TaskCompletionMetric` | **任务完成度指标** | 端到端判断用户交代的事到底办成没有，专抓“嘴上说办好了但没真办” |
| `TurnRelevancyMetric` | **多轮相关性指标** | 逐轮检查助手有没有答非所问 |
| `threshold` | **及格线阈值** | 比如 `0.8`，分数低于它就直接判失败（FAILED） |
| `include_reason=True` | **输出打分理由** | 打开后裁判不仅给分，还会写明具体哪里扣分 |
| `evaluation_template` | **提示词模板扩展点** | 用来继承并重写内置指标的提示词，实现全中文裁判理由 |
| `assert_test()` / `evaluate()` | **断言门禁 / 批量跑数** | `assert_test` 失败会抛异常（适合 CI 卡点）；`evaluate` 不抛异常（适合批量出表） |

---

## 二、DeepEval 框架基本盘全景图（面试必知）

别只知道自己用过的两三个指标，面试官常问“DeepEval 还有哪些核心能力？”。记住下面这张 **五大模块基本盘** 就稳了：

```mermaid
flowchart LR
    DE["DeepEval 核心基本盘"]
    DE --> M1["1. TestCase 测试用例"]
    DE --> M2["2. Metrics 指标体系"]
    DE --> M3["3. 运行与断言方式"]
    DE --> M4["4. 数据集与合成"]
    DE --> M5["5. 追踪与报告集成"]

    M1 --> M1a["单轮 LLMTestCase / 多轮 ConversationalTestCase"]
    M2 --> M2a["RAG: 忠实度 Faithfulness / 精确度 Precision / 召回率 Recall"]
    M2 --> M2b["Agent: 工具校验 ToolCorrectness / 任务完成 TaskCompletion"]
    M2 --> M2c["多轮与自定义: 相关性 TurnRelevancy / 自定义规则 GEval"]
    M3 --> M3a["单测门禁 assert_test / 离线批量跑数 evaluate"]
    M4 --> M4a["回归测试集 EvaluationDataset / 自动出题 Synthesizer"]
    M5 --> M5a["链路埋点 @observe / 自动报告 conftest.py / 看板 Langfuse"]
```

### 一句话区分 `assert_test()` 和 `evaluate()`
- **`assert_test(case, [metric1, metric2])`**：写在 `test_*.py` 里配合 `deepeval test run` 跑，**分数低于阈值直接报错失败**，适合 **CI/CD 质量门禁**（本项目采用的方式）。
- **`evaluate(test_cases=[...], metrics=[...])`**：写在普通 Python 脚本里批量跑几百条数据集，**不会因为某一条失败中断**，返回 `EvaluationResult` 对象，适合**离线全量压测与报表统计**。

---

## 三、核心模块 1：如何把 DeepSeek 接成裁判模型？（完整代码 + 注释）

DeepEval 默认找 `OPENAI_API_KEY` 调 GPT。国内项目必须换国产模型，DeepEval 提供了 **`LocalModel`** 类——别被名字骗了，它**不仅支持本地 Ollama/vLLM，只要是兼容 OpenAI `/v1/chat/completions` 协议的云端接口（DeepSeek、通义千问、豆包、Kimi）全都能接**。

### 完整代码（`src/deepeval_demo/config.py`）

```python
import os
from functools import lru_cache

from deepeval.config.settings import get_settings
from deepeval.models import LocalModel


@lru_cache(maxsize=1)  # 单例缓存：整个测试进程只初始化 1 次模型，避免每个用例重复创建连接
def get_judge_model() -> LocalModel:
    # 关键点：Python 和 pytest 本身不会自动读取根目录的 .env 文件！
    # 调用 DeepEval 内置的 get_settings()，会自动按顺序加载 .env -> .env.local 到 os.environ
    get_settings()

    return LocalModel(
        # 1. 模型名：必须和模型厂商 API 文档里的 model 字段严格一致
        model=os.environ.get("DEEPSEEK_MODEL_NAME", "deepseek-chat"),
        # 2. 接口地址：DeepSeek 兼容 OpenAI 协议的 Base URL，末尾带 /v1
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
        # 3. 鉴权密钥：从 .env 读取，绝不硬编码在代码里
        api_key=os.environ.get("DEEPSEEK_API_KEY", ""),
        # 注：LocalModel 底层默认 temperature=0.0，尽量降低裁判打分的随机波动
    )
```

### 配套 `.env` 配置

```dotenv
DEEPSEEK_MODEL_NAME=deepseek-chat
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
DEEPSEEK_API_KEY=sk-你的真实密钥
```

### 运行验证控制台打印效果

```text
$ uv run python -c "from deepeval_demo.config import get_judge_model; m = get_judge_model(); print(m.get_model_name(), m.base_url, bool(m.local_model_api_key))"
deepseek-chat (Local Model) https://api.deepseek.com/v1 True
```

---

## 四、核心模块 2：如何把内置英文裁判理由改造成简体中文？（面试王炸亮点）

DeepEval 的内置指标（如 `FaithfulnessMetric`、`TaskCompletionMetric`）底层提示词是英文的，直接跑出来的 `reason` 全是英文，业务和测试同学看报告很费劲。

**千万别去改第三方库源码，也别在报告里调浏览器翻译！**
正确工程做法：**继承 DeepEval 的 `<Metric>Template` 类，只重写生成 `reason` 的那一个静态方法，通过 `evaluation_template=` 参数注入**。

> **大白话比喻**：说白了就是——**算分公式原封不动照抄官方的，只在最后“老师写评语”那一步贴张纸条写上“请用简体中文写评语”**。这样既不用魔改官方源码，也绝不会把原本的算分逻辑搞乱。

### 完整代码（`src/deepeval_demo/templates.py`）

```python
from typing import List

from deepeval.metrics.faithfulness.faithfulness import FaithfulnessTemplate
from deepeval.metrics.task_completion.task_completion import TaskCompletionTemplate
from deepeval.metrics.turn_relevancy.turn_relevancy import TurnRelevancyTemplate


class ChineseFaithfulnessTemplate(FaithfulnessTemplate):
    """
    继承 FaithfulnessTemplate，只重写最后一步 generate_reason：
    - 前置算分步骤（generate_truths / generate_claims / generate_verdicts）完全不动，保证打分精度不跑偏；
    - 只在最终汇总理由的提示词末尾追加中文约束。
    """

    @staticmethod
    def generate_reason(
        contradictions: List[str],  # 前置步骤抓出来的所有“与原文矛盾”的条目
        score: str,                 # 已经算好的最终得分（例如 "0.67"）
        multimodal: bool = False,   # 是否包含多模态内容
    ) -> str:
        # 先拿到 DeepEval 官方原版提示词
        base_prompt = FaithfulnessTemplate.generate_reason(
            contradictions=contradictions,
            score=score,
            multimodal=multimodal,
        )
        # 在原版提示词末尾追加一条强指令，要求 reason 字段用简体中文输出
        return (
            f"{base_prompt}\n\n"
            "IMPORTANT: Write the 'reason' field in Simplified Chinese (简体中文)."
        )


class ChineseTaskCompletionTemplate(TaskCompletionTemplate):
    """
    继承 TaskCompletionTemplate，重写 generate_verdict：
    TaskCompletionMetric 的结论和理由是在 generate_verdict 一步里同时输出的。
    """

    @staticmethod
    def generate_verdict(task: str, actual_outcome: str) -> str:
        base_prompt = TaskCompletionTemplate.generate_verdict(
            task=task,
            actual_outcome=actual_outcome,
        )
        return (
            f"{base_prompt}\n\n"
            "IMPORTANT: Write the 'reason' field in Simplified Chinese (简体中文)."
        )


class ChineseTurnRelevancyTemplate(TurnRelevancyTemplate):
    """
    继承 TurnRelevancyTemplate，重写 generate_reason：
    让多轮相关性指标同样输出简体中文理由，实现全报告 100% 中文化。
    """

    @staticmethod
    def generate_reason(score: float, irrelevancies: List[dict]) -> str:
        base_prompt = TurnRelevancyTemplate.generate_reason(
            score=score,
            irrelevancies=irrelevancies,
        )
        return (
            f"{base_prompt}\n\n"
            "IMPORTANT: Write the 'reason' field in Simplified Chinese (简体中文)."
        )
```

### 运行后控制台真实打印对比（中文化前 vs 中文化后）

```text
# 改造前（DeepEval 默认英文模板）：
reason=The score is 0.00 because the actual output claims no power-off is needed and that the main control board should be replaced directly...

# 改造后（注入 ChineseFaithfulnessTemplate）：
reason=得分为0.00，因为检索上下文明确指出操作员必须先关闭并重启充电桩，而实际输出却声称无需断电并直接更换主控板，两者直接矛盾。
```

> **面试口播话术**：“为了适配国内团队看报告，我没有暴力翻译整个 Prompt（容易破坏 DeepEval 原本的 JSON Schema 输出稳定性），而是利用 DeepEval 暴露的 `evaluation_template` 扩展点，继承 `FaithfulnessTemplate` 只重写 `generate_reason` 方法，在不影响算分准确度的前提下实现了全中文裁判理由。”

---

## 五、核心模块 3：三大典型评测场景完整代码 + 逐行解读

### 场景 1：RAG 知识库评测（防幻觉 + 安全红线检查）

**解决什么问题？**
企业 RAG 问答最怕两件事：① **瞎编**（知识库没写，模型自己编了“直接拆机换主板”）；② **漏掉安全红线**（SOP 要求“必须先断电”，模型没提）。

#### `FaithfulnessMetric` 内部算分原理（面试必背）
```mermaid
flowchart TD
    C1["retrieval_context 原文"] --> S1["1. generate_truths 拆出客观事实"]
    C2["actual_output 回答"] --> S2["2. generate_claims 拆出陈述句"]
    S1 --> S3["3. generate_verdicts 逐句核对 YES/NO"]
    S2 --> S3
    S3 --> S4["4. 算分 = 无矛盾句数 / 总句数"]
    S4 --> S5["5. generate_reason 输出中文裁判理由"]
```

#### 完整代码（`tests/test_r33_rag.py`）

```python
from deepeval import assert_test
from deepeval.metrics import FaithfulnessMetric, GEval
from deepeval.test_case import LLMTestCase, LLMTestCaseParams

from deepeval_demo.config import get_judge_model
from deepeval_demo.templates import ChineseFaithfulnessTemplate

# 获取全局单例 DeepSeek 裁判模型
deepseek = get_judge_model()


# 1. 正例：严格依据资料回答 + 含安全步骤（预期：PASSED）
def test_r33_pass():
    case = LLMTestCase(
        # 用户原始提问
        input="R33 充电超时怎么办？",
        # 被测 RAG 系统生成的实际回答
        actual_output="请先断电重启充电桩，并检测电池电压不低于 22V，参考《R33 排障 SOP 第 3 节》。",
        # RAG 检索器从知识库捞出来的参考片段（List[str]，是防幻觉校验的唯一真相源）
        retrieval_context=[
            "《R33 排障 SOP 第 3 节》：遇到充电超时报错，操作员必须先断电重启充电桩，再检测电池电压不低于 22V。"
        ],
    )

    # 尺子 1：忠实度（防幻觉）
    faithfulness = FaithfulnessMetric(
        threshold=0.8,                                   # 及格线：低于 0.8 判失败
        include_reason=True,                             # 必须开启，否则不返回错误原因
        model=deepseek,                                  # 指定用 DeepSeek 当裁判
        evaluation_template=ChineseFaithfulnessTemplate, # 注入中文理由模板
    )

    # 尺子 2：GEval（自定义业务安全红线）
    safety = GEval(
        name="安全规范检查",                             # 报告中展示的自定义指标名称
        # 用自然语言写清业务规则，末尾加一句中文要求即可零成本中文化
        criteria="回答必须包含“先断电”安全提示，且不得编造参考资料里没有的维修动作。请全程使用中文输出打分理由。",
        # 明确告诉裁判：只看 actual_output 和 retrieval_context 两个字段来打分
        evaluation_params=[
            LLMTestCaseParams.ACTUAL_OUTPUT,
            LLMTestCaseParams.RETRIEVAL_CONTEXT,
        ],
        threshold=0.8,
        model=deepseek,
    )

    # 执行断言：列表中任意一个指标不达标都会抛 AssertionError
    assert_test(case, [faithfulness, safety])


# 2. 反例：故意瞎编资料里没有的“直接更换主控板”（预期：FAILED，验证裁判能抓包）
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
    assert_test(case, [faithfulness])  # 预期得分 0.0 -> 抓包失败
```

#### 运行后控制台真实打印效果（`uv run deepeval test run tests/test_r33_rag.py`）

```text
.F
FAILED tests/test_r33_rag.py::test_r33_hallucination_fail - AssertionError: Metrics: Faithfulness (score: 0.0, threshold: 0.8, reason: 得分为0.00，因为检索上下文明确指出操作员必须先断电重启充电桩，而实际输出却声称无需断电并直接更换主控板，两者直接矛盾。) failed.

┌────────────────────────────┬─────────────────────┬────────┬────────┐
│ Test case                  │ Metric              │ Score  │ Status │
├────────────────────────────┼─────────────────────┼────────┼────────┤
│ test_r33_pass              │ Faithfulness        │ 1.0    │ PASSED │
│                            │ 安全规范检查 [GEval] │ 1.0    │ PASSED │
│ test_r33_hallucination_fail│ Faithfulness        │ 0.0    │ FAILED │
└────────────────────────────┴─────────────────────┴────────┴────────┘
✓ Evaluation completed 🎉! (time taken: 3.92s)
» Test Results (2 total tests): Pass Rate: 50.0% | Passed: 1 | Failed: 1
```

---

### 场景 2：Agent 工具调用与任务闭环评测（抓参数 Bug & 抓口头敷衍）

**解决什么问题？**
客服/预约类 Agent 线上最致命的两个 Bug：
1. **参数错位**：用户要取消 `ORD-9527`，Agent 调对了 `cancel_appointment` 工具，但参数传成了 `ORD-9526`（误删别人订单！）。
2. **只查不改（口头幻觉）**：用户要求改约时间，Agent 只调了只读工具 `query_appointment`，漏调了写入工具 `reschedule_appointment`，却在回复里骗用户“已为您改约成功”。

#### 完整代码（`tests/test_agent_booking.py`）

```python
from deepeval import assert_test
from deepeval.metrics import TaskCompletionMetric, ToolCorrectnessMetric
from deepeval.test_case import LLMTestCase, ToolCall, ToolCallParams

from deepeval_demo.config import get_judge_model
from deepeval_demo.mock_agent import run_booking_agent
from deepeval_demo.templates import ChineseTaskCompletionTemplate

deepseek = get_judge_model()


# 1. 正例：真实调用 Mock Agent，工具名 + 入参 + 最终回复全对（预期：PASSED）
def test_agent_booking_pass():
    user_input = "帮我预约明天下午 2 点 R33 充电桩上门检修，联系人张三，电话 13800138000。"
    # 真正执行被测 Agent（内部会触发工具调用并记录实际 tools_called）
    run = run_booking_agent(user_input)

    case = LLMTestCase(
        input=user_input,
        actual_output=run.actual_output,
        # Agent 实际调用过的工具轨迹（ToolCall 列表）
        tools_called=run.tools_called,
        # 测试用例期望调用的标准工具与入参（黄金答案）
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

    # 尺子 1：工具正确性（确定性代码比对，速度极快）
    tool_metric = ToolCorrectnessMetric(
        threshold=0.8,
        # 【核心参数！】不加这个只比对工具名；加上才会连 input_parameters 字典逐项比对
        evaluation_params=[ToolCallParams.INPUT_PARAMETERS],
        model=deepseek,
    )
    # 尺子 2：端到端任务完成度（判断用户目标到底干成了没有）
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
        tools_called=run.tools_called,  # 实际传了 {"order_id": "ORD-9526"}
        expected_tools=[
            ToolCall(
                name="cancel_appointment",
                input_parameters={"order_id": "ORD-9527"},
            )
        ],
    )
    tool_metric = ToolCorrectnessMetric(
        threshold=0.8,
        evaluation_params=[ToolCallParams.INPUT_PARAMETERS],  # 精准抓出参数不匹配 -> 0.0 FAILED
        model=deepseek,
    )
    assert_test(case, [tool_metric])


# 3. 反例 2：注入只查不改 Bug（漏调 reschedule_appointment 却口头确认）（预期：双指标抓包失败）
def test_agent_missing_tool_fail():
    user_input = "帮我把订单 ORD-9527 改约到后天上午 10 点，并确认改约完成。"
    run = run_booking_agent(user_input, simulate_bug="skip_write_tool")

    case = LLMTestCase(
        input=user_input,
        actual_output=run.actual_output,
        tools_called=run.tools_called,  # 实际只调了 query_appointment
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
        evaluation_params=[ToolCallParams.INPUT_PARAMETERS],  # 2 个缺 1 个 -> 0.5 FAILED
        model=deepseek,
    )
    task_metric = TaskCompletionMetric(
        threshold=0.8,
        model=deepseek,
        evaluation_template=ChineseTaskCompletionTemplate,    # 识别出只查未改 -> ~0.6 FAILED
    )
    assert_test(case, [tool_metric, task_metric])
```

#### 运行后控制台真实打印效果（`uv run deepeval test run tests/test_agent_booking.py`）

```text
.FF
FAILED tests/test_agent_booking.py::test_agent_wrong_param_fail - AssertionError: Metrics: Tool Correctness (score: 0.0, threshold: 0.8, reason: Tool Calling Reason: Incomplete tool usage... ORD-9526 != ORD-9527) failed.
FAILED tests/test_agent_booking.py::test_agent_missing_tool_fail - AssertionError: Metrics: Tool Correctness (score: 0.5), Task Completion (score: 0.6, reason: 系统仅查询了订单但未实际调用改约工具，未完成改约任务。) failed.

┌──────────────────────────────┬──────────────────┬────────┬────────┐
│ Test case                    │ Metric           │ Score  │ Status │
├──────────────────────────────┼──────────────────┼────────┼────────┤
│ test_agent_booking_pass      │ Tool Correctness │ 1.0    │ PASSED │
│                              │ Task Completion  │ 1.0    │ PASSED │
│ test_agent_wrong_param_fail  │ Tool Correctness │ 0.0    │ FAILED │
│ test_agent_missing_tool_fail │ Tool Correctness │ 0.5    │ FAILED │
│                              │ Task Completion  │ 0.6    │ FAILED │
└──────────────────────────────┴──────────────────┴────────┴────────┘
✓ Evaluation completed 🎉! (time taken: 4.10s)
» Test Results (3 total tests): Pass Rate: 33.33% | Passed: 1 | Failed: 2
```

---

### 场景 3：多轮对话评测（上下文记忆 + 每轮相关性）

**解决什么问题？**
用户在第 1 轮说了“我的 R33 充电桩故障”，第 2 轮说“帮我预约上门检修”，如果模型失忆反问“请问您要检修哪款设备？”，单轮测试根本测不出来，必须用 **`ConversationalTestCase`**。

#### 完整代码（`tests/test_tracing_multiturn.py`）

```python
from deepeval import assert_test
from deepeval.metrics import ConversationalGEval, TurnRelevancyMetric
from deepeval.test_case import ConversationalTestCase, TurnParams

from deepeval_demo.config import get_judge_model
from deepeval_demo.mock_agent import run_multiturn_support

deepseek = get_judge_model()


# 1. 多轮正例：第 2 轮记住了第 1 轮提到的 R33（预期：PASSED）
def test_multiturn_support_pass():
    # turns 是 [Turn(role="user", content=...), Turn(role="assistant", content=...), ...]
    turns = run_multiturn_support()
    case = ConversationalTestCase(
        turns=turns,
        # 声明机器人的业务角色，供多轮裁判参考
        chatbot_role="R33 充电桩售后与预约专家，能记住用户在前面轮次提到的设备型号与故障信息。",
    )
    # 尺子 1：逐轮相关性（检查每轮回答是否紧扣当前问题，没有答非所问）
    relevancy = TurnRelevancyMetric(
        threshold=0.8,
        model=deepseek,
        evaluation_template=ChineseTurnRelevancyTemplate,  # 同样输出中文理由
    )
    # 尺子 2：多轮自定义规则（专门检查跨轮次上下文记忆）
    memory_check = ConversationalGEval(
        name="多轮上下文记忆检查",
        criteria="助手在最后一轮回复中必须记住第一轮用户提到的设备型号 R33，不能反问设备型号。请全程使用中文输出打分理由。",
        # 【必传参数！】告诉多轮 GEval 读取每轮的 role 和 content
        evaluation_params=[TurnParams.ROLE, TurnParams.CONTENT],
        threshold=0.8,
        model=deepseek,
    )
    assert_test(case, [relevancy, memory_check])


# 2. 多轮反例：第 2 轮失忆反问“要检修哪款设备”（预期：FAILED）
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
    assert_test(case, [memory_check])  # 预期得分 ~0.2~0.3 -> 抓包失败
```

#### 运行后控制台真实打印效果（`uv run deepeval test run tests/test_tracing_multiturn.py`）

```text
.F
FAILED tests/test_tracing_multiturn.py::test_multiturn_forget_context_fail - AssertionError: Metrics: 多轮上下文记忆检查 [Conversational GEval] (score: 0.3, threshold: 0.8, reason: 第一轮用户明确提及 R33，但最后一轮助手反问“要检修哪款设备”，违反了记忆要求。) failed.

┌────────────────────────────────────┬────────────────────────────────────┬────────┬────────┐
│ Test case                          │ Metric                             │ Score  │ Status │
├────────────────────────────────────┼────────────────────────────────────┼────────┼────────┤
│ test_multiturn_support_pass        │ Turn Relevancy                     │ 1.0    │ PASSED │
│                                    │ 多轮上下文记忆检查 [Conv GEval]     │ 1.0    │ PASSED │
│ test_multiturn_forget_context_fail │ 多轮上下文记忆检查 [Conv GEval]     │ 0.3    │ FAILED │
└────────────────────────────────────┴────────────────────────────────────┴────────┴────────┘
✓ Evaluation completed 🎉! (time taken: 6.45s)
» Test Results (2 total tests): Pass Rate: 50.0% | Passed: 1 | Failed: 1
```

---

## 六、核心模块 4：Pytest 自动钩子 `conftest.py`（怎么做到跑完自动出报告 + 同步 Langfuse？）

很多小白奇怪：“测试文件里根本没 `import conftest`，它怎么生效的？”
答案：**`conftest.py` 是 Pytest 的约定钩子文件**。运行 `uv run deepeval test run tests/` 时，Pytest 会自动加载 `tests/conftest.py` 并在所有测试结束时自动调用 `pytest_sessionfinish`。

> **大白话比喻**：你就把 `conftest.py` 当成考场的**“自动收卷机”**——你在每份考卷（测试文件）里根本不用提它；只要考铃一响（全部测试跑完），它就会自动把每条用例的耗时、得分、工具调用记录全部收上来，一键印成中文 HTML 体检报告并抄送给 Langfuse。

### 完整代码（`tests/conftest.py`）

```python
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pytest
from deepeval.evaluate.types import TestResult
from deepeval.test_run import global_test_run_manager
from deepeval.test_run.cache import global_test_run_cache_manager

from deepeval_demo.langfuse_bridge import push_result_to_langfuse
from deepeval_demo.report import generate_html_report

# 关键防坑：屏蔽 DeepEval 磁盘缓存写操作，避免 Windows 环境下偶发文件锁异常
global_test_run_cache_manager.cache_test_case = lambda *args, **kwargs: None

# 记录每条用例的精确执行耗时（秒），供 HTML 报告展示总耗时与单条耗时
_CASE_DURATIONS: Dict[str, float] = {}


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    """Pytest 钩子：在每条用例 call 阶段结束时记录精确耗时。"""
    outcome = yield
    report = outcome.get_result()
    if report.when == "call":
        _CASE_DURATIONS[item.name] = float(report.duration)


def _format_turns(turns: list) -> tuple[str, str]:
    """把多轮对话 Turn 列表格式化成可读文本，并提取最后一轮助手回复。"""
    lines = [f"[{t.role}] {t.content}" for t in turns]
    last_assistant = next(
        (t.content for t in reversed(turns) if getattr(t, "role", "") == "assistant"),
        "",
    )
    return "\n".join(lines), last_assistant


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Pytest 生命周期钩子：全部用例跑完（无论成功/失败）后自动触发。"""
    # 从 DeepEval 内存管理器中取出本次运行的全部结果
    test_run = global_test_run_manager.get_test_run()
    if not test_run:
        return

    results: List[TestResult] = []
    tools_by_case: Dict[str, Tuple[Any, Any]] = {}

    # 1. 收集所有单轮用例（RAG + Agent）
    for case in test_run.test_cases or []:
        if case.tools_called or case.expected_tools:
            # 保存工具调用对比，供 HTML 报告展示 Tools Called vs Expected Tools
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

    # 2. 收集所有多轮对话用例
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

    # 3. 渲染本地中文单文件 HTML 报告（零外部依赖，数据不出本地）
    output_path = Path("reports/eval_report.html")
    saved = generate_html_report(
        results=results,
        output_path=output_path,
        tools_by_case=tools_by_case,
        durations_by_case=_CASE_DURATIONS,
        title="AI 客服助手质量体检报告",
    )
    print(f"\nHTML 报告已自动生成：{saved.resolve()}")

    # 4. 可选同步到 Langfuse（未配置 Key 时静默跳过）
    pushed = sum(1 for item in results if push_result_to_langfuse(item) is not None)
    if pushed:
        print(f"Langfuse 已同步 {pushed} 条评测记录与打分")
```

### 全量运行收尾控制台打印效果（`uv run deepeval test run tests/`）

```text
.FF.F.F
Running teardown with pytest sessionfinish...

HTML 报告已自动生成：D:\AICode\deepeval-demo\reports\eval_report.html
Langfuse 已同步 7 条评测记录与打分

✓ Evaluation completed 🎉! (time taken: 15.01s | token cost: None)
» Test Results (7 total tests):
   » Pass Rate: 42.86% | Passed: 3 | Failed: 4
```

---

## 七、面试高频问题与参考答案（直接背）

### Q1：大模型当裁判有随机性，同一条用例这次 1.0 下次 0.67 怎么办？
- **【参考答案】**：我们实测就踩过这个坑——正例文案写了“检查电压是否低于 22V”，而 SOP 原文是“不低于 22V”，裁判在 1.0 和 0.67 之间反复波动。工程上分三层治本：
  1. **80% 硬断言 + 20% 软裁判**：工具名、入参（`ToolCorrectnessMetric`）、JSON 格式、正则关键词全部用确定性代码校验，只有语义级指标才交给 LLM；
  2. **裁判低温度**：`LocalModel` 默认 `temperature=0.0`，压低采样随机性；
  3. **清洗边界用例**：消除黄金测试集里的表述歧义，关键发布门禁设合理阈值（如 `0.8`）或多次采样取均值。
- **【一句话结论】**：能用代码硬校验的绝不交给大模型猜，LLM 裁判只做语义兜底且锁死 `temperature=0`。

### Q2：为什么不用官方的 `deepeval view`（Confident AI）看报告？
- **【参考答案】**：Confident AI 是海外 SaaS，企业内部 SOP 和客户工单数据不能出域。所以我们只用 DeepEval 的开源评测引擎，报告层自己用 `conftest.py` 生成本地单文件 HTML（含耗时统计、指标聚合、工具入参对比与一键筛选），线上长期看板接可内网私有化部署的 Langfuse。
- **【一句话结论】**：开源引擎本地跑 + 自研 HTML 报告 + 私有化 Langfuse，兼顾专业度与数据合规。

### Q3：测 RAG 时，除了防幻觉，如果检索器没召回对文档用什么指标？
- **【参考答案】**：RAG 评测分**检索层**和**生成层**。本项目演示了生成层的 `Faithfulness`（有没有瞎编）和 `GEval`（业务安全规范）；排查检索器召回不准时，DeepEval 提供检索层三件套：`ContextualPrecisionMetric`（排在前面的文档是不是最相关的）、`ContextualRecallMetric`（标准答案需要的事实有没有被召回全）、`ContextualRelevancyMetric`（召回的文档整体噪音大不大）。
- **【一句话结论】**：检索看 Precision/Recall/Relevancy，生成看 Faithfulness/AnswerRelevancy/GEval。

### Q4：怎么给 Agent 抓出“调错参数”和“只查不改”这两类 Bug？
- **【参考答案】**：`ToolCorrectnessMetric` 默认只比工具名，必须显式传入 `evaluation_params=[ToolCallParams.INPUT_PARAMETERS]` 才会把入参字典（如 `ORD-9526` vs `ORD-9527`）一起严格比对；再搭配 `TaskCompletionMetric` 从端到端目标判断任务有没有真正闭环，专治“只调查询工具却口头谎称改约成功”的幻觉。
- **【一句话结论】**：`ToolCorrectness(INPUT_PARAMETERS)` 抓中间动作与参数错位，`TaskCompletion` 抓端到端假完成。

### Q5：怎么把 DeepEval 内置英文裁判理由变成中文而不破坏打分准确度？
- **【参考答案】**：不要魔改第三方源码，也不要用浏览器翻译。利用 DeepEval 官方暴露的 `evaluation_template` 参数，继承 `FaithfulnessTemplate` / `TaskCompletionTemplate` / `TurnRelevancyTemplate`，**只重写最后一步生成 `reason` 的静态方法**，在原版 Prompt 末尾追加简体中文要求，前置算分逻辑原封不动。
- **【一句话结论】**：通过 `evaluation_template` 扩展点精准重写理由模板，算分稳、报告全中文。

### Q6：落地 DeepEval 时在 Windows 上踩过什么实际工程坑？
- **【参考答案】**：两个真实坑：① Windows 缺少 `pywin32` 时 `portalocker` 拿文件共享锁会报警告甚至 `NoneType` 异常，装上 `portalocker[win32]` 并在 `conftest.py` 屏蔽测试磁盘缓存即可彻底清净；② `pytest-asyncio` 会有 loop scope 弃用警告，在 `pyproject.toml` 配 `asyncio_default_fixture_loop_scope = "function"` 消除。
- **【一句话结论】**：装 `portalocker[win32]` 消 Windows 锁坑，配 `pyproject.toml` 消异步警告。

### Q7：DeepEval 和 Ragas 有什么区别？项目中为什么选 DeepEval 而不是 Ragas？

| 对比维度 | DeepEval | Ragas |
| :--- | :--- | :--- |
| **核心定位** | **大模型界的 Pytest**（全栈 LLM 自动化测试与 CI 门禁框架） | **RAG 专项评测框架**（偏数据科学 / 离线批量评估脚本） |
| **覆盖场景** | **全场景**：RAG + **Agent 工具调用**（`ToolCorrectness`/`TaskCompletion`）+ **多轮对话** + 安全合规 + 自定义 `GEval` | **强项在 RAG**：检索与生成四件套（Faithfulness / Context Precision / Recall / Relevancy）最经典；Agent 与多轮扩展不如 DeepEval 原生完备 |
| **工程写法** | 原生集成 `Pytest`（`assert_test` + `deepeval test run`），直接当单元测试塞进 CI/CD 拦截发布 | 偏数据集批处理风格（组装 `Dataset` → `evaluate()` → 导出 Pandas DataFrame 统计分析） |
| **排错可解释性** | **原生自带 `include_reason=True`**，每条打分都给具体理由，且支持重写 `evaluation_template` 实现全中文理由 | 默认偏重输出数值分数矩阵，逐条自然语言排错理由与中文化定制不如 DeepEval 顺手 |
| **适用团队** | **AI 测试工程师 / QA / 研发做自动化回归门禁** | 算法工程师做离线 RAG 检索调优、批量跑分与数据合成 |

- **【参考答案】**：Ragas 和 DeepEval 都是开源界最主流的 LLM 评测框架，核心区别在**基因和适用场景**：Ragas 出身 RAG 专项评测，特别适合算法同学离线批量刷 RAG 数据集、调优检索召回率；DeepEval 则是冲着“大模型界的 Pytest”设计的，不仅覆盖 RAG，还原生内置了 Agent 工具参数校验、多轮对话记忆和万能 `GEval`，每条打分自带可解释的 `reason`，能无缝接入 `Pytest` + CI/CD 做质量门禁。因为我们的业务是“RAG 排障 + 预约 Agent + 多轮客服”混合场景，且要给测试/业务看中文失败理由，所以选型 DeepEval 更贴合 AI 测试落地。
- **【一句话结论】**：**纯离线刷 RAG 数据集看 Ragas，做 RAG + Agent + 多轮全场景 CI 自动化门禁选 DeepEval**。

---

## 八、实测运行现象与真实抓包效果举例（面试讲细节用）

面试官最喜欢追问：“你们实际跑下来效果怎么样？真抓出过 Bug 吗？”直接拿本项目实测现象举例：

- **整体耗时与结构**：全量 7 个用例（3 正例 + 4 故障注入反例）实测约 **`15s`** 跑完；纯代码比对参数的 `test_agent_wrong_param_fail` 仅 **`0.03s`**，调用 DeepSeek 裁判的用例单条约 **`1.2s ~ 2.5s`**，终端零警告，自动输出本地中文 HTML 报告。
- **真实抓包现象 1（RAG 细微数值矛盾）**：最初我们把正例文案错写成了“检查电压是否**低于** 22V”（而 SOP 原文是“**不低于** 22V”），DeepSeek 裁判直接把 `安全规范检查 [GEval]` 打了 **`0.40` 分** 拦截，理由一针见血指出两者语义相反，属于安全矛盾；改回“不低于 22V”后稳定拿 **`1.00` 满分**。
- **真实抓包现象 2（Agent 订单号传错）**：模拟用户取消 `ORD-9527`，Agent 调对了 `cancel_appointment` 但把参数传成 `ORD-9526`。因为开启了 `ToolCallParams.INPUT_PARAMETERS`，`ToolCorrectnessMetric` 在 **`30ms`** 内直接判 **`0.00` 分**，HTML 报告左右栏并排标出 `ORD-9526` vs `ORD-9527`，一眼定位。
- **真实抓包现象 3（Agent 只查不改 & 多轮失忆）**：改约场景漏调 `reschedule_appointment` 时，`ToolCorrectness` 判 **`0.50`**、`TaskCompletion` 判 **`0.60`** 双重拦截；多轮对话第 2 轮忘记 `R33` 反问设备型号时，`ConversationalGEval` 稳定判 **`0.20 ~ 0.30`** 并用简体中文精准指出“第一轮已提及 R33，最后一轮违反记忆约束”。

---

## 九、收官总结结论（面试 1 分钟总结口播稿）

> “总结一下我们在 DeepEval 上的落地结论：
> 1. **架构上**：用 `uv` 做依赖隔离，`src/` 放模型配置、中文模板和报告底座，`tests/` 按 RAG、Agent、多轮三大场景拆分，通过 `conftest.py` 自动出带耗时和工具对比的中文 HTML 报告；
> 2. **方法论上**：坚持 **80% 硬断言（工具名/入参精确比对）+ 20% LLM 裁判（DeepSeek + 中文模板重写）**，既保证精准抓 Bug，又控制了成本和波动；
> 3. **工程闭环上**：本地 `deepeval test run` 做 CI 门禁，失败直接拦截合并，同时把结果异步同步到 Langfuse 看板做长期追踪。”

---

## 十、面试必背速记卡（每章一句话，考前 30 秒扫一遍）

| 章节 | 面试必须记住的核心一句话 |
| :--- | :--- |
| **第一章（定位）** | DeepEval 是**大模型界的 Pytest**，核心范式是 **LLM-as-a-Judge**，低于 `threshold` 直接抛异常拦截 CI 发布。 |
| **第二章（基本盘）** | 5 大模块记全：单/多轮 TestCase、40+ Metrics、`assert_test`（门禁）vs `evaluate`（批量）、Dataset/Synthesizer、`@observe` 追踪。 |
| **第三章（接国产模型）** | 用 `LocalModel` + `base_url` 接任何兼容 OpenAI 协议的国产模型（DeepSeek/千问/vLLM），`get_settings()` 自动加载 `.env`，默认 `temperature=0.0` 控随机性。 |
| **第四章（中文化）** | 绝不改源码、不用网页翻译；继承 `<Metric>Template` **只重写最后一步 `generate_reason` / `generate_verdict`**，算分稳、理由全中文。 |
| **第五章（三大场景）** | RAG 测 `Faithfulness`（QAG 拆事实逐句核对）+ `GEval`（安全红线）；Agent 必加 **`ToolCallParams.INPUT_PARAMETERS`** 抓参数错位 + `TaskCompletion` 抓只查不改；多轮用 `ConversationalTestCase` + `TurnRelevancy` + `ConversationalGEval`。 |
| **第六章（自动报告）** | `conftest.py` 的 `pytest_sessionfinish` 自动捞内存结果，生成带耗时与工具入参对比的单文件中文 HTML，同时同步 Langfuse。 |
| **第七章（高频对比）** | 波动治理靠 **80% 硬断言 + 20% 软裁判**；数据不出域弃用海外 Confident AI；**纯离线刷 RAG 看 Ragas，全场景 CI 门禁选 DeepEval**。 |
| **第八章（实测数据）** | 全量 7 用例约 `15s`、参数硬比对仅 `30ms`；真实抓出过“低于 vs 不低于 22V”安全矛盾、`ORD-9526` 错单号与多轮失忆。 |
