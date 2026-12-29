import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# 离线样例库使用全权本地账号，测试会话显式豁免 SHOW GRANTS 物理只读基线；
# 生产默认不豁免（WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT 未设置即 fail-closed）。
# 只读账号基线本身的拒绝行为由 test_round73_attack_surface_fixes.py 在 delenv 下锁定。
os.environ.setdefault("WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT", "1")

# test_algorithm_review_fixes.py 现已改为 pytest 可收集：
# 断言在模块加载时执行，sys.exit 只在直接运行时触发。
