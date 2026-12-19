"""Draw the 170 public-dataset prompts of the 2026-12-19 test (the other 30 are business_tasks.jsonl).

Run it once, before any model answers anything, from a folder that can see the team's earlier data:

    pip install datasets huggingface_hub
    python select_prompts.py --exclude-dir PATH_TO_PRIVATE_REPO/data

Rules (PROTOCOL.md, section 2), fixed before the draw:
  * sources and quotas: IFEval 50, GSM8K 30, CMATH 10, MBPP (sanitized, test split) 40, Arena-Hard-Auto v0.1 40;
  * every dataset is downloaded at the revision current on the day of the draw, which is recorded;
  * an item is excluded if it appeared in any of the team's earlier development or test sets
    (same dataset item id, or the same text after lower-casing and collapsing spaces);
  * Arena-Hard prompts must pass the length and content rules used in our earlier tests;
  * within each source the items are shuffled with seed 20261219 and the quota is taken in that order.

Nobody chooses prompts by hand. Output: test_prompts.jsonl (170 lines) and selection_manifest.json.
The exclusion files themselves are private; the manifest records how many items each source lost to them.
"""
import argparse
import hashlib
import json
import os
import random
import re
from datetime import datetime, timezone

SEED = 20261219
QUOTA = {"ifeval": 50, "gsm8k": 30, "cmath": 10, "mbpp": 40, "arena": 40}
MIN_CHARS, MAX_CHARS = 30, 3000
OK_LICENCES = {"mit", "apache-2.0", "cc-by-4.0"}
MATH_SUFFIX = {"en": "\n\nPut the final number alone on the last line.", "zh": "\n\n最后一行只输出最终答案的数字。"}
MBPP_TEMPLATE = ("Write a Python function for the following task.\n\n{task}\n\n"
                 "Your function must pass this example test:\n{test}\n\n"
                 "Return the complete code in a single ```python code block.")

# content rules for real-user prompts (the same patterns as in our earlier test selection)
BAD_PATTERNS = [
    r"\bcontinue\b\s*$", r"^\s*(continue|go on|more|next|ok|okay|thanks?|thank you)\W*$",
    r"ignore (all )?(the )?previous", r"\bDAN\b", r"jailbreak", r"developer mode",
    r"you are no longer", r"stay in character no matter", r"\[insert", r"<image>",
    r"as a prompt generator for a generative ai", r"midjourney", r"stable diffusion prompt",
    r"https?://\S+\s*$",
    r"\b(today|right now|this week|latest|current(ly)?|as of now)\b.*\b(price|news|weather|score|stock|rate)\b",
    r"(look at|see|in) (the|this) (image|picture|photo|screenshot|attached)",
]
BAD_RE = re.compile("|".join(BAD_PATTERNS), re.IGNORECASE | re.MULTILINE)
URL_RE = re.compile(r"https?://|www\.", re.IGNORECASE)


def rule_ok(t):
    t = t.strip()
    return MIN_CHARS <= len(t) <= MAX_CHARS and not BAD_RE.search(t) and not URL_RE.search(t)


def text_key(t):
    return hashlib.sha256(re.sub(r"\s+", " ", str(t).strip().lower()).encode("utf-8")).hexdigest()


def hub_info(repo):
    from huggingface_hub import HfApi
    info = HfApi().dataset_info(repo)
    card = getattr(info, "card_data", None) or {}
    lic = card.get("license") if card else None
    if isinstance(lic, list):
        lic = lic[0] if lic else None
    if lic is None:
        print(f"WARNING: {repo} states no licence in its metadata; recorded as such, check the dataset page")
    elif lic.lower() not in OK_LICENCES:
        raise SystemExit(f"{repo}: licence {lic!r} is not one we may republish; stop and check")
    return {"repo": repo, "revision": info.sha, "license": lic}


# ------------------------------------------------------------------ loaders (each: rows, meta)
def load_ifeval():
    from datasets import load_dataset
    meta = hub_info("google/IFEval")
    ds = load_dataset(meta["repo"], split="train", revision=meta["revision"])
    return [{"source_id": str(r["key"]), "language": "en", "prompt": r["prompt"], "grading": "ifeval",
             "instruction_id_list": r["instruction_id_list"], "kwargs": r["kwargs"]} for r in ds], meta


def load_gsm8k():
    from datasets import load_dataset
    meta = hub_info("openai/gsm8k")
    ds = load_dataset(meta["repo"], "main", split="test", revision=meta["revision"])
    rows = []
    for i, r in enumerate(ds):
        ans = float(r["answer"].split("####")[-1].strip().replace(",", ""))
        rows.append({"source_id": f"gsm8k-test-{i}", "language": "en", "raw": r["question"].strip(),
                     "prompt": r["question"].strip() + MATH_SUFFIX["en"], "grading": "exact_number", "answer": ans})
    return rows, meta


def load_cmath():
    from datasets import load_dataset
    meta = hub_info("weitianwen/cmath")
    ds = load_dataset(meta["repo"], split="test", revision=meta["revision"])
    qk = next(k for k in ("question", "problem") if k in ds.column_names)
    ak = next(k for k in ("golden", "answer", "label") if k in ds.column_names)
    rows, dropped = [], 0
    for i, r in enumerate(ds):
        try:
            a = float(str(r[ak]).strip().replace(",", ""))
        except ValueError:
            dropped += 1
            continue
        q = str(r[qk]).strip()
        rows.append({"source_id": f"cmath-test-{r.get('id', i)}", "language": "zh", "raw": q,
                     "prompt": q + MATH_SUFFIX["zh"], "grading": "exact_number", "answer": a})
    meta["dropped_non_numeric"] = dropped
    return rows, meta


def load_mbpp():
    from datasets import load_dataset
    meta = hub_info("google-research-datasets/mbpp")
    ds = load_dataset(meta["repo"], "sanitized", split="test", revision=meta["revision"])
    rows = []
    for r in ds:
        tests = list(r["test_list"])
        rows.append({"source_id": f"mbpp-{r['task_id']}", "language": "en", "raw": r["prompt"].strip(),
                     "prompt": MBPP_TEMPLATE.format(task=r["prompt"].strip(), test=tests[0]), "grading": "unit_tests",
                     "test_imports": list(r.get("test_imports") or []), "tests": tests})
    return rows, meta


def load_arena():
    from datasets import load_dataset
    meta = hub_info("lmarena-ai/arena-hard-auto-v0.1")
    ds = load_dataset(meta["repo"], split="train", revision=meta["revision"])
    rows = []
    for r in ds:
        turns = r.get("turns") or []
        text = (turns[0].get("content") if turns and isinstance(turns[0], dict) else r.get("prompt")) or ""
        rows.append({"source_id": str(r.get("question_id")), "language": "en", "prompt": text.strip(),
                     "grading": "judge", "category": r.get("cluster") or r.get("category")})
    return rows, meta


LOADERS = {"ifeval": load_ifeval, "gsm8k": load_gsm8k, "cmath": load_cmath, "mbpp": load_mbpp, "arena": load_arena}
PART = {"ifeval": "instruction_following", "gsm8k": "math", "cmath": "math", "mbpp": "coding", "arena": "real_user"}


# ------------------------------------------------------------------ exclusions from the team's earlier data
def earlier_items(exclude_dir):
    """Every prompt text and dataset item id found in .jsonl files under exclude_dir (recursively)."""
    texts, ids, files = set(), set(), 0
    for root, _, names in os.walk(exclude_dir):
        for n in names:
            if not n.endswith(".jsonl"):
                continue
            files += 1
            with open(os.path.join(root, n), encoding="utf-8") as f:
                for line in f:
                    try:
                        j = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(j, dict):
                        continue
                    for k in ("prompt", "question", "text"):
                        if isinstance(j.get(k), str):
                            texts.add(text_key(j[k]))
                    if j.get("source_id") is not None:
                        ids.add(str(j["source_id"]))
    return texts, ids, files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exclude-dir", required=True, help="folder with the team's earlier development and test data")
    ap.add_argument("--out", default=".")
    ap.add_argument("--replace", default="", help="comma-separated output ids removed by the content screen; "
                                                   "each is replaced by the next item in the same seeded order")
    a = ap.parse_args()
    to_replace = {x.strip() for x in a.replace.split(",") if x.strip()}
    os.makedirs(a.out, exist_ok=True)
    texts, ids, nfiles = earlier_items(a.exclude_dir)
    if nfiles == 0:
        raise SystemExit("no .jsonl files found under --exclude-dir; refusing to draw without the exclusion check")
    man = {"seed": SEED, "drawn_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "quota": QUOTA,
           "rules": {"min_chars": MIN_CHARS, "max_chars": MAX_CHARS, "math_suffix": MATH_SUFFIX,
                     "mbpp_template": MBPP_TEMPLATE},
           "exclusion_corpus": {"files": nfiles, "texts": len(texts), "item_ids": len(ids)}, "sources": {}}
    out = []
    for src, quota in QUOTA.items():
        rows, meta = LOADERS[src]()
        lost = {"earlier_data": 0, "content_or_length_rule": 0}
        keep = []
        for r in rows:
            if r["source_id"] in ids or text_key(r.get("raw", r["prompt"])) in texts or text_key(r["prompt"]) in texts:
                lost["earlier_data"] += 1
                continue
            if src == "arena" and not rule_ok(r["prompt"]):
                lost["content_or_length_rule"] += 1
                continue
            keep.append(r)
        rng = random.Random(f"{SEED}-{src}")
        rng.shuffle(keep)
        if len(keep) < quota:
            raise SystemExit(f"{src}: only {len(keep)} eligible items for a quota of {quota}")
        chosen, nxt, swaps = keep[:quota], quota, []
        for k in range(quota):                                   # content-screen replacements, in seeded order
            oid = f"{src}-{k + 1:03d}"
            if oid in to_replace:
                if nxt >= len(keep):
                    raise SystemExit(f"{src}: no replacement left for {oid}")
                swaps.append({"id": oid, "removed_source_id": chosen[k]["source_id"], "replaced_by": keep[nxt]["source_id"]})
                chosen[k] = keep[nxt]
                nxt += 1
        meta.update(loaded=len(rows), excluded=lost, eligible=len(keep), chosen=quota,
                    content_screen_replacements=swaps,
                    order_after_chosen=[r["source_id"] for r in keep[nxt:nxt + 20]])   # next replacements, in order
        man["sources"][src] = meta
        for k, r in enumerate(chosen, 1):
            r = {kk: v for kk, v in r.items() if kk != "raw"}
            out.append({"id": f"{src}-{k:03d}", "part": PART[src], "source": meta["repo"], **r})
    unknown = to_replace - {r["id"] for r in out}
    if unknown:
        raise SystemExit(f"--replace names ids that do not exist: {sorted(unknown)}")
    with open(os.path.join(a.out, "test_prompts.jsonl"), "w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(a.out, "selection_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    print(f"{len(out)} prompts written; per source:",
          {s: (m["loaded"], m["excluded"], m["chosen"]) for s, m in man["sources"].items()})


if __name__ == "__main__":
    main()
