"""Grading rules of the 2026-12-19 public test (PROTOCOL.md, section 4). This exact file is used by the run.

  * code-graded parts: IFEval (Google's checker as packaged in lm-eval, strict), exact final number (tolerance 1e-6),
    MBPP unit tests (all of the dataset's asserts, run against the answer's code in a separate process);
  * judged parts: Gemini 4 Carbon, frozen spec, pass at score >= 0.7; for business tasks the judge also sees the
    task's checklist;
  * an empty answer, or one cut off at max_tokens, fails without grading;
  * Amendment 1 (made after the 5-prompt check run, before the full run): if the judge's reply is cut off at its
    2,048-token limit without a grade, the judge is asked once more with a limit of 8,192 tokens.
The helper modules (frc/router_test.py, frc/ifeval_grader.py, frc/judges.py) are published next to this file.
"""
from frc import judges as J
from frc import router_test as RT
from frc.ifeval_grader import grade_ifeval

JUDGED = ("real_user", "business")


def mbpp_test_file(row):
    """The answer's code is saved as solution.py; the tests import it, then run every assert of the dataset."""
    return "\n".join(["from solution import *"] + list(row.get("test_imports") or []) + list(row["tests"])) + "\n"


def code_grade(row, ans):
    """Code-graded parts. An empty answer or one cut off at max_tokens fails (protocol section 3)."""
    why = J.code_rule(ans)
    if why:
        return {"passed": False, "score": 0.0, "detail": {"reason": why}}
    try:
        if row["grading"] == "ifeval":
            s, d = grade_ifeval(ans["text"], row)
        elif row["grading"] == "exact_number":
            s, d = RT.grade_exact_router(ans["text"], {"answer": row["answer"], "tolerance": 1e-6})
        elif row["grading"] == "unit_tests":
            s, d = RT.grade_unit_tests_router(ans["text"], {"tests": mbpp_test_file(row)})
        else:
            raise ValueError(row["grading"])
        return {"passed": float(s) >= 1.0, "score": float(s), "detail": d}
    except Exception as e:                                 # a grader error never crashes the run; it is a fail, logged
        return {"passed": False, "score": 0.0, "detail": {"grader_error": f"{type(e).__name__}: {e}"[:300]}}


def judge_task_text(row):
    if row["part"] == "business":
        return row["prompt"] + "\n\nRequirements the answer must meet (written by the task author):\n" + \
            "\n".join(f"- {c}" for c in row["checklist"])
    return row["prompt"]


def judge_grade(client, key, row, ans):
    """Gemini 4 Carbon with the frozen judge spec (judge_spec.json) and one repair attempt (frc/judges.py)."""
    why = J.code_rule(ans)
    if why:
        return {"passed": False, "score": 0.0, "detail": {"reason": why}}
    s, d = J.carbon(client, key, judge_task_text(row), ans["text"])
    long_retry = False
    if s is None and d.get("error") == "cut_off_at_token_limit":
        # Amendment 1: the judge spent its 2,048-token limit thinking and wrote no grade; ask once more with 8,192.
        long_retry = True
        s, d = J.carbon(client, key + "|8k", judge_task_text(row), ans["text"], max_tokens=8192)
    if s is None:
        return {"passed": None, "score": None, "detail": {"judge_error": d.get("error"), "long_retry": long_retry}}
    p = d.get("parsed") or {}
    return {"passed": s >= J.PASS_LINE, "score": s,
            "detail": {"reason": p.get("reason"), "critique": p.get("critique"), "repaired": bool(d.get("repaired")),
                       "long_retry": long_retry}}
