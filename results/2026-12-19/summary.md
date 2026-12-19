# 2026-12-19 public test: results

200 prompts; each answered once by our router, OpenRouter Auto and always-Terra. Costs are the per-call costs reported by OpenRouter, every call of our router included. Computed by `analysis/recompute.py` from `answers.jsonl` and `grades.jsonl`.

## Cost

| | Our router | OpenRouter Auto | Always Terra |
|---|---|---|---|
| Total cost, 200 prompts | $0.0649 | $0.6947 | $0.2312 |

**Our router cost 9.3% of Auto's cost** (95% interval 6.3% to 14.4%), and 28.1% of always-Terra's (20.9% to 38.9%).

| Part | Ours | Auto | Terra |
|---|---|---|---|
| instruction following | $0.0085 | $0.1731 | $0.0575 |
| math | $0.0019 | $0.0221 | $0.0129 |
| coding | $0.0252 | $0.0289 | $0.0193 |
| real user | $0.0280 | $0.4559 | $0.1297 |
| business | $0.0014 | $0.0146 | $0.0117 |

## Quality: our router vs OpenRouter Auto

Graded prompts: 200 (excluded for both systems: 0).

Passed: ours 90.5%, Auto 92.5%; difference -2.0 points (95% interval -6.0 to +2.0). Only ours passed: 7; only Auto passed: 11.

| Part | n | Ours | Auto |
|---|---|---|---|
| instruction following | 50 | 80.0% | 82.0% |
| math | 40 | 97.5% | 100.0% |
| coding | 40 | 95.0% | 95.0% |
| real user | 40 | 85.0% | 92.5% |
| business | 30 | 100.0% | 96.7% |

Real-user and business answers were graded by an AI judge (Gemini 4 Carbon); the others by code. With this many prompts the quality difference is uncertain by several points; this test measures cost.

## Quality on the code-graded prompts: our router vs always-Terra

Passed: ours 90.0%, Terra 93.8%; difference -3.8 points (95% interval -9.2 to +1.5), on 130 prompts.

## Models used

OpenRouter Auto chose: GPT-6.1 Terra 114, GPT-6 Luna 50, Claude Sonnet 5.5 36.

Our router's route: luna 190, luna+terra 10.
(luna = Luna's answer kept; retry = rewritten once for a length limit; terra = escalated after the code check.)
