# G-1~G-5 现场验收执行 SOP

> 本目录是**现场验收执行包**，只提供可执行命令、证据模板与预检工具；**不包含任何现场数据或代签结果**。
> 唯一放行真源：`config/release_gate.json` + `GET /release-gate`；`release_allowed` 仅在 G-1~G-5 全部由对应角色人工签字且机器证据校验通过后才为 `true`（`scripts/attest_g5_to_release_gate.py` 明确禁止代签 `status/signed_by/signed_at`）。
> **禁止事项**：AI 侧自编候选池/回放样本冒充现场验收；用离线 stub / 合成压测 PASS 替代现场数据；代填签字人姓名、签字时间或 `evidence_ref`；先抽样后补 salt。

## 0. 启动前预检（任何现场角色均可执行）

```bash
cd wms-ai-agent
python acceptance/run_preflight.py
```

输出 `acceptance/preflight_report.json`（默认仅预览、不写 `release_gate.json`）。确认：
- `release_allowed=false`、`blockers=["G-1","G-2","G-3","G-4","G-5"]`、`machine_blocker_ids=[]`（**已移除打包新鲜度门禁，不再检查一键包**）；
- 各证据模板齐备；`acceptance/evidence/` 下不存在 AI 自编样本；
- `evidence_hash_checks` 逐门禁可见；未绑定 `evidence_sha256` 的门禁列在 `evidence_hash_unverified_gates`，本地可读证据一旦被篡改即自动降回 BLOCKED。
- 若现场已提供真实 `candidate_pool.json` + `sampling_log.json`，附加 `--g5-candidate/--g5-log/--g5-report` 做 G-5 抽样复算（见第 5 步）。

## 1. G-1｜单账号知情接受 / 审计列拆分

- **责任角色**：客户信息安全/合规负责人（+ WMS 后端负责人，若选择物理列拆分路径）。
- **二选一路径**：
  - A（本期单账号口径）：客户书面知情接受 `approval_identity_trust=unverified_claimed_only`、`WMS_API_TOKEN` 服务账号令牌、操作人自述不可验证 + 审计留痕；填写 `G1_signoff_template.md`。
  - B（多账号升级）：WMS 后端审计表物理拆分 `approver_claimed` / `approver_verified` 并由独立账号写入；提交 schema 变更脚本 + 独立账号联调记录。注意：一旦切换 `WMS_AUTH_MODE=multi_account`，M-1 恒 BLOCKED，签字不可替代。
- **回填**：由客户/项目经理按受控归档路径填写 `config/release_gate.json` 中 G-1 的 `status=SIGNED`/`signed_by`/`signed_at`/`evidence_ref`，文档签字栏与 `evidence_ref` 指向同一受控文件。
- **证据模板**：`G1_signoff_template.md`。

## 2. G-2｜addWave / issue / createTask 后端唯一键

- **责任角色**：WMS 后端负责人 + 客户代表。
- **前置**：AI 侧 `api.execution_requires_backend_idempotency=false` 维持 fail-closed；**不得仅凭 `api.idempotency.enabled=true` 宣称全端点幂等**（仅 `wmsAiExecution.create` 已落地）。
- **现场动作**：在 WMS 后端为三端点登记唯一键，按 `G2_backend_idempotency_evidence_template.md` 完成双实例并发 / 重启重放联调并出具报告；确认就绪后方可将 `api.execution_requires_backend_idempotency` 设 `true`。若客户选择保持 `false`，须在 G-2 签字接受多实例重复下发风险。
- **AI 侧逐次知情缓解（不替代后端唯一键）**：保持 `false` 期间，审批涉及 `wmsWave.addWave` / `wmsWave.issue` / `wmsRack3D.createTask` 的建议时，每次 `POST /suggestions/{id}/approve` 必须在 `risk_acknowledgement` 填写「我已知晓本次下发可能重复」，否则 400 拒绝；审批请求的 `X-Request-ID` / 客户端 IP / User-Agent / 时间戳 / `suggestion_id` 会话指纹写入 `approval_log.detail_json`（不验证身份，仅供争议交叉比对）。
- **证据模板**：`G2_backend_idempotency_evidence_template.md`。

## 3. G-3｜≥20 条真实任务回放与现场标定

- **责任角色**：现场立库工程师（+ 业务专家）。
- **通过标准**：≥20 条真实任务，平均绝对误差 ≤30% 且无单项 >100%；物理约束 `blocking` 与 `asrs_3d` 系数（`vertical_weight` / `layer_height_units` / `layer_direction`）经现场实测确认。
- **闭环回写前置 SOP**（不可自动标定）：见 `docs/现场验收checklist.md` §14.4.2 六步人工评审，命令：
  ```bash
  python scripts/import_closure_feedback.py --readiness --out data/closure_feedback.jsonl --report data/closure_feedback_readiness.json
  ```
  必须 `ok=true`、`next_action.action=ready_for_manual_calibration_review`、4 个消费者 `remaining_samples=0`，方可人工评审并签字。
- **证据模板**：`G3_replay_template.json`（空模板，现场逐条填入真实预测/实测值）。

## 4. G-4｜≥8 周真实历史回测 + 55 项假设逐项签字

- **责任角色**：客户业务专家。
- **通过标准**：≥8 周连续真实历史回测（非本地 14 天样例）；`docs/算法假设与业务确认清单.md` 未签项逐项签字，含 `total_urgent` 大单量权重、SAVINGS 保留正当性、物料命名规范与层号方向。
- **证据模板**：`G4_backtest_signoff_template.md`。

## 5. G-5｜可复现抽样 + ≥100 条真实问法盲评

- **责任角色**：客户业务专家（盲评人须非算法工程师）+ 独立复核人（如触发短间隔警示）。
- **严禁**：AI 侧自编样本；先抽样后补 salt；用「专家说随机」备忘录代替抽样日志。
- **现场顺序**：
  1. 从真实工单/对话日志导出候选池 `candidate_pool.json`（`log_id` + `layer`），记录导出时间与文件 SHA-256；
  2. **导出后**运行 `python scripts/verify_g5_sampling.py --emit-salt` 生成 CSPRNG salt 并立即冻结；
  3. 以 `config/g5_sampling_log.template.json` 为模板填写 `sampling_log.json`（含 `sampling_started_at`、`log_written_at`、抽样人与复核人及时间、≥100 条 `selected_log_ids`：general ≥70 + injection_keyword ≥30）；
  4. 复算：`python scripts/verify_g5_sampling.py --candidate candidate_pool.json --log sampling_log.json --report g5_sampling_verify.json`，须 `ok=true`；
  5. 机器证据回填（**不代签**）：`python scripts/attest_g5_to_release_gate.py --report g5_sampling_verify.json --sampling-log sampling_log.json --apply`；回填后 `release_allowed` 仍为 `false`，须人工签齐 `status=SIGNED`/`signed_by`/`signed_at` 且 `g5_verify_ok=true`；
  6. 盲评 ≥100 条，误拦率 = 被错误拒答或错误路由导致答案错误/缺失的正常问法数 ÷ 正常问法总数 ≤5%；降级到确定性渲染但答案正确、或专家确认合理澄清不计入误拦；**正常问法须分层统计，其中 WMS 中英混合术语问法（SKU、order_no、status、wave、AUTO/SAVINGS 等与中文业务词混排）不少于 20 条**，单独列示该层误拦率，避免总体误拦率掩盖术语混合场景；
  7. 若 `g5_recheck_advised=true`（`<60s` 短间隔 informational 警示），签字人须填 `g5_independent_recheck_by` 并在签字栏声明已阅读警示并完成独立复核。
- **能力边界**：`verify_g5_sampling.py` 只校验抽样可复算、不校验抽样意图；必要时须独立方交叉抽样复核。若坚持人工挑选，标 `sampling_method=expert_selected`，样本仅作回归用例、不得推断总体误拦率且 G-5 不得判通过。
- **证据模板**：`G5_blind_review_template.md`。

## 6. 签字与放行核对

1. 五道门禁的 `evidence_ref` 统一指向受控归档路径，纸质/电子签字栏与 `config/release_gate.json` 引用同一路径（见 `docs/现场验收checklist.md` 第 15 节与签字栏）。若证据文件本机可读，建议填写 `evidence_sha256`（SHA-256；多文件用 `{"文件名":"SHA-256"}` 逐份覆盖）：一旦绑定，`GET /release-gate` 每次重算全部路径比对，篡改、覆盖不全或哈希格式错误即自动降回 BLOCKED（`EVIDENCE_TAMPERED` / `EVIDENCE_HASH_SCOPE_INCOMPLETE` / `EVIDENCE_SHA256_MALFORMED`）；未绑定哈希或受控归档路径本机不可读时列入 `evidence_hash_unverified_gates` 并标注 `CONTROLLED_ARCHIVE_UNREADABLE`，由现场核对受控原件，不得伪称已校验哈希。
2. 现场证据哈希若要驱动 `forecast.global_decision_usable` 从 `false` 翻转为 `true`，须另填 `config/decision_usable_attestation.json`（绑定 G-3/G-4 签字证据哈希与回放报告哈希），且回放报告须含 `wmape_pct`/`mape_pct`/`sample_size`/`skus_covered`/`holdout_labels`/`min_samples_per_metric_met` 并满足 `sample_size >= 30`，否则 CI `check_algorithm_contract.py` 直接拒绝（哈希防篡改，不防空洞报告）。
3. 在线策略健康观测（`WMS_STRATEGY_HEALTH_LOG`）若为不同基线版本/哈希的批次，须带 `baseline_version` 或 `baseline_hash`；切换基线后连续劣化计数从新基线重置，防止跨基线误判。
4. 完成后运行：
   ```bash
   python -c "from app.release_gate import load_release_gate; import json; print(json.dumps(load_release_gate(), ensure_ascii=False, indent=2))"
   ```
   确认 `release_allowed=true` 且 `blockers=[]`。
5. 其余非 G 门禁项（55 项假设逐项确认、FE-DEBT-1 人工签收、TS7 复跑等）按各自清单独立完成，不得混入 G-1~G-5 机器判定。

## 7. 在线运行期信号（G-5 周度复核输入）

- 注入拒答只记录脱敏指纹（SHA-256 + 命中类别 + 时间）至 `config/shadow_blocklist.jsonl`，不存原文；现场工程师每周调用 `intent_router.shadow_blocklist_stats()` 抽样复核误拦，结果回写 G-5 盲评指标与策略迭代记录。
- 策略推荐出口挂 `strategy_health_guard`：仅在真实批次观测（不得写入 `synthetic_stress_test` 样本）连续 ≥2 批劣化 >10% 时强制降级；无真实观测时标注 `INSUFFICIENT_REAL_OBSERVATIONS`，不得宣称在线监控已验证。
