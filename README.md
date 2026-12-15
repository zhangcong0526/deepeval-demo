# DeepEval + Langfuse 大模型评测实战项目（标准配置 SOP 手册）

本项目基于 `uv` + `DeepEval` + `DeepSeek` + `Langfuse`，覆盖 **RAG 防幻觉**、**Agent 工具调用抓 Bug**、**多轮对话记忆** 三大核心评测场景，运行后自动生成**本地中文 HTML 报告**，并可选同步到 **Langfuse 嵌套瀑布图看板**。

> 配套面试讲义（口播大白话 + 图解）：
> - [AI 应用测试面试 10 分钟速背精华版（考前冲刺推荐）](docs/interview_cheatsheet.md)
> - [DeepEval 接入与核心参数讲义（完整代码版）](docs/deepeval_guide.md)
> - [Langfuse 链路追踪与打分回传讲义（完整代码版）](docs/langfuse_guide.md)

---

## 一、项目目录一览

```text
deepeval-demo/
├── .env                         # 【需自行创建】本地真实密钥（已被 .gitignore 忽略，不会入库）
├── .env.example                 # 环境变量模板
├── pyproject.toml               # 依赖清单与 pytest 配置
├── docs/                        # 技术讲义目录（面试复习用）
│   ├── deepeval_guide.md        # DeepEval 接入与参数解读
│   └── langfuse_guide.md        # Langfuse 接入与参数解读
├── reports/
│   └── eval_report.html         # 运行后自动生成的中文可视化评估报告
├── src/deepeval_demo/           # 公共基础层
│   ├── config.py                # 读取 .env 并初始化 DeepSeek 裁判模型
│   ├── templates.py             # 中文裁判理由模板
│   ├── mock_agent.py            # Mock R33 售后预约 Agent（含嵌套追踪与 Bug 注入）
│   ├── langfuse_bridge.py       # Langfuse 嵌套 Trace 与打分回传桥接
│   └── report.py                # 本地 HTML 报告渲染器
└── tests/                       # 评测用例层（共 3 个场景 / 7 个用例）
    ├── conftest.py              # pytest 自动钩子：生成报告 & 同步 Langfuse
    ├── test_r33_rag.py          # 场景 1：R33 排障 RAG（Faithfulness + GEval）
    ├── test_agent_booking.py    # 场景 2：客服预约 Agent（ToolCorrectness + TaskCompletion）
    └── test_tracing_multiturn.py # 场景 3：多轮对话记忆（TurnRelevancy + ConversationalGEval）
```

---

## 二、零基础配置 SOP（照着做 5 分钟跑通）

### 步骤 1：准备基础环境
- **操作系统**：Windows 10/11（PowerShell）或 macOS/Linux。
- **安装 `uv` 包管理器**（如未安装，在 PowerShell 执行）：
  ```powershell
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```
- **验收标准**：重新打开终端，执行 `uv --version` 能正常打印版本号。

---

### 步骤 2：进入项目并安装全部依赖
在项目根目录（`deepeval-demo`）下打开 PowerShell，执行：

```powershell
uv sync
```

- **说明**：`uv` 会自动创建 `.venv` 虚拟环境，并按 `uv.lock` 装齐 `deepeval`、`langfuse`、`portalocker[win32]` 等所有依赖，无需手动 `pip install`。
- **验收标准**：命令退出码为 0，项目根目录下出现 `.venv/` 文件夹。

---

### 步骤 3：获取 DeepSeek API Key（必填，用于裁判打分）
1. 打开 [DeepSeek 开放平台](https://platform.deepseek.com/) 并登录。
2. 左侧菜单进入 **API keys** → 点击 **创建 API key**。
3. 复制生成的 `sk-...` 密钥妥善保存（账户需有少量余额，跑一次全量 7 个用例仅消耗不到 1 分钱）。

---

### 步骤 4：获取 Langfuse API Key（可选，想看云端瀑布图看板才配）
> 如果只想先在本地跑通并看 HTML 报告，**可直接跳过本步**，代码会自动忽略 Langfuse。

1. 打开 [cloud.langfuse.com](https://cloud.langfuse.com) 注册并登录（免费 Hobby 套餐即可）。
2. 新建一个 Project（或进入默认的 `My Project`）。
3. 按 **`Ctrl + K`** 搜索 **`API Keys`**（或左侧滚到底部点 **Settings → API Keys**）→ 点击 **Create new API keys**。
4. 点击弹窗里的 **`Copy .env`** 按钮，复制这 3 行配置（**注意保留页面显示的地区 URL**，不要手改）。

---

### 步骤 5：创建并填写 `.env` 环境变量文件
1. 在项目根目录执行命令复制模板：
   ```powershell
   Copy-Item .env.example .env
   ```
2. 用编辑器打开 `.env`，填入你的真实密钥并保存：
   ```dotenv
   # 必填：DeepSeek 裁判模型配置
   DEEPSEEK_MODEL_NAME=deepseek-chat
   DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
   DEEPSEEK_API_KEY=sk-替换为你自己的DeepSeek密钥

   # 可选：Langfuse 链路追踪配置（不接可保持注释状态）
   LANGFUSE_PUBLIC_KEY=pk-lf-替换为你自己的公钥
   LANGFUSE_SECRET_KEY=sk-lf-替换为你自己的私钥
   LANGFUSE_BASE_URL=https://cloud.langfuse.com
   ```
- **安全红线**：`.env` 已在 `.gitignore` 中被忽略，**绝对不要**把真实密钥提交到 Git 或贴进代码文件。

---

### 步骤 6：运行评测（全量或按场景）
在项目根目录 PowerShell 中运行：

```powershell
# 推荐：一键运行全部 3 个场景（共 7 个用例）
uv run deepeval test run tests/
```

也可以按业务场景单独运行：
```powershell
uv run deepeval test run tests/test_r33_rag.py
uv run deepeval test run tests/test_agent_booking.py
uv run deepeval test run tests/test_tracing_multiturn.py
```

---

### 步骤 7：验收运行结果
1. **查看终端输出**：
   看到以下两行即代表链路全部打通（**3 个正例通过、4 个故意埋雷的反例被裁判成功抓包失败，属于预期结果**）：
   ```text
   HTML 报告已自动生成：...\reports\eval_report.html
   Langfuse 已同步 7 条评测记录与打分
   » Test Results (7 total tests):
      » Pass Rate: 42.86% | Passed: 3 | Failed: 4
   ```
2. **查看本地中文报告**：
   双击或用浏览器打开 `reports/eval_report.html`，可直观查看通过率、Agent 工具调用入参对比（`Tools Called` vs `Expected Tools`）与中文裁判理由。
3. **查看 Langfuse 看板（如已配置步骤 4）**：
   - 打开 Langfuse 左侧 **Observability → Tracing**：点开 `run_booking_agent` 即可看到父子嵌套的 Tool 耗时瀑布图；
   - 打开左侧 **Evaluation → Scores**：即可看到所有 DeepEval 指标得分与中文裁判理由。

---

## 三、常见问题排查（FAQ）

| 现象 / 报错 | 原因 | 解决方法 |
| :--- | :--- | :--- |
| 为什么跑完显示 `4 failed`，退出码是 1？ | 正常现象！本项目刻意设计了 4 个带 Bug 的反例（编造维修动作、传错订单号 `ORD-9526`、漏调写入工具、多轮失忆）来演示“裁判抓包”。 | 只要看到 `Passed: 3 | Failed: 4` 且 3 个 `*_pass` 用例全绿，即代表环境完全正常。 |
| 报错 `AuthenticationError` / `401` | `.env` 中的 `DEEPSEEK_API_KEY` 未填、填错或已吊销。 | 检查 `.env` 文件名是否在根目录（不要多出 `.txt` 后缀），确认 Key 有效且有余额。 |
| 没看到 `Langfuse 已同步 7 条评测记录与打分` | `.env` 中未取消注释 Langfuse 的 3 行配置，或 `LANGFUSE_BASE_URL` 地区不匹配。 | 检查 `.env` 中 `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` / `LANGFUSE_BASE_URL` 是否已取消 `#` 注释。 |
| 提示 `uv` 不是内部或外部命令 | 安装 `uv` 后未重启终端，环境变量未刷新。 | 关闭当前 PowerShell 窗口重新打开即可。 |

---

## 四、目录整洁与文件忽略说明

1. **Git 提交忽略（`.gitignore`）**
   项目已自动忽略 `.env`（防止泄露 API Key）、`.venv/`（虚拟环境）、`reports/`（本地生成的报告）、`.deepeval/` 与 `__pycache__/`，执行 `git add .` 时不会把密钥和缓存提交到仓库。
2. **编辑器侧边栏隐藏与源码跳转（`.vscode/settings.json`）**
   - 已默认绑定 `.venv/Scripts/python.exe` 并开启源码解析，在代码中按 **`Ctrl + 左键`**（或 **`F12`**）即可直接跳进 `deepeval` / `langfuse` 及 `src/` 业务源码；
   - 已通过 `files.exclude` 自动隐藏 `__pycache__`、`*.pyc`、`.pytest_cache`、`.deepeval` 缓存目录；如需在侧边栏隐藏更多文件，直接在 `.vscode/settings.json` 的 `files.exclude` 中追加 `"目录或匹配规则": true` 即可。
