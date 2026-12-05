<template>
	<el-dialog v-model="visible" draggable :close-on-click-modal="false" width="900px" append-to-body>
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-View /> </el-icon>
				<span> {{ props.title }} </span>
			</div>
		</template>

		<el-descriptions :column="2" border size="small">
			<el-descriptions-item label="维护单号">{{ form.recordNo || '-' }}</el-descriptions-item>
			<el-descriptions-item label="设备">{{ deviceText }}</el-descriptions-item>
			<el-descriptions-item label="维护类型">
				<g-sys-dict v-model="form.maintenanceType" code="WmsDeviceMaintenanceTypeEnum" />
			</el-descriptions-item>
			<el-descriptions-item label="状态">
				<g-sys-dict v-model="form.status" code="WmsDeviceMaintenanceStatusEnum" />
			</el-descriptions-item>
			<el-descriptions-item label="标题" :span="2">{{ form.title || '-' }}</el-descriptions-item>
			<el-descriptions-item label="报修时间">{{ form.reportTime || '-' }}</el-descriptions-item>
			<el-descriptions-item label="处理人">
				<WmsUserSelect v-if="form.assigneeId" v-model="form.assigneeId" disabled width="200px" />
				<span v-else>-</span>
			</el-descriptions-item>
			<el-descriptions-item label="开始处理时间">{{ form.startTime || '-' }}</el-descriptions-item>
			<el-descriptions-item label="处理完成时间">{{ form.endTime || '-' }}</el-descriptions-item>
			<el-descriptions-item label="工时(分钟)">{{ form.laborMinutes ?? 0 }}</el-descriptions-item>
			<el-descriptions-item label="总成本(元)">{{ money(form.totalCost) }}</el-descriptions-item>
			<el-descriptions-item label="详细描述" :span="2">
				<div class="pre-wrap">{{ form.description || '-' }}</div>
			</el-descriptions-item>
			<el-descriptions-item label="处理措施" :span="2">
				<div class="pre-wrap">{{ form.solution || '-' }}</div>
			</el-descriptions-item>
			<el-descriptions-item label="备件明细" :span="2">
				<el-table v-if="parts.length" :data="parts" size="small" border style="width: 100%">
					<el-table-column prop="code" label="备件编码" width="140" align="center" show-overflow-tooltip />
					<el-table-column prop="name" label="备件名称" min-width="160" align="center" show-overflow-tooltip />
					<el-table-column prop="qty" label="数量" width="90" align="center" />
					<el-table-column label="单价(元)" width="110" align="center">
						<template #default="scope">{{ money(scope.row.price) }}</template>
					</el-table-column>
					<el-table-column label="金额(元)" width="110" align="center">
						<template #default="scope">{{ lineAmount(scope.row) }}</template>
					</el-table-column>
				</el-table>
				<span v-else>-</span>
			</el-descriptions-item>
			<el-descriptions-item label="创建时间">{{ form.createTime || '-' }}</el-descriptions-item>
			<el-descriptions-item label="创建人">{{ form.createUserName || '-' }}</el-descriptions-item>
		</el-descriptions>

		<template #footer>
			<el-button @click="visible = false">关 闭</el-button>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsViewMaintenance">
	// ============================================================================
	// 设备维护记录 查看弹窗（只读）
	// 列表「查看」直接复用整行数据，不额外请求详情接口；备件 json 在打开时解析成表格行。
	// ============================================================================
	import { computed, ref } from 'vue';
	import WmsUserSelect from '/@/views/wms/common/wmsUserSelect.vue';

	const props = defineProps({
		title: { type: String, default: '维护记录详情' },
	});

	const visible = ref(false);
	const form = ref<any>({});
	const parts = ref<any[]>([]);

	// 设备显示：优先显示编码 + 名称，缺导航对象时退回设备 Id
	const deviceText = computed(() => {
		const device = form.value.device;
		if (!device) return form.value.deviceId ? `设备#${form.value.deviceId}` : '-';
		return `${device.deviceCode ?? ''} ${device.deviceName ?? ''}`.trim() || '-';
	});

	// 金额统一保留两位小数
	const money = (value: any) => Number(value ?? 0).toFixed(2);

	// 单行备件金额 = 数量 × 单价
	const lineAmount = (part: any) => money(Number(part.qty ?? 0) * Number(part.price ?? 0));

	// 打开弹窗：深拷贝避免只读展示影响列表行；时间去掉 ISO 的 T 并截到秒
	const openDialog = (row: any) => {
		form.value = JSON.parse(JSON.stringify(row));
		['reportTime', 'startTime', 'endTime', 'createTime', 'updateTime'].forEach((key) => {
			const value = form.value[key];
			if (typeof value === 'string' && value) form.value[key] = value.replace('T', ' ').substring(0, 19);
		});
		// 备件 json → 数组；历史脏数据解析失败时按空展示，不阻塞查看
		try {
			const parsed = form.value.partsJson ? JSON.parse(form.value.partsJson) : [];
			parts.value = Array.isArray(parsed) ? parsed : [];
		} catch {
			parts.value = [];
		}
		visible.value = true;
	};

	defineExpose({ openDialog });
</script>

<style lang="scss" scoped>
	.pre-wrap {
		white-space: pre-wrap;
		word-break: break-word;
	}
</style>
