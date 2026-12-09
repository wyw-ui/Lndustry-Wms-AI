# AI 执行闭环链路核查报告

> 生成时间：2026年12月09日 15时40分00秒
>
> 核查目标：回答用户提出的问题——"WMS 里功能可能是关联的，点击一个按钮后另一个表单出现数据然后再可以点击；AI 点击执行后到底跟后端对接到哪一层？"

---

## 一、结论先行

1. **WMS 本身就是分阶段链式业务**：入库预约 → 入库单 → 收货 → 质检 → 上架任务 → 设备任务 → 库存；出库预约 → 出库单 → 波次/出库任务 → 拣货 → 复核包装 → 正式出库。每个阶段由不同页面/表单承载，**上一个按钮生成下一张单据或任务**，下一张单据出现后才有新的按钮。

2. **AI 的"确认执行"负责生成下一阶段单据/任务，后续步骤已在 AI 内做成了可点击的"下一步向导"**：
   - 波次建议：建波 + 下发，生成出库任务（拣货任务）；
   - 库位/移库建议：生成设备任务（入库任务或移库任务）；
   - 其余 9 类建议：生成 AI 执行工单，状态为待处理。

   执行成功后 AI 会自动弹出执行留痕，展示业务链进度和"下一步"按钮。用户不需要跳到 WMS 各个页面找按钮，直接在这个弹窗里一路点下去即可走完拣货、复核包装、复核、打包、正式出库，或设备任务下发与完成。

   **边界**：实收数量、实拣数量、复核数量、包裹数量、差异原因、托盘编码必须由用户录入，AI 不代填；设备完成依赖真实设备回报或人工现场确认。

3. **不能把整条链自动串完**。原因不是技术做不到，而是中间多个环节必须由人或设备录入真实数据：实收数量、合格/不合格数量、实拣数量、复核数量、包裹数量、差异原因、设备回报、托盘编码。AI 自动填这些数字属于业务造假风险。

4. **最新融合工具 `wms_recommend_putaway` / `wms_recommend_pick` 目前没有"确认执行"按钮**，且返回字段是中文业务列名（`最终上架库位` / `最终拣货库位`），与现有 `executeLocation()` 期待的 `location_code` + `container_code` 不匹配，不能直接复用。

5. 因此产品表述必须统一为：**"AI 生成下一阶段单据/任务并登记留痕，后续业务在对应 WMS 页面完成"**，而不是"一键完成"。

---

## 二、WMS 真实按钮链（逐段证据）

### 2.1 入库链

| 步骤 | 页面 | 按钮 | 调用接口 | 状态/生成物 | 关键输入 |
|---|---|---|---|---|---|
| 1 | `inbound/reserve/index.vue` | 审核 | `wmsInboundReserveApi.approve` | 待审核 → 已通过 | 无 |
| 2 | `inbound/reserve/index.vue` | 开始入库 | `wmsInboundReserveApi.startInbound` | 已通过 → 已转入库单；**后端同步生成入库单**，预约明细平移为入库单明细 | 无；前端弹窗提示跳转入库单继续收货 |
| 3 | `inbound/order/component/receiveDialog.vue` | 提交收货 | `wmsInboundOrderApi.receive` | 需质检 → **生成质检单**；不需质检 → **生成上架任务** | 每条明细实收数量、批次号、SN；SN 物料未录入由后端自动取号 |
| 4 | `inbound/qc/component/qcSubmitDialog.vue` | 提交质检 | `wmsQcOrderApi.submit` | **生成上架任务** | 每条明细合格数量、不合格数量、不合格处理方式 |
| 5 | `inbound/putaway/component/putawayIssueDialog.vue` | 确认上架并下发设备任务 | `wmsPutawayTaskApi.issue` | 后端二次校验、拆分明细、**创建库位设备任务** | 每条明细分配库位和数量（合计必须等于上架数量）、上架执行人 |
| 6 | `workbench/task/component/taskStartDialog.vue` | 下发 | `wmsTaskApi.startDispatch` / `clearPalletForInbound` | 任务下发；必要时先创建移库前置任务 | 入库托盘编码；必要时选移库目标库位 |
| 7 | `workbench/task/index.vue` / 3D 页 | 完成 / 修改完成 | `wmsTaskApi.finish` / `wmsRack3DApi.completeTask` | **库存、库位状态发生实际变化** | 设备回报；3D 页 demo 模式只改前端状态不写库 |

代码证据：

```ts
// inbound/reserve/index.vue:174-189
// 开始入库：已通过 → 已转入库单，后端同步生成入库单（预约明细平移为入库单明细）
const startInbound = async (row: any) => {
    await wmsInboundReserveApi.startInbound(row.id);
    ...
    await ElMessageBox.confirm('已生成入库单，是否跳转到入库单页面继续收货？', ...);
};
```

```ts
// inbound/order/component/receiveDialog.vue:169-170
ElMessage.success(state.order.needQc ? '收货提交成功，已生成质检单' : '收货提交成功，已生成上架任务');
```

```ts
// inbound/putaway/component/putawayIssueDialog.vue:227-228
ElMessage.success('已创建库位设备任务，请在任务中心下发并执行');
```

这说明 WMS 自己就把"创建设备任务"和"下发并执行"明确分成两步。

### 2.2 出库链

| 步骤 | 页面 | 按钮 | 调用接口 | 状态/生成物 | 关键输入 |
|---|---|---|---|---|---|
| 1 | `outbound/reserve/index.vue` | 审核 | `wmsOutboundReserveApi.approve` | 预约审核通过 | 无 |
| 2 | `outbound/order/index.vue` | 审核 | `wmsOutboundOrderApi.approve` | 待审核 → 已审核；后端做可用库存预检 | 无 |
| 3a | `outbound/order/index.vue` | 出库任务 | `wmsWaveApi.issueByOrder` | **直接生成出库设备任务**，不建波次；设备完成时后端按订单锚点激活拣货任务 | 推荐货源或手动 contentId+qty |
| 3b | `outbound/wave/index.vue` | 出库任务 | `wmsWaveApi.issue` | 波次 → 生成出库任务 | 推荐货源或手动 contentId+qty |
| 4 | `outbound/pick/component/pickWorkDialog.vue` | 提交拣货 | `wmsPickTaskApi.submitPick` | 拣货数据写入，可结案 | 拣货员、每行实拣数量、是否短拣 |
| 5 | `outbound/pick/index.vue` | 确认复核包装 | `wmsPickTaskApi.confirm` | **生成复核包装单**，后端按出库订单幂等 | 无 |
| 6 | `outbound/recheck/index.vue` | 开始复核 | `wmsRecheckOrderApi.start` | 复核中 | 复核员 |
| 7 | `outbound/recheck/component/recheckQtyDialog.vue` | 录入复核 | `wmsRecheckOrderApi.saveRecheckQty` | 复核数量写入 | 每行复核数量 |
| 8 | `outbound/recheck/component/packageDialog.vue` | 录入打包 | `wmsRecheckOrderApi.savePackage` | 包裹信息写入 | 包裹数量 |
| 9 | `outbound/recheck/component/recheckDetailDrawer.vue` | 确认正式出库 | `wmsRecheckOrderApi.ship` | 流转到"已出库" | 短拣缺口/复核差异必须填原因 |

代码证据：

```ts
// outbound/pick/index.vue:98-103
// 确认生成复核包装：任务完成后才创建，重复确认由后端按出库订单幂等
const confirmPick = async (row: any) => {
    await wmsPickTaskApi.confirm(row.id);
    ElMessage.success('已生成复核包装单');
};
```

```ts
// outbound/recheck/component/recheckDetailDrawer.vue:73-75
// 差异守卫：短拣缺口（应收>实拣）或复核差异（实拣>复核）时必须填写原因
```

这条链上，AI 最多安全走到第 3 步（生成出库任务）。第 4 步起的实拣数量、复核数量、包裹数量、差异原因都属于必须由人确认的真实业务数据。

### 2.3 设备任务链

`wmsRack3DApi.createTask`（创建，status 0/1）→ `wmsTaskApi.startDispatch`（下发，status 2）→ 设备回报 → `wmsRack3DApi.completeTask` 或 `wmsTaskApi.finish`（status 4，库存/库位变化）。

`rack3d/index.vue` 明确区分真实模式与 demo 模式：demo 模式只改前端动画状态，不写库。AI 执行不能依赖 demo 模式判断"已完成"。

---

## 三、AI 当前到底执行到哪一层

| 建议类型 | 前端执行函数 | 真实调用的 WMS 接口 | 生成物 | WMS 后续阶段 | 当前是否自动串联 |
|---|---|---|---|---|---|
| `suggest_waves` | `executeWave` | `wmsWaveApi.addWave` + `wmsWaveApi.issue` | 波次 + 出库任务 | 拣货 → 确认复核包装 → 复核 → 打包 → 正式出库 | 是，通过留痕弹窗内的下一步向导继续 |
| `suggest_locations` | `executeLocation` | `wmsRack3DApi.createTask(optType:'In')` | 入库设备任务 | 任务下发 → 设备执行 → 完成 → 库存变化 | 是，通过向导下发并完成 |
| `suggest_reslot` | `executeReslot` | `wmsRack3DApi.createTask(optType:'Move')` | 移库设备任务 | 任务下发 → 设备执行 → 完成 → 库位变化 | 是，通过向导下发并完成 |
| 其余 9 类 | `executeAiOrder` | `wmsAiExecutionApi.create` | AI 执行工单（待处理） | 业务人员按工单执行 | 否，停在"工单已创建" |
| `wms_recommend_putaway` | `executeAiOrder` | `wmsAiExecutionApi.create` + 向导调用 `wmsInboundOrder.receive` / `wmsPutawayTask.issue` | 上架库位执行单 + 按最终库位生成设备任务 | 设备任务下发 → 设备执行 → 完成 → 库位变化 | 是，通过向导按最终库位下发 |
| `wms_recommend_pick` | `executeAiOrder` | `wmsAiExecutionApi.create` + 向导调用 `wmsWave.issue` / `wmsWave.issueByOrder` | 拣货货源执行单 + 按最终货源生成出库任务 | 拣货 → 复核包装 → 正式出库 | 是，通过向导按最终货源下发 |

现有代码里的提示语本身是诚实：

```ts
// executeAiOrder
message: `已创建${meta.title} ${orderNo}（待处理，需业务人员按单执行）`;
```

但 `executeWave` 的 `message` 是"已创建波次 xxx 并下发拣货任务"，客户容易把"下发拣货任务"理解成"出库已完成"，需要补充下一阶段说明。

---

## 四、闭环边界矩阵（核心结论）

| 环节 | 是否可 AI 自动串联 | 原因 |
|---|---|---|
| 预约审核 | 可（需明确授权） | 纯状态流转，无真实数量输入；已有库存预检兜底 |
| 订单审核 | 可（需明确授权） | 后端做可用库存预检，失败会阻断 |
| 建波 + 下发 | 已实现 | `addWave` + `issue`，后端有货源校验 |
| 创建设备任务 | 已实现 | `createTask`，后端校验库位状态/承载 |
| 设备任务下发 | 谨慎 | 入库任务需托盘编码，可能还需前置移库任务 |
| 收货实收数量 | **禁止自动** | 必须由收货员按实物录入 |
| 质检合格/不合格数量 | **禁止自动** | 必须由质检员按实物判定 |
| 拣货实拣数量 | **禁止自动** | 必须由拣货员按实物录入 |
| 复核数量 | **禁止自动** | 必须由复核员核对 |
| 包裹数量 | **禁止自动** | 必须由打包人员录入 |
| 差异原因 | **禁止自动** | 合规留痕，必须人工填写 |
| 正式出库 | **禁止自动** | 影响库存和财务口径，必须人工确认 |
| 设备完成回报 | **禁止自动** | 依赖真实设备或人工现场确认；3D demo 不写库 |

**产品口径**：AI 负责"建议 + 生成下一阶段单据/任务 + 留痕"，不负责替人完成实物作业和财务口径动作。

---

## 五、待补缺口与建议

### 5.1 已完成：AI 内直接显示并点击"下一步"

用户明确要求"AI 直接提示并显示下一步，用户不用去各个地方点击"。已实现：

- 执行成功后**自动打开执行留痕弹窗**；
- 弹窗内展示业务链进度条，区分已完成步骤与当前步骤；
- 当前步骤直接显示"下一步：xxx"按钮；
- 点击后弹出对应表单，用户录入**真实数据**后调用 WMS 接口；
- 每步完成自动推进到下一步，进度写入本地留痕并持久化。

**波次链**：建波并下发（已完成）→ 提交拣货 → 确认复核包装 → 开始复核 → 录入复核数量 → 录入打包 → 正式出库。

**设备任务链**：创建任务（已完成）→ 下发任务 → 完成任务。

**安全边界**：实拣数量、复核数量、包裹数量、差异原因、托盘编码、复核员/拣货员全部由用户在弹窗内录入，AI 不自动填写；系统只负责把用户录入的值通过真实 WMS 接口提交。

代码位置：`Web/src/views/wms/aiCopilot/index.vue`
- `CHAIN_DEFS`：两条业务链的步骤定义
- `chainFor()` / `ensureChain()` / `persistChain()`：链路进度推断与持久化
- `openNextStep()`：按步骤加载单据明细（拣货任务明细、复核单明细、任务下发预检）
- `submitNextStep()`：按步骤调用真实 WMS 接口

### 5.2 已完成：最终推荐落到真实执行字段

融合工具在中文展示字段之外，同时输出机器可读字段，展示答案不再出现英文标识：

| 工具 | 机器可读字段 | 用途 |
|---|---|---|
| `wms_recommend_putaway` | `inbound_detail_id`、`sku_id`、`location_id`、`location_code`、`alloc_qty`、`batch_no`、`container_code`、`strategy_code` | 向导提交收货后，把最终库位组装成 `wmsPutawayTask.issue` 的 `allocations` |
| `wms_recommend_pick` | `order_id`、`order_detail_id`、`sku_id`、`location_id`、`location_code`、`container_code`、`batch_no`、`alloc_qty`、`need_qty`、`strategy_code` | 向导用 `wmsWave.manualSources` 反查 `contentId`，把最终货源组装成 `wmsWave.issue` / `issueByOrder` 的 `manualSources` |

执行口径：
- 最终推荐工具本身仍是只读，不直接写业务库；
- 点击"确认执行"先创建 AI 执行工单并登记留痕，再在留痕弹窗里按最终推荐继续；
- 上架链加入"提交收货 → 需质检时质检 → 按最终推荐上架 → 下发设备任务 → 完成上架"；
- 出库链加入"按最终推荐创建出库任务 → 提交拣货 → 确认复核包装 → 复核 → 打包 → 正式出库"；
- 数量、库位、装载行以 WMS 后端二次校验为准；校验不通过时拒绝下发，不静默回退到另一套算法。

### 5.3 不建议做：全链路自动串完

即使技术上可以依次调用 `receive → qc.submit → putaway.issue → task.start → task.finish → pick.submit → recheck.start → ship`，也不应该做。中间任何一步的真实数量、差异原因由 AI 生成，都会造成账实不符和审计风险。

### 5.4 文档与测评口径

测评时须明确区分三个层次，不能混用：
1. AI 审计"批准"（默认 `audit_only`，只推进审计状态，不写业务库）；
2. 前端"确认执行"（真实写 WMS，生成下一阶段单据/任务）；
3. 业务"彻底结束"（WMS 后续阶段 + 实物作业 + 设备回报）。

---

## 六、代码证据索引

| 文件 | 关键位置 | 说明 |
|---|---|---|
| `Web/src/views/wms/inbound/reserve/index.vue` | 174-189 | 开始入库生成入库单 |
| `Web/src/views/wms/inbound/order/component/receiveDialog.vue` | 159-171 | 收货生成质检单或上架任务 |
| `Web/src/views/wms/inbound/qc/component/qcSubmitDialog.vue` | 170-184 | 提交质检 |
| `Web/src/views/wms/inbound/putaway/component/putawayIssueDialog.vue` | 200-232 | 上架创建设备任务 |
| `Web/src/views/wms/outbound/order/index.vue` | 154-211 | 审核 + 直发出库任务 |
| `Web/src/views/wms/outbound/wave/index.vue` | 156-184 | 波次下发 |
| `Web/src/views/wms/outbound/pick/index.vue` | 98-103 | 生成复核包装单 |
| `Web/src/views/wms/outbound/recheck/component/recheckDetailDrawer.vue` | 73-102 | 正式出库 + 差异守卫 |
| `Web/src/views/wms/workbench/task/component/taskStartDialog.vue` | 139-169 | 任务下发与前置移库 |
| `Web/src/views/wms/aiCopilot/index.vue` | 504-510, 1816-1851, 1949-2110 | AI 执行入口与分支 |
| `wms-ai-agent/app/tools/wms_backend_tools.py` | 150-216, 271-354 | 融合最终推荐字段 |
| `wms-ai-agent/config/execution.yaml` | `mode: audit_only` | AI 审计默认不写业务库 |

---

## 七、真实点击验证尝试与"后台自动波次竞态"发现（2026-12-09）

### 7.1 本次尝试目标

拿一条真实波次，从 AI"确认执行"开始把 7 步在前端真实点击走完（用户选择"启动前端真实点击 + 走完含正式出库"）。

### 7.2 环境与数据准备（均已完成）

- 前端 8888（vite dev server，自动加载最新代码）、后端 5005、AI 服务 8100（14B）全部在线。
- 浏览器：Edge 已登录超级管理员，AI Copilot 页面正常，建议中心 50 条。
- 备份：`backups/biz_before.sql`（370KB）+ `backups/audit_before.sql`（180KB）。
- 用 AI-ORD-001/002/003 三张测试单：提为已审核(status=2)、补 3 条可拣装载行（测试 SKU 201/202/203）、创建建议 #450（suggest_waves，pending）。

### 7.3 关键发现：后台自动波次任务抢占

准备数据后，三单**没有等来 AI 点击，就被后台自动建波了**：

```
16:44:00  波次 BC-20261209-0002 (879168054677573) auto_flag=1, create_user_id=NULL
16:47:xx  波次 BC-20261209-0003 (879168791658565) auto_flag=1, create_user_id=NULL
```

根因（代码证据）：
- `Admin.NET/Wms.Application/Job/WmsWaveAutoJob.cs:10-11`：`[Minutely(TriggerId="trigger_wms_outbound_wave_auto")]`——**每分钟**扫描一次。
- `WmsWaveAutoJob.cs:25`：`IsAutoEnabledAsync()` 读开关 `wms_outbound_wave_auto_enabled=true`（`admin_wms.sys_config` id=1300000000241）。
- `WmsWaveAutoService.cs:48/63`：审核后 + 定时补偿都会把"已审核未入波"订单自动成波。

**这是真实的竞态**：AI 波次建议"确认执行"的业务键解析（`resolveOrderIds`）要求订单 status=2（已审核未入波），而后台自动任务以每分钟频率抢先把同一批订单变成 status=3（已加波次）。一旦被抢先，前端"确认执行"会因状态不符被后端拒绝——这是符合预期的防御，不是 bug，但会让用户看到"可确认却点不动"的困惑。

### 7.4 按用户指令的处置

用户明确指令：**"后台先一步入波了就删掉这个 AI 任务，不要动后台"**。已执行：

1. 恢复后台自动波次开关 `wms_outbound_wave_auto_enabled=true`（撤销本次验证中临时改成 false 的改动）；
2. 删掉 AI 建议 #450 及其 1 条审批日志（AI 侧任务清零）；
3. 后台波次 `BC-20261209-0003` 与三单 status=3 保持原样，**未做任何改动**。

### 7.5 结论与产品建议

- 本次**7 步浏览器点击未实际走完**：第 1 步"确认执行"的前置条件（已审核未入波订单）已被后台正常业务占用，强行验证会与后台自动任务竞态，且会产生不可逆出库。按用户指令选择删 AI 任务、不动后台。
- **产品改进项已落地**：不再依赖用户刷新，已上线"建议时效主动巡检器"（见第八节）——后台先入波时 AI 自动把对应 pending 建议置为 rejected 并留痕，用户不会再看到"可确认却点不动"的僵尸建议。
- 上一轮已实现的"下一步向导"代码本身通过前端构建验证；7 步端到端点击验证因本次竞态未完成，待后续在关闭自动波次的隔离测试环境再做。

---

## 八、建议时效主动巡检（解决"不能被动等人刷新"）

### 8.1 需求与边界

用户反馈：**"如果我们也要经常检查任务是否自动入波了，不能被动等人刷新。"**

处理原则（延续 7.4 指令）：

- **只读业务库**：查 `wms_outbound_order` 的 `status / wave_id`，绝不改后台订单或波次；
- **只写审计库**：过期建议 `pending → rejected`，并写 `ai_approval_log`（`action=reject`，`actor=ai-staleness-sweeper`）；
- **后台先入波时删 AI 任务，不动后台**；
- 与人工审批共用状态机与 `FOR UPDATE` 行锁：若用户正在审批/执行，巡检的 `reject` 会抛 `AuditConflict`，记为单条错误，绝不覆盖人工结果。

### 8.2 判定口径

从建议 `content.data[].order_numbers` 提取订单号（兼容 `orderNumbers` / `order_nos` 与 JSON 字符串），逐单查业务库：

| 订单当前状态 | wave_id | 判定 |
|---|---|---|
| 2（已审核未入波） | 空 | 仍可成波 → 建议保持 pending |
| 3（已加波次） | 非空 | 后台已先处理 → 建议失效 |
| 1/4/5/6/9/0 | 任意 | 状态已推进 → 建议失效 |
| 查无此单 | — | 建议失效 |

只要**任意一条**订单失效，整条建议失效（一条波次建议对应一组订单，部分入波即无法整体执行）。

### 8.3 代码位置

| 文件 | 内容 |
|---|---|
| `wms-ai-agent/app/audit/staleness.py` | `SweepConfig`（env 配置）、`extract_order_numbers()`、`decide_stale()`（纯函数）、`StalenessSweeper.sweep_once()` |
| `wms-ai-agent/app/main.py` | `lifespan()` 启动即巡检一次 + `asyncio.create_task(_suggestion_sweep_loop())` 每 60 秒巡检；shutdown 取消任务；`POST /suggestions/sweep` 手动端点；`/health` 暴露 `suggestion_sweep` 状态 |
| `wms-ai-agent/tests/test_staleness.py` | 9 个纯逻辑单测：字段提取、状态判定、缺单判定、SQL 参数化、适配器表名来源、单条失败隔离、非法标识符拦截 |
| `wms-ai-agent/.env` / `.env.example` | 4 个巡检开关 |

关键实现（表名/列名全部来自 adapter YAML，Python 不写物理表）：

```python
def decide_stale(order_rows, actionable_status=2) -> tuple[bool, str]:
    for row in order_rows:
        if status_int == actionable_status and not wave_id:
            actionable.append(no)
        else:
            blockers.append(f"{no}：{STATUS_LABELS.get(status_int, ...)}（波次{wave_id}）")
    if blockers:
        return True, "订单已被后台处理或不存在，建议失效：" + "；".join(blockers)
    return False, ""
```

```python
class StalenessSweeper:
    def sweep_once(self):
        pending = self.store.list("pending", self.config.lookback_limit)
        candidates = [s for s in pending if s.get("suggestion_type") == "suggest_waves"]
        for suggestion in candidates:
            numbers = extract_order_numbers(suggestion.get("content"))
            rows = self._query_orders(numbers)   # 参数化 IN 查询，只读
            stale, reason = decide_stale([*rows, *missing], self.config.actionable_status)
            if stale:
                self.store.reject(sid, ACTOR, reason)  # 状态机 + 行锁，失败只记单条错误
```

### 8.4 配置

```env
SUGGESTION_SWEEP_ENABLED=true
SUGGESTION_SWEEP_INTERVAL_SECONDS=60
SUGGESTION_SWEEP_LOOKBACK=200
SUGGESTION_SWEEP_ACTIONABLE_STATUS=2
```

`ACTIONABLE_STATUS` 是"仍可被 AI 成波"的订单状态值；换其它 WMS 只改这一项和 `config/adapters/*.yaml`，不用改 Python。间隔有 5 秒下限，防止误配刷库。

### 8.5 真实验证结果（2026-12-09）

1. 单测：`python -m pytest tests/test_staleness.py -q` → **9 passed**。
2. 启动巡检：重启 AI 服务后 `/health.suggestion_sweep` 显示 `available=true`、`last_swept_at=2026-12-09T16:59:06`：
   ```json
   {"checked": 14, "stale": 14, "rejected": 14, "errors": []}
   ```
   审计库确认 `suggest_waves` 的 14 条 pending **全部变为 rejected**，每条都有 `actor=ai-staleness-sweeper` 的 `reject` 日志，原因精确到订单号和波次号。
3. 手动端点：新建一条含 `AI-ORD-001` 的待确认建议 #451 → `POST /suggestions/sweep` 返回 `checked=1, stale=1, rejected=1`，随后查询 #451 状态为 `rejected`，拒绝原因写入审计库。
4. 后台数据未变：三张单仍是 `status=3`、波次 `BC-20261209-0003` 保持原样；开关 `wms_outbound_wave_auto_enabled=true` 未改。

运维可随时手动触发：

```bash
curl -X POST http://127.0.0.1:8100/suggestions/sweep
```

### 8.6 已知边界

- 每轮最多看最近 `SUGGESTION_SWEEP_LOOKBACK`（默认 200）条 pending；更早的建议需调大该值或由人工审批清理。
- 巡检周期 60 秒，后台自动波次周期 60 秒，最坏情况用户会看到约 1 分钟的窗口期；前端建议列表刷新后即为最终状态。
- 巡检不生成新建议、不执行任何业务写入；它只把"已经做不了"的 AI 建议清理掉。

### 8.7 六类业务全覆盖（本轮扩展）

用户反馈"刚才只是波次做了这些"，要求出库、入库、上架任务、拣货任务、盘点、移库都纳入同一机制。现已完成：

| 业务域 | 建议类型 | 巡检业务表 | 仍可执行的业务状态 | AI 内下一步向导 |
|---|---|---|---|---|
| 出库 | `suggest_waves` | `wms_outbound_order` | 2（已审核未入波，且无波次） | 建波下发 → 提交拣货 → 复核包装 → 正式出库 |
| 拣货任务 | `wms_recommend_pick` / `suggest_pick_path` | `wms_outbound_order` / `wms_pick_task` | 2 / 1、2 | 提交拣货 → 确认复核包装 → 复核 → 打包 → 出库 |
| 入库 | `wms_recommend_putaway` | `wms_inbound_order` | 1 待收货、2 收货中 | 提交收货 → 开始质检 → 提交质检 |
| 上架任务 | `suggest_locations` | `wms_inbound_order` | 1、2、4 待上架 | 创建设备任务 → 下发 → 完成 |
| 盘点 | `suggest_stocktake` | `wms_check_order` | 1 待盘点、2 盘点中 | 开始盘点 → 录入实盘 → 差异入账完成 |
| 移库 | `suggest_movement` / `suggest_reslot` | `wms_movement_order` / `wms_task` | 1、2 / 1 | 审核移库单 → 下发设备任务 → 完成 |

实现要点：

- 规则集中在 `config/staleness_rules.yaml`；状态中文名、可操作状态、取值路径全部可改，Python 不含业务状态硬编码。
- 业务表名/列名仍只来自 `config/adapters/admin_net_wms.yaml`（本轮补了 `putaway_task` / `pick_task` / `movement_order` 三个实体）。
- `sweep_once()` 返回新增 `by_type` 统计，运维可一眼看到每类巡检/拒绝数量。
- 前端 `CHAIN_DEFS` 新增 `inbound_order_created` / `putaway_task_created` / `pick_task_created` / `check_order_created` / `movement_created` 五条链；所有步骤都调用真实 WMS 接口，实收/实拣/实盘/差异原因仍必须由用户录入。
- 截图里暴露的 `wms_recommend_putaway` / `wms_recommend_pick` 等内部标识已统一走 `TYPE_LABELS` 中文映射；执行类型统一走 `EXECUTION_LABELS`，界面不再回退显示英文标识。
- 交付代码（AI 服务 Python、AI Copilot 前端、启动脚本）已清除全部中文注释与中文文档字符串；中文说明统一保留在本文档和《算法与代码说明》，界面与操作日志仍全部中文。

### 8.8 六类巡检真实验证（2026-12-09）

重启 AI 服务后，通过 `POST /suggestions` 分别构造 9 条待确认建议（7 条对应已完成/已入波业务对象，2 条对应仍可操作对象），再调用 `POST /suggestions/sweep`：

```text
checked=35  stale=7  rejected=7  errors=[]
by_type: 出库波次1 拣货货源1 上架库位1 拣货路径1 盘点1 移库1 货位优化1
```

7 条过期建议全部变为 `rejected` 并写入 `actor=ai-staleness-sweeper` 的审计日志；2 条仍可操作的建议保持 `pending`。前端 `vite build` 通过；全量测试 128 passed + 5 个脚本式测试 PASS。

## 9. 对话式新增/修改全量核查（2026-12-09 本轮）

### 9.1 物料"手机 / IPHONE"失败根因

用户原话："我要新增个物料，手机，IPHONE"。真实接口复现结果：

```text
POST /api/wmsItemSku/add
{"Code":"AI-TEST-PHONE-1","Name":"手机","CategoryId":"手机"}
=> {"code":400,"message":"{\n  \"\": [\n    \"The supplied value is invalid.\"\n  ]\n}"}
```

根因有三层：

1. `WmsItemSku.CategoryId` 是 `long`，前端 lookup 曾开启 `allow-create`，用户自由输入的"手机"未被下拉选项命中时被原样提交，ASP.NET Core 模型绑定失败。
2. 字段抽取把中文商品名写进了 `Name`，把型号 `IPHONE` 当成唯一名称；`Code` 又被误设为必填，而后端实际支持留空自动生成。
3. 后端还要求分类必须合法（物料必须挂末级分类），所以即使类型改成数字，也不能凭空生成分类 ID。

```csharp
// Admin.NET/Wms.Application/Service/Basic/WmsItemSku/WmsItemSkuService.cs
entity.Code = await WmsAutoCodeHelper.EnsureAsync(entity.Code, entity.Name, c => Rep.IsAnyAsync(u => u.Code == c));
if (await Rep.IsAnyAsync(u => u.Code == entity.Code)) throw Oops.Oh("物料编码已存在");
await CheckLeafCategoryAsync(entity.CategoryId);
```

### 9.2 修复实现

| 层级 | 文件 | 修复内容 |
|---|---|---|
| 字段定义 | `config/form_definitions.yaml` | `item_sku.Code` 改为非必填并提示可自动生成；`CategoryId` 提示必须选择末级分类；新增 `IsSnManage` 开关 |
| 字段抽取 | `app/agent/form_filler.py` | 新增物料专用确定性抽取："手机"→`Name`、`IPHONE`→`Spec`；分类补充轮次不再覆盖已有名称；lookup/Id 字段禁止普通文本进入 |
| 前端下拉 | `Web/src/views/wms/aiCopilot/index.vue` | 所有 lookup 去掉 `allow-create`；物料分类只展示无子级的末级分类；未匹配到真实选项时清空并提示重新选择 |
| 提交校验 | `Web/src/views/wms/aiCopilot/index.vue` | 新增 `buildFormPayload()`：lookup 必须命中真实选项；`*Id`/number/enum 统一类型归一；必填空值逐项拦截 |
| 后端联动 | 表单配置 | 补 `AisleId`、`OrderNo`、`RecordNo`、`SegmentConfig` 等真实后端必填字段；数值型"类型"字段全部改为中文枚举 |
| 不支持操作 | `form_definitions.yaml` / `form_filler.py` | `recheck_order` 明确标注 `create_supported=false`、`update_supported=false`，AI 返回业务原因而不是调用被后台封禁的接口 |

关键代码：

```python
def _extract_item_sku_fields(form_key: str, message: str, result: dict[str, Any]) -> None:
    category_reply = not explicit_name and bool(re.search(r"(分类|类别)", text))
    if category_reply or (_field_value_present(result.get("CategoryId")) and not explicit_name):
        if not explicit_code: result.pop("Code", None)
        if not explicit_name: result.pop("Name", None)
        if not explicit_spec: result.pop("Spec", None)
```

```ts
function resolveLookupValue(field: FormFieldDef, value: any): { ok: boolean; value: any } {
	if (value === undefined || value === null || String(value).trim() === '') return { ok: true, value: undefined };
	const opts = formLookups[field.lookup || ''] || [];
	const text = String(value).trim();
	if (opts.length) {
		const hit = opts.find((o) => String(o.value) === text || o.label === text || (o.code && o.code === text));
		return hit ? { ok: true, value: hit.value } : { ok: false, value: undefined };
	}
	if (/^-?\d+$/.test(text)) return { ok: true, value: Number(text) };
	return { ok: false, value: undefined };
}
```

### 9.3 全量矩阵结果

脚本：`scripts/verify_form_matrix.py`
报告：`.agent-runs/2026-12-09/form-matrix/report-96816549.json`

```text
forms=28
intent_pass=28  intent_fail=0
state_ready_pass=28
create_pass=26  create_fail=0
update_pass=26  update_fail=0
```

口径说明：

- 28 类表单全部能被 AI 意图识别并生成 ready 表单状态；
- 26 类可新增表单全部通过真实 WMS `add/update` 接口验证；
- `recheck_order` 后台禁止手工新增/通用编辑，AI 改为明确提示走"拣货完成 → 生成复核包装"业务链；
- `inventory_sn` 为系统生成，不支持修改；矩阵用本轮创建的 SN 物料真实生成 2 个序列号后清理；
- `check_order` 新增受"同一仓库不能存在进行中全仓盘点"业务约束，本轮改用现有盘点单验证修改链路；
- 所有矩阵创建数据均通过真实 delete 接口清理；盘点单使用既有单据，不做业务状态变更。

### 9.4 复验用户原始场景

```text
input:  我要新增个物料，手机，IPHONE
turn1:  Name=手机, Spec=IPHONE, Unit=个; missing=CategoryId
turn2:  分类选择电器 -> CategoryId=电器（前端映射为真实末级分类 ID）
add:    code=200, result=879212030885957
cleanup: code=200
```

说明：AI 不再猜分类；分类必须来自真实下拉选项。物料编码留空时由后台按编码规则生成，避免用户被迫填无用字段。

### 9.5 全量测试与构建

```text
pytest tests -q --ignore=tests/test_algorithm_review_fixes.py
=> 171 passed

python tests/test_algorithm_review_fixes.py
=> 27 PASS / 0 FAIL

python tests/test_display_values.py          => 10 PASS
python tests/test_entity_query_and_update.py  => 8 PASS
python tests/test_form_filler.py              => 15 PASS
python tests/test_wms_backend_fusion.py       => 10 PASS

vite build => success
Chinese comments in delivered code => 0
```
