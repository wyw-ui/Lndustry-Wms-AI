// ============================================================================
//
//
// ============================================================================
import { storeToRefs } from 'pinia';
import { useUserInfo } from '/@/stores/userInfo';

export interface WmsCurrentUser {
	
	id: string;
	
	name: string;
}


export function useWmsCurrentUser(): WmsCurrentUser {
	const stores = useUserInfo();
	const { userInfos } = storeToRefs(stores);
	const info = userInfos.value as any;
	return {
		id: info?.id == null ? '' : String(info.id),
		name: info?.realName || info?.account || '',
	};
}
