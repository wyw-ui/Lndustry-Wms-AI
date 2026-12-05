using DocumentFormat.OpenXml.Office2010.ExcelAc;

namespace Wms.Application;

// ============================================================================
// WMS 菜单与按钮权限种子数据
//
// 【为什么按钮也要建菜单记录】
//   前端用 v-auth="'wmsInboundOrder:add'" 控制按钮显示，而 v-auth 的实现是：
//   如果当前用户的权限集合里没有这个值，就直接把 DOM 元素移除（不是隐藏）。
//   所以每一个页面按钮都必须有一条 Type=Btn 的菜单记录，否则按钮在页面上根本不出现。
//
// 【Id 分配规则】（避开框架自带的 1300x 段，从 1310000000000 开始）
//   目录 Id = 131000000X000
//   菜单 Id = 目录 Id + Y*100
//   按钮 Id = 菜单 Id + 1、+2、+3 ……（不超过 99 个，不会与下一个菜单 Id 冲突）
//
// 【权限标识格式】
//   {路由Name}:{按钮key}，例如 wmsInboundOrder:add
//   路由 Name 与前端组件路径、后端服务类名保持一致，便于对照维护。
//
// ============================================================================

/// <summary>WMS 菜单种子数据</summary>
//[IgnoreUpdateSeed] // 启动只增不改：手工改的菜单不被刷回；要恢复种子覆盖时注释本行重启一次（说明见文件头【启动行为开关】）
public class WmsMenuSeedData : ISqlSugarEntitySeedData<SysMenu>
{
    private static readonly DateTime SeedTime = DateTime.Parse("2026-10-20 00:00:00");

    /// <summary>全部菜单（供其他种子数据复用）</summary>
    public static List<SysMenu> AllMenus { get; } = new();

    public IEnumerable<SysMenu> HasData()
    {
        var list = new List<SysMenu>();

        #region 工作台

        var workbench = Dir(1310000000000, "WMS工作台", "/wms", "wms", "ele-DataAnalysis", 0);
        list.Add(workbench);
        list.AddRange(Menu(1310000001100, workbench.Id, "工作台", "/wms/workbench", "wmsWorkbench", "/wms/workbench/index", "ele-HomeFilled", 100,
            ("page", "查询"), ("recent", "最近单据")));
        // 【2026-10 需求4】统一任务中心（wms_task：拣货/上架/移库合并后的新任务页，旧拣货/上架页保留）
        list.AddRange(Menu(1310000001200, workbench.Id, "设备任务", "/wms/workbench/task", "wmsTask", "/wms/workbench/task/index", "ele-Operation", 110,
            ("page", "查询"), ("start", "下发"), ("finish", "完成"), ("fail", "标记失败"), ("retry", "重新执行"), ("delete", "删除")));
        // 库位操作台（库位→托盘→物料：快捷出入库/移库/盘点/托盘设备出入库，操作接口在 wmsLocation service）
        list.AddRange(Menu(1310000001300, workbench.Id, "库位操作台", "/wms/workbench/locationBoard", "wmsLocationBoard", "/wms/workbench/locationBoard/index", "ele-Grid", 120,
            ("page", "查询"), ("startInOut", "出入库发起"), ("confirmInOut", "出入库确认"), ("move", "移库"),
            ("check", "盘点"), ("deviceInOut", "设备出入库")));
        // 立体库 3D 演示（three.js 立体货架/双深位/堆垛机动画；另有免登录外链 /wms/rack3dDemo，不在菜单里）
        list.AddRange(Menu(1310000001400, workbench.Id, "立体库3D演示", "/wms/workbench/rack3d", "wmsRack3d", "/wms/workbench/rack3d/index", "ele-DataLine", 130,
            ("page", "查询")));

        #endregion 工作台

        #region 基础资料分组（顶级目录：仓储资源 / 商品资料 / 设备与配置）

        // 【2026-10 菜单重分组】原一级目录"基础资料"(1310000005000) 已撤销，三个分组直接提升为顶级目录，
        // 与入库/出库/库存同级：仓储资源=仓库存储结构+容器，商品资料=物料相关，设备与配置=设备及策略/编码配置
        var storage = Dir(1310000005010, "仓储管理", "/wms/basic/storage", "wmsBasicStorage", "ele-OfficeBuilding", 100);
        var goods = Dir(1310000005020, "物料资料", "/wms/basic/goods", "wmsBasicGoods", "ele-Goods", 110);
        var equipment = Dir(1310000005030, "设备与配置", "/wms/basic/equipment", "wmsBasicEquipment", "ele-Monitor", 120);
        list.Add(storage);
        list.Add(goods);
        list.Add(equipment);

        // 仓储资源：仓库/库区/巷道/库位 + 容器/容器装载
        list.AddRange(CRUDMenu(1310000005100, storage.Id, "仓库管理", "/wms/basic/warehouse", "wmsWarehouse", "仓储信息", 100));
        list.AddRange(CRUDMenu(1310000005200, storage.Id, "库区管理", "/wms/basic/zone", "wmsZone", "仓储信息", 110));
        list.AddRange(CRUDMenu(1310000005250, storage.Id, "巷道管理", "/wms/basic/aisle", "wmsAisle", "仓储信息", 115));
        list.AddRange(CRUDMenu(1310000005300, storage.Id, "库位管理", "/wms/basic/location", "wmsLocation", "仓储信息", 120,
            ("batchAdd", "批量配置")));
        // 【2026-10】容器管理补 batchAdd 按钮：前端批量生成按钮挂 v-auth="wmsContainer:batchAdd"，
        // 种子缺这条时 sys_menu 里无此权限，v-auth 会把按钮 DOM 直接移除（页面上"写了却不显示"）
        list.AddRange(CRUDMenu(1310000005800, storage.Id, "容器管理", "/wms/basic/container", "wmsContainer", "Box", 170,
            ("batchAdd", "批量生成")));
        list.AddRange(CRUDMenu(1310000005900, storage.Id, "容器装载", "/wms/basic/content", "wmsContainerContent", "ele-Box", 175));

        // 商品资料：物料类型/物料/品牌/往来单位/批次
        list.AddRange(CRUDMenu(1310000005400, goods.Id, "物料档案", "/wms/basic/category", "wmsItemCategory", "CollectionTag", 130));
        //list.AddRange(CRUDMenu(1310000005500, goods.Id, "物料管理", "/wms/basic/sku", "wmsItemSku", "Goods", 140));
        list.AddRange(CRUDMenu(1310000005600, goods.Id, "品牌管理", "/wms/basic/brand", "wmsBrand", "Medal", 150));
        list.AddRange(CRUDMenu(1310000005700, goods.Id, "往来单位", "/wms/basic/merchant", "wmsMerchant", "ele-Connection", 160));
        list.AddRange(CRUDMenu(1310000005910, goods.Id, "批次管理", "/wms/basic/batch", "wmsBatch", "ele-Calendar", 180));

        // 设备：设备管理 + 策略管理/编码规则（作业配置随设备归组）
        list.AddRange(CRUDMenu(1310000005920, equipment.Id, "设备管理", "/wms/basic/device", "wmsDevice", "ele-Monitor", 185));
        list.AddRange(CRUDMenu(1310000005930, equipment.Id, "策略管理", "/wms/basic/strategy", "wmsStrategy", "ele-SetUp", 190));
        list.AddRange(CRUDMenu(1310000005940, equipment.Id, "编码规则", "/wms/basic/encodingRule", "wmsEncodingRule", "ele-Postcard", 195,
            ("generate", "生成测试")));
        // 库存预警配置（设备与配置目录）：按「仓库 + 物料」维护最低/最高库存阈值，
        // 库存台账据此提示低库存/超储；阈值配置属于作业参数，与策略/编码规则同组管理
        // 注意：Id 不能用 1310000005950，该 Id 属于框架「开发工具 → WMS代码生成」菜单
        list.AddRange(CRUDMenu(1310000005970, equipment.Id, "库存预警", "/wms/basic/stockWarning", "wmsItemStockWarning", "ele-Bell", 200));
        // 设备维护记录（保养/维修/点检/校准）：与设备台账同组，按设备/类型/状态筛选；
        // 追加状态流转按钮（开始处理/完成/取消），列表可直接操作，无需进编辑弹窗改状态
        list.AddRange(CRUDMenu(1310000005960, equipment.Id, "设备维护", "/wms/basic/maintenance", "wmsDeviceMaintenance", "ele-Tools", 205,
            ("start", "开始处理"), ("finish", "完成"), ("cancel", "取消")));
        // 出库波次策略配置：按策略/仓库/容量维护已审核订单自动成波模板，按钮权限 wmsWaveStrategyConfig:*
        list.AddRange(Menu(1310000005980, equipment.Id, "波次配置", "/wms/basic/waveStrategy", "wmsWaveStrategyConfig", "/wms/basic/waveStrategy/index", "ele-SetUp", 210,
            ("page", "查询"), ("add", "新增"), ("update", "编辑"), ("delete", "删除")));
        #endregion 基础资料

        #region 入库管理

        var inbound = Dir(1310000002000, "入库管理", "/wms/inbound", "wmsInbound", "ele-Download", 200);
        list.Add(inbound);
        list.AddRange(Menu(1310000002100, inbound.Id, "入库预约", "/wms/inbound/reserve", "wmsInboundReserve", "/wms/inbound/reserve/index", "ele-Document", 100,
            ("page", "查询"), ("add", "新增"), ("update", "编辑"), ("delete", "删除"),
            ("approve", "审核"), ("reject", "驳回"), ("cancel", "取消"), ("startInbound", "开始入库")));
        list.AddRange(Menu(1310000002200, inbound.Id, "入库单", "/wms/inbound/order", "wmsInboundOrder", "/wms/inbound/order/index", "ele-Tickets", 110,
            ("page", "查询"), ("add", "新增"), ("update", "编辑"), ("delete", "删除"),
            ("assign", "分配收货员"), ("receive", "提交收货"), ("cancel", "取消")));
        list.AddRange(Menu(1310000002300, inbound.Id, "质检管理", "/wms/inbound/qc", "wmsQcOrder", "/wms/inbound/qc/index", "ele-View", 120,
            ("page", "查询"), ("assign", "分配质检员"), ("start", "开始质检"), ("submit", "提交质检"), ("cancel", "取消")));
        list.AddRange(Menu(1310000002400, inbound.Id, "上架任务", "/wms/inbound/putaway", "wmsPutawayTask", "/wms/inbound/putaway/index", "ele-Upload", 130,
            ("page", "查询"), ("issue", "下发任务"), ("cancel", "撤销任务"), ("complete", "确认上架")));
        #endregion 入库管理

        #region 出库管理

        var outbound = Dir(1310000003000, "出库管理", "/wms/outbound", "wmsOutbound", "ele-Upload", 300);
        list.Add(outbound);
        list.AddRange(Menu(1310000003100, outbound.Id, "出库预约", "/wms/outbound/reserve", "wmsOutboundReserve", "/wms/outbound/reserve/index", "ele-Document", 100,
            ("page", "查询"), ("add", "新增"), ("update", "编辑"), ("delete", "删除"),
            ("approve", "审核"), ("reject", "驳回"), ("cancel", "取消"), ("startOutbound", "开始出库")));
        list.AddRange(Menu(1310000003200, outbound.Id, "出库订单", "/wms/outbound/order", "wmsOutboundOrder", "/wms/outbound/order/index", "ele-Tickets", 110,
            ("page", "查询"), ("add", "新增"), ("update", "编辑"), ("approve", "审核"), ("void", "作废")));
        list.AddRange(Menu(1310000003300, outbound.Id, "波次管理", "/wms/outbound/wave", "wmsWave", "/wms/outbound/wave/index", "ele-Files", 120,
            ("page", "查询"), ("add", "加入波次"), ("issue", "下发拣货"), ("void", "作废")));
        list.AddRange(Menu(1310000003400, outbound.Id, "拣货任务", "/wms/outbound/pick", "wmsPickTask", "/wms/outbound/pick/index", "ele-Guide", 130,
            ("page", "查询"), ("submitPick", "提交拣货")));
        list.AddRange(Menu(1310000003500, outbound.Id, "复核包装", "/wms/outbound/recheck", "wmsRecheckOrder", "/wms/outbound/recheck/index", "ele-SoldOut", 140,
            ("page", "查询"), ("assign", "分配复核员"), ("start", "开始复核"), ("savePackage", "录入打包"), ("ship", "确认出库"), ("cancel", "取消复核")));
        #endregion 出库管理

        #region 库存管理

        var stock = Dir(1310000004000, "库存管理", "/wms/stock", "wmsStock", "ele-Coin", 400);
        list.Add(stock);
        list.AddRange(Menu(1310000004100, stock.Id, "库存台账", "/wms/stock/inventory", "wmsInventory", "/wms/stock/inventory/index", "ele-Notebook", 100,
            ("page", "查询"), ("history", "出入库记录"), ("summary", "库存汇总"), ("quickAction", "冻结/移库")));
        // 【2026-11 下线】「库存操作」页已移除（页面组件 /wms/stock/movement 已删）：
        //   移库/冻结/解冻等操作统一走库存台账的「冻结/移库」快捷入口（wmsMovement/quickAction），菜单种子不再创建。
        list.AddRange(Menu(1310000004300, stock.Id, "盘点管理", "/wms/stock/check", "wmsCheckOrder", "/wms/stock/check/index", "ele-DataLine", 120,
            ("page", "查询"), ("add", "新增盘点"), ("start", "开始盘点"), ("inputRealQty", "录入实盘"), ("finish", "差异入账"), ("cancel", "取消"), ("delete", "删除盘点"), ("complete", "完成盘点")));
        // 库存流水：独立只读模块（出入库/移库/盘点等变动记录），只有查询权限，无增删改按钮
        list.AddRange(Menu(1310000004400, stock.Id, "库存流水", "/wms/stock/history", "wmsInventoryHistory", "/wms/stock/history/index", "ele-Clock", 130,
            ("page", "查询")));
        // 序列号管理（库存目录）：SN 物料入库时逐件登记，页面查询 + 手工出库核销（P0 不接入拣货/复核自动核销）
        list.AddRange(Menu(1310000004500, stock.Id, "序列号管理", "/wms/stock/sn", "wmsInventorySn", "/wms/stock/sn/index", "ele-Postcard", 140,
            ("page", "查询"), ("writeOff", "出库核销")));
        // 【2026-10 新增】移库订单（库存目录：基于库存操作单表 type=移库 的专项页面，与台账快捷操作同接口 /api/wmsMovement，
        // 路由/组件仍在 /wms/outbound/movement 不动前端；权限独立为 wmsMoveOrder:* 便于按页授权）
        // 【2026-11】移库单改「整托 + 审核」：新增 audit 权限（审核通过生成设备任务）
        list.AddRange(Menu(1310000003600, stock.Id, "移库订单", "/wms/outbound/movement", "wmsMoveOrder", "/wms/outbound/movement/index", "ele-Sort", 150,
            ("page", "查询"), ("add", "新增"), ("update", "编辑"), ("delete", "删除"), ("audit", "审核")));

        #endregion 库存管理

        AllMenus.Clear();
        AllMenus.AddRange(list);
        return list;
    }

    #region 构造辅助

    /// <summary>一级目录</summary>
    private static SysMenu Dir(long id, string title, string path, string name, string icon, int orderNo, bool isHide = false) => new()
    {
        Id = id,
        Pid = 0,
        Title = title,
        Path = path,
        Name = name,
        Component = "Layout",
        Icon = icon,
        Type = MenuTypeEnum.Dir,
        CreateTime = SeedTime,
        OrderNo = orderNo
        ,IsHide = isHide
    };

    /// <summary>
    /// 普通页面菜单 + 若干按钮权限
    /// </summary>
    /// <param name="id">菜单主键（固定值，保证种子幂等）</param>
    /// <param name="pid">父级菜单 Id</param>
    /// <param name="title">菜单标题（显示名）</param>
    /// <param name="path">路由地址</param>
    /// <param name="name">路由 name（前端组件匹配用，须全站唯一）</param>
    /// <param name="component">组件路径（相对 src/views）</param>
    /// <param name="icon">图标</param>
    /// <param name="orderNo">排序号（小者靠前）</param>
    /// <param name="btns">按钮集合：(权限后缀, 按钮标题)</param>
    private static IEnumerable<SysMenu> Menu(long id, long pid, string title, string path, string name, string component,
        string icon, int orderNo, params (string key, string text)[] btns)
    {
        var result = new List<SysMenu>
        {
            new()
            {
                Id = id, Pid = pid, Title = title, Path = path, Name = name, Component = component,
                Icon = icon, Type = MenuTypeEnum.Menu, CreateTime = SeedTime, OrderNo = orderNo
            }
        };

        // 按钮 Id 从菜单 Id +1 开始连续分配，权限标识统一为 {菜单Name}:{按钮key}
        var btnId = id;
        foreach (var (key, text) in btns)
        {
            result.Add(new SysMenu
            {
                Id = ++btnId,
                Pid = id,
                Title = text,
                Permission = $"{name}:{key}",
                Type = MenuTypeEnum.Btn,
                CreateTime = SeedTime,
                OrderNo = 100
            });
        }
        return result;
    }

    /// <summary>
    /// 基础资料通用菜单：查询 + 新增 + 编辑 + 删除 四个标准按钮，可再追加自定义按钮
    /// </summary>
    private static IEnumerable<SysMenu> CRUDMenu(long id, long pid, string title, string path, string name, string icon, int orderNo,
        params (string key, string text)[] extraBtns)
    {
        var btns = new List<(string key, string text)>
        {
            ("page", "查询"), ("add", "新增"), ("update", "编辑"), ("delete", "删除")
        };
        btns.AddRange(extraBtns);
        return Menu(id, pid, title, path, name, $"/wms/basic/{path.Split('/').Last()}/index", icon, orderNo, btns.ToArray());
    }

    #endregion 构造辅助
}
