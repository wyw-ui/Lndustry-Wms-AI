"""本地 OPC UA 仿真服务器：给 WMS AI 的数字孪生/OPC UA 工具提供可验证的实时节点。

来源：基于 FreeOpcUa/opcua-asyncio 官方 minimal-server 示例裁剪，仅保留仓储设备节点。
边界：这是仿真数据（不是真实设备），节点值按固定周期变化，仅用于联调与测试。
启动：python scripts/opcua_sim_server.py
"""
from __future__ import annotations

import asyncio
import logging

from asyncua import Server, ua

ENDPOINT = "opc.tcp://0.0.0.0:53530/OPCUA/SimulationServer"
NAMESPACE = "http://wms.local/opcua/simulation"
DEVICES = ("Stacker01", "Stacker02", "AGV01", "Conveyor01")


async def main() -> None:
    # asyncua 加载标准地址空间时会刷大量无关 add_node 警告，仿真服务器只保留自身日志
    logging.getLogger("asyncua").setLevel(logging.ERROR)
    server = Server()
    await server.init()
    server.set_endpoint(ENDPOINT)
    server.set_server_name("WMS OPC UA 仿真服务器")
    idx = await server.register_namespace(NAMESPACE)

    wms = await server.nodes.objects.add_object(ua.NodeId("WMS", idx), "WMS")
    variables: dict[str, object] = {}
    for device in DEVICES:
        obj = await wms.add_object(ua.NodeId(device, idx), device)
        # 节点名自带单位、状态值自带中文语义，避免 AI 自行脑补单位或状态码含义
        initial = {
            "State": "运行中",
            "Speed_m_s": 1.2,
            "Load_pct": 30,
            "Temperature_C": 36.5,
            "TaskNo": "无",
        }
        for name, value in initial.items():
            key = f"{device}.{name}"
            variables[key] = await obj.add_variable(ua.NodeId(key, idx), name, value)

    logging.info("OPC UA 仿真服务器已启动：%s", ENDPOINT)
    async with server:
        tick = 0
        while True:
            await asyncio.sleep(2)
            tick += 1
            phase = tick % 12
            # 可预测的状态循环：运行 -> 停机 -> 运行 -> 故障，便于验证 AI 是否如实读数
            state = "运行中" if phase < 8 else ("停机" if phase < 10 else "故障")
            await variables["Stacker01.State"].write_value(state)
            await variables["Stacker01.Speed_m_s"].write_value(round(1.0 + (tick % 6) * 0.1, 2))
            await variables["Stacker01.Load_pct"].write_value((tick * 7) % 101)
            await variables["Stacker01.Temperature_C"].write_value(round(35.0 + (tick % 8) * 0.6, 1))
            await variables["Stacker01.TaskNo"].write_value(
                f"SIM-TASK-{tick:04d}" if state == "运行中" else "无"
            )
            await variables["Stacker02.State"].write_value("运行中")
            await variables["Stacker02.Speed_m_s"].write_value(round(1.4 - (tick % 5) * 0.05, 2))
            await variables["Stacker02.Load_pct"].write_value((tick * 11) % 101)
            await variables["AGV01.State"].write_value("停机" if tick % 5 == 0 else "运行中")
            await variables["AGV01.TaskNo"].write_value(f"AGV-SIM-{tick:04d}")
            await variables["Conveyor01.State"].write_value("运行中")
            await variables["Conveyor01.Speed_m_s"].write_value(round(0.8 + (tick % 4) * 0.05, 2))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    asyncio.run(main())
