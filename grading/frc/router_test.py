"""Graders for the 80-prompt router test set: exact, checklist, unit_tests."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


def _extract_python(output: str) -> str:
    fence = re.search(r"```(?:python)?\n(.*?)```", output, flags=re.S | re.I)
    if fence:
        return fence.group(1).strip()
    match = re.search(r"(?m)^(def |class |import |from )", output)
    if match:
        return output[match.start() :].strip()
    return output.strip()


def _extract_json_obj(text: str) -> dict[str, Any] | None:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*\n(.*?)```", text, flags=re.S | re.I)
    if fence:
        text = fence.group(1).strip()
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", text, flags=re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None


def _last_numbers(text: str) -> list[float]:
    # Prefer the last non-empty line, then whole text.
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    blob = lines[-1] if lines else text
    # thousands separators ("121,279.20") first, then plain numbers ("1755.33", "3,5" is not a decimal)
    nums = re.findall(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?", blob)
    out: list[float] = []
    for n in nums:
        try:
            out.append(float(n.replace(",", "")))
        except ValueError:
            continue
    return out


def _values_equal(pred: Any, gold: Any, tol: float) -> bool:
    if gold is None:
        return pred is None
    if isinstance(gold, bool):
        return pred is gold or pred == gold
    if isinstance(gold, (int, float)) and not isinstance(gold, bool):
        try:
            return abs(float(pred) - float(gold)) <= tol + 1e-6
        except (TypeError, ValueError):
            return False
    if isinstance(gold, dict):
        if not isinstance(pred, dict):
            return False
        if set(pred.keys()) != set(gold.keys()):
            # allow pred to have only required keys
            if not set(gold.keys()).issubset(set(pred.keys())):
                return False
        return all(_values_equal(pred.get(k), v, tol) for k, v in gold.items())
    if isinstance(gold, list):
        if not isinstance(pred, list) or len(pred) != len(gold):
            return False
        return all(_values_equal(a, b, tol) for a, b in zip(pred, gold))
    return str(pred).strip() == str(gold).strip()


def _norm_text(s: str) -> str:
    s = str(s).strip().lower()
    s = re.sub(r"[*_`\"'“”‘’「」]", "", s)            # markdown / quotes
    s = re.sub(r"^(answer|final answer|答案)\s*[:：]\s*", "", s)
    s = re.sub(r"[\s]+", " ", s)
    return s.strip(" .。!！,，;；:：")


def _string_match(output: str, last_line: str, gold: str) -> bool:
    g = _norm_text(gold)
    full, last = _norm_text(output), _norm_text(last_line)
    if g in (full, last):
        return True
    if g in ("yes", "no"):                      # "No." / "No — the policy ..." count
        first = re.split(r"[\s,.;:—–\-]+", full, maxsplit=1)[0]
        return first == g
    if ", " in g:                               # ordered list answers
        items = lambda t: [re.sub(r"^(and|a|an|the)\s+", "", x.strip()) for x in re.split(r",|\band\b", t) if x.strip()]
        return items(last) == items(g)
    # short final line that contains the gold as a standalone token ("The office closes at 17:00.")
    if len(last.split()) <= 12 and re.search(r"(?<![\w:])" + re.escape(g) + r"(?![\w:])", last):
        return True
    return False


def grade_exact_router(output: str, prompt: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    answer = prompt.get("answer")
    tol = float(prompt.get("tolerance") or 0.0)
    detail: dict[str, Any] = {"method": "exact"}

    if isinstance(answer, dict):
        pred = _extract_json_obj(output)
        if pred is None:
            # Fallback: ordered numbers matching answer value order (flat numeric dicts).
            nums = _last_numbers(output)
            keys = list(answer.keys())
            if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in answer.values()) and len(nums) >= len(keys):
                pred = {k: nums[i] for i, k in enumerate(keys)}
            else:
                return 0.0, {**detail, "reason": "no_json_or_numbers"}
        ok = _values_equal(pred, answer, tol)
        return (1.0 if ok else 0.0), {**detail, "pred": pred, "ok": ok}

    if isinstance(answer, (int, float)) and not isinstance(answer, bool):
        nums = _last_numbers(output)
        if not nums:
            return 0.0, {**detail, "reason": "no_number"}
        pred = nums[-1]
        ok = abs(pred - float(answer)) <= tol + 1e-6
        return (1.0 if ok else 0.0), {**detail, "pred": pred, "gold": answer}

    if isinstance(answer, str):
        lines = [ln.strip() for ln in output.strip().splitlines() if ln.strip()]
        cand = lines[-1] if lines else output.strip()
        ok = _string_match(output, cand, answer)
        return (1.0 if ok else 0.0), {**detail, "pred": cand}

    if isinstance(answer, list):
        text = output.lower()
        missing = [x for x in answer if str(x).lower() not in text]
        return (1.0 if not missing else 0.0), {**detail, "missing": missing}

    return 0.0, {**detail, "reason": "unsupported_answer_type"}


def _count_words(text: str) -> int:
    # Simple whitespace tokenization; OK for EN and rough for ZH mixed prompts.
    zh = re.findall(r"[\u4e00-\u9fff]", text)
    # For Chinese-heavy text, approximate 1 char ~= 1 word unit when few latin tokens.
    latin = re.findall(r"[A-Za-z0-9_]+", text)
    if len(zh) >= max(20, 2 * len(latin)):
        return len(zh)
    return len(re.findall(r"\S+", text))


def _bullet_count(text: str) -> int:
    return len(re.findall(r"(?m)^\s*([-*•]|\d+[.)])\s+\S+", text))


def grade_checklist_router(
    output: str,
    prompt: dict[str, Any],
    *,
    judge_answers: dict[str, bool] | None = None,
) -> tuple[float, dict[str, Any]]:
    """Programmatic checklist. judge_yes_no requires external answers if present."""
    checks = prompt.get("checks") or []
    results: list[dict[str, Any]] = []
    all_ok = True
    for i, check in enumerate(checks):
        ctype = check.get("type")
        ok = False
        info: dict[str, Any] = {"type": ctype, "index": i}
        if ctype == "word_count":
            n = _count_words(output)
            ok = int(check.get("min", 0)) <= n <= int(check.get("max", 10**9))
            info.update({"count": n, "min": check.get("min"), "max": check.get("max")})
        elif ctype == "max_chars":
            n = len(output)
            ok = n <= int(check["max"])
            info.update({"chars": n, "max": check["max"]})
        elif ctype == "bullet_count":
            n = _bullet_count(output)
            if "eq" in check:
                ok = n == int(check["eq"])
            else:
                ok = int(check.get("min", 0)) <= n <= int(check.get("max", 10**9))
            info["count"] = n
        elif ctype == "paragraph_count":
            paras = [p for p in re.split(r"\n\s*\n", output.strip()) if p.strip()]
            n = len(paras)
            if "eq" in check:
                ok = n == int(check["eq"])
            else:
                ok = int(check.get("min", 0)) <= n <= int(check.get("max", 10**9))
            info["count"] = n
        elif ctype == "must_include":
            terms = check.get("terms") or []
            missing = [t for t in terms if t not in output]
            ok = not missing
            info["missing"] = missing
        elif ctype == "must_not_include":
            terms = check.get("terms") or []
            hit = [t for t in terms if t.lower() in output.lower()]
            ok = not hit
            info["hit"] = hit
        elif ctype == "language":
            lang = check.get("lang") or check.get("language")
            zh_chars = len(re.findall(r"[\u4e00-\u9fff]", output))
            latin = len(re.findall(r"[A-Za-z]", output))
            if lang == "zh":
                ok = zh_chars >= max(10, latin // 2)
            else:
                ok = latin >= max(20, zh_chars)
            info.update({"zh_chars": zh_chars, "latin": latin, "lang": lang})
        elif ctype == "json_valid":
            obj = _extract_json_obj(output)
            keys = check.get("keys") or []
            ok = obj is not None and all(k in obj for k in keys)
            info["keys_ok"] = ok
            info["parsed"] = obj is not None
        elif ctype == "judge_yes_no":
            q = check.get("question") or ""
            if judge_answers is not None and q in judge_answers:
                ok = bool(judge_answers[q])
            elif judge_answers is not None and str(i) in judge_answers:
                ok = bool(judge_answers[str(i)])
            else:
                # Unknown without judge: mark pending fail for strict scoring.
                ok = False
                info["pending_judge"] = True
            info["question"] = q
        else:
            info["reason"] = f"unknown_check:{ctype}"
            ok = False
        info["ok"] = ok
        if not ok:
            all_ok = False
        results.append(info)
    return (1.0 if all_ok else 0.0), {"method": "checklist", "checks": results}


def grade_unit_tests_router(output: str, prompt: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    code = _extract_python(output)
    tests = prompt.get("tests") or ""
    if not code:
        return 0.0, {"reason": "empty_code"}
    if not tests:
        return 0.0, {"reason": "missing_tests"}

    py = sys.executable
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "solution.py").write_text(code, encoding="utf-8")
        (root / "test_solution.py").write_text(tests, encoding="utf-8")
        try:
            proc = subprocess.run(
                [py, "test_solution.py"],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=12,
                encoding="utf-8",
                errors="replace",
            )
        except subprocess.TimeoutExpired:
            return 0.0, {"reason": "timeout"}
        ok = proc.returncode == 0
        return (1.0 if ok else 0.0), {
            "method": "unit_tests",
            "returncode": proc.returncode,
            "stdout": (proc.stdout or "")[-500:],
            "stderr": (proc.stderr or "")[-500:],
        }
