# 通用 WMS AI 接入服务

独立 Python 服务，与现有 .NET 项目物理隔离。目标：**AI 层不绑定任何一家 WMS 的表结构**——换一套 WMS 只改 YAML 和 `.env`，不改 Python 代码。

## 一键启动（Git Bash / Windows）

```bash
# Git Bash
bash bootstrap.sh
```

```bat
:: Windows CMD
bootstrap.bat
```

脚本依次检查 Python、MySQL 3306、`.env`；**按 `.env` 的 LLM 配置决定是否拉起本地 Ollama**（远程 14B 模式会跳过），然后按需启动 uvicorn 8100；最后跑 `/health` + 一条 `/chat` 库存查询 smoke test。
**不会自动建库、不会自动跑 seed**，避免误改数据；建库/导入/造数仍需人工按本文档执行。

## LLM 后端（生产 14B）

生产部署使用 `qwen2.5:14b`，可跑在客户机本地或局域网服务器。只需改 `.env` 三项，代码/脚本不用动：

```env
LLM_BACKEND=ollama
LLM_BASE_URL=http://127.0.0.1:11434   # 客户机本地；远程改服务器 IP
LLM_MODEL=qwen2.5:14b
```

也支持 `LLM_BACKEND=vllm`（OpenAI 兼容 `/v1`，Qwen2.5 需 `--enable-auto-tool-choice --tool-call-parser hermes`）。三项留空则回退到本地 3B。切换后重启服务，`/health` 的 `llm` 段显示实际后端。

**注意**：开发期测试地址（示例内网 IP）不得写入交付配置或文档。启动脚本会读 `LLM_BASE_URL` 判断：远程时不启动也不检查本地 Ollama。

## 一键启动全部服务（推荐，脱离会话）

`bootstrap.sh/.bat` 只负责 Ollama + AI，且进程会随启动会话退出。完整栈请使用本目录的 PowerShell 启动器：它通过 WMI `Win32_Process.Create` 拉起独立的 `launch-service.ps1`，服务父进程是 WMI 宿主而不是当前会话，关掉启动窗口后仍继续运行：

```bat
:: 双击入口（项目根目录或 wms-ai-agent 目录均可）
一键启动.bat
```

```powershell
# 或命令行执行
cd wms-ai-agent
powershell -NoProfile -ExecutionPolicy Bypass -File .\start-all.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\status-all.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\stop-all.ps1
```

- `start-all.ps1`：前置检查（MySQL 3306、python/node/dotnet/npm/curl、后端 DLL、`.env`；仅本地 LLM 模式才要求 ollama），按端口幂等启动服务，远程 LLM 模式下跳过本地 Ollama，健康轮询后打印汇总表。
- `status-all.ps1`：查看四端口、健康检查与记录的 PID。
- `stop-all.ps1`：仅停止 `.start-all.pids` 中记录且命令行匹配的进程（含 `taskkill /T /F` 子进程树），停完清空 PID 文件；不会误杀其它进程。
- 日志：`ollama-11435.log` / `backend-5005.log` / `uvicorn-8100.log` / `frontend-8888.log`（同目录另有 `.err.log`）。
- PID 记录：`.start-all.pids`（JSON，服务名 → PID 列表）。
- 服务端口：Ollama `11435`、后端 `5005`、AI `8100`、前端 `8888`；MySQL `3306` 需已在本机运行，启动器不会自动建库或 seed。

故障排查：先看 `status-all.ps1` 哪一列是 `FAIL`，再看对应日志文件；端口被占用时 `start-all.ps1` 会打印「已运行」并跳过，不会重复启动。健康检查使用 `curl.exe --noproxy '*'` 绕过本机代理。

## 生产环境凭据

`.env` 已被 `.gitignore` 忽略，禁止提交明文凭据。生产环境请用系统环境变量或密钥管理服务注入：

- `DB_ROOT_PASSWORD`：仅用于审计库建表/审批留痕的根账号密码。
- `DB_PASSWORD`：业务库只读账号密码。
- `DB_HOST` / `DB_PORT` / `DB_USER` / `DB_NAME`、`OLLAMA_BASE_URL`、`OLLAMA_MODEL`、`AGENT_MODE` 同理。

本地校验：

```text
$ git check-ignore -v wms-ai-agent/.env
.gitignore:3:wms-ai-agent/.env	wms-ai-agent/.env
```

## 分层

| 层 | 目录 | 职责 |
| --- | --- | --- |
| 标准语义模型 / 端口 | `app/domain/` | Warehouse / Zone / Location / Sku / InventoryItem / StockMovement；`WmsAdapter` 抽象接口 |
| 数据源适配器 | `app/adapters/sql_adapter.py` | 读 YAML 映射 → 生成参数化 SQL → 映射回标准模型；不含具体表名 |
| 只读工具 | `app/tools/` | 27 个只读工具（`/tools` 实测）：基础查询3 + 全菜单1 + 仓储算法3 + 智能算法9 + 平台融合2 + OPC2 + 仿真3 + 盘点核查4；写工具仅占位、未启用 |
| 算法引擎 | `app/algorithms/` | 纯 Python：波次组合、库位分配、货位优化、需求/缺货/补货/调拨/人力/异常/履约/维护/拣货路径；不做 I/O |
| Agent 编排 | `app/agent/` | **固定原生 function calling（AGENT_MODE=native），prompt 降级路径已删除**；不降级、不空结果 |
| 配置 | `config/adapters/*.yaml` | 唯一出现具体表名/列名的地方 |

## 启动

```bash
cd wms-ai-agent
python -m pip install -r requirements.txt      # 或 python -m pip install -e .
cp .env.example .env                           # 按需修改
python -m uvicorn app.main:app --host 127.0.0.1 --port 8100
```

- `GET /health`：DB 与 Ollama 连通状态、当前适配器、工具列表（HTTP 200）
- `GET /tools`：27 个只读工具与 Ollama function calling schema
- `POST /chat`：`{"message": "电机还有多少库存？"}`，也支持三类算法问题：
  - 「帮我给待出库订单组合波次」→ `suggest_waves`
  - 「电机放哪个库位合适？」→ `suggest_locations`
  - 「哪些货位该调整？」→ `suggest_reslot`

所有算法建议均为只读草稿：数据查询走适配器，组合/匹配/排序走纯 Python 引擎，LLM 只做意图识别与解释，不做算术；写操作仍需人工确认后经业务 API 执行。

> 本机注意：Ollama 默认 11434 实例的 `llama-server` 启动失败（exit status 5，CUDA 探测异常）；
> 已用 `CUDA_VISIBLE_DEVICES=-1 OLLAMA_HOST=127.0.0.1:11435 ollama serve` 启动 CPU 实例，`.env` 指向 11435。

## 如何接入一家新 WMS（三步）

1. `cp config/adapters/admin_net_wms.yaml config/adapters/<new_name>.yaml`；
   改 `name`、`database`、`tables.*`、`columns.*`、`joins.*`、`derived.available_qty`（口径不同时）。
   可参考 `config/adapters/example_other_wms.yaml`（表名已改成 `t_*` 的示例）。
2. 在 `.env` 中把 `ACTIVE_ADAPTER=<new_name>`，并填好 `DB_HOST/DB_PORT/DB_USER/DB_PASSWORD/DB_NAME`。
3. 重启服务，访问 `/health` 确认 `adapter` 与 `db.ok`；`/chat` 无需改代码即可工作。

字段口径不同时只改 YAML 的 `derived`、`joins`、`where`；新增查询也只在 YAML 的 `queries` 加一段。
Python 代码中不存在任何具体表名，可用 `python -m pytest tests/test_architecture.py` 验证。

## 模拟数据（可回滚）

```bash
python scripts/seed_mock_data.py     # 先备份 7 张表为 *_bak_20261207，再写入保留 ID 段数据
python scripts/clear_mock_data.py    # 删除保留 ID 段数据并移除 ai_carrier_code 列
```

新增行 ID 全部落在 `[990000000000000, 990999999999999]`，用 `AI-SEED-20261207` 标记，
不覆盖原始导入数据。备份表不会被清理脚本删除，便于人工复核。

## 测试

```bash
python -m pytest -q
```

## 不降级策略

- `AGENT_MODE=native`，Orchestrator 已删除 prompt fallback；首轮未触发工具时仅做一次原生 function calling 重试。
- 9 类智能能力基于真实数据给出具体数字/编码/建议；数据不足时明确为空并给出原因，不返回 0 或伪建议。seed 脚本仅用于开发/演示，不属于生产数据来源。
- 所有工具只读；写操作占位保持禁用，任何建议需人工确认后经业务 API 执行。
