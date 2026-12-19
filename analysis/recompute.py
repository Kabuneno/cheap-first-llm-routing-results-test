"""Recompute every number of the 2026-12-19 test from the published files (PROTOCOL.md, section 5).

    python recompute.py --results results/2026-12-19 --prompts prompts

Reads answers.jsonl and grades.jsonl, writes summary.json and summary.md next to them. Standard library only.
"""
import argparse
import collections
import json
import os
import random

SEED = 20261219
B = 10000
JUDGED = ("real_user", "business")
PART_ORDER = ["instruction_following", "math", "coding", "real_user", "business"]
NAMES = {"openai/gpt-6-luna": "GPT-6 Luna", "openai/gpt-6.1-terra": "GPT-6.1 Terra",
         "anthropic/claude-sonnet-5.5": "Claude Sonnet 5.5", "deepseek/deepseek-v4.1-flash": "DeepSeek V4.1 Flash"}


def name(m):
    for k, v in NAMES.items():
        if m and m.startswith(k):
            return v
    return m or "?"


def load(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def strat_boot(groups, stat, rng):
    """95% interval of stat(sample) by resampling prompts within each part (10,000 resamples)."""
    vals = []
    for _ in range(B):
        sample = [x for g in groups for x in (rng.choice(g) for _ in range(len(g)))]
        v = stat(sample)
        if v is not None:
            vals.append(v)
    vals.sort()
    return vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]


def by_part(items):
    g = collections.defaultdict(list)
    for x in items:
        g[x["part"]].append(x)
    return [g[p] for p in PART_ORDER if g.get(p)]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--prompts", default=None)
    a = ap.parse_args(argv)
    A = load(os.path.join(a.results, "answers.jsonl"))
    G = load(os.path.join(a.results, "grades.jsonl"))
    ans = collections.defaultdict(dict)
    for r in A:
        ans[r["prompt_id"]][r["system"]] = r
    grd = collections.defaultdict(dict)
    for r in G:
        grd[r["prompt_id"]][r["system"]] = r
    pids = [p for p in ans if all(s in ans[p] for s in ("ours", "auto", "terra"))]
    part = {p: ans[p]["ours"]["part"] for p in pids}
    rng = random.Random(SEED)
    R = {"n_prompts": len(pids), "per_part_n": dict(collections.Counter(part.values()))}

    # ---- 1. cost (primary)
    C = [{"part": part[p], **{s: float(ans[p][s]["cost_usd"] or 0) for s in ("ours", "auto", "terra")}} for p in pids]
    tot = {s: sum(x[s] for x in C) for s in ("ours", "auto", "terra")}
    ratio = lambda xs, s: (sum(x["ours"] for x in xs) / sum(x[s] for x in xs)) if sum(x[s] for x in xs) else None
    R["cost"] = {"total_usd": {k: round(v, 6) for k, v in tot.items()},
                 "ours_over_auto": round(tot["ours"] / tot["auto"], 4) if tot["auto"] else None,
                 "ours_over_auto_ci95": [round(v, 4) for v in strat_boot(by_part(C), lambda xs: ratio(xs, "auto"), rng)],
                 "ours_over_terra": round(tot["ours"] / tot["terra"], 4) if tot["terra"] else None,
                 "ours_over_terra_ci95": [round(v, 4) for v in strat_boot(by_part(C), lambda xs: ratio(xs, "terra"), rng)],
                 "per_part_usd": {pt: {s: round(sum(x[s] for x in C if x["part"] == pt), 6) for s in ("ours", "auto", "terra")}
                                  for pt in PART_ORDER if any(x["part"] == pt for x in C)}}

    # ---- 2. quality, ours vs Auto (judged prompts with a missing grade for either system are excluded for both)
    def pairs(sys_b, parts):
        out, excl = [], []
        for p in pids:
            if part[p] not in parts:
                continue
            ga, gb = grd[p].get("ours"), grd[p].get(sys_b)
            if not ga or not gb or ga["passed"] is None or gb["passed"] is None:
                excl.append(p); continue
            out.append({"part": part[p], "a": int(bool(ga["passed"])), "b": int(bool(gb["passed"]))})
        return out, excl

    def quality(sys_b, parts):
        P, excl = pairs(sys_b, parts)
        diff = lambda xs: 100.0 * sum(x["a"] - x["b"] for x in xs) / len(xs) if xs else None
        lo, hi = strat_boot(by_part(P), diff, rng) if P else (None, None)
        per = {}
        for pt in PART_ORDER:
            xs = [x for x in P if x["part"] == pt]
            if xs:
                per[pt] = {"n": len(xs), "ours_pass_pct": round(100 * sum(x["a"] for x in xs) / len(xs), 1),
                           f"{sys_b}_pass_pct": round(100 * sum(x["b"] for x in xs) / len(xs), 1)}
        return {"n_graded": len(P), "excluded": excl,
                "ours_pass_pct": round(100 * sum(x["a"] for x in P) / len(P), 1) if P else None,
                f"{sys_b}_pass_pct": round(100 * sum(x["b"] for x in P) / len(P), 1) if P else None,
                "difference_points": round(diff(P), 1) if P else None,
                "difference_ci95": [round(lo, 1), round(hi, 1)] if P else None,
                "ours_only_passed": sum(1 for x in P if x["a"] and not x["b"]),
                f"{sys_b}_only_passed": sum(1 for x in P if x["b"] and not x["a"]), "per_part": per}

    R["quality_vs_auto"] = quality("auto", PART_ORDER)
    R["quality_vs_terra_code_graded"] = quality("terra", [p for p in PART_ORDER if p not in JUDGED])

    # ---- 3. which models were used, and how our router routed
    R["auto_models"] = dict(collections.Counter(name((ans[p]["auto"]["models_used"] or [None])[0]) for p in pids))
    R["ours_routes"] = dict(collections.Counter(ans[p]["ours"]["route"] for p in pids))
    R["unanswered"] = {s: [p for p in pids if not ans[p][s]["answered"]] for s in ("ours", "auto", "terra")}
    nr = os.path.join(a.results, "not_run.json")
    if os.path.exists(nr):
        R["not_run"] = json.load(open(nr))
    json.dump(R, open(os.path.join(a.results, "summary.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    md = render(R)
    open(os.path.join(a.results, "summary.md"), "w", encoding="utf-8").write(md)
    print(md)
    return R


def render(R):
    c, q, t = R["cost"], R["quality_vs_auto"], R["quality_vs_terra_code_graded"]
    L = ["# 2026-12-19 public test: results", "",
         f"{R['n_prompts']} prompts; each answered once by our router, OpenRouter Auto and always-Terra. "
         "Costs are the per-call costs reported by OpenRouter, every call of our router included. "
         "Computed by `analysis/recompute.py` from `answers.jsonl` and `grades.jsonl`.", "",
         "## Cost", "",
         "| | Our router | OpenRouter Auto | Always Terra |", "|---|---|---|---|",
         f"| Total cost, {R['n_prompts']} prompts | ${c['total_usd']['ours']:.4f} | ${c['total_usd']['auto']:.4f} | ${c['total_usd']['terra']:.4f} |",
         ""]
    if c["ours_over_auto"]:
        L += [f"**Our router cost {100 * c['ours_over_auto']:.1f}% of Auto's cost** "
              f"(95% interval {100 * c['ours_over_auto_ci95'][0]:.1f}% to {100 * c['ours_over_auto_ci95'][1]:.1f}%), "
              f"and {100 * c['ours_over_terra']:.1f}% of always-Terra's "
              f"({100 * c['ours_over_terra_ci95'][0]:.1f}% to {100 * c['ours_over_terra_ci95'][1]:.1f}%).", ""]
    L += ["| Part | Ours | Auto | Terra |", "|---|---|---|---|"]
    for pt, v in c["per_part_usd"].items():
        L.append(f"| {pt.replace('_', ' ')} | ${v['ours']:.4f} | ${v['auto']:.4f} | ${v['terra']:.4f} |")
    L += ["", "## Quality: our router vs OpenRouter Auto", "",
          f"Graded prompts: {q['n_graded']} (excluded for both systems: {len(q['excluded'])}"
          + (f": {', '.join(q['excluded'])}" if q["excluded"] else "") + ").", "",
          f"Passed: ours {q['ours_pass_pct']}%, Auto {q['auto_pass_pct']}%; difference {q['difference_points']:+.1f} points "
          f"(95% interval {q['difference_ci95'][0]:+.1f} to {q['difference_ci95'][1]:+.1f}). "
          f"Only ours passed: {q['ours_only_passed']}; only Auto passed: {q['auto_only_passed']}.", "",
          "| Part | n | Ours | Auto |", "|---|---|---|---|"]
    for pt, v in q["per_part"].items():
        L.append(f"| {pt.replace('_', ' ')} | {v['n']} | {v['ours_pass_pct']}% | {v['auto_pass_pct']}% |")
    L += ["", "Real-user and business answers were graded by an AI judge (Gemini 4 Carbon); the others by code. "
          "With this many prompts the quality difference is uncertain by several points; this test measures cost.", "",
          "## Quality on the code-graded prompts: our router vs always-Terra", "",
          f"Passed: ours {t['ours_pass_pct']}%, Terra {t['terra_pass_pct']}%; difference {t['difference_points']:+.1f} points "
          f"(95% interval {t['difference_ci95'][0]:+.1f} to {t['difference_ci95'][1]:+.1f}), on {t['n_graded']} prompts.", "",
          "## Models used", "",
          "OpenRouter Auto chose: " + ", ".join(f"{k} {v}" for k, v in sorted(R["auto_models"].items(), key=lambda x: -x[1])) + ".", "",
          "Our router's route: " + ", ".join(f"{k} {v}" for k, v in sorted(R["ours_routes"].items(), key=lambda x: -x[1])) + ".",
          "(luna = Luna's answer kept; retry = rewritten once for a length limit; terra = escalated after the code check.)", ""]
    un = {s: v for s, v in R["unanswered"].items() if v}
    if un:
        L += ["Unanswered after all retries (counted as failed): " + "; ".join(f"{s}: {', '.join(v)}" for s, v in un.items()), ""]
    if R.get("not_run", {}).get("not_run"):
        L += [f"Not run (spending cap reached): {', '.join(R['not_run']['not_run'])}", ""]
    return "\n".join(L)


if __name__ == "__main__":
    main()
