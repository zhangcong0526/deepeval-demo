# Langfuse 复习讲义（小白秒懂 · 面试精简版）

> **阅读说明**：本文把 Langfuse 的核心概念、与 DeepEval 的配合原理、关键代码（带中文注释 + 实测日志）、AI 测试必懂菜单和面试高频问答浓缩到 **10 分钟就能吃透** 的篇幅，小白顺着读下来就能直接上场讲。

---

## 一、1 分钟搞懂：有了 DeepEval，为什么还要接 Langfuse？

面试官最爱问两者是不是重复，直接用这句大白话答：
> **“一点不重复，他俩是黄金搭档：DeepEval 是‘阅卷老师’（负责离线自动化测试、CI 门禁、算专业指标），跑完一次 Pytest 就结束了；Langfuse 是‘行车记录仪 + 历史成绩单’（负责记录每次 AI 干活的耗时瀑布图、工具入参、Token 成本以及版本历史趋势）。”**

而且 Langfuse 是 **MIT 协议完全开源** 的：Demo 阶段用免费云端版 5 分钟跑通；**上企业生产直接用 Docker / K8s 私有化部署在公司内网**，代码一行不改，只把 `.env` 里的 `LANGFUSE_BASE_URL` 换成内网地址，彻底满足企业数据不出域要求。

### 两者协作时序图（3 列精简版）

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

---

## 二、4 个核心概念 + 高频英文术语速查（10 秒看懂瀑布图）

```mermaid
flowchart TD
    TR["Trace (整次请求总流水号: trace_id)"]
    TR --> S1["父 Span: run_booking_agent (Agent 入口)"]
    S1 --> S2["子 Span 1: check_technician_slot (工具调用)"]
    S1 --> S3["子 Span 2: create_appointment (工具调用)"]
    S1 --> G1["子 Generation (大模型调用，自动算 Token 与费用)"]
    TR -.-> SC1["Score: Tool Correctness = 1.0 / Task Completion = 1.0"]
```

| 英文术语 / API | 大白话解释 | 一句话记住干嘛用的 |
| :--- | :--- | :--- |
| `Trace` / `trace_id` | **整次请求链路 / 运单号** | 一次完整用户请求的总流水号，把所有子步骤和打分绑在一起 |
| `Span` / `Observation` | **单个步骤节点** | 每次 Agent 调度或工具调用；父调子自动形成**耗时瀑布图** |
| `Generation` | **大模型调用节点** | 专门记录 LLM API 调用，自动统计 Token 消耗与美元费用 |
| `Score` | **评估打分标签** | DeepEval 贴回该 `trace_id` 上的分值（`value`）和中文理由（`comment`） |
| `@observe(as_type=...)` | **自动埋点装饰器** | 加在父子函数头上自动画嵌套瀑布图，记录入参、出参和耗时 |
| `get_current_trace_id()` | **拿当前运单号** | 在 Agent 运行时记下 `trace_id`，方便测试结束后挂回分数 |
| `create_score()` | **按运单号贴分数** | 把 DeepEval 算出的分数和中文评语精准贴回同一条瀑布图 |
| `flush()` | **强刷上报队列** | Pytest 短脚本结束前**必调**！把内存异步队列里的数据立刻发出去防丢数 |

---

## 三、怎么和 DeepEval 打通？（配置 + 核心代码 + 真实日志）

### 1. 只需 3 行 `.env` 配置（v5 避坑）
```dotenv
LANGFUSE_PUBLIC_KEY=pk-lf-你的公钥
LANGFUSE_SECRET_KEY=sk-lf-你的私钥
# 注意地区：欧洲云 cloud.langfuse.com / 美国云 us.cloud.langfuse.com / 内网 Docker http://内网IP:3000
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```
> **v5 版本避坑（面试加分）**：Langfuse v5 全面切到了 OpenTelemetry（业界通用链路追踪标准，自动识别父子调用），旧版 `LANGFUSE_HOST` 已改为 `LANGFUSE_BASE_URL`，旧版 `client.trace()` / `start_as_current_span()` 已升级为 `start_as_current_observation(as_type="span")` 和 `score_current_trace()`。

### 2. 核心打通代码（只做 3 件小事：降级 + 记运单号 + 挂分强刷）

> **大白话理解**：别把桥接想复杂——① **没配 Key 就安静跳过不报错**；② **Agent 跑完把运单号（`trace_id`）记在小本本上**；③ **等 DeepEval 批完卷子，按运单号把分数和中文评语贴回去，最后喊一声 `flush()` 确保全发出去**。

```python
# 1. Agent 与业务工具嵌套埋点（src/deepeval_demo/mock_agent.py）
@langfuse_observe(as_type="agent")            # 父节点：Agent 入口（未配 Key 时自动退化为空操作）
def run_booking_agent(user_input: str):
    register_current_trace()                  # 取出当前 trace_id，绑定给当前正在跑的 Pytest 用例名
    check_technician_slot(...)                # @langfuse_observe(as_type="tool") -> 自动嵌套为子 Span 1
    create_appointment(...)                   # @langfuse_observe(as_type="tool") -> 自动嵌套为子 Span 2

# 2. 测试结束后在 conftest.py 按 trace_id 挂回 DeepEval 分数（src/deepeval_demo/langfuse_bridge.py）
client = get_client()
if existing_trace_id:                         # Agent / 多轮用例：直接挂回刚才那条瀑布图
    for metric in result.metrics_data or []:
        client.create_score(
            trace_id=existing_trace_id,
            name=metric.name,                 # 如 "Tool Correctness" / "Task Completion"
            value=float(metric.score),        # 0.0 ~ 1.0 得分
            comment=metric.reason or "",      # 简体中文裁判理由
        )
    client.flush()                            # 【必写！】强刷后台异步队列，防止 Pytest 退出丢数据
```
*(注：纯 RAG 用例没有经过 Agent，代码会自动用 `start_as_current_observation(as_type="span")` + `score_current_trace()` 新建一条 Trace 并打分。)*

### 3. 运行后控制台日志 & 看板上报结构

```text
# 终端真实输出：
HTML 报告已自动生成：D:\AICode\deepeval-demo\reports\eval_report.html
Langfuse 已同步 7 条评测记录与打分

# Langfuse 看板单条嵌套 Trace 结构示意（抓包订单号传错 Bug）：
Trace: run_booking_agent  (trace_id: 9f4a...c1e2)
├── [agent] run_booking_agent  (入参: "帮我取消订单 ORD-9527 的上门预约。")
│   └── [tool] cancel_appointment  (耗时: 1ms)
│       └── Input: {"order_id": "ORD-9526"}   <-- 一眼看出传错了订单号！
└── Scores (DeepEval 回挂):
    └── Tool Correctness = 0.00  (工具入参不匹配：ORD-9526 != ORD-9527)
```

---

## 四、AI 测试必懂的 4 块看板菜单（知道怎么用才显资深）

| 重要度 | 菜单 | AI 测试怎么用 / 面试怎么答 |
| :--- | :--- | :--- |
| **核心必懂（主战场）** | **Tracing（追踪） / Scores（分数）** | 已实操跑通：Tracing 看嵌套子 Span 瀑布图与工具入参，Scores 看所有中文打分与低分下钻 |
| | **Datasets（数据集） / Experiments（实验）** | **版本回归核心**：把线上错题存进 `Datasets`（黄金测试集），用 `Experiments` 跑提示词 v1 vs v2 做 A/B 对比（比均分、延迟、费用），拿数据决定能否上线 |
| | **Human annotation（人工注释）** | **校准裁判核心**：抽样争议记录让测试/业务人工盲标，算人机一致率，反向校准大模型裁判准不准 |
| | **Evaluators（评估人员/在线评估）** | 在线实时抽检（如对线上 10% 真实流量自动跑质检），与本地 DeepEval 离线门禁形成前后双保险 |
| **了解即可** | **Sessions / Prompts / Playground / Dashboards** | `Sessions` 串多轮聊天；`Prompts` 核对线上生效版本；`Playground` 复现 Bug；`Dashboards` 盯 P95 延迟与费用 |
| **不必深挖** | **Skills / Users / Topics / AI Gateway** | 偏研发技能库、运营分析与运维网关，AI 测试了解概念即可 |

---

## 五、面试高频 5 问 & 30 秒演示话术

1. **接 Langfuse 会不会拖慢线上接口响应时间？**
   > 不会。SDK 底层走异步批处理队列非阻塞上报，不卡主线程；只有在 Pytest 这类跑完就退出的短脚本里，才要在末尾显式调用 `client.flush()` 防丢数。
2. **如何把 DeepEval 事后算出的分数精准挂回 Agent 执行时的瀑布图？**
   > 执行期用 `get_current_trace_id()` 把当前瀑布图的 `trace_id` 记下来并绑定用例名；测试结束后按该 `trace_id` 调用 `client.create_score()` 回挂分数和中文理由，保证瀑布图与评分在同一条 Trace 里。
3. **企业数据保密不能传海外云怎么落地？**
   > Langfuse 是 MIT 开源的，Demo 用免费云端版，生产直接用 Docker / K8s 内网私有化部署，只改 `.env` 里一行 `LANGFUSE_BASE_URL` 即可，业务代码零改动。
4. **线上真实流量怎么用 Langfuse + DeepEval 形成持续优化闭环（LLMOps）？**
   > 4 步闭环：① 线上 `@observe` 全量录 Trace 瀑布图 → ② 定时拉取慢请求/差评对话 → ③ 喂给 DeepEval 离线打分并用 `create_score()` 写回 Langfuse → ④ 把典型错题沉淀进黄金回归题库（Golden Dataset），合入发版流水线防复发。
5. **怎么用 30 秒向面试官现场演示 Langfuse 看板？**
   > ① 打开 **Tracing** 点开一条 `run_booking_agent` 反例（如 `skip_write_tool`），展示入参/出参、只调了 `query_appointment` 的工具轨迹以及顶部回挂的 `Tool Correctness 0.50` / `Task Completion 0.60`；② 打开 **Scores** 展示全部 7 条用例的中文评语列表，并点击一条 `0.30` 低分直接下钻回多轮失忆现场。
