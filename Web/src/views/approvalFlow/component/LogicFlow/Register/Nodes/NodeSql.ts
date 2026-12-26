import { HtmlNode, HtmlNodeModel, h } from '@logicflow/core';

interface SqlField {
	key: string;
	type: string;
}

interface SqlNodeProperties {
	fields?: unknown;
	tableName?: unknown;
	isConnection?: boolean;
}

interface SqlAnchor {
	[key: string]: any;
	x: number;
	y: number;
	id: string;
	edgeAddable?: boolean;
	type: 'left' | 'right';
}

const asSqlFields = (value: unknown): SqlField[] =>
	Array.isArray(value) ? (value as SqlField[]) : [];

class SqlNode extends HtmlNode {
	/**
	 * 1.1.7版本后支持在view中重写锚点形状。
	 * 重写锚点新增
	 */
	getAnchorShape(anchorData: { x: number; y: number; type?: string }) {
		const { x, y, type } = anchorData;
		return h('rect', {
			x: x - 5,
			y: y - 5,
			width: 10,
			height: 10,
			className: `custom-anchor ${type === 'left' ? 'incomming-anchor' : 'outgoing-anchor'
				}`,
		});
	}
	setHtml(rootEl: SVGForeignObjectElement) {
		rootEl.innerHTML = '';
		const props = (this.props.model.properties || {}) as SqlNodeProperties;
		const fields = asSqlFields(props.fields);
		const tableName = String(props.tableName ?? '');
		rootEl.setAttribute('class', 'table-container');
		const container = document.createElement('div');
		container.className = `table-node table-color-${Math.ceil(
			Math.random() * 4,
		)}`;
		const tableNameElement = document.createElement('div');
		tableNameElement.innerText = tableName;
		tableNameElement.className = 'table-name';
		container.appendChild(tableNameElement);
		const fragment = document.createDocumentFragment();
		for (let i = 0; i < fields.length; i++) {
			const item = fields[i];
			const itemElement = document.createElement('div');
			itemElement.className = 'table-feild';
			const itemKey = document.createElement('span');
			itemKey.innerText = item.key;
			const itemType = document.createElement('span');
			itemType.innerText = item.type;
			itemType.className = 'feild-type';
			itemElement.appendChild(itemKey);
			itemElement.appendChild(itemType);
			fragment.appendChild(itemElement);
		}
		container.appendChild(fragment);
		rootEl.appendChild(container);
	}
}

class SqlNodeModel extends HtmlNodeModel {
	/**
	 * 给model自定义添加字段方法
	 */
	addField(item: SqlField) {
		const props = (this.properties || {}) as SqlNodeProperties;
		const fields = asSqlFields(props.fields);
		props.fields = fields;
		fields.unshift(item);
		this.setAttributes();
		// 为了保持节点顶部位置不变，在节点变化后，对节点进行一个位移,位移距离为添加高度的一半。
		this.move(0, 24 / 2);
		// 更新节点连接边的path
		this.incoming.edges.forEach((egde) => {
			// 调用自定义的更新方案
			(egde as any).updatePathByAnchor?.();
		});
		this.outgoing.edges.forEach((edge) => {
			// 调用自定义的更新方案
			(edge as any).updatePathByAnchor?.();
		});
	}
	getOutlineStyle() {
		const style = super.getOutlineStyle();
		style.stroke = 'none';
		style.hover!.stroke = 'none';
		return style;
	}
	// 如果不用修改锚地形状，可以重写颜色相关样式
	getAnchorStyle(anchorInfo?: any) {
		const style = super.getAnchorStyle();
		if (anchorInfo.type === 'left') {
			style.fill = 'red';
			style.hover!.fill = 'transparent';
			style.hover!.stroke = 'transpanrent';
			style.className = 'lf-hide-default';
		} else {
			style.fill = 'green';
		}
		return style;
	}
	setAttributes() {
		this.width = 200;
		const props = (this.properties || {}) as SqlNodeProperties;
		const fields = asSqlFields(props.fields);
		this.height = 60 + fields.length * 24;
		const circleOnlyAsTarget = {
			message: '只允许从右边的锚点连出',
			validate: (_sourceNode: any, _targetNode: any, sourceAnchor: any) => {
				return sourceAnchor.type === 'right';
			},
		};
		this.sourceRules.push(circleOnlyAsTarget);
		this.targetRules.push({
			message: '只允许连接左边的锚点',
			validate: (_sourceNode?: any, _targetNode?: any, _sourceAnchor?: any, targetAnchor?: any) => {
				return targetAnchor?.type === 'left';
			},
		});
	}
	getDefaultAnchor(): SqlAnchor[] {
		const {
			id,
			x,
			y,
			width,
			height,
			isHovered,
			isSelected,
			properties,
		} = this;
		const fields = asSqlFields((properties || {}).fields);
		const isConnection = Boolean((properties as SqlNodeProperties).isConnection);
		const anchors: SqlAnchor[] = [];
		fields.forEach((feild: SqlField, index: number) => {
			// 如果是连出，就不显示左边的锚点
			if (isConnection || !(isHovered || isSelected)) {
				anchors.push({
					x: x - width / 2 + 10,
					y: y - height / 2 + 60 + index * 24,
					id: `${id}_${feild.key}_left`,
					edgeAddable: false,
					type: 'left',
				});
			}
			if (!isConnection) {
				anchors.push({
					x: x + width / 2 - 10,
					y: y - height / 2 + 60 + index * 24,
					id: `${id}_${feild.key}_right`,
					type: 'right',
				});
			}
		});
		return anchors;
	}
}

export default {
	type: 'sql-node',
	model: SqlNodeModel,
	view: SqlNode,
};
