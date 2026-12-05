// ============================================================================
// WMS 通用「当前登录用户」取值
//
// 用途：收货员 / 质检员 / 上架执行人 / 拣货员 / 复核员等作业页面默认带出当前登录用户，
//       用户仍可在 WmsUserSelect 下拉里改选他人。
//
// 注意：系统用户 Id 是雪花 Id，可能超过 JS 安全整数（Number.MAX_SAFE_INTEGER）。
//       这里保持后端原值的字符串形式，绝不做 Number() 转换；比较时也统一用 String()。
// ============================================================================
import { storeToRefs } from 'pinia';
import { useUserInfo } from '/@/stores/userInfo';

export interface WmsCurrentUser {
	/** 用户 Id（字符串形式，避免精度丢失；未取到为空串） */
	id: string;
	/** 姓名（优先真实姓名，回退账号） */
	name: string;
}

/** 取当前登录用户；页面 setup 里调用即可，未登录/未加载时返回空值让用户自行选择 */
export function useWmsCurrentUser(): WmsCurrentUser {
	const stores = useUserInfo();
	const { userInfos } = storeToRefs(stores);
	const info = userInfos.value as any;
	return {
		id: info?.id == null ? '' : String(info.id),
		name: info?.realName || info?.account || '',
	};
}
