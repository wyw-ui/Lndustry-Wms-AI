# WMS 业务流程说明（入库 → 库存 → 出库 → 盘点）

> 本文对应后台管理系统（Admin.NET + Vue3）的实现现状，不含 App/PDA。
> 接口统一前缀 `/api/{service}/{action}`，库存变更统一走 `WmsStockService`。

## 1. 总体流程

```
基础资料（仓库/库区/巷道/库位/分类/品牌/物料）
        │
        ▼
入库预约 ──审核──► 生成入库单 ──收货──► 收货暂存位（库存 +）
                                    │
                     ┌──────────────┴──────────────┐
                     │ 需质检                       │ 免检
                     ▼                              ▼
              质检单 ──提交──► 合格→上架任务      上架任务
                     └──► 不合格→暂存位冻结
                                    │
                                    ▼
                          上架（暂存位 → 存储位，库存移库）
                                    │
                                    ▼
                              入库单完成 / 库存可售
                                    │
        ┌───────────────────────────┘
        ▼
出库订单 ──审核（可用库存预检）──► 加入波次 ──下发拣货（库位+FIFO 分配）──► 拣货任务
        │                                                                      │
        │                                                          提交拣货（按增量扣库存）
        │                                                          缺货短拣 / 异常上报
        ▼                                                                      ▼
     作废（未入波次）                                                    复核包装 ──出库──► 订单完成
                                                                                   │
                                                                                   ▼
                                                                              盘点（全仓/库区/库位）
                                                                                   │
                                                                        录入实盘数 → 差异入账（盘盈/盘亏）
```

## 2. 各环节关键规则

### 2.1 入库

| 环节 | 服务 | 关键规则 |
| --- | --- | --- |
| 入库预约 | `WmsInboundReserveService` | 审核后 `StartInbound` 生成入库单；一单可多明细 |
| 收货 | `WmsInboundOrderService.Receive` | 货入「地堆(FLOOR)」暂存位；批次按物料 `is_batch_manage` 解析（启用才生成/建档，非批次允许空批次）；SN 物料逐件登记序列号；整单事务 |
| 质检 | `WmsQcOrderService.Submit` | 合格数 + 不合格数 = 送检数；合格生成上架任务，不合格在暂存位冻结 |
| 上架 | `WmsPutawayTaskService.Complete` | 移库（暂存位 → 存储位）；已上架行重复提交自动跳过；全部完成后入库单闭环 |
| 取消 | `WmsInboundOrderService.Cancel` | 仅待收货/待质检；已收货库存从暂存位退回，未提交质检单同步作废 |

免检（`NeedQc = false`）收货后直接生成上架任务，不再停在「待上架」。

### 2.2 库存

`WmsStockService` 是唯一写入口，提供 `In / Out / Freeze / Unfreeze / Move / Adjust`：

- 库存按 **仓库 + 物料 + 批次** 唯一定位（库位/容器在托盘装载明细上，不再进入库存唯一键）；
- 所有增减使用 SQL 原子表达式，并校验「可用量 = 总量 - 冻结量」，不足直接报错；
- 每次变更都写 `WmsInventoryHistory`，记录变更前后数量、业务类型、单号，便于对账。

**批次开关（P0 方案 A）**：`is_batch_manage=1` 时批次号必填或自动生成并建批次档案；
`is_batch_manage=0` 时批次号可空，空批次不建档案、库存记 `batch_no=''`（手工填了仍建档）。
历史物料上线前用 `doc/wms-p0-batch-sn-upgrade.sql` 回填为 1，避免新旧库存落在不同批次行。

**序列号台账**：`is_sn_manage=1` 的物料收货时按实收件数登记 SN（`wms_inventory_sn`，同仓同物料唯一）；
未录入序列号时默认按编码规则 `SN_NO` 自动生成（前缀/位数/重置周期可在「编码规则」页调整），也可在收货弹框手工录入或点「自动生成」；
取消入库会同步删除该单仍在库的 SN；快捷入库没有 SN 录入入口，SN 物料会被拦截。
库存管理 → 序列号管理页可查询与手工出库核销。核销只改 SN 状态，不扣库存（库存扣减仍走出库审批/复核链路）。

### 2.3 出库

| 环节 | 服务 | 关键规则 |
| --- | --- | --- |
| 审核 | `WmsOutboundOrderService.Approve` | 校验本仓可用库存是否满足待出数量 |
| 组波 | `WmsWaveService.Add` | 仅已审核、同仓库订单可入同一波次 |
| 下发拣货 | `WmsWaveService.Issue` | 按库位 + FIFO 分配拣货明细，生成拣货任务 |
| 提交拣货 | `WmsWaveService.SubmitPick` | 按「本次增量」扣库存，可分批提交；不允数量回退 |
| 短拣结案 | 同上 `Finish = true` | 未拣满时显式结案，任务置「短拣完成(4)」，缺口写入任务与订单备注 |
| 异常上报 | `ReportAbnormal / Resume` | 缺货、破损等现场异常挂起任务，处理完恢复继续拣货 |
| 复核出库 | `WmsRecheckOrderService.Ship` | 校验订单必须「待复核」且有已拣数量；复核数 = 实拣数 |

拣货任务状态：`1 待拣货 / 2 拣货中 / 3 有异常 / 4 短拣完成 / 9 已完成`。

### 2.4 盘点

`WmsCheckOrderService`：建单（全仓/库区/库位）→ 开始 → 录入实盘数（可分批）→ 差异入账。

- 差异走 `AdjustAsync`，自动生成盘盈/盘亏流水；
- **实盘数不得小于该库存行冻结数**，否则拒绝入账（避免可用库存变负数）；
- 账实一致的行不产生无意义流水。

## 3. 典型接口时序（手工联调 / 自动化测试）

```text
POST /api/sysAuth/login
POST /api/wmsInboundReserve/add → /approve → /startInbound
POST /api/wmsInboundOrder/receive
POST /api/wmsQcOrder/start → /submit
POST /api/wmsPutawayTask/issue → /complete
GET  /api/wmsInventory/page
GET  /api/wmsInventorySn/page           # 序列号台账
POST /api/wmsInventorySn/generateCodes  # 序列号自动取号（收货补号/批量取号）
POST /api/wmsInventorySn/writeOff       # 序列号手工出库核销（不扣库存）
POST /api/wmsOutboundOrder/add → /approve
POST /api/wmsWave/addWave → /issue
GET  /api/wmsWave/pickTask?waveId=
POST /api/wmsWave/submitPick            # 支持分批；finish=true 为短拣结案
POST /api/wmsRecheckOrder/start → /savePackage → /saveRecheckQty → /ship
POST /api/wmsCheckOrder/add → /start → /inputRealQty → /finish
```

## 4. 本轮补齐的缺陷

1. 拣货扣库存未带 `ContainerCode`，会新建空容器库存行并误报「可用库存不足」——已修正，并改为按增量扣减，支持分批/重复提交。
2. 未拣满时无法结案——新增 `Finish` 短拣结案与 `ShortPick` 状态。
3. 上架重复提交会重复移库——已上架明细自动跳过，并补目标库位校验与事务。
4. 取消入库单不回滚已收库存、质检单悬挂——取消时退回暂存位库存并作废待质检单。
5. 免检入库收货后无上架任务、单据卡在「待上架」——收货时直接生成上架任务。
6. 质检冻结流水类型误用「损益调整」——改为「冻结」。
7. 复核出库缺少前置校验（可能对未拣货/已作废订单出库）——补齐状态与已拣数量校验，并加事务。
8. 盘点实盘数小于冻结数会写出负库存——增加冻结数校验。
9. 已入波次订单可直接作废导致波次脏数据——禁止直接作废，需先作废波次。
10. 枚举转字典任务在枚举增删成员后会主键冲突（`ShortPick` 无法入库）——新增项改用雪花 Id 插入，已有项仍按「字典类型 + 值」更新。
11. 拣货异常上报/恢复接口与前端交互缺失——已补充。

## 5. 尚待完善（未在本轮实现）

- 单号生成采用「当日最大值 + 1」，高并发下可能撞号，建议改为号段/序列或数据库自增。
- 按钮权限仅前端 `v-auth`，后端未逐接口鉴权。
- 策略（上架策略、拣货策略）、编码规则表尚未真正接入业务。
- 不支持分批收货（一次收货即整单流转）；复核无装箱明细/箱号表。
- 波次拣货只做「库位 + FIFO」，未接批次/效期/先进先出策略配置。
