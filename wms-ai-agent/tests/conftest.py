import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# 该脚本用顶层断言与 sys.exit 输出结果，直接被 pytest 收集会触发 INTERNALERROR。
# 它仍可通过 python tests/test_algorithm_review_fixes.py 单独运行。
collect_ignore = ["test_algorithm_review_fixes.py"]
