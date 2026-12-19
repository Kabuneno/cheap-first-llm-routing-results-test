# Cheap-first LLM routing: public test results

This repository holds a public test of our cost-saving LLM router against **OpenRouter Auto** and against **always using GPT-6.1 Terra**, on 200 prompts. Every prompt, every answer, every grade and every cost is published here, so anyone can check our numbers. The router itself is not open source; how it works is described in our paper.

Project ID OPC2026-MX33CCMC · Team: Bakyt Kadyrkulov, Abdulmutalibova Elina, Trunkin Yegor, Karashayeva Ayana, Britikov Aleksandr

## How the router works (short)

The cheapest model in a four-model pool (GPT-6 Luna) answers every request first. Two inexpensive checks then look at the answer: a check against a length limit stated in the request (one rewrite if it is broken), and a check for wrong code that compares independently written solutions on generated inputs (escalation to GPT-6.1 Terra if they disagree). Stronger models are used only after a check fails.

## The 2026-12-19 test

200 single-turn prompts: IFEval 50, GSM8K 30 + CMATH 10, MBPP 40, Arena-Hard-Auto 40, business tasks written by the team 30. The protocol (`PROTOCOL.md`), the prompts and the grading rules were committed **before** the run, and one amendment before the full run; see the commit history.

### Why a new test, and how it differs from the paper's

The numbers in our paper come from two pre-registered evaluations, run on 2026-12-11 (single requests) and 2026-12-15 (conversations), whose prompts and answers cannot be published (some prompts are real users' conversations, and some datasets do not allow republishing). So we ran a **new, separate test** on 2026-12-19: new prompts, a new protocol, everything published. Its purpose is to show, days later and in the open, that the same router still behaves as the paper reports. It is not a re-run of the paper's evaluation and its numbers are not the paper's numbers.

| | Paper's evaluations (2026-12-11 and 2026-12-15) | This public test (2026-12-19) |
|---|---|---|
| Router | frozen router | the same frozen router, unchanged |
| Requests | 450 single requests (441 graded) and 200 conversations | 200 single requests only |
| Prompt sources | WildChat (real users), Arena-Hard, IFEval, LiveCodeBench, GSM8K, CMATH, 150 AI-generated tasks | Arena-Hard, IFEval, MBPP, GSM8K, CMATH, 30 business tasks written by the team; no item from the paper's test |
| Compared with | OpenRouter Auto (same settings); always-Luna and always-Terra on the code-graded part | OpenRouter Auto (same settings); always-Terra |
| AI judge | Gemini 4 Carbon for real-user requests, plus a second opinion from Claude Haiku and a small human comparison | Gemini 4 Carbon for real-user requests and business tasks, ours and Auto only; one retry when the judge's reply is cut off (Amendment 1) |
| Decision rule | a quality margin fixed in advance, to decide whether quality was equal | no quality claim; cost is the main measure, quality is reported with its uncertainty |
| Data | private (available to the organisers on request) | fully public |

### Results

| | Our router | OpenRouter Auto | Always Terra |
|---|---|---|---|
| Total cost, 200 prompts | $0.065 | $0.695 | $0.231 |
| Passed (all 200 prompts) | 90.5% | 92.5% | not judged on all |
| Passed (130 code-graded prompts) | 90.0% | 91.5% | 93.8% |

- **Cost: our router cost 9.3% of OpenRouter Auto's cost** (95% interval 6.3% to 14.4%) and 28.1% of always-Terra's (20.9% to 38.9%).
- **Quality: 2.0 points below Auto** (95% interval −6.0 to +2.0); our router passed 7 prompts that Auto failed, and Auto passed 11 that ours failed. Against always-Terra on the code-graded prompts: −3.8 points (−9.2 to +1.5).
- OpenRouter Auto chose GPT-6.1 Terra for 114 prompts, Claude Sonnet 5.5 for 36 and GPT-6 Luna for 50. Our router kept GPT-6 Luna's answer for 190 prompts and escalated 10 to GPT-6.1 Terra after its code check.

Full results: `results/2026-12-19/summary.md`; exclusions and the one amendment: `results/2026-12-19/DEVIATIONS.md`. With 200 prompts the quality difference is uncertain by several points: this test shows cost, not equal quality.

These results agree with the main evidence in our paper, two pre-registered evaluations whose data is not public: on 441 single requests our router cost 11.6% of Auto's at −2.0 points (95% CI −4.8 to +0.7), and on 200 conversations 6.5%.

## How to check our numbers

Every number in `results/2026-12-19/summary.md` can be recomputed from the published answers and grades, with standard Python 3 and no other packages:

```bash
python analysis/recompute.py --results results/2026-12-19
```

It rewrites `summary.md` and `summary.json` in that folder; they should come out identical. To re-grade the code-graded answers yourself, the graders are in `grading/` (the IFEval checker needs `pip install "lm_eval[ifeval]"`). Every judge grade in `grades.jsonl` includes the judge's score, a one-line reason and its full critique.

## Repository layout

```
PROTOCOL.md                  what was decided before the run
prompts/
  select_prompts.py          draws the 170 public-dataset prompts (seed 20261219)
  draw_prompts_colab.ipynb   the notebook that ran select_prompts.py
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
  not_run.json               prompts not run (none) and the total measured spend
analysis/
  recompute.py               recomputes every number in summary.md from the files above
```

## Licences

- Prompts from public datasets keep their licences: IFEval (Apache-2.0), GSM8K (MIT), CMATH (CC-BY-4.0), MBPP (CC-BY-4.0), Arena-Hard-Auto v0.1 (Apache-2.0).
- Our business tasks, the grades and the summaries: CC-BY-4.0.
- Model answers in `answers.jsonl` were produced through OpenRouter by the models named in each row and are published as produced, subject to the model providers' terms.
- Our scripts: MIT (`LICENSE`).
