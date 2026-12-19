# Protocol: the 2026-12-19 public test

This file, the prompts and the grading rules were committed to this repository **before** any system answers a test prompt. The results are committed afterwards in `results/2026-12-19/`. The commit history is the record that nothing was changed after seeing the answers.

## 1. Purpose

A small, fully public comparison of our router with OpenRouter Auto and with always using GPT-6.1 Terra, on 200 prompts whose texts, answers and grades are all published. It complements the pre-registered evaluation in our paper (441 single-turn prompts, 200 conversations), whose data is not public. This test covers single requests only.

What this test can show: the **cost** of each system on the same requests, measured precisely. What it cannot show: equal quality. With 200 prompts the quality difference has an uncertainty of roughly ±3.5 points, so it is reported, not used for a claim.

## 2. Prompts (200)

| Part | Source | Licence | Count | Graded by |
|---|---|---|---|---|
| Instruction following | IFEval | Apache-2.0 | 50 | Google's official IFEval checker (strict) |
| Math | GSM8K 30, CMATH 10 | MIT, CC-BY-4.0 | 40 | Exact final number (tolerance 1e-6) |
| Coding | MBPP (sanitized, test split) | CC-BY-4.0 | 40 | The dataset's unit tests, all must pass |
| Real-user requests | Arena-Hard-Auto v0.1 | Apache-2.0 | 40 | AI judge (Section 4) |
| Business tasks | Written by the team | CC-BY-4.0 | 30 | AI judge with a written checklist (Section 4) |

- **Public datasets (170):** drawn by `prompts/select_prompts.py`: seed 20261219; each dataset at the revision current on the day of the draw (recorded in `prompts/selection_manifest.json`); items that appeared in any of the team's earlier development or test sets are excluded; real-user prompts must pass the length and content rules of our earlier tests; within each source the quota is taken in the seeded order. Nobody chooses prompts by hand.
- **Business tasks (30):** written by the team before any answer existed, each with a checklist of 4 requirements (`prompts/business_tasks.jsonl`).
- **Prompt formats:** math prompts end with "Put the final number alone on the last line" (Chinese equivalent for CMATH). MBPP prompts show the task and the first of its unit tests, and ask for one Python code block; grading uses all of its tests.
- **Content screen:** before the commit, a team member reads all 40 real-user and 30 business prompts. A prompt that could insult or cause harm is replaced by the next item in the same seeded order, and the replacement is recorded in the manifest.

## 3. Systems

All three receive the identical request, once, through OpenRouter.

| System | What it is |
|---|---|
| **Our router** | The frozen router described in the paper, unchanged: GPT-6 Luna answers; a length check and a code check can trigger one rewrite or an escalation to GPT-6.1 Terra. Its cost includes every call it makes, checks included. Only its route (Luna / rewrite / Terra) is published, not its internals. |
| **OpenRouter Auto** | `openrouter/auto`, restricted to the same four models (GPT-6 Luna, GPT-6.1 Terra, DeepSeek V4.1 Flash, Claude Sonnet 5.5), cost setting "low", exactly as in the paper's test. |
| **Always Terra** | Every request answered by GPT-6.1 Terra with the same settings our router uses when it escalates. |

- Costs are the per-call costs that OpenRouter reports, summed per prompt.
- A failed API call is retried with increasing waits, up to 8 attempts, by the same client as in the paper's test. A received answer is never re-asked to get a better one.
- Every system's answer is capped at 8,192 tokens. An empty answer, or one cut off at the cap, counts as failed.

## 4. Grading

- **Code-graded parts (130 prompts):** Google's IFEval checker as packaged in lm-eval (strict: every instruction must be followed); the last number in the answer must equal the key; MBPP code must pass all of the dataset's tests, run in a separate process with a 12-second limit. Applied to all three systems.
- **Judged parts (70 prompts):** Gemini 4 Carbon (not in the pool, not told which system wrote the answer) gives a score from 0 to 1; 0.7 or more passes. The judge prompt and settings are the same as in the paper's test and are published in `grading/data/carbon_judge_spec.json`. For business tasks the judge also receives the task's checklist. **Only our router and Auto are judged** on these 70 prompts, to stay within budget; Terra's answers on them are published with their cost but not graded.
- If the judge gives no usable grade after one repair attempt (and, under Amendment 1, after one retry with a larger token limit), the prompt is excluded **for both systems** and listed in the results.

## 5. What is reported

Computed by `analysis/recompute.py` from the published files only (standard Python, no other packages):

1. **Primary:** cost ratio, our router's total cost divided by Auto's on the same 200 prompts, with a 95% interval from a paired bootstrap (10,000 resamples within parts, seed 20261219).
2. Pass rates of our router and Auto, overall and per part; the paired difference (our wins minus our losses) with a 95% bootstrap interval.
3. On the 130 code-graded prompts, the same for our router against always-Terra, and Terra's cost on all 200.
4. How often each system used each model, and how often our router rewrote or escalated.
5. Every exclusion and every deviation from this protocol, in `results/2026-12-19/DEVIATIONS.md`.

All results are reported, whichever way they go. The grading rules in code are `grading/grading_rules.py`, the exact file used by the run.

## 6. Budget

- **Estimate:** about $4.70, from per-prompt costs measured in the paper's test.
- **Stop rule:** the run stops starting new prompts if the total reaches $5.80. Prompts not run are reported as not run, never replaced.

## 7. What is not published

The router's code and settings, the internal prompts of its checks, the team's development data, the paper's private test sets, and raw API logs (they contain request metadata). The paper describes the method in enough detail to understand it.

## 8. Amendments

**Amendment 1 (2026-12-19, after the 5-prompt check run, before the full run).** In the check run (prompts ifeval-001, gsm8k-001, mbpp-001, arena-001, biz-001), the judge's grade of Auto's answer to arena-001 was empty: the judge used its whole 2,048-token limit on reasoning and wrote no grade (finish reason "length"). Long answers make the judge reason longer, so this would remove mostly prompts with long answers, which are more often Auto's, and could tilt the comparison. The paper's test had the same limit; 28 of its 803 judge calls were cut off this way.

Change: if the judge's reply is cut off at its 2,048-token limit without a grade, the judge is asked once more with a limit of 8,192 tokens. Nothing else changes: same judge, prompt, settings and pass line; grades that finish under 2,048 tokens are unaffected. The cut-off call stays in the log. Expected extra cost: up to about $0.19 per retry. This amendment was committed before the full run started; the check run's other answers and grades are kept and reused.
