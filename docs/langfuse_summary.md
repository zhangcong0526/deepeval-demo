# Langfuse 面试极简速背版（考前 5 分钟）

> 完整代码与配置详见 [langfuse_guide.md](langfuse_guide.md)。

## 一、1 分钟定位口播
> “DeepEval 和 Langfuse 不重叠、是黄金搭档：**DeepEval 是阅卷老师（离线打分与 CI 门禁），Langfuse 是行车记录仪 + 成绩单（全链路耗时瀑布图、Token 成本、历史版本趋势）**。我们用 `@observe` 给 Agent 和工具做嵌套埋点，跑完 DeepEval 后把分数和中文理由按 `trace_id` 挂回同一条瀑布图；生产环境直接用 MIT 开源版 Docker/K8s 内网私有化部署，数据不出域。”

## 二、核心数据模型（4 个词）
- **Trace（`trace_id`）**：一次完整请求的唯一总流水号。
- **Span（Observation）**：请求里的每个步骤（Agent 入口、工具调用、RAG 检索），父子嵌套自动画瀑布图。
- **Generation**：专门记录大模型 API 调用的节点，自动统计 Token 与费用。
- **Score**：贴在 `trace_id` 上的评估分值（`name` + `value` + 中文 `comment`）。

## 三、v5 SDK 必背 4 个 API + 3 个环境变量
- **环境变量**：`LANGFUSE_PUBLIC_KEY`、`LANGFUSE_SECRET_KEY`、`LANGFUSE_BASE_URL`（v5 已废弃旧版 `LANGFUSE_HOST`）。
- **`@observe(as_type="agent"/"tool")`**：父子函数加装饰器，基于 OpenTelemetry 自动画嵌套瀑布图，且可做未配 Key 时优雅降级。
- **`get_client().get_current_trace_id()`**：Agent 执行期登记活跃 `trace_id`，绑定到当前 Pytest 用例名。
- **`client.create_score(trace_id=..., name=..., value=..., comment=...)`**：测试结束后把 DeepEval 分数与中文理由精准挂回原 Trace。
- **`client.flush()`**：短生命周期脚本（Pytest）末尾**必调**，强刷后台异步队列防丢数。

## 四、AI 测试必懂 4 块看板菜单
1. **Tracing / Scores**（已实操）：看嵌套子 Span 瀑布图、入参/出参、耗时，以及回挂的中文打分。
2. **Datasets / Experiments**：把线上 Bad Case 沉淀成黄金测试集，对 Prompt v1/v2 做 A/B 回归对比决定能否上线。
3. **Human annotation**：人工标注队列，抽检线上 Trace 做人机一致性校准，验证 LLM 裁判准不准。
4. **Evaluators**：线上实时抽检（如抽 10% 真实流量），与本地 DeepEval 离线门禁形成互补。

## 五、30 秒面试演示路径 & LLMOps 闭环
- **演示路径**：① 打开 **Tracing** 展开 `run_booking_agent` 瀑布图，点开 `cancel_appointment` 子 Span 看错单号 `ORD-9526` 入参，右侧直接看回挂的 `0.00` 分；② 打开 **Scores** 看全局中文理由汇总。
- **生产闭环**：线上 `@observe` 录 Trace → 离线拉异常流跑 DeepEval 打分回写 → Bad Case 沉淀进 Golden Dataset 回归防复发。
