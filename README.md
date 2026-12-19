# Cheap-first LLM routing: public test results

This repository holds a public test of our cost-saving LLM router against **OpenRouter Auto** and against **always using GPT-6.1 Terra**, on 200 prompts. Every prompt, every answer, every grade and every cost is published here, so anyone can check our numbers. The router itself is not open source; how it works is described in our paper.

Project ID OPC2026-MX33CCMC · Team: Bakyt Kadyrkulov, Abdulmutalibova Elina, Trunkin Yegor, Karashayeva Ayana, Britikov Aleksandr

## How the router works (short)

The cheapest model in a four-model pool (GPT-6 Luna) answers every request first. Two inexpensive checks then look at the answer: a check against a length limit stated in the request (one rewrite if it is broken), and a check for wrong code that compares independently written solutions on generated inputs (escalation to GPT-6.1 Terra if they disagree). Stronger models are used only after a check fails.

## The 2026-12-19 test

- 200 single-turn prompts: IFEval 50, GSM8K 30 + CMATH 10, MBPP 40, Arena-Hard-Auto 40, business tasks written by the team 30.
- The protocol (`PROTOCOL.md`), the prompts and the grading rules were committed **before** the run; see the commit history.
- Results: `results/2026-12-19/summary.md` *(after the run)*.

This is a small public test of cost. The main evidence, two pre-registered evaluations on 441 prompts and 200 conversations, is in our paper: at 11.6% of Auto's cost on single requests (−2.0 points, 95% CI −4.8 to +0.7) and 6.5% on conversations.

## Repository layout

```
PROTOCOL.md                  what was decided before the run
prompts/
  select_prompts.py          draws the 170 public-dataset prompts (seed 20261219)
  selection_manifest.json    dataset revisions, exclusion counts, replacement order
  business_tasks.jsonl       the 30 team-written tasks with their checklists
  test_prompts.jsonl         the 170 drawn prompts (with their tests or answer keys)
grading/
  grading_rules.py           the grading rules exactly as run (code checks, judge, fail rules)
  frc/                       the graders it uses: IFEval checker wrapper, exact number, unit tests, judge parsing
  data/carbon_judge_spec.json  the AI judge's prompt and settings
results/2026-12-19/
  answers.jsonl              per prompt and system: answer, model(s) used, route, cost
  grades.jsonl               per prompt and system: pass/fail, judge score and reason
  summary.md / summary.json  the reported numbers
  DEVIATIONS.md              exclusions and any deviation from the protocol
analysis/
  recompute.py               recomputes every number in summary.md from the files above
```

## Licences

- Prompts from public datasets keep their licences: IFEval (Apache-2.0), GSM8K (MIT), CMATH (CC-BY-4.0), MBPP (CC-BY-4.0), Arena-Hard-Auto v0.1 (Apache-2.0).
- Our business tasks, the answers, grades and summaries: CC-BY-4.0.
- Our scripts: MIT.
