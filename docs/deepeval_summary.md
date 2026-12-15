# DeepEval 面试极简速背版（考前 5 分钟）

> 完整代码与配置详见 [deepeval_guide.md](deepeval_guide.md)。

## 一、1 分钟项目开场口播
> “我落地过一套面向 **AI 售后客服助手** 的自动化评测闭环（`uv` + `DeepEval` + `DeepSeek`），覆盖 **RAG 排障、Agent 预约工具调用、多轮对话** 三大场景：RAG 用 `Faithfulness` 防瞎编 + `GEval` 查断电等安全红线；Agent 用 `ToolCorrectness(INPUT_PARAMETERS)` 抓错单号 `ORD-9526` + `TaskCompletion` 抓只查不改；多轮用 `ConversationalTestCase` + `ConversationalGEval` 抓上下文失忆；通过重写 `evaluation_template` 实现全中文理由，用 `conftest.py` 自动生成本地中文 HTML 体检报告。”

## 二、DeepEval 必背 5 句话
1. **定位**：大模型界的 Pytest（**LLM-as-a-Judge**），低于 `threshold`（`0.8`）直接抛异常拦截 CI；`assert_test` 做 CI 门禁，`evaluate` 做离线批量跑数。
2. **接国产模型**：用 `LocalModel(model, base_url, api_key)` 接任何兼容 OpenAI 协议的模型（DeepSeek / 千问 / 内网 vLLM），默认 `temperature=0.0` 控随机性。
3. **中文化亮点**：不改源码、不用网页翻译；继承 `<Metric>Template` **只重写最后一步 `generate_reason` / `generate_verdict`**，算分稳、理由全中文。
4. **波动治理**：**80% 硬断言 + 20% 软裁判**——工具名、入参（`ToolCallParams.INPUT_PARAMETERS`）、JSON 格式、关键词全部代码硬校验，只有语义级指标交给 LLM。
5. **DeepEval vs Ragas**：**Ragas** 偏算法离线刷 RAG 数据集；**DeepEval** 偏测试写 Pytest 做 **RAG + Agent + 多轮** 全场景 CI 门禁，且自带可解释 `reason`。

## 三、AI 测试延伸 4 问（30 秒标准答案）
- **评测集怎么建？** 冷启动靠业务 SOP 写核心正反例 + `Synthesizer` 合成变体；上线后从 Langfuse 捞真实 Bad Case 回流；另留一份**盲测集**防过拟合。
- **安全红队怎么测？** 测提示词注入（Prompt Injection）、越狱（Jailbreak）、PII 隐私泄露（`PIILeakage` / `Toxicity`），工程上配输入/输出双层 Guardrail 护栏。
- **大模型性能看什么？** 盯 **TTFT（首字延迟）**、**TPOT（每 Token 耗时）**、**Tokens/s 吞吐量** 和 **单次会话 Token 成本基线**。
- **怎么证明裁判准？** 抽 50~100 条用人工盲标算**人机一致率**，安全红线类宁可略微误报（FP），绝不允许漏报（FN）。

## 四、实测抓包数字卡
- 全量 7 用例约 **`15s`**；工具参数硬校验仅 **`30ms`**；DeepSeek 裁判单条约 **`1.2s ~ 2.5s`**。
- **RAG 边界矛盾**：文案“低于 22V” vs SOP“不低于 22V”，`GEval` 打 **`0.40`** 拦住，修正后 **`1.00`**。
- **Agent 抓包**：错单号 `ORD-9526` → `ToolCorrectness` **`0.00`**；漏调改约工具 → `ToolCorrectness` **`0.50`** + `TaskCompletion` **`0.60`**。
- **多轮失忆**：第 2 轮反问设备型号 → `ConversationalGEval` **`0.20 ~ 0.30`**。
