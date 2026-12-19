# 2026-12-19 test: deviations, exclusions and notes

## Changes to the protocol

**Amendment 1: judge token-limit retry.** In the 5-prompt check run, the judge's grade of Auto's answer to arena-001 was empty because the judge used its whole 2,048-token limit on reasoning. Before the full run we added one retry with an 8,192-token limit for such cases (`PROTOCOL.md`, section 8). It was committed before the full run started; the check run's other answers and grades were kept and reused.

In the full run the retry was used **3 times**: Auto's answers to arena-001 and arena-017, and our router's answer to arena-019. All three then received a grade. Without the amendment these three prompts would have been excluded for both systems.

No other change was made.

## Exclusions

None. All 200 prompts were answered by all three systems, and every answer that needed a judge grade received one.

## Answers that failed without grading

One answer was cut off at the 8,192-token answer limit: **Auto's answer to arena-004**. By the protocol's rule (section 3) it counts as failed and was not sent to the judge. Our router's answer to the same prompt passed.

## Run facts

- Prompts not run: none; the spending cap ($5.80) was not reached.
- Total measured spend: **$3.81** (answers of all three systems $0.99, judge $2.82), against an estimate of $4.70.
- Grader errors: none.
- Our router escalated 10 requests to GPT-6.1 Terra after its code check (9 MBPP problems and arena-012); it made no length rewrites.
- The numbers in `summary.md` are reproduced exactly by `analysis/recompute.py` from `answers.jsonl` and `grades.jsonl`.
