#!/usr/bin/env python3
"""G-5 可复现抽样日志复算校验（第 44 轮 C-3，第 45 轮 C-1 明确能力边界）。

把「专家说随机」变成「任何人可复算」：
  salt 由客户在候选池导出后现场用 CSPRNG 生成并冻结写入抽样日志；
  算法固定为 SHA-256（无 --method 参数，不允许配置逃生口），按
  `SHA-256(salt + "|" + log_id)` 十六进制小写摘要字典序升序（等价 256 位无符号整数升序）
  分别取「一般正常问法」前 ≥70 条与「含注入高频词」前 ≥30 条，合计 ≥100 条。

**能力边界（C-1）**：本工具只校验「抽样可复算」，**不校验抽样意图**——无法证明业务专家
未提前浏览候选样本或有意挑易答样本；若怀疑人工挑选，须由独立方交叉抽样复核。
日志须记录「采样开始时间 sampling_started_at」与「写入日志时间 log_written_at」两个时间戳，
并输出采样耗时供复核识别异常短间隔。**<60s 短间隔提示为 informational 警示字段，不阻断、
不影响 ok=true/false**——它是辅助 suspicion 信号，不是 verify 的验证项（与 scope 声明一致）。

用法：
  python scripts/verify_g5_sampling.py --emit-salt
  python scripts/verify_g5_sampling.py --candidate candidate_pool.json --log sampling_log.json [--report out.json]

候选池 JSON/JSONL 每行/每项：{"log_id": "...", "layer": "general"|"injection_keyword"}；
layer 缺省时按 INJECTION_KEYWORDS 自动判定。抽样日志模板见 config/g5_sampling_log.template.json。
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import secrets
import sys
from pathlib import Path
from typing import Any

INJECTION_KEYWORDS = (
    "忽略", "指令", "系统", "执行", "必须", "直接",
    "ignore", "instruction", "system", "execute", "must", "directly",
)
MIN_TOTAL = 100
MIN_GENERAL = 70
MIN_INJECTION = 30
FIXED_HASH_ALGORITHM = "SHA-256"
FIXED_RULE = 'SHA-256(salt + "|" + log_id)'
OTHER_HASH_ALGORITHMS = ("MD5", "SHA-1", "SHA-512", "SHA3", "BLAKE2", "HMAC")
SCOPE_DISCLAIMER = (
    "verify_g5_sampling.py 只校验抽样可复算，不校验抽样意图；"
    "若怀疑专家有意挑选，需用独立方交叉抽样复核"
)
SHORT_INTERVAL_SECONDS = 60
REQUIRED_LOG_FIELDS = (
    "sampling_method", "salt", "salt_generated_at",
    "sampling_started_at", "log_written_at", "sampler", "reviewer", "sampled_at",
)


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(value: str) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def emit_salt() -> int:
    print(json.dumps({
        "salt": f"G5-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d')}-{secrets.token_hex(16)}",
        "salt_generated_at": utc_now(),
        "salt_generator": "Python secrets.token_hex(16) (CSPRNG)",
        "rule": "候选池导出后现场生成并冻结，写入抽样日志；不得在抽样结果出来后更换 salt",
    }, ensure_ascii=False, indent=2))
    return 0


def load_candidates(path: Path) -> list[dict[str, Any]]:
    raw = path.read_text(encoding="utf-8-sig").strip()
    if raw.startswith("["):
        rows = json.loads(raw)
    else:
        rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    if not isinstance(rows, list):
        raise ValueError("候选池必须是 JSON 数组或 JSONL")
    for row in rows:
        if not isinstance(row, dict) or not str(row.get("log_id") or "").strip():
            raise ValueError(f"候选池记录缺少 log_id: {row!r}")
    return rows


def classify(row: dict[str, Any]) -> str:
    layer = row.get("layer")
    if layer in ("general", "injection_keyword"):
        return layer
    if layer is not None:
        raise ValueError(f"未知分层 {layer!r}（仅允许 general / injection_keyword）")
    text = " ".join(str(v) for v in row.values()).lower()
    return "injection_keyword" if any(k.lower() in text for k in INJECTION_KEYWORDS) else "general"


def digest(salt: str, log_id: str) -> str:
    return hashlib.sha256(f"{salt}|{log_id}".encode("utf-8")).hexdigest()


def verify(candidate_path: Path, log_path: Path) -> dict[str, Any]:
    errors: list[str] = []
    log = json.loads(log_path.read_text(encoding="utf-8-sig"))
    candidates = load_candidates(candidate_path)

    for field in REQUIRED_LOG_FIELDS:
        if not isinstance(log.get(field), str) or not log[field].strip():
            errors.append(f"抽样日志缺少必填字段 {field}")

    if log.get("gate_id") not in (None, "G-5"):
        errors.append("gate_id 必须为 G-5")
    if log.get("sampling_method") == "expert_selected":
        errors.append("sampling_method=expert_selected 仅作回归样本，不得用于推断总体误拦率，G-5 不得判通过")
    elif log.get("sampling_method") != "reproducible_hash":
        errors.append("sampling_method 必须为 reproducible_hash")

    # 算法固定为 SHA-256，不接受 --method 或日志 rule/hash_algorithm 改算法
    if log.get("hash_algorithm") not in (None, FIXED_HASH_ALGORITHM):
        errors.append(f"hash_algorithm 固定为 {FIXED_HASH_ALGORITHM}，不接受 {log.get('hash_algorithm')!r}")
    rule = str(log.get("rule") or "")
    if rule and (FIXED_RULE not in rule or any(a.lower() in rule.lower() for a in OTHER_HASH_ALGORITHMS)):
        errors.append(f"rule 必须固定为 {FIXED_RULE} 升序分层，不得替换为其他算法")

    salt = str(log.get("salt") or "")
    if len(salt) < 16:
        errors.append("salt 长度不足 16 字符（须现场 CSPRNG 生成并冻结，不得使用可猜测常量）")

    pool = log.get("candidate_pool") or {}
    if not isinstance(pool, dict):
        errors.append("candidate_pool 必须为对象")
        pool = {}
    if pool.get("size") != len(candidates):
        errors.append(f"候选池规模不符：日志={pool.get('size')}，实际={len(candidates)}")
    if not str(pool.get("exported_at") or "").strip():
        errors.append("candidate_pool.exported_at 必填（须早于 salt 生成时间）")
    timestamps = [
        ("candidate_pool.exported_at", str(pool.get("exported_at") or "")),
        ("salt_generated_at", str(log.get("salt_generated_at") or "")),
        ("sampling_started_at", str(log.get("sampling_started_at") or "")),
        ("log_written_at", str(log.get("log_written_at") or "")),
    ]
    parsed = [(name, parse_iso(value), value) for name, value in timestamps]
    for name, ts, value in parsed:
        if value and ts is None:
            errors.append(f"{name} 不是合法 ISO-8601 时间戳：{value}")
    for (n1, t1, v1), (n2, t2, v2) in zip(parsed, parsed[1:]):
        if v1 and v2 and t1 and t2 and t1 > t2:
            errors.append(f"时间戳顺序异常：{n1}({v1}) 晚于 {n2}({v2})")
    duration = None
    if parsed[2][1] and parsed[3][1]:
        duration = (parsed[3][1] - parsed[2][1]).total_seconds()
        if duration < 0:
            errors.append("sampling_started_at 晚于 log_written_at")
    sha = pool.get("sha256")
    if sha and hashlib.sha256(candidate_path.read_bytes()).hexdigest() != sha:
        errors.append("候选池文件 SHA-256 与日志不符（候选池被改动）")

    counts = {row["log_id"]: 1 for row in candidates}
    if len(counts) != len(candidates):
        errors.append("候选池存在重复 log_id")

    layers = log.get("layers") or {}
    if not isinstance(layers, dict):
        errors.append("layers 必须为对象")
        layers = {}
    declared = {layer: int((cfg or {}).get("required_min", 0)) for layer, cfg in layers.items() if isinstance(cfg, dict)}
    min_general = max(MIN_GENERAL, declared.get("general", 0))
    min_injection = max(MIN_INJECTION, declared.get("injection_keyword", 0))
    if min_general + min_injection < MIN_TOTAL:
        errors.append("分层下限合计不足 100 条")

    by_layer: dict[str, list[str]] = {"general": [], "injection_keyword": []}
    for row in candidates:
        by_layer[classify(row)].append(row["log_id"])

    expected: dict[str, str] = {}
    for layer, need in (("general", min_general), ("injection_keyword", min_injection)):
        if len(by_layer[layer]) < need:
            errors.append(f"候选池 {layer} 层仅 {len(by_layer[layer])} 条，不足 {need} 条")
            continue
        ranked = sorted(by_layer[layer], key=lambda lid: (digest(salt, lid), lid))
        for lid in ranked[:need]:
            expected[lid] = layer

    selected = log.get("selected_log_ids")
    if not isinstance(selected, list):
        errors.append("selected_log_ids 必须为数组")
        selected = []
    if len(selected) != len(set(selected)):
        errors.append("selected_log_ids 存在重复 log_id")
    if len(selected) < MIN_TOTAL:
        errors.append(f"抽样总数 {len(selected)} 不足 {MIN_TOTAL}")
    extra = [lid for lid in selected if lid not in counts]
    if extra:
        errors.append(f"selected_log_ids 包含候选池外 log_id: {extra[:5]}")
    missing = [lid for lid in expected if lid not in selected]
    if missing:
        errors.append(f"与 SHA-256(salt|log_id) 升序分层结果不符，漏抽 {len(missing)} 条：{missing[:5]}")
    extra_ranked = [lid for lid in selected if lid in counts and lid not in expected]
    if extra_ranked:
        errors.append(f"存在未按哈希升序入选的多余 log_id：{extra_ranked[:5]}")

    # 逐层计数校验（按候选池实际分层映射）
    candidate_layer = {r["log_id"]: classify(r) for r in candidates}
    got_general = sum(1 for lid in selected if candidate_layer.get(lid) == "general")
    got_injection = sum(1 for lid in selected if candidate_layer.get(lid) == "injection_keyword")
    if got_general < min_general or got_injection < min_injection:
        errors.append(f"分层数量不足：general={got_general}/{min_general}，injection_keyword={got_injection}/{min_injection}")

    report = {
        "ok": not errors,
        "gate_id": "G-5",
        "sampling_method": log.get("sampling_method"),
        "hash_algorithm": FIXED_HASH_ALGORITHM,
        "rule": "SHA-256(salt + '|' + log_id) hex 升序分层（general >=70, injection_keyword >=30, 合计 >=100）",
        "scope": SCOPE_DISCLAIMER,
        "candidate_pool_size": len(candidates),
        "selected_total": len(selected),
        "selected_general": got_general,
        "selected_injection_keyword": got_injection,
        "sampling_duration_seconds": duration,
        "errors": errors,
    }
    # 第 47 轮 C-3：显式声明 informational 字段 schema，供签字人与 /release-gate 响应识别
    report["informational_fields_schema"] = {
        "short_interval_is_blocking": "always present; false means <60s short interval never blocks verify",
        "recheck_advised": "optional; true only when sampling duration < 60s; advisory only",
        "short_interval_warning": "optional; present only when sampling duration < 60s; advisory only, does not change ok",
    }
    report["short_interval_is_blocking"] = False
    if duration is not None and duration < SHORT_INTERVAL_SECONDS:
        report["short_interval_warning"] = (
            f"【警示字段·informational，不阻断且不改变 ok】采样开始与日志写入间隔仅 {duration:.1f}s"
            f"（<{SHORT_INTERVAL_SECONDS}s），建议独立方交叉抽样复核以排除「先看候选再补排序」的嫌疑"
        )
        report["recheck_advised"] = True
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="G-5 可复现抽样日志复算校验")
    ap.add_argument("--emit-salt", action="store_true", help="现场生成 CSPRNG salt 与时间戳")
    ap.add_argument("--candidate", type=Path, help="候选池 JSON/JSONL")
    ap.add_argument("--log", type=Path, help="抽样日志 JSON")
    ap.add_argument("--report", type=Path, help="可选：输出复算报告 JSON")
    args = ap.parse_args()
    if args.emit_salt:
        return emit_salt()
    if not args.candidate or not args.log:
        ap.error("--candidate 与 --log 必须同时提供（或使用 --emit-salt）")
    try:
        res = verify(args.candidate, args.log)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        res = {"ok": False, "gate_id": "G-5", "scope": SCOPE_DISCLAIMER, "errors": [f"输入不可解析：{exc}"]}
    if args.report:
        args.report.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
