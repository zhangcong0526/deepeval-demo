# Langfuse 轻松上手与面试口播讲义（零门槛版）

> **怎么读这篇讲义**：别把它当运维文档，就当成**一位老测试带你搞懂：为什么 AI 项目上线必须装“行车记录仪”、它怎么帮测试和开发排坑、以及面试官问 Langfuse vs LangSmith 怎么答**。独立看完这一篇就能轻松上手、从容面试。

---

## 一、一针见血：Langfuse 是干嘛的？引入它的价值是什么？

**一句话说透**：**Langfuse 是一个开源的大模型全链路监控与评测看板（AI 应用的“黑匣子 / 行车记录仪”）——专门用来记录 AI 每次干活的全过程（调了哪些工具、传了什么参数、每步花了多少毫秒、烧了多少钱），并把测试打分挂在上面，方便测试和开发排错、比版本、控成本。**

- **和 DeepEval 是什么关系？** 一点不重复，是黄金搭档：**DeepEval 是“阅卷老师”**（只管发版前离线打分、不及格就拦住）；**Langfuse 是“行车记录仪 + 历史成绩单”**（负责记录线上线下每次调用的耗时瀑布图、Token 账单和历史版本趋势）。

### 生产环境：接入 Langfuse vs 不接入，最明显的区别是什么？

| 真实工作场景 | 不接入 Langfuse（黑盒裸奔） | 接入 Langfuse（透明可视） |
| :--- | :--- | :--- |
| **线上客诉“AI 胡说八道/取消错订单”** | 翻服务器海量纯文本日志，根本还原不出当时检索了啥、工具传了啥参数 | 打开 **Tracing（追踪）** 搜这条记录，10 秒看清用户输入、知识库原文、工具入参（如 `ORD-9526`） |
| **用户抱怨“AI 回复太慢了”** | 只知道总耗时 8 秒，开发和测试互相甩锅，不知道慢在检索、工具还是大模型 | 点开 **耗时瀑布图**，一眼定位是知识库查询占了 5 秒，还是工具接口超时 |
| **老板问“这个月 AI 烧了多少钱？”** | 只能看月底厂商总账单，不知道哪个功能、哪版提示词最费钱 | **Dashboards（监控看板）** 自动按功能、模型、用户统计 Token（词元）与费用 |
| **改完提示词准备发版** | 凭感觉试聊几句就上线，线上出退化都不知道 | 用 **Datasets（数据集）+ Experiments（实验）** 跑 v1 vs v2 对比，分数和耗时都有数可查 |

---

## 二、日常 AI 测试中，Langfuse 能指导测试和开发做什么？

### 1. 它怎么指导 AI 测试干活？（4 个核心抓手）
1. **精准定位 Bug 归因（不背锅）**：AI 回答错了，在瀑布图里顺着节点一看就能分清——是**知识库没捞对文档**、是**工具代码传错参数**，还是**大模型自己瞎编**，提 Bug 单直接指到具体环节。
2. **捞线上真实错题建题库（Datasets）**：测试不用拍脑袋编用例，直接把线上用户差评、低分记录一键存进 **Datasets（黄金回归题库）**，越跑越准。
3. **版本 A/B 回归放行（Experiments）**：研发改完提示词或换模型，拿同一份题库跑 **Experiments（对比实验）**，并排比对新旧版本的通过率、均分、耗时和费用，达标才放行上线。
4. **校准大模型裁判准不准（Human annotation）**：大模型裁判不是 100% 靠谱，测试用 **Human annotation（人工注释队列）** 抽样盲标 50~100 条争议题，算人机一致率，反向校准裁判提示词。

### 2. 它的看板能帮开发人员分析出哪些具体结论？
- **性能瓶颈结论**：瀑布图精确到毫秒，直接看出是检索慢、外部工具慢，还是首字延迟（TTFT）高；
- **参数与逻辑 Bug 结论**：点开任意工具子 Span 就能看到原始入参/出参 JSON（例如本 Demo 直接抓出 `skip_write_tool` 漏调改约接口、`ORD-9526` 错单号）；
- **成本优化结论**：看哪条提示词上下文太长导致 Token 暴涨，针对性瘦身省钱；
- **质量退化结论**：结合 DeepEval 回传的分数趋势，一眼发现哪次发版后“防瞎编”或“多轮记忆”分数突然往下掉。

---

## 三、核心运作机制（小白 1 分钟看懂底层原理）

### 1. 4 个核心对象：一次请求怎么变成一棵“瀑布树”？
```mermaid
flowchart TD
    TR["Trace (整次请求总运单号: trace_id)"]
    TR --> S1["父 Span: run_booking_agent (智能体入口)"]
    S1 --> S2["子 Span 1: check_technician_slot (工具调用)"]
    S1 --> S3["子 Span 2: create_appointment (工具调用)"]
    S1 --> G1["子 Generation (大模型调用，自动算 Token 与费用)"]
    TR -.-> SC1["Score (DeepEval 回挂的分数与中文评语)"]
```
- **`Trace`（链路，`trace_id`）**：整次用户请求的总运单号，把所有步骤和事后打分串在一起；
- **`Span`（步骤节点）**：Agent 入口或每次工具调用；基于 OpenTelemetry（行业通用追踪标准），父函数调子函数时会自动形成**嵌套耗时瀑布图**；
- **`Generation`（生成节点）**：专门记大模型 API 调用，自动算 Token 和费用；
- **`Score`（打分标签）**：贴在 `trace_id` 上的评估分值与中文理由。

### 2. 为什么不影响线上速度？怎么和 DeepEval 打通？
- **不卡主线程**：Langfuse SDK 底层走**后台异步批量队列**上报，业务接口该返回就返回；但像 Pytest 这种跑完立刻退出的短脚本，末尾**必须调 `client.flush()`** 把队列里的数据强刷出去防丢数。
- **和 DeepEval 精准合体（3 列协作图）**：
```mermaid
sequenceDiagram
    participant A as 测试用例与 Agent
    participant D as DeepEval 裁判
    participant L as Langfuse 看板

    A->>L: 1. 上报父 Span (Agent) 与子 Span (工具)，生成 trace_id
    A->>D: 2. 把回复与工具轨迹交给 DeepEval 打分
    D-->>A: 3. 返回 0~1 分数与中文裁判理由
    A->>L: 4. 按 trace_id 调用 create_score() 挂回分数
    A->>L: 5. 调用 flush() 强刷队列防丢数
```

**5 步流程大白话拆解（看图顺着念一遍就懂）**：
1. **先干活、记运单号**：测试用例调用预约 Agent 时，Langfuse 自动记下 Agent 入口和每个工具调用（画成瀑布图），同时生成唯一的运单号 `trace_id` 存进小本本。
2. **交卷给裁判**：Agent 跑完拿到最终回复和实际调用的工具列表，打包交给 DeepEval 裁判（DeepSeek）。
3. **裁判批卷出分**：DeepEval 按指标算出 `0 ~ 1` 分，并生成简体中文扣分理由返回给测试程序。
4. **按运单号贴成绩单**：测试收尾时，`conftest.py` 翻出第 1 步记下的 `trace_id`，调用 `create_score()` 把分数和中文评语精准贴回刚才那条瀑布图上（避免瀑布图和分数分家）。
5. **收尾强刷防丢数**：最后调用 `flush()` 把内存异步队列里还没发完的数据立刻推送到 Langfuse，确保测试进程一退出也不会漏掉最后几条记录。

---

## 四、结合 Demo 源码：怎么接入与打通（4 步搞定 + 核心代码）

**接入步骤总览（从 0 到 1 只要 4 步）**：
- **第 1 步（装依赖）**：执行 `uv add langfuse`（本项目已写入 `pyproject.toml`，直接 `uv sync` 即可装齐）。
- **第 2 步（拿钥匙填 `.env`）**：登录 Langfuse 控制台 → `Settings → API Keys → Create new API keys` → 点 `Copy .env`，把 3 行配置粘进项目根目录 `.env`。
- **第 3 步（代码埋点 + 挂分）**：给 Agent 和工具加上 `@langfuse_observe` 画瀑布图并登记 `trace_id`；测试结束后按同一 `trace_id` 调 `create_score()` 挂回 DeepEval 分数，末尾调 `flush()` 强刷队列。
- **第 4 步（运行验货）**：敲 `uv run deepeval test run tests/`，看到终端打印 `Langfuse 已同步 7 条评测记录与打分`，打开看板 **Tracing（追踪）** 和 **Scores（分数）** 即可验货。

1. **只需 3 行 `.env` 配置**（SDK v5 已废弃旧版 `LANGFUSE_HOST`，统一用 `LANGFUSE_BASE_URL`）：
```dotenv
LANGFUSE_PUBLIC_KEY=pk-lf-你的公钥
LANGFUSE_SECRET_KEY=sk-lf-你的私钥
LANGFUSE_BASE_URL=https://cloud.langfuse.com   # 内网 Docker 私有部署改成 http://内网IP:3000
```

2. **核心代码只干 3 件小事**（① 没配 Key 安静跳过不报错；② Agent 运行时把运单号记在小本本上；③ DeepEval 打完分按同一运单号贴回去并 `flush()`）：
```python
# 1. Agent 与工具嵌套埋点（src/deepeval_demo/mock_agent.py）
@langfuse_observe(as_type="agent")            # 父节点：Agent 入口
def run_booking_agent(user_input: str):
    register_current_trace()                  # 取出当前 trace_id，绑定给当前 Pytest 用例名
    check_technician_slot(...)                # @langfuse_observe(as_type="tool") -> 子 Span 1
    create_appointment(...)                   # @langfuse_observe(as_type="tool") -> 子 Span 2

# 2. 测试结束后按同一 trace_id 挂回 DeepEval 分数（src/deepeval_demo/langfuse_bridge.py）
client = get_client()
if existing_trace_id:
    for metric in result.metrics_data or []:
        client.create_score(
            trace_id=existing_trace_id,       # 贴回刚才那条瀑布图，不割裂！
            name=metric.name,                 # 指标名（如 Tool Correctness）
            value=float(metric.score),        # 0.0 ~ 1.0 得分
            comment=metric.reason or "",      # 简体中文评语
        )
    client.flush()                            # 【必写】强刷队列，防 Pytest 退出丢数据
```
*(注：纯 RAG 用例不经过 Agent，代码会自动用 v5 的 `start_as_current_observation(as_type="span")` + `score_current_trace()` 新建 Trace 并打分。)*

**实测效果**：跑完 `uv run deepeval test run tests/` 终端打印 `Langfuse 已同步 7 条评测记录与打分`；打开看板 **Tracing（追踪）** 能看到 `run_booking_agent` 下的工具入参（如 `ORD-9526`），顶部直接挂着 `Tool Correctness: 0.50` / `Task Completion: 0.60`；打开 **Scores（分数）** 能看全量中文评语并一键下钻原现场。

---

## 五、面试必考选型：Langfuse 和 LangSmith 有什么区别？

| 对比维度 | Langfuse | LangSmith |
| :--- | :--- | :--- |
| **开源与私有化** | **MIT 协议完全开源**，免费支持 Docker / K8s **内网私有化部署**，企业数据不出域 | **闭源商业 SaaS**（LangChain 官方出品），私有化部署属于昂贵的企业版收费项 |
| **框架绑定度** | **框架无关（中立）**：原生 Python、OpenAI SDK、DeepSeek、Dify、LangChain 全都能接 | **深度绑定 LangChain / LangGraph 生态**，非 LangChain 项目接入体验一般 |
| **费用成本** | 开源自部署几乎零软件费；云端 Hobby 免费额度够个人/小团队起步 | 按 Trace 条数与团队席位收费，规模上来后成本较高 |
| **适用场景** | **国内企业首选**（数据敏感、多模型混用、非纯 LangChain 技术栈） | 海外或重度使用 LangChain 全家桶且不介意数据上云的团队 |

> **选型口播一句话**：“LangSmith 跟 LangChain 绑定很深、闭源且私有化贵；国内企业最看重**数据不出内网**和**技术栈中立**（我们接了 DeepSeek + DeepEval），所以选 MIT 开源、免费支持内网 Docker 部署的 **Langfuse** 性价比和合规性都完胜。”

---

## 六、Langfuse 全篇 1 分钟速记卡（考前扫一眼就能答）

- **1. 定位与价值**：AI 应用的“行车记录仪 + 历史成绩单”，专治线上客诉难还原、接口慢找不到瓶颈、Token 费用黑盒；和 DeepEval（阅卷老师）互补。
- **2. 4 个核心概念**：一次请求 = 1 条 `Trace`（总运单号 `trace_id`），里面嵌套每个步骤 `Span`（画瀑布图）和大模型计费节点 `Generation`，事后贴上去的分数叫 `Score`。
- **3. 接入 4 步与防坑**：装 `langfuse` → `.env` 配 3 行（`LANGFUSE_BASE_URL`）→ 函数加 `@observe` 并记下 `trace_id` → 评测完按 `trace_id` 调 `create_score()` 挂分，**短脚本末尾必调 `flush()` 防丢数**。
- **4. AI 测试必看 4 块菜单**：
  - `Tracing`（追踪）& `Scores`（分数）：看瀑布图查错入参、看中文扣分理由；
  - `Datasets`（数据集）& `Experiments`（实验）：存线上错题，跑新旧提示词 A/B 回归对比；
  - `Human annotation`（人工注释）：抽检争议题人工盲标，校准大模型裁判准不准；
  - `Evaluators`（在线评估）：给线上真实流量配实时抽检规则。
- **5. 选型对比与 30 秒演示**：**vs LangSmith** 记住“Langfuse 开源免费、可 Docker 内网部署数据不出域、不绑定 LangChain”；**现场演示**先在 `Tracing` 点开 `run_booking_agent` 反例看 `skip_write_tool` 轨迹与顶部回挂的 `0.50 / 0.60` 分，再切 `Scores` 看全量中文理由并点 `0.30` 低分下钻多轮失忆现场。
