# Langfuse 备考精华版（逻辑完整 + 面试口播）

> **定位**：把 500 行完整讲义压缩到 **5 分钟能读懂、讲得透** 的篇幅——重点讲清“为什么要用、数据怎么流转、怎么和 DeepEval 配合、AI 测试怎么用看板”。想查全量源码看 [langfuse_guide.md](langfuse_guide.md)。

---

## 一、先讲透核心定位：有了 DeepEval，为啥还要接 Langfuse？

面试官最爱问两者是否重复，直接用这个类比答：
> **“完全不重复，是黄金搭档：DeepEval 是‘阅卷老师’（负责离线自动化测试、CI 门禁、算专业指标），跑完一次 Pytest 就结束了；Langfuse 是‘行车记录仪 + 历史成绩单’（负责全链路可观测性、耗时瀑布图、Token 成本监控、以及版本历史趋势对比）。”**

而且 Langfuse 是 **MIT 协议开源**的：Demo 阶段用免费云端版（Langfuse Cloud）5 分钟跑通；**上企业生产时直接用 Docker / K8s 私有化部署在公司内网**，业务代码一行不改，只把 `.env` 里的 `LANGFUSE_BASE_URL` 换成内网地址，彻底解决企业数据不出域的合规问题。

---

## 二、4 个核心数据概念（看懂瀑布图的基础）

一次用户请求进入系统后，在 Langfuse 里会形成一棵清晰的树：
1. **Trace（链路，`trace_id`）**：整次请求的总流水号（好比快递总运单号），用来把所有子步骤和事后打分串在一起。
2. **Span（跨度/节点）**：请求里的每一个执行步骤（如 Agent 调度入口、调工具查排班、调工具建预约单）。只要父函数调子函数，Langfuse 基于 OpenTelemetry 自动把它们画成**父子嵌套的耗时瀑布图**。
3. **Generation（生成节点）**：专门用来记录调用大模型 API 的特殊 Span，除了输入输出和耗时，还会自动统计 `prompt_tokens`、`completion_tokens` 和美元成本。
4. **Score（打分）**：贴在某条 `trace_id` 上的评估成绩，包含指标名 `name`、分值 `value` 和中文理由 `comment`。

---

## 三、怎么和 DeepEval 打通？（核心闭环原理 + v5 关键代码）

**最核心的技术难点**：Agent 执行和 DeepEval 打分是**前后分开的两个阶段**。如果直接把 DeepEval 结果另起一条新记录上报，就会出现“瀑布图在一条 Trace，分数在另一条 Trace”的两张皮问题！

**我们的解法（3 步精准合体）**：
1. **第 1 步（执行期自动画瀑布图）**：给 Agent 入口加 `@observe(as_type="agent")`，给每个工具加 `@observe(as_type="tool")`。Langfuse 自动记录父子嵌套关系、每次工具的入参 JSON、返回值 JSON 和毫秒级耗时。
2. **第 2 步（执行期记下运单号）**：在 Agent 入口里调用 `get_client().get_current_trace_id()`，拿到当前活跃瀑布图的 `trace_id`，绑定到当前正在跑的 Pytest 用例名（`PYTEST_CURRENT_TEST`）。
3. **第 3 步（评测完按运单号挂回分数 + 强刷队列）**：在 `conftest.py` 的 `pytest_sessionfinish` 里，拿到 DeepEval 算出的每个指标分数和中文理由，按刚才记下的 `trace_id` 调用 `client.create_score(...)` 精准贴回同一条瀑布图；纯 RAG 用例（无 Agent）则用 `start_as_current_observation(as_type="span")` + `score_current_trace()` 兜底。

```python
# 1. Agent 与工具嵌套埋点（我们在 langfuse_bridge.py 里包了一层优雅降级，没配 Key 自动跳过不报错）
@langfuse_observe(as_type="agent")
def run_booking_agent(user_input):
    register_current_trace()      # 登记当前 trace_id -> 绑定给当前 pytest 用例名
    check_technician_slot(...)    # @langfuse_observe(as_type="tool") 自动成为子 Span
    create_appointment(...)       # @langfuse_observe(as_type="tool") 自动成为子 Span

# 2. 测试结束后按 trace_id 挂回 DeepEval 分数
client.create_score(trace_id=existing_trace_id, name=metric.name, value=score, comment=reason)
client.flush()  # 【必考！】强刷后台异步队列，防止 Pytest 进程退出导致数据丢失
```

> **SDK v5 接入避坑（面试加分！）**：
> - `.env` 配 3 行：`LANGFUSE_PUBLIC_KEY`、`LANGFUSE_SECRET_KEY`、`LANGFUSE_BASE_URL`（注意区分欧洲云 `cloud.langfuse.com` / 美国云 `us.cloud.langfuse.com` / 内网地址；v5 已废弃旧版 `LANGFUSE_HOST`）；
> - v5 全面转向 OpenTelemetry，旧教程的 `client.trace()` 和 v3 的 `start_as_current_span()` 已替换为 `start_as_current_observation(as_type="span")` 和 `score_current_trace()`。

---

## 四、AI 测试工程师必懂的 4 块看板菜单（知道怎么用才显资深）

Langfuse 左侧菜单很多，AI 测试核心聚焦这 4 块（其余如 `Skills` 偏研发、`Users/Topics` 偏运营、`AI Gateway` 偏运维，了解即可）：

1. **Tracing & Scores（排错显微镜 + 成绩单，已实操）**：在 Tracing 展开嵌套瀑布图查错入参（如 `ORD-9526`），右侧直接看 DeepEval 挂回的 `0.00` 分与中文理由；在 Scores 看全局指标明细与趋势。
2. **Datasets & Experiments（版本 A/B 回归核心）**：把线上抓到的典型 Bad Case 一键存进 `Datasets` 沉淀成黄金测试集；每次改 Prompt 或换模型时，用 `Experiments` 在同一份 Dataset 上跑 v1 vs v2，并排对比通过率、均分、P95 延迟和 Token 成本，拿数据决定能否放行上线。
3. **Human annotation（校准 LLM 裁判核心）**：大模型裁判不是 100% 准的。测试同学用人工标注队列抽检争议 Trace 做人工盲标，和 DeepEval 自动打分算人机一致率，反向校准裁判 Prompt。
4. **Evaluators（线上实时抽检器）**：在控制台配置在线评估规则，对线上 10% 真实流量实时跑自动质检，与本地 DeepEval 的“离线 CI 门禁”形成前后双保险。

---

## 五、面试高频追问 & 30 秒演示话术

- **问：接 Langfuse 会拖慢线上接口吗？**
  > 不会。SDK 底层基于异步批处理队列非阻塞上报，完全不卡主线程；只有在 Pytest 这类跑完就退出的短脚本里，才要在末尾调 `client.flush()` 防止最后几条数据来不及发出就丢了。
- **问：线上真实流量怎么形成 LLMOps 持续优化闭环？**
  > 4 步闭环：① 线上请求用 `@observe` 全量录 Trace 瀑布图 → ② 定时拉取慢请求/差评对话 → ③ 喂给 DeepEval 离线跑指标并用 `create_score()` 写回 Langfuse → ④ 把典型 Bad Case 沉淀进 Golden Dataset 合入 CI 回归集，彻底防止同类 Bug 复发。
- **30 秒现场演示话术**：
  > “看这里：先点 **Tracing** 打开一条 `run_booking_agent` 反例，能看到父节点下面挂着工具调用记录，入参清清楚楚写着 `skip_write_tool` 只查没改，顶部直接挂着 DeepEval 回传的 `Tool Correctness 0.50` 和 `Task Completion 0.60`；再点 **Scores**，所有 7 条用例的得分和简体中文裁判理由一目了然，点低分还能直接下钻回对应的多轮对话现场。”
