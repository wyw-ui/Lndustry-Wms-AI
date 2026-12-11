import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# test_algorithm_review_fixes.py 现已改为 pytest 可收集：
# 断言在模块加载时执行，sys.exit 只在直接运行时触发。
