"""IFEval grader for the final run: Google's official instruction checker (as packaged in lm-eval:
lm_eval.tasks.ifeval.instructions_registry), strict mode, exactly as the official
test_instruction_following_strict: an answer passes only if it follows EVERY instruction of the prompt.
Install in Colab:  pip install "lm_eval[ifeval]"   (pulls langdetect, immutabledict, nltk)."""


def _registry():
    from lm_eval.tasks.ifeval import instructions_registry
    return instructions_registry


def grade_ifeval(answer, row):
    reg = _registry()
    response = answer or ""
    results = []
    for iid, kw in zip(row["instruction_id_list"], row["kwargs"]):
        inst = reg.INSTRUCTION_DICT[iid](iid)
        inst.build_description(**{k: v for k, v in (kw or {}).items() if v is not None})
        args = inst.get_instruction_args()
        if args and "prompt" in args:
            inst.build_description(prompt=row["prompt"])
        results.append(bool(response.strip()) and bool(inst.check_following(response)))
    return (1.0 if all(results) else 0.0), {"followed": results, "instructions": row["instruction_id_list"]}

