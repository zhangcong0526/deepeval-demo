# DeepEval 备考精华版（逻辑完整 + 面试口播）

> **定位**：把 760 行完整讲义压缩到 **5 分钟能读懂、讲得透** 的篇幅——保留“是什么、为什么、怎么写、面试怎么答”的完整逻辑，去掉冗长源码。想查全量源码看 [deepeval_guide.md](deepeval_guide.md)。

---

## 一、一句话定位与 1 分钟项目开场

**DeepEval 是什么？** 它是 **大模型界的 Pytest**。传统软件测试靠 `assert a == b` 精确比对，但大模型吐的是自然语言（比如“低于 22V”和“不低于 22V”只差一个字，意思全反）。DeepEval 用 **LLM-as-a-Judge（大模型当裁判）** 的思路：把提问、回答、参考资料、工具轨迹打包成 `TestCase`，让裁判模型按指标打 `0~1` 分，低于 `threshold`（默认 `0.8`）直接让 Pytest 报错，拦截代码合入。

**1 分钟开场口播（可直接背）**：
> “我用 `uv` + `DeepEval` + `DeepSeek` 搭建了一套面向 **AI 售后客服助手** 的自动化评测闭环，覆盖 **RAG 排障问答、Agent 预约工具调用、多轮对话** 三个核心场景：RAG 用 `Faithfulness` 防瞎编、`GEval` 守住‘必须先断电’安全红线；Agent 用 `ToolCorrectness` 校验工具名和入参防误删订单，配合 `TaskCompletion` 抓只查不改的口头敷衍；多轮用 `ConversationalTestCase` 抓跨轮失忆。工程上我们接了国产 DeepSeek 当裁判，通过重写 `evaluation_template` 实现全中文打分理由，再用 `conftest.py` 自动生成本地中文 HTML 体检报告。”

---

## 二、核心接入与 2 个高频工程亮点

### 1. 国产模型接入（为什么用 `LocalModel`？）
DeepEval 默认调 OpenAI GPT，国内落地成本高且不合规。我们用 `LocalModel` 接入兼容 OpenAI 协议的 DeepSeek（换通义千问、豆包、内网 vLLM 只改 `.env`，零代码改动）：
```python
get_settings()  # 触发自动读取 .env，避免密钥写死在代码里
LocalModel(model="deepseek-chat", base_url="https://api.deepseek.com/v1", api_key=...)
```
`LocalModel` 默认 `temperature=0.0`，尽量压低裁判打分的随机波动。

### 2. 中文理由改造（面试王炸细节！）
DeepEval 内置指标（如 `Faithfulness`、`TaskCompletion`、`TurnRelevancy`）默认吐英文理由，业务看不懂。
- **错误做法**：改第三方源码（升级就丢）或用浏览器翻译（容易把表头和字段翻乱）。
- **我们的做法**：继承 `<Metric>Template`，**只重写最后一步 `generate_reason` / `generate_verdict`**，在官方原版 Prompt 末尾追加 `Write the 'reason' field in Simplified Chinese`，通过 `evaluation_template=` 注入。
- **为什么好？** 前面算分的步骤（拆事实、核对矛盾）一字不动，**打分精度不跑偏，理由 100% 简体中文**。

---

## 三、三大评测场景的核心原理（讲清“怎么抓 Bug”）

### 1. RAG 排障问答：`FaithfulnessMetric` + `GEval`
- **`FaithfulnessMetric`（防瞎编）怎么算分？** 不是拍脑袋打分，而是 **QAG 三步法**：① 把 `retrieval_context` 拆成客观事实（truths）→ ② 把 `actual_output` 拆成陈述句（claims）→ ③ 逐句比对有没有矛盾（verdicts），最终 **得分 = 无矛盾句数 / 总句数**。
- **`GEval`（业务红线）什么时候用？** 通用指标管不了行业规矩（例如“必须包含先断电提示”），用 `GEval` 写自然语言 `criteria`，通过 `evaluation_params` 限定只看回答和参考资料，末尾加一句“请全程使用中文输出打分理由”即可零成本中文化。
- **检索层补充**：如果排查“知识库没捞对文档”，DeepEval 还有检索三件套——`ContextualPrecision`（排前面的是否相关）、`ContextualRecall`（答案所需事实是否捞全）、`ContextualRelevancy`（召回噪音大不大）。

### 2. Agent 预约工具：`ToolCorrectnessMetric` + `TaskCompletionMetric`
- **致命坑点**：`ToolCorrectnessMetric` 默认**只比工具名**！如果用户取消 `ORD-9527`，Agent 调对了 `cancel_appointment` 却传错成 `ORD-9526`，默认配置会漏放！
- **解法**：必须显式加 **`evaluation_params=[ToolCallParams.INPUT_PARAMETERS]`**，让它用确定性代码把入参字典逐项比对（速度极快，实测仅 `30ms`）。
- **为什么还要配 `TaskCompletionMetric`？** `ToolCorrectness` 盯中间动作，`TaskCompletion` 盯最终目标——专抓“只调了查询接口、漏调改约写入接口，却嘴上骗用户已改约成功”的假完成 Bug。

### 3. 多轮对话：`ConversationalTestCase` + `TurnRelevancyMetric` + `ConversationalGEval`
- 单轮用 `LLMTestCase`，多轮必须用 `ConversationalTestCase(turns=[Turn(role, content)...], chatbot_role=...)`。
- `TurnRelevancyMetric` 查每轮是否答非所问；`ConversationalGEval`（**必传 `evaluation_params=[TurnParams.ROLE, TurnParams.CONTENT]`**）专门抓“第 1 轮提了 R33，第 2 轮失忆反问设备型号”的跨轮记忆 Bug。

---

## 四、面试必考 5 问（原理 + 选型 + AI 测试延伸）

1. **裁判模型波动（今天 1.0 明天 0.67）怎么治？**
   > **核心思路：80% 硬断言 + 20% 软裁判**。工具名、入参、JSON 格式、必填关键词全用代码硬校验；语义裁判锁死 `temperature=0.0`；清洗测试集里的歧义文案（我们实测就抓出过“低于 22V”vs“不低于 22V”的边界波动），关键门禁可跑多次取均值。
2. **DeepEval 和 Ragas 怎么选型？**
   > **Ragas** 出身 RAG 专项评测，强在离线批量刷 RAG 数据集（出 Pandas 表格做检索调优）；**DeepEval** 是“大模型界的 Pytest”，原生覆盖 **RAG + Agent + 多轮**，自带 `include_reason` 可解释理由，天然契合 **Pytest + CI/CD 质量门禁**。另外，`assert_test()` 失败抛异常做 CI 门禁，`evaluate()` 不抛异常适合离线批量出表。
3. **评测集（Golden Dataset）从哪来？怎么防过拟合？**
   > 冷启动由业务 SOP 写核心正反例 + `Synthesizer` 合成变体；上线后从 Langfuse 捞真实差评/异常 Bad Case 持续回流沉淀；同时维护一份**不给研发看的盲测集**防止 Prompt 针对测试集过拟合。
4. **安全红队（Red Teaming）与 AI 性能测试测什么？**
   > 安全重点测**提示词注入（Prompt Injection）、越狱（Jailbreak）、PII 隐私泄露**（配 `PIILeakage`/`Toxicity` + 输入输出双层 Guardrail 护栏）；流式大模型性能不能只看总 RT，必盯 **TTFT（首字延迟）、TPOT（每 Token 耗时）、并发吞吐量（Tokens/s）与单次会话 Token 成本基线**。
5. **怎么证明大模型裁判本身是准的？**
   > 抽 50~100 条做人工盲标，与 DeepEval 自动打分算**人机一致率**，重点看**误报率（FP）和漏报率（FN）**——安全红线类宁可略微误报，绝不允许漏放高危幻觉。

---

## 五、实测真实数字卡（面试用来佐证真实做过）
- **耗时**：全量 7 用例（3 正例 + 4 故障注入反例）约 **`15s`**；工具参数硬校验 **`30ms`**；DeepSeek 裁判单条 **`1.2s ~ 2.5s`**。
- **真实抓包**：RAG 误写“低于 22V”被 `GEval` 判 **`0.40`** 拦截（修后 **`1.00`**）；Agent 错单号 `ORD-9526` 被 `ToolCorrectness` 秒判 **`0.00`**；改约漏调写入工具被双指标判 **`0.50` / `0.60`**；多轮失忆被 `ConversationalGEval` 判 **`0.20 ~ 0.30`**。
- **自动报告**：通过 `conftest.py` 的 `pytest_sessionfinish` + `pytest_runtest_makereport` 自动生成本地中文 HTML 体检报告（含耗时、指标汇总、工具入参对比与一键筛选），不依赖海外 Confident AI 云端。
