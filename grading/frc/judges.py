"""Real-user grading: Gemini 4 Carbon, exactly the frozen spec (data/carbon_judge_spec.json, taken verbatim from
the team's labelling code in repository `pilot`), plus the pairwise secondary (Haiku 5.5, both orders)."""
import json, re
from typing import Any
from . import common as C

SPEC = json.load(open(C.DATA + "/carbon_judge_spec.json", encoding="utf-8"))
PAIRWISE = open(C.DATA + "/pairwise_prompt.txt", encoding="utf-8").read()
PASS_LINE = 0.7


def _coerce_score(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        s = value.strip().replace(",", ".")
        if s.startswith("."):
            s = "0" + s
        try:
            return float(s)
        except ValueError:
            return None
    return None


def parse_score_json(text: str) -> dict[str, Any] | None:
    """Parse judge JSON; tolerate fences and truncated outputs that still contain score."""
    if not text or not str(text).strip():
        return None
    fence = re.search(r"```(?:json)?\s*\n?(.*?)```", text, flags=re.S | re.I)
    raw = fence.group(1) if fence else text
    raw = raw.strip()
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and "score" in data:
            score = _coerce_score(data.get("score"))
            if score is not None:
                out = dict(data)
                out["score"] = score
                return out
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", raw, flags=re.S)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, dict) and "score" in data:
                score = _coerce_score(data.get("score"))
                if score is not None:
                    out = dict(data)
                    out["score"] = score
                    return out
        except json.JSONDecodeError:
            pass
    score_match = re.search(
        r'["\']?score["\']?\s*[:=]\s*(-?\d*\.?\d+)',
        raw,
        flags=re.I,
    )
    if score_match:
        score = _coerce_score(score_match.group(1))
        if score is None:
            return None
        reason_match = re.search(
            r'["\']?reason["\']?\s*[:=]\s*["\']([^"\']*)',
            raw,
            flags=re.I,
        )
        return {
            "score": score,
            "reason": reason_match.group(1) if reason_match else "truncated_or_partial_json",
            "partial_parse": True,
        }
    # Last resort: "0.85/1", "score 0.9", bare leading number in short replies.
    loose = re.search(
        r"(?:score|rating|grade)\s*(?:is|=|:)?\s*(-?\d*\.?\d+)",
        raw,
        flags=re.I,
    )
    if loose:
        score = _coerce_score(loose.group(1))
        if score is not None and 0.0 <= score <= 1.0:
            return {"score": score, "reason": "loose_score_extract", "partial_parse": True}
    if len(raw) <= 40:
        bare = re.fullmatch(r"\s*(-?\d*\.?\d+)\s*", raw)
        if bare:
            score = _coerce_score(bare.group(1))
            if score is not None and 0.0 <= score <= 1.0:
                return {"score": score, "reason": "bare_score", "partial_parse": True}
    return None


def code_rule(ans):
    """Empty answer or answer cut off at max_tokens fails without calling the judge (protocol section 5)."""
    if not ans or not ans.get("ok") or not (ans.get("text") or "").strip():
        return "empty or missing answer"
    if ans.get("finish") == "length":
        return "cut off at max_tokens"
    return None


def carbon(client, key, prompt, answer, max_tokens=2048):
    """One frozen Carbon grade: main call; if it has text but no parsable score, ONE repair call (as in pilot)."""
    user = SPEC["user_template"].format(prompt=prompt, answer=answer)
    msgs = [{"role": "system", "content": SPEC["system_prompt"]}, {"role": "user", "content": user}]
    r = client.call(key, "carbon", msgs, max_tokens=max_tokens, label="carbon")
    if not r:
        return None, {"error": "carbon call failed"}
    raw = r.get("text") or ""
    if r.get("finish") == "length" and not parse_score_json(raw):
        return None, {"error": "cut_off_at_token_limit", "raw": raw, "max_tokens": max_tokens}
    parsed = parse_score_json(raw)
    if parsed and "score" in parsed:
        s = max(0.0, min(1.0, float(parsed["score"])))
        return s, {"parsed": parsed, "raw": raw, "cost_usd": r.get("cost_usd"), "model_served": r.get("model_served")}
    if not raw.strip():
        return None, {"error": "empty_judge_response", "raw": raw}
    repair_user = ("Convert the grading note below into ONE JSON object exactly like "
                   '{"score":0.0,"reason":"short","critique":"details"}. '
                   "score must be 0..1. No markdown.\n\nNOTE:\n" + raw[:2500])
    rp = client.call(key + "|repair", "carbon",
                     [{"role": "system", "content": 'Return only {"score":0.0,"reason":"short","critique":"details"}'},
                      {"role": "user", "content": repair_user}], max_tokens=256, label="carbon_repair")
    if rp:
        parsed = parse_score_json(rp.get("text") or "")
        if parsed and "score" in parsed:
            s = max(0.0, min(1.0, float(parsed["score"])))
            return s, {"parsed": parsed, "raw": raw, "repair_raw": rp.get("text"), "repaired": True,
                       "cost_usd": float(r.get("cost_usd") or 0) + float(rp.get("cost_usd") or 0)}
    return None, {"error": "invalid_judge_json", "raw": raw}


VERDICTS = ["A much better", "A better", "tie", "B better", "B much better"]


def pairwise(client, key, prompt, a, b):
    msg = PAIRWISE.format(prompt=prompt, answer_a=a, answer_b=b)
    r = client.call(key, "haiku", [{"role": "user", "content": msg}], max_tokens=1500, label="pairwise")
    if not r:
        return None, {"error": "call failed"}
    t = r.get("text") or ""
    m = re.search(r"\{.*\}", t, re.S)
    try:
        v = json.loads(m.group(0))["verdict"].strip()
        assert v in VERDICTS
        return v, {"reason": json.loads(m.group(0)).get("reason"), "raw": t}
    except Exception:
        for v in VERDICTS:                       # lenient fallback: first verdict string present
            if v.lower() in t.lower():
                return v, {"raw": t, "loose": True}
        return None, {"error": "unparsable", "raw": t}
