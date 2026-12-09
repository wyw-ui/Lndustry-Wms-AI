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
| `wms_recommend_putaway` | **无** | **无** | **无** | — | **无执行入口** |
| `wms_recommend_pick` | **无** | **无** | **无** | — | **无执行入口** |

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

### 5.2 待补：`wms_recommend_putaway` / `wms_recommend_pick` 执行入口

现状：
- 不在前端 `SUGGESTION_TYPES` 中，没有执行按钮；
- 工具返回中文键 `最终上架库位` / `最终拣货库位`，缺 `container_code`、缺 `detailId`/`contentId`；
- 不能直接复用 `executeLocation()`（它要求托盘编码 + 库位编码）。

建议：
- 短期：在回答中明确"此为最终推荐，需在入库单/波次页面按推荐库位执行"，不放执行按钮；
- 中期：工具层补出 `inbound_order_id`、`detail_id`、`location_code`、`container_code`、`content_id`，并通过只读校验确认单据状态后，再开放受控执行按钮。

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
