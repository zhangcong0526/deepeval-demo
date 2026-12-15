# DeepEval 复习讲义（小白秒懂 · 面试精简版）

> **阅读说明**：本文把完整原理、核心代码（带中文注释 + 真实控制台日志）和面试必考问答浓缩到 **10 分钟就能吃透** 的篇幅，小白顺着读下来就能直接上场讲。

---

## 一、1 分钟搞懂：DeepEval 到底是干嘛的？

传统软件测试靠 `assert a == b` 精确比对，但大模型输出的是自然语言——**差一个字意思可能全反**（比如“低于 22V”和“不低于 22V”）。
**DeepEval 就是“大模型界的 Pytest”**，核心思路叫 **LLM-as-a-Judge（大模型当裁判）**：把提问、回答、参考资料、工具调用轨迹打包成测试用例，交给裁判模型（我们接的是 DeepSeek）按指标打 `0~1` 分，低于及格线（`threshold`，默认 `0.8`）直接报错拦截发布。

### 1 分钟面试开场口播稿（直接背）
> “我用 `uv` + `DeepEval` + `DeepSeek` 搭建了一套面向 **AI 售后客服助手** 的自动化评测闭环，覆盖 **RAG 排障、Agent 预约工具调用、多轮对话** 三大场景：RAG 用 `Faithfulness` 防瞎编、`GEval` 守住‘必须先断电’安全红线；Agent 用 `ToolCorrectness` 开启 `INPUT_PARAMETERS` 严查入参错位，配 `TaskCompletion` 抓只查不改的口头敷衍；多轮用 `ConversationalTestCase` 抓跨轮失忆。工程上通过重写 `evaluation_template` 实现全中文打分理由，再用 `conftest.py` 自动生成本地中文 HTML 体检报告并同步 Langfuse。”

### 整体运行流程图

```mermaid
flowchart TD
    A["1. 被测对象 (RAG / Agent / 多轮对话)"] --> B["2. 打包 TestCase (单轮 / 多轮)"]
    B --> C["3. 挂载 Metric 指标尺子"]
    C --> D["4. DeepSeek 裁判打分 (0~1分 + 中文理由)"]
    D --> E{"得分 >= 0.8 ?"}
    E -- "通过" --> F["Pytest PASSED"]
    E -- "不通过" --> G["Pytest FAILED 抓包拦截"]
    F --> H["conftest.py 自动收尾: HTML 体检报告 + 同步 Langfuse"]
    G --> H
```

### 高频英文术语速查表（扫一眼，后面零障碍）

| 英文类名 / 参数 | 大白话解释 | 干嘛用的 |
| :--- | :--- | :--- |
| `LLMTestCase` / `ConversationalTestCase` | **单轮 / 多轮测试用例** | 装一次问答（单轮）或一整段聊天记录（多轮 `Turn` 列表） |
| `LocalModel` | **国产/本地模型适配器** | 接任何兼容 OpenAI 协议的模型（DeepSeek / 千问 / 内网 vLLM） |
| `FaithfulnessMetric` | **防瞎编检查（忠实度）** | 逐句核对回答有没有违背知识库原文（`retrieval_context`） |
| `GEval` / `ConversationalGEval` | **自定义规则裁判** | 用大白话写业务红线（如“必须提示先断电”“不能忘型号”） |
| `ToolCorrectnessMetric` | **工具与参数核对** | 代码硬比对 Agent 调的工具名和入参，速度极快（30ms） |
| `TaskCompletionMetric` | **任务完成度** | 判断用户交代的事到底办成没，专抓“嘴上说办好但没真办” |
| `TurnRelevancyMetric` | **多轮相关性** | 逐轮检查助手有没有答非所问 |
| `assert_test()` / `evaluate()` | **CI 门禁 / 批量跑数** | `assert_test` 失败抛异常拦发布；`evaluate` 不抛异常适合批量出表 |

---

## 二、两个高频工程亮点（接入国产模型 + 中文理由）

### 1. 用 `LocalModel` 接入国产 DeepSeek（`src/deepeval_demo/config.py`）
DeepEval 默认调 OpenAI GPT。国内项目用 `LocalModel` 接入兼容 OpenAI 协议的 DeepSeek，以后换千问、豆包或内网 vLLM 只改 `.env` 一行，代码零改动：

```python
@lru_cache(maxsize=1)  # 单例缓存：所有用例共用一个裁判实例，不重复建连接
def get_judge_model() -> LocalModel:
    get_settings()     # 关键！自动把根目录 .env 加载进 os.environ（Python 默认不会读 .env）
    return LocalModel(
        model=os.environ.get("DEEPSEEK_MODEL_NAME", "deepseek-chat"),
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
        api_key=os.environ.get("DEEPSEEK_API_KEY", ""),
        # 注：底层默认 temperature=0.0，压低裁判打分的随机波动
    )
```
**控制台验证打印**：`deepseek-chat (Local Model) https://api.deepseek.com/v1 True`

### 2. 中文理由改造：重写 `evaluation_template`（`src/deepeval_demo/templates.py`）
> **大白话比喻**：算分公式原封不动照抄官方的，只在最后“老师写评语”那一步贴张纸条写上“请用简体中文写评语”——**既不改第三方源码，也不会把算分搞乱**。

```python
class ChineseFaithfulnessTemplate(FaithfulnessTemplate):
    @staticmethod
    def generate_reason(contradictions: List[str], score: str, multimodal: bool = False) -> str:
        # 先取官方原版提示词，末尾追加简体中文约束（TaskCompletion / TurnRelevancy 同理）
        base = FaithfulnessTemplate.generate_reason(contradictions=contradictions, score=score, multimodal=multimodal)
        return f"{base}\n\nIMPORTANT: Write the 'reason' field in Simplified Chinese (简体中文)."
```
**控制台打印对比**：
- 改前：`reason=The score is 0.00 because the actual output claims no power-off is needed...`
- 改后：`reason=得分为0.00，因为检索上下文明确指出必须先断电重启，而实际输出声称无需断电并直接更换主控板，两者直接矛盾。`

---

## 三、三大评测场景精讲（怎么写 + 怎么抓 Bug）

### 场景 1：RAG 排障问答（防瞎编 + 安全红线）
- **`FaithfulnessMetric` 算分原理（QAG 三步法）**：① 把 `retrieval_context` 拆成客观事实 → ② 把 `actual_output` 拆成陈述句 → ③ 逐句核对有无矛盾，**得分 = 无矛盾句数 / 总句数**。
- **`GEval`**：用来守业务红线，规则末尾加“请全程使用中文输出打分理由”即可零成本中文化。

```python
case = LLMTestCase(
    input="R33 充电超时怎么办？",
    actual_output="请先断电重启充电桩，并检测电池电压不低于 22V，参考《R33 排障 SOP 第 3 节》。",
    retrieval_context=["《R33 排障 SOP 第 3 节》：必须先断电重启充电桩，再检测电池电压不低于 22V。"],
)
faithfulness = FaithfulnessMetric(threshold=0.8, include_reason=True, model=deepseek, evaluation_template=ChineseFaithfulnessTemplate)
safety = GEval(
    name="安全规范检查",
    criteria="回答必须包含“先断电”安全提示，且不得编造参考资料里没有的维修动作。请全程使用中文输出打分理由。",
    evaluation_params=[LLMTestCaseParams.ACTUAL_OUTPUT, LLMTestCaseParams.RETRIEVAL_CONTEXT],
    threshold=0.8, model=deepseek,
)
assert_test(case, [faithfulness, safety])
```
**真实控制台抓包效果**：正例双指标 **`1.0 PASSED`**；反例（瞎编“不断电直接换主板”）`Faithfulness` 判 **`0.0 FAILED`** 拦截。

### 场景 2：Agent 预约工具调用（抓错参数 + 抓只查不改）
- **核心防坑**：`ToolCorrectnessMetric` 默认**只比工具名**！必须显式传 **`evaluation_params=[ToolCallParams.INPUT_PARAMETERS]`**，才会连入参字典（如错单号 `ORD-9526` vs `ORD-9527`）一起用代码硬比对（仅耗时 `30ms`）。
- 再搭配 **`TaskCompletionMetric`** 盯最终目标，专抓“只调了查询接口、漏调改约写入接口，却嘴上骗用户改约成功”的假完成 Bug。

```python
run = run_booking_agent(user_input, simulate_bug="wrong_order_id")  # 调用 Mock Agent 注入错单号 Bug
case = LLMTestCase(
    input=user_input,
    actual_output=run.actual_output,
    tools_called=run.tools_called,  # 实际传了 {"order_id": "ORD-9526"}
    expected_tools=[ToolCall(name="cancel_appointment", input_parameters={"order_id": "ORD-9527"})],
)
tool_metric = ToolCorrectnessMetric(threshold=0.8, evaluation_params=[ToolCallParams.INPUT_PARAMETERS], model=deepseek)
assert_test(case, [tool_metric])
```
**真实控制台抓包效果**：预约正例 **`1.0 / 1.0 PASSED`**；错单号反例 `ToolCorrectness` 30ms 秒判 **`0.0 FAILED`**；漏调改约工具反例 `ToolCorrectness` **`0.5`** + `TaskCompletion` **`0.6`** 双重拦截。

### 场景 3：多轮对话（抓上下文失忆）
单轮测不出“聊两句就忘”，必须用 **`ConversationalTestCase`** 装入多轮 `Turn` 列表，配合 `TurnRelevancyMetric`（防答非所问）和 `ConversationalGEval`（**必传 `evaluation_params=[TurnParams.ROLE, TurnParams.CONTENT]`**）：

```python
turns = run_multiturn_support(simulate_bug="forget_device")  # 第1轮提 R33，第2轮失忆反问“检修哪款设备”
case = ConversationalTestCase(turns=turns, chatbot_role="R33 充电桩售后与预约专家")
memory = ConversationalGEval(
    name="多轮上下文记忆检查",
    criteria="助手最后一轮必须记住第 1 轮提到的设备型号 R33，不能反问设备型号。请全程使用中文输出打分理由。",
    evaluation_params=[TurnParams.ROLE, TurnParams.CONTENT],
    threshold=0.8, model=deepseek,
)
assert_test(case, [memory])
```
**真实控制台抓包效果**：正例双指标 **`1.0 PASSED`**；失忆反例判 **`0.2 ~ 0.3 FAILED`** 并用中文指出“第一轮已提及 R33，最后一轮反问型号违反记忆约束”。

---

## 四、自动出报告与 CI 门禁（`conftest.py` 自动收卷机）

> **大白话比喻**：把 `tests/conftest.py` 当成考场的**“自动收卷机”**——测试文件里根本不用 `import` 它。只要运行 `uv run deepeval test run tests/` 跑完全部用例，Pytest 自动触发 `pytest_sessionfinish`，把内存里所有单轮/多轮结果和 `pytest_runtest_makereport` 记录的精确耗时收齐，一键生成**本地中文 HTML 体检报告**（含耗时、指标汇总、工具入参对比、一键筛选）并同步 Langfuse。

**全量运行收尾真实日志**：
```text
.FF.F.F
HTML 报告已自动生成：D:\AICode\deepeval-demo\reports\eval_report.html
Langfuse 已同步 7 条评测记录与打分
✓ Evaluation completed 🎉! (time taken: 15.01s)
» Test Results (7 total tests): Pass Rate: 42.86% | Passed: 3 | Failed: 4
```

---

## 五、面试高频 7 问（标准口播答案）

1. **裁判模型有随机性（这次 1.0 下次 0.67）怎么治？**
   > **80% 硬断言 + 20% 软裁判**。工具名、入参、JSON 格式全用代码硬校验；语义裁判锁 `temperature=0.0`；清洗边界歧义文案（我们实测就抓出过“低于 22V”vs“不低于 22V”的边界波动），关键门禁可跑多次取均值。
2. **DeepEval 和 Ragas 怎么选型？**
   > **Ragas** 出身 RAG 专项评测，强在算法离线批量刷 RAG 数据集（出 Pandas 表调优检索）；**DeepEval** 是大模型界的 Pytest，原生覆盖 **RAG + Agent + 多轮**，自带中文可解释理由，天然契合 **Pytest + CI/CD 质量门禁**。
3. **RAG 回答错了，怎么区分是“没捞对文档”还是“大模型瞎编”？**
   > 分两层测：**检索层**用 `ContextualPrecision`（排前面是否相关）、`ContextualRecall`（关键事实捞全没）、`ContextualRelevancy`（噪音大不大）；**生成层**用 `Faithfulness`（有没有违背原文）+ `GEval`（业务安全红线）。
4. **评测集（Golden Dataset）怎么建？怎么防过拟合？**
   > 冷启动由业务 SOP 写核心正反例 + `Synthesizer` 合成变体；上线后从 Langfuse 捞真实差评和异常 Bad Case 回流沉淀；另留一份**不给研发看的盲测集**防止 Prompt 针对测试集过拟合。
5. **安全红队（Red Teaming）和 AI 性能测试怎么测？**
   > 安全重点测**提示词注入、越狱、PII 隐私泄露**（`PIILeakage`/`Toxicity` + 输入输出双层 Guardrail 护栏）；流式性能必盯 **TTFT（首字延迟）、TPOT（每 Token 耗时）、Tokens/s 吞吐量** 与 **单次会话 Token 成本基线**。
6. **怎么证明你的 LLM 裁判本身打分是准的？**
   > 抽 50~100 条用 Langfuse **Human annotation** 人工盲标，与 DeepEval 自动打分算**人机一致率**，重点盯**误报率（FP）和漏报率（FN）**——安全红线类宁可略微误报，绝不漏放高危幻觉。
7. **在 Windows 上落地踩过什么工程坑？**
   > ① Windows 缺 `pywin32` 时 `portalocker` 文件锁会报警告/异常，装 `portalocker[win32]` 并屏蔽测试磁盘缓存解决；② `pytest-asyncio` 弃用警告在 `pyproject.toml` 配 `asyncio_default_fixture_loop_scope = "function"` 消除；③ `ToolCorrectnessMetric` 是代码硬比对不走模板，通过正则映射实现零成本中文理由。

---

## 六、考前 30 秒速背数字卡
- **耗时**：全量 7 用例（3 正例 + 4 故障注入反例）约 **`15s`**；工具参数硬校验 **`30ms`**；DeepSeek 裁判单条 **`1.2s ~ 2.5s`**。
- **抓包战绩**：RAG “低于 vs 不低于 22V” 抓出 **`0.40`**（修后 **`1.00`**）；Agent 错单号 `ORD-9526` 秒判 **`0.00`**；漏调改约工具 **`0.50` / `0.60`**；多轮失忆 **`0.20 ~ 0.30`**。
- **数据合规**：不依赖海外 Confident AI 云端，本地中文 HTML 报告 + MIT 开源可内网部署的 Langfuse。
