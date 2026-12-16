# DeepEval 轻松上手与面试口播讲义（零门槛版）

> **怎么读这篇讲义**：别把它当技术手册，就当成**一位老测试坐在你旁边，手把手带你跑通这个项目、顺便教你面试怎么聊**。独立看完这一篇，你既能自己上手写 DeepEval 测试，也能从容应付 AI 应用测试面试。

---

## 一、一针见血：DeepEval 到底是用来干嘛的？

**一句话说透**：**DeepEval 是一个开源的 Python 大模型自动化测试框架——专门用来替代人工肉眼验收，自动检查你的 AI 应用（知识库问答、Agent 工具调用、多轮对话）有没有瞎编乱造、有没有调错接口参数、有没有聊两句就失忆，并在代码上线前自动打分拦截不合格版本。**

**为什么传统测试搞不定，必须用它？**
传统接口输入 `1 + 1`，断言 `== 2` 就完事了；但 AI 客服每次吐出来的句子都不一样，没法用 `==` 硬比，而且“低于 22V”和“不低于 22V”只差一个字、意思全反。DeepEval 把 **“用大模型当裁判打分”** 封装成了标准 Pytest 用例：
1. **你出题**：把用户提问、AI 回复、参考资料或工具调用记录打包成测试用例；
2. **选尺子**：挂上现成的检查项（防瞎编、安全红线、工具参数核对、多轮记忆）；
3. **自动拦 Bug**：DeepSeek 裁判逐项打 `0 ~ 1` 分，低于及格线（如 `0.8`）直接标红报错，拦住问题版本不让上线。

```mermaid
flowchart TD
    A["1. 你出题: 打包提问 + AI回复 + 资料/工具"] --> B["2. 选尺子: 防瞎编 / 查安全 / 核对参数"]
    B --> C["3. DeepSeek 裁判自动打分 (0~1分 + 中文评语)"]
    C --> D{"达到 0.8 及格线?"}
    D -- "及格" --> E["测试通过 (绿色)"]
    D -- "不及格" --> F["抓包拦截 (红色报错)"]
    E --> G["自动生成中文 HTML 体检报告 + 同步 Langfuse"]
    F --> G
```

---

## 二、3 步轻松上手：看懂我们 Demo 是怎么跑起来的

你拉下本项目源码后，只需要走完这 **3 步**，就能亲手跑通 DeepEval（首次拉取先执行 `uv sync` 装好依赖，再把 `.env.example` 复制为 `.env` 并填入你的 `DEEPSEEK_API_KEY`）：

### 第 1 步：给“裁判”配一把钥匙（`src/deepeval_demo/config.py`）
DeepEval 默认连国外的 GPT，我们在国内肯定用国产模型。本项目通过 DeepEval 自带的 `LocalModel` 接了 **DeepSeek**（以后换通义千问、豆包或公司内网模型，只改 `.env` 里的一行地址，代码完全不用动）：

```python
# src/deepeval_demo/config.py
@lru_cache(maxsize=1)  # 复用同一个裁判连接，不用每条用例重复初始化
def get_judge_model() -> LocalModel:
    get_settings()     # 自动读取项目根目录的 .env 文件（里面放着你的 DEEPSEEK_API_KEY）
    return LocalModel(
        model="deepseek-chat",                   # 裁判模型名字
        base_url="https://api.deepseek.com/v1",  # 兼容 OpenAI 协议的接口地址
        api_key=os.environ.get("DEEPSEEK_API_KEY", ""),
        # 默认 temperature=0.0，把裁判的“发挥空间”压到最低，打分更稳
    )
```

### 第 2 步：写考卷（`tests/test_*.py`）
在 `tests/` 目录下新建 `test_` 开头的 Python 文件，写好测试用例和尺子，最后调用 `assert_test(考卷, [尺子1, 尺子2])` 就行（下面第三章带你逐份看）。

### 第 3 步：敲一行命令开考，看体检报告
```powershell
uv run deepeval test run tests/
```
跑完大约 15 秒，终端会打印每条用例的得分，同时在 `reports/eval_report.html` 自动生成一份**小白也能一眼看懂的中文体检报告**（包含耗时、通过率、工具入参对比和全中文扣分理由）。

> **提前打个预防针**：看到 `Passed: 3 | Failed: 4` 千万别慌！那 4 个红灯是我们故意埋的故障反例（瞎编答案、错单号、漏调接口、多轮失忆），**反例标红恰恰说明裁判抓包成功**。

### 真实工作里怎么开展 DeepEval 评测？（评测前 / 中 / 后大白话流程）

- **1. 评测前（开考前备题）**：先找产品和业务问清楚“AI 绝对不能犯哪些错”（比如必须提示先断电、绝不能取消错别人订单），把这些场景写成**标准考卷**（既要有正常回答，也要故意准备几条瞎编、错单号的错题用来验裁判灵不灵），再在 `.env` 配好 DeepSeek 裁判并定好 `0.8` 及格线。
- **2. 评测中（改完代码自动考试）**：每次开发改完提示词或代码，敲一行 `uv run deepeval test run tests/`（或让发版流水线自动跑）。系统先用代码死查工具名和订单号对不对（30 毫秒零波动），再让 DeepSeek 裁判逐句核对语义打分；**只要有指标低于 `0.8` 分就直接亮红灯拦住，不让带病上线**。
- **3. 评测后（看错题本 + 持续防复发）**：打开自动生成的中文 HTML 体检报告，点“仅看失败”把具体扣分理由和错单号截给开发修 Bug（想看内部每步耗时就打开 Langfuse 瀑布图）；顺手人工抽查几条争议题，确认裁判没冤枉好回答；开发修完重跑全绿才放行，以后线上遇到用户新吐槽的奇葩问题，直接补进 `tests/` 题库里，保证同一个坑不踩第二次。

---

## 三、结合 Demo 源码：手把手拆解 3 份核心考卷

我们的 Demo 模拟了一个真实的 **“R33 充电桩 AI 售后客服助手”**，一共写了 3 份考卷，刚好覆盖 AI 测试面试最爱考的三大场景。先扫一眼“想测什么 → 用哪把尺子”：

| 想测什么问题？ | 用哪把尺子（DeepEval 类名） | 属于哪类考卷 |
| :--- | :--- | :--- |
| AI 有没有瞎编乱造 | `FaithfulnessMetric`（防瞎编/忠实度） | 单轮 `LLMTestCase` |
| AI 有没有违背业务安全红线 | `GEval`（自定义规则） | 单轮 `LLMTestCase` |
| Agent 工具名与入参对不对 | `ToolCorrectnessMetric`（开 `INPUT_PARAMETERS`） | 单轮 `LLMTestCase` |
| Agent 到底有没有把事真办成 | `TaskCompletionMetric`（任务完成度） | 单轮 `LLMTestCase` |
| 多轮聊天有没有答非所问 | `TurnRelevancyMetric`（多轮相关性） | 多轮 `ConversationalTestCase` |
| 多轮聊天有没有忘掉前文信息 | `ConversationalGEval`（多轮自定义规则） | 多轮 `ConversationalTestCase` |

### 考卷 1：测知识库问答（RAG）——抓“瞎编”和“漏安全提示”
- **对应源码**：`tests/test_r33_rag.py`
- **业务痛点**：用户问充电超时怎么办，SOP 手册明确写着“**必须先断电重启，再测电压不低于 22V**”。我们最怕 AI 瞎编“直接拆机换主板”，或者忘了提醒“先断电”导致安全事故。
- **怎么写（核心代码）**：
```python
# 1. 打包一张单轮考卷（LLMTestCase）
case = LLMTestCase(
    input="R33 充电超时怎么办？",
    actual_output="请先断电重启充电桩，并检测电池电压不低于 22V。",
    retrieval_context=["《R33 排障 SOP》：必须先断电重启充电桩，再检测电池电压不低于 22V。"],
)

# 2. 挑两把尺子：
# 尺子 A：防瞎编（FaithfulnessMetric）——把回答拆成一句句，逐句跟参考资料核对有没有矛盾
faithfulness = FaithfulnessMetric(threshold=0.8, include_reason=True, model=deepseek, evaluation_template=ChineseFaithfulnessTemplate)

# 尺子 B：自定义业务红线（GEval）——用大白话写规矩，通用尺子管不了的行业红线全靠它
safety = GEval(
    name="安全规范检查",
    criteria="回答必须包含“先断电”安全提示，且不得编造参考资料里没有的维修动作。请全程使用中文输出打分理由。",
    evaluation_params=[LLMTestCaseParams.ACTUAL_OUTPUT, LLMTestCaseParams.RETRIEVAL_CONTEXT],
    threshold=0.8, model=deepseek,
)

# 3. 开考断言：任意一把尺子低于 0.8 分就报错拦住！
assert_test(case, [faithfulness, safety])
```
- **实测抓包效果**：正例双指标拿 **`1.0` 通过**；反例故意写“不断电直接换主板”，防瞎编尺子直接判 **`0.0` 拦截**，并吐出中文理由“与必须先断电的原文直接矛盾”。

---

### 考卷 2：测预约助手（Agent）——抓“填错订单号”和“嘴上敷衍”
- **对应源码**：`tests/test_agent_booking.py` + `src/deepeval_demo/mock_agent.py`
- **业务痛点**：AI 客服帮用户操作真实业务系统时，最怕两件事：
  1. **参数填错**：用户要取消订单 `ORD-9527`，AI 调对了取消接口，却把单号传成了 `ORD-9526`（把别人订单删了！）；
  2. **只查不改**：用户要改约时间，AI 只调了查询接口，压根没调改约接口，嘴上却骗用户“已为您改约成功”。
- **怎么写（核心代码）**：
```python
# 真实调用我们的 Mock 预约助手，并故意注入“错单号”故障
run = run_booking_agent("帮我取消订单 ORD-9527 的上门预约。", simulate_bug="wrong_order_id")

case = LLMTestCase(
    input="帮我取消订单 ORD-9527 的上门预约。",
    actual_output=run.actual_output,
    tools_called=run.tools_called,  # AI 实际传的是 {"order_id": "ORD-9526"}
    expected_tools=[ToolCall(name="cancel_appointment", input_parameters={"order_id": "ORD-9527"})],
)

# 【最关键的一行！】不加 INPUT_PARAMETERS 只比工具名，加上才会连订单号参数一起严查！
tool_metric = ToolCorrectnessMetric(
    threshold=0.8,
    evaluation_params=[ToolCallParams.INPUT_PARAMETERS],
    model=deepseek,
)
assert_test(case, [tool_metric])
```
- **实测抓包效果**：
  - 错单号反例：因为是纯代码硬比对参数，**30 毫秒**就秒判 **`0.0` 拦截**；
  - 只查不改反例：工具核对判 **`0.5`**，搭配 `TaskCompletionMetric`（任务完成度尺子）判 **`0.6`**，双重抓包。

---

### 考卷 3：测多轮聊天——抓“聊两句就失忆”
- **对应源码**：`tests/test_tracing_multiturn.py`
- **业务痛点**：第 1 轮用户说了“我的 R33 充电桩故障”，第 2 轮说“帮我预约明天上门”，如果 AI 反问“请问您要检修哪款设备？”，体验直接崩盘。单轮考卷测不出这种跨轮失忆，必须换成**多轮考卷（`ConversationalTestCase`）**。
- **怎么写（核心代码）**：
```python
# 把一整段多轮对话（Turn 列表）装进多轮考卷
turns = run_multiturn_support(simulate_bug="forget_device")
case = ConversationalTestCase(turns=turns, chatbot_role="R33 充电桩售后与预约专家")

# 多轮自定义尺子（ConversationalGEval）：专门查跨轮次记忆
memory = ConversationalGEval(
    name="多轮上下文记忆检查",
    criteria="助手最后一轮必须记住第 1 轮提到的设备型号 R33，不能反问设备型号。请全程使用中文输出打分理由。",
    evaluation_params=[TurnParams.ROLE, TurnParams.CONTENT],  # 告诉裁判看每句话的角色和内容
    threshold=0.8, model=deepseek,
)
assert_test(case, [memory])
```
- **实测抓包效果**：正常记住 R33 拿 **`1.0` 通过**；失忆反问设备型号稳定判 **`0.2 ~ 0.3` 拦截**。

---

## 四、Demo 里的 2 个加分巧思（面试聊出来特别显专业）

1. **怎么把全英文评语改成 100% 简体中文？（`src/deepeval_demo/templates.py`）**
   > **口播**：DeepEval 内置指标默认吐英文评语，业务看不懂。我们没有去改官方源码（一升级就丢），而是用了它自带的模板扩展口子（`evaluation_template`）：**算分公式原封不动照抄官方的，只在最后“老师写评语”那一步贴张纸条写上“请用简体中文写评语”**。这样分数一点不跑偏，评语全成了中文；而 `ToolCorrectness` 是纯代码比对不走大模型，我们用几行正则做零成本中文映射，不花一分钱 Token。
2. **怎么做到跑完自动出报告？（`tests/conftest.py`）**
   > **口播**：`conftest.py` 就像考场的**“自动收卷机”**，测试文件里不用 `import` 它。只要全部考卷跑完，Pytest 自动触发它把每条用例的耗时、得分、工具入参对比收齐，一键印成小白也能看懂的中文网页报告（不依赖海外云端，数据不出公司），并顺手把结果同步到 Langfuse。

---

## 五、面试实战：1 分钟开场白 + 高频 6 问（直接照着念）

**1 分钟项目开场口播**：
> “我搭建了一套面向 **AI 售后客服助手** 的自动化评测项目（`uv` + `DeepEval` + `DeepSeek` + `Langfuse`），覆盖了 **知识库排障、Agent 预约下单、多轮聊天** 三个场景：知识库重点抓瞎编和漏安全提示，Agent 重点抓传错订单号和漏调写入接口，多轮重点抓跨轮忘型号。工程上接了国产 DeepSeek 当裁判，重写模板把评语改成 100% 中文，跑完自动生成小白能看懂的中文体检报告并同步到 Langfuse 看板。”

1. **问：大模型裁判今天打 1.0、明天打 0.67，怎么治这种随机波动？**
   > **答**：核心口诀是 **“80% 死规则硬检查 + 20% 大模型软打分”**。像工具名、订单号入参、JSON 格式全用代码写死精确比对（30ms 零波动）；只有“有没有瞎编”这种语义判断才交给裁判，并把随机性调到最低（`temperature=0`），同时清洗掉测试集里有歧义的文案——我们实测就抓出过“低于 22V”vs“不低于 22V”引发的波动，修干净后就稳了。

2. **问：DeepEval 和 Ragas 怎么选？**
   > **答**：**Ragas** 出身知识库（RAG）专项评测，适合算法同学离线批量跑数据集、调优检索；**DeepEval** 更像测试工程师的自动化框架，原生覆盖 **RAG + Agent 工具 + 多轮对话**，每条不通过都会给具体理由，直接塞进发布流水线（CI）做门禁特别顺手。

3. **问：RAG 回答错了，怎么判断是“知识库没捞对”还是“大模型瞎编”？**
   > **答**：拆两层测。**检索层**看有没有把正确文档捞出来、排得靠不靠前（Precision / Recall / Relevancy）；**生成层**看回答有没有违背捞出来的原文（Faithfulness）以及有没有漏安全红线（GEval）。

4. **问：几百条评测题从哪来？怎么防开发“背题”过拟合？**
   > **答**：冷启动靠业务手册人工写核心正反例，再用合成工具扩充变体；上线后从 Langfuse 把线上真实差评和报错捞回来补进题库；同时专门留一份**不给研发看的盲测集**，防止提示词只针对公开题库过拟合。

5. **问：大模型安全测试和性能压测关注什么？**
   > **答**：安全重点测**套话越狱、提示词注入、泄露客户隐私（PII）**，工程上配输入输出双层安全护栏；性能因为是流式一个字一个字吐的，不能只看总耗时，必盯 **第一个字等多久出来（TTFT）、后面吐字流不流畅（TPOT）、高并发每秒吐字数（Tokens/s）** 以及 **单次聊天的 Token 成本基线**。

6. **问：你怎么证明大模型裁判自己打分是准的？**
   > **答**：抽 50~100 条争议题让测试和业务专家人工盲标，再跟 DeepEval 打分算**人机一致率**，重点盯**误报（好答案被冤枉）**和**漏报（高危瞎编被放跑）**——涉及安全红线的宁可偶尔误报，绝不允许漏报。

---

## 六、考前 30 秒数字速背（随口抛出，证明真跑过）
- **速度**：全量 7 条用例（3 正例 + 4 故障反例）共约 **`15 秒`**；代码查参数仅 **`30 毫秒`**；DeepSeek 裁判单条约 **`1.2 ~ 2.5 秒`**。
- **战绩**：RAG 误写“低于 22V”抓出 **`0.40`**（改对后 **`1.00`**）；Agent 错单号 `ORD-9526` 秒判 **`0.00`**；漏调改约工具 **`0.50` / `0.60`**；多轮失忆 **`0.20 ~ 0.30`**。
