# academic-polish-ledger 0.2.0 — submission bundle for 写作02｜学术语言润色

Skill for **minimal-edit academic polishing** (English, Chinese, zh↔en translation of academic text). The agent edits
sentence by sentence; scripts merge the edits back into the original format (txt / Markdown / LaTeX / DOCX), record every
change (original → revised, from → to, type, reason) and check that the polish did not move a fact or change claim
strength: numbers and units, citation markers, Fig./Table/Eq. references, math, hedges, boosters, approximators,
significance and novelty wording, negation, quantifiers, causal vs correlational wording, conditions, direction words; plus a
termbase sweep (variants, abbreviation first use, hyphen/case drift, US/UK mix). `result.json` leads with the delivered
answer (`headline`, `status_reason`), then the contract fields, then an `integrity` block with one preservation verdict
per meaning class and a `boundary` block with the diff, the unreviewed spans and every open item.

| path | content |
|---|---|
| `submission/` | **the Skill** (`SKILL.md`, `scripts/`, `rules/`, `templates/`, `examples/`, `README.md` = field dictionary, method, results, limits) |
| `skills/SKILL.md` | copy of the Skill entry file |
| `src/reproduce.py` | reruns the whole self-evaluation (≈ 20 s, CPU, standard library) |
| `tests/` | 6 author-written cases (`cases/*/input`), gold edits (`eval/gold`), planted defects (`eval/mutations_dev.json`, `eval/mutations_holdout.json`), planted language errors, `run_eval.py`, `semantic_probes.py`, `FREEZE_holdout.sha256`, `make_zip.py` |
| `tests/adversarial/` | 3 independent suites (162 checks) that build their own documents: fidelity, determinism, contract-field fuzz, accept matrix, false-positive hunt, meaning-change matrix, scale, CLI/path robustness, encodings, edit edge cases, termbase formats, detection, translation, status semantics — `python tests/adversarial/run_all.py` |
| `execution/` | `run.log`, `results/metrics.json`, `results/metrics_holdout_at_freeze.json`, `results/eval_rows*.json`, `results/commands.json`, per-case outputs (`results/cases/*/output`: polished text, change log, diff.html preview, fact map, check report, result.json), robustness runs, fresh-directory run |
| `arm_manifest.json`, `characterization.json`, `trace/trace.jsonl` | ARM bundle metadata |

## Reproduce

```bash
python src/reproduce.py        # optional: pip install pymupdf (only the PDF robustness check needs it)
```

## Results (author-written cases; not the platform's fixed cases; no model was run)

| set | planted defects caught (fail) | incl. warnings | benign edits passed | clean gold edits failing | baseline: numbers + citations only |
|---|---:|---:|---:|---:|---:|
| dev (4 cases, rules tuned on it) | 42/42 | 42/42 | — | 0/27 | 10/42 |
| held-out (2 cases written after the code freeze) | 13/18 | 15/18 | 3/4 | 0/10 | 5/18 |
| held-out after the post-freeze lexicon fix | 17/18 | 18/18 | 4/4 | 0/10 | 5/18 |

Defects are bad edits disguised with plausible change records (so "undocumented change" alone cannot catch them).
A record-coverage-only check catches 3/42 and 1/18. 8 of 37 clean gold edits needed an explicit `accept` with a reason
(intended weakening of absolute wording etc.). Robustness: 13/13 checks pass. Meaning probes
(`tests/semantic_probes.py`): 33/33 - 24 meaning-changing edits must fail, 7 benign copy-edits must not, 2 non-waivable
codes must survive an `accept` reason. The held-out set is no longer clean after the fix; both numbers are kept.
Details and limits: `submission/README.md`.

## What changed in 0.2.2 - found by the adversarial suites, all re-verified

`tests/adversarial/` (162 checks over three suites, `python tests/adversarial/run_all.py`) builds its own documents - no
author case, no gold edit - and hunts for defects the self-evaluation cannot see. It found five, now fixed:

- **The polished file lost the input's formatting.** A CRLF manuscript came back as LF, and a UTF-8 BOM was dropped, so
  `diff` against the author's file showed every line changed. The polished file is now written with the input's own line
  endings and BOM (the `.md` reading copy stays LF/UTF-8).
- **A contract field named `case_id` overwrote the case id** (the one field the platform needs to identify the answer);
  same for `status`, `headline`, `status_reason`. Those names are now reserved, and the field's own value is kept under
  `contract_field_values` with a note in `uncertainty`.
- **False failure on Chinese distributive emphasis.** `大部分样品开裂` -> `大部分样品均开裂` was a FAIL (universal
  quantifier added), although the sentence still says "most". It is now a warning; a real `most` -> `all` still fails.
- **Contrast check was too loose and too narrow.** It fired on any two known opposite words traded (`low` -> `small`),
  and it had no metal or element coverage. It now fires only on a real pair swap, and the identifier check also reads
  element symbols (`Au` -> `Ag`, `Ni` -> `Co`) and lower-case protein/sample codes (`p53`).
- **A hyphen-only termbase variant was silently dropped**, so `density-functional theory` against a termbase that prefers
  `density functional theory` was never reported. It is now a D04 hyphen/space-drift warning for the exact spelling.

Also: a build with no edited sentence is a `partial`, never a `success` (it would hand back the original text unchanged).

Verification after the fixes: `src/reproduce.py` and `tests/run_eval.py --set all` keep the numbers above (dev 42/42,
held-out 17/18, benign 4/4, 0 clean gold edits failing, robustness 13/13, six cases `success`), the meaning probes are
35/35, and the adversarial suites are 162/162. Measured lexical limits that remain are listed in
`submission/README.md` -> Limits.

## What changed in 0.2.1 (all re-verified by `src/reproduce.py`; the numbers above are unchanged)

- **New meaning checks.** `I15` an opposite pair traded one for the other (control/treatment, in vitro/in vivo,
  before/after, toxic/safe, male/female, 对照/治疗 ...), `I16` an entity identifier swapped (gene, compound, sample,
  acronym; plural and hyphen normalised), `I17` the whole sentence deleted, and a comparison-operator check under `I01`
  (`p<0.05` -> `p>0.05`). `I01 I02 I04 I16 R01 R02` are non-waivable: an `accept` reason cannot paper over them.
  `I13` (a dropped condition) stays a fail in translation mode too.
- **Formatting is not a content change.** `10-nm` / `10nm` / `10 nm` compare equal, and a bare subscript run
  (`CO2` -> `CO$_2$`) is notation, not a math edit - both were false failures, and both sat in the non-waivable set,
  which made a legitimate polish unrecoverable (`status` stuck at `partial`).
- **Fewer spurious flags.** The promotional lexicon no longer fires on a plain "best fit"; `integrity` now covers
  `contrast_terms`, `entity_identifiers` and `sentence_deleted`.
- **The probes are evidence, not a side file.** `tests/semantic_probes.py` (24 damage probes that must fail, 7 benign
  copy-edits that must not, 2 accept reasons that must be refused) now runs inside `tests/run_eval.py`, and its result is
  recorded in `metrics.json` / `characterization.json`: 33/33.
- **Bookkeeping partials explain themselves.** When every chunk file has edits but none carries `status: "done"`, the
  build says so instead of only reporting `partial`.

## What changed in 0.2.0 (all re-verified by `src/reproduce.py`; the numbers above are unchanged)

- **No self-inflicted `partial`.** A contract field whose name the scripts do not recognise is filled with the deliverable
  plus a recap instead of `null`, and it no longer downgrades the status; `ap_build.py --reviewed-all` lets the editor
  declare a complete review at the end (recorded in `uncertainty`). `ap_init.py` already writes the original text into the
  text field, so an interrupted run returns a deliverable, not an empty field.
- **The conclusion comes first.** `result.json` now starts with `case_id`, `status`, `headline`, `status_reason` and the
  contract fields, followed by `integrity` (one preservation verdict per meaning class: numbers/units, citations,
  figure-table-section refs, math, hedge strength, boosters, approximators, significance, novelty/promotional, negation,
  quantifiers, causality, conditions, direction) and `boundary` (diff, unreviewed and out-of-scope spans, unresolved fails).
- **Mode safety.** A translate mode that does not fit the manuscript's own language falls back to `polish` with a note, so a
  polish task that merely mentions "bilingual"/双语 is not forced into sentence-by-sentence translation.
- **Leaner entry file.** `submission/SKILL.md` (and its copy in `skills/SKILL.md`) is shorter, states the `$SKILL_DIR` /
  `/skills/weekly-skill` path rule explicitly, and documents the failure path for each abnormal input.
