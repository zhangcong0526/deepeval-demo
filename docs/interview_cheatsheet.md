# AI 应用测试面试 10 分钟速背精华版（压缩口播稿）

> **用法**：面试前 10 分钟只看这一页就够了！需要查完整源码与配置细节时，再翻 [deepeval_guide.md](deepeval_guide.md) 和 [langfuse_guide.md](langfuse_guide.md)。

---

## 一、1 分钟项目开场口播（背熟这段，直接定调）

> “我落地过一套面向 **AI 售后客服助手** 的自动化评测与可观测闭环（`uv` + `DeepEval` + `DeepSeek` + `Langfuse`），覆盖了 **RAG 排障问答、Agent 工具调用预约、多轮对话** 三大场景：
> 1. **防幻觉与安全红线**：RAG 场景用 `Faithfulness`（逐句核对防瞎编）+ `GEval`（查必须先断电等业务红线）；
> 2. **Agent 抓工具 Bug**：用 `ToolCorrectness` 开启 `INPUT_PARAMETERS` 严查入参错位（如误删错订单号 `ORD-9526`），配 `TaskCompletion` 抓只查不改、口头敷衍的假完成；
> 3. **多轮防失忆**：用 `ConversationalTestCase` + `TurnRelevancy` + `ConversationalGEval` 抓跨轮忘型号；
> 4. **工程闭环**：通过重写 `evaluation_template` 实现全中文裁判理由，`conftest.py` 自动输出本地中文 HTML 体检报告，并把嵌套子 Span 瀑布图与打分同步回 Langfuse（生产可内网私有化部署）。”

---

## 二、DeepEval 必背 5 句话

1. **核心定位**：大模型界的 Pytest（**LLM-as-a-Judge**），低于 `threshold`（如 `0.8`）直接抛异常拦截 CI 发布；`assert_test` 做 CI 门禁，`evaluate` 做离线批量跑数。
2. **接国产模型**：用 `LocalModel(model, base_url, api_key)` 接任何兼容 OpenAI 协议的模型（DeepSeek / 千问 / 内网 vLLM），默认 `temperature=0.0` 控随机性。
3. **中文化亮点**：不改源码、不用网页翻译；继承 `<Metric>Template` **只重写最后一步 `generate_reason` / `generate_verdict`**，前置算分逻辑不动，算分稳、理由全中文。
4. **波动治理（高频！）**：**80% 硬断言 + 20% 软裁判**——工具名、入参（`ToolCallParams.INPUT_PARAMETERS`）、JSON 格式、关键词全部代码确定性校验，只有语义级指标交给 LLM，并清洗边界歧义用例。
5. **DeepEval vs Ragas**：**Ragas** 偏算法离线批量刷 RAG 数据集（检索四件套 + Pandas 分析）；**DeepEval** 偏测试写 Pytest 做 **RAG + Agent + 多轮** 全场景 CI 门禁，且自带可解释 `reason`。

---

## 三、Langfuse 必背 4 句话

1. **和 DeepEval 的关系**：不重叠、强互补——**DeepEval 是阅卷老师（离线打分与门禁），Langfuse 是行车记录仪 + 成绩单（耗时瀑布图、Token 成本、历史趋势）**，MIT 开源支持内网 Docker/K8s 私有化部署（改一行 `LANGFUSE_BASE_URL` 即可）。
2. **核心数据模型**：1 次请求 = 1 条 `Trace`（`trace_id`），内部嵌套多个 `Span`（步骤）和 `Generation`（LLM 计费节点），评估结果作为 `Score` 挂回同一条 `trace_id`。
3. **4 个核心 API（v5）**：父子函数加 `@observe(as_type="agent"/"tool")` 自动画嵌套瀑布图 → `get_current_trace_id()` 登记流水号 → `create_score()` 挂回分数 → 短脚本末尾**必调 `flush()`** 防后台异步队列丢数。
4. **AI 测试必懂 4 块菜单**：`Tracing / Scores`（排错看分）、`Datasets / Experiments`（黄金测试集 + Prompt v1/v2 A/B 回归对比）、`Human annotation`（人工标注校准裁判）、`Evaluators`（线上实时抽检）。

---

## 四、AI 应用测试延伸 4 问（30 秒标准答案）

### 1. 评测集（Golden Dataset）怎么建？怎么防过拟合？
> **答**：三层来源——冷启动靠业务/SOP 人工写核心正反例 + `Synthesizer` 自动合成变体；上线后从 Langfuse 捞真实差评和异常 Bad Case 持续回流沉淀；同时保留一份**不给研发看的盲测集**，防止 Prompt 针对测试集过拟合。

### 2. 安全与红队测试（Red Teaming）怎么测？
> **答**：重点测三类攻击——**提示词注入（Prompt Injection）**、**越狱（Jailbreak）**、**PII 隐私泄露**（如套取系统 Prompt 或输出客户手机号）。指标上用 `PIILeakage` / `Toxicity`，工程上配输入/输出双层 Guardrail 安全护栏 + 敏感词硬拦截。

### 3. 大模型性能与成本测试看什么指标？
> **答**：流式大模型不能只看总 RT，必盯 4 个专项指标：**TTFT（首字延迟，决定体感快慢）**、**TPOT（每 Token 生成耗时）**、**并发吞吐量（Tokens/s）**，以及**单次对话 Token 成本基线**（防止改完 Prompt 费用暴涨）。

### 4. 怎么证明大模型裁判本身是准的？
> **答**：用 Langfuse **Human annotation** 抽样 50~100 条让测试/业务人工盲标，与 DeepEval 自动打分算**人机一致率**，重点盯**漏报率（FN，高危幻觉没拦住）**和**误报率（FP，好回答被冤枉）**——安全红线类宁可略微误报，绝不漏报。

---

## 五、实测真实数字卡（面试随口抛，立刻显真实）

- **全量耗时**：7 个用例（3 正例 + 4 故障注入反例）共约 **`15s`**；其中纯代码入参比对仅 **`30ms`**，DeepSeek 裁判单条约 **`1.2s ~ 2.5s`**。
- **真实抓包 1（RAG 边界矛盾）**：文案误写“低于 22V” vs SOP 原文“不低于 22V”，`GEval` 直接判 **`0.40` 分**拦住并指出安全矛盾，修正后稳定 **`1.00`**。
- **真实抓包 2（Agent 参数错位 & 只查不改）**：取消订单错传 `ORD-9526` → `ToolCorrectness` 30ms 秒判 **`0.00`**；改约漏调写入工具却口头确认 → `ToolCorrectness` **`0.50`** + `TaskCompletion` **`0.60`** 双重拦截。
- **真实抓包 3（多轮失忆）**：第 2 轮忘记第 1 轮设备 `R33` 反问型号 → `ConversationalGEval` 稳定判 **`0.20 ~ 0.30`**。
