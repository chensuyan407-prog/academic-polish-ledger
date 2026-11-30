# academic-polish-ledger 0.2.0 — reference

Minimal-edit academic polishing with a verifiable change ledger. The agent writes sentence-level edits; five
standard-library Python scripts segment the manuscript, merge the edits back into the original format, check
meaning invariants per sentence, sweep terminology over the whole text, and write the deliverables.

## Files

| path | role |
|---|---|
| `SKILL.md` | entry point: workflow, edit format, editing rules, check codes, failure handling |
| `scripts/ap_common.py` | reading (UTF-8/UTF-16/GB18030, mojibake repair, DOCX, PDF via PyMuPDF/pdftotext), format-aware segmentation (txt, Markdown, LaTeX), protected tokens, number extraction, lexicon matching, termbase loading |
| `scripts/ap_init.py` | step 1: case discovery, mode/genre detection, section filter, chunk files, edit templates, termbase + conflicts, skeleton result.json |
| `scripts/ap_build.py` | step 3: apply edits, run checks, write polished files, change log, diff, bilingual table, termbase, fact map, report, result.json |
| `scripts/ap_check.py` | the checks (importable) + standalone audit of any two versions (`--orig --rev`) |
| `scripts/ap_lint.py` | candidate finder (heuristic hints), also used for residual-problem warnings |
| `rules/lexicon.json` | meaning classes compared by the checks (hedges by strength, boosters, approximators, significance, novelty, promotional, negation, quantifiers, causal, correlational, conditions, direction), EN + ZH, with exclusions |
| `rules/style_rules.json` | 47 candidate rules (EN, ZH, LaTeX): contractions, colloquial/promotional/absolute wording, Chinglish formulas, uncountable plurals, prepositions, articles, agreement, abbreviation stops, unit spacing, ranges, 主语缺失, 名词化, 标点, 引号 ... |
| `templates/termbase_template.csv` | termbase columns |
| `examples/minimal_example.md` | input, calls and (illustrative) output |

Requirements: Python ≥ 3.8. Optional: `pymupdf` (PDF manuscripts), `pdftotext` as a fallback. No network, no model calls
inside the scripts.

## Inputs

`case.json` keys are read loosely; anything that resolves to a file is classified by key and file name:

- manuscript: keys like `manuscript, draft, text, document, source_text, original, abstract, section, 原文, 稿件, 正文, 摘要`
  (inline strings ≥ 40 chars or file paths); else the largest unclassified text file; a lone PDF is extracted and noted.
- termbase: keys `termbase, glossary, terms, terminology, 术语, 术语表, 词表` or file names containing term/glossary/术语/词表.
  Formats: CSV, TSV, JSON (list or dict), Markdown table, `variant -> preferred` lines, inline list/dict. Columns are matched
  loosely: preferred/standard/推荐/标准/统一, variants/avoid/deprecated/禁用/不推荐/别名, zh/中文, en/英文, abbr/缩写, note/备注.
- style / constraints: keys `style, style_guide, requirements, target_style, venue, journal, audience, genre, 文体, 要求, 受众`
  and style files (printed by init; the agent applies them).
- reference material (PDF/DOCX/text): extracted to `work/materials/*.txt` for look-ups (grep), never edited.
- output contract: `output_contract` (dict or list; also `outputs`, `output_schema`, `required_outputs`, `deliverables`).
  Fields are mapped by name/description to kinds (`polished_text`, `change_log`, `termbase`, `bilingual`, `fact_map`,
  `check_report`, `needs_confirmation`, `uncertainty`, `boundary`, `sources`, `summary`, `status`). A field with no
  recognised kind is filled with the deliverable plus a recap and listed in `uncertainty`; it is never `null` and it does
  not change the status. Map it explicitly in an edit file (`fields`) when it needs specific content.

Mode: `translate_zh_en` / `translate_en_zh` when the task or case asks to translate (翻译, 译成, translate ...), else
`polish`. A translate mode that does not fit the manuscript's own language falls back to `polish` with a note (a polish
task that merely mentions "bilingual"/双语 must not become a translation), unless `--mode` or `case.json:mode` sets it.
Genre: response, grant, thesis, journal, abstract (keywords in task/case; default journal). Section filter: "only polish
the Methods section" / "仅润色引言部分" keeps other sentences unchanged (reported).

## Segment ids

`p<paragraph>.s<sentence>` for prose, `h<n>` for headings (Markdown `#`, LaTeX `\section{}`, numbered headings in text);
with several manuscripts `d2:p3.s1`. Offsets into the original text are kept, so polishing replaces exactly the sentence
span and leaves everything else (LaTeX preamble, equations, figure/table environments, comments, code blocks, Markdown
tables, line breaks) byte-identical. Sentence boundaries are never placed inside math, citations or cross-references;
abbreviations (e.g., et al., Fig., Eq., i.e., No.) do not end sentences.

## Outputs (field dictionary)

| file / key | content |
|---|---|
| `result.json.case_id`, contract fields | as in case.json; values by kind (see above). The file is ordered for a reader: `case_id`, `status`, `headline`, `status_reason`, **contract fields**, `integrity`, ... |
| `status`, `headline`, `status_reason` | `success` / `partial` / `failed`, one line on what was delivered, and why (unreviewed sentences, unresolved fails) |
| `integrity` | one verdict per meaning class (`numbers_and_units`, `citation_markers`, `figure_table_section_refs`, `math_latex_urls`, `hedge_strength`, `boosters`, `approximators`, `significance_wording`, `novelty_and_promotional_wording`, `negation`, `quantifiers`, `causal_vs_correlational`, `conditions`, `direction_of_change`, `contrast_terms`, `entity_identifiers`, `sentence_deleted`): `preserved` / `preserved_with_notes` / `changed`, with fail/warn/accepted counts |
| `boundary` | version and boundaries: diff files, edited units, unreviewed and out-of-scope segments, unresolved fails, accepted overrides, open items, termbase conflicts |
| `change_summary` | edited units, segments in scope, counts per change type, verdicts |
| `checks` | segments, reviewed, not reviewed, severity counts, fails, accepted overrides, counts per code |
| `sources` | manuscript(s), materials, termbase files with SHA-256 and read info (encoding, repairs) |
| `needs_confirmation` | agent questions, `confirm` notes, accepted flags (with the original flag), termbase conflicts, undefined abbreviations |
| `uncertainty` | encoding repairs, classification guesses, ignored edits, unreviewed sentences, out-of-scope sentences, agent notes |
| `polished.<ext>` / `polished.md` / `polished.docx` | full polished text in the input format |
| `change_log.json` | per edited unit: sid(s), original, revised, records (from, to, type, reason), verdict, findings, confirm |
| `change_log.md` / `.csv` | the same for reading / spreadsheets (one CSV row per record) |
| `diff.md`, `diff.html` | every in-scope sentence: inline diff (~~del~~ **ins**), unchanged/not-reviewed markers; HTML = rendered preview with flags |
| `bilingual.md` / `.csv` | sentence-aligned original / revised (translation, or when a contract field asks for bilingual output) |
| `termbase.csv` | preferred, abbr, variants, zh, en, source (file / agent / text), count in revised text, variant counts, enforced, conflict |
| `fact_map.json` | per sentence: offsets, numbers, citations, references, math, hedges, boosters, negation, quantifiers, causal words, conditions in original and revised; `preserved` and meaning flags |
| `check_report.json` | all findings per unit and for the document, termbase conflicts, summary |
| `review.md` | one-page summary: status, unresolved fails, items to confirm, document checks, limits |

Finding severities: `fail` (blocks success), `warn` (decide), `info`, `accepted` (an agent `accept` with its reason; the
original severity is kept in `severity_original` and the item is listed in needs_confirmation).

## Method

1. **Edit at sentence level, record at span level.** Each record must be locatable in the original (`from`) and the revised
   sentence (`to`); a token diff (word-level for Latin script, character-level for CJK) must be fully covered by records.
   This makes every change reviewable on its own and stops silent rewrites.
1b. **Format fidelity.** The polished manuscript file is written back with the input's line endings (CRLF, CR or LF)
   and its UTF-8 BOM, so `diff polished.txt manuscript.txt` shows only the edits; the Markdown reading copy stays
   LF/UTF-8. DOCX is rebuilt as paragraph text (run formatting is not kept - a stated limit).

2. **Meaning invariants.** For each edited unit the original and revised sentences are reduced to profiles: numbers with
   units (digits and number words, thousands separators and dash styles normalised; a hyphen or space before a unit,
   `10nm` / `10-nm` / `10 nm`, is formatting and compares equal), citation markers (`[3]`, `[1-3]`, author–year,
   `\cite{}`), cross-references (Fig./Table/Eq./Section, 图/表/式, `\ref{}`), math and LaTeX commands (a bare
   subscript/superscript run such as `$_2$` is notation, so `CO2` and `CO$_2$` compare equal), comparison operators
   (`p<0.05` vs `p>0.05`), entity identifiers (gene, compound, sample and acronym tokens, plural and hyphen normalised)
   and counts of lexicon classes. Hedges are compared by strength (weak: may, 可能, 有望, 以期; moderate: suggest, 表明,
   拟, aim to): losing a hedge without an equal or weaker replacement is a strengthened claim. An association replaced by
   an effect verb (associated with -> increased the risk of) counts as a causal claim. Antonym swaps show up as one
   polarity losing words while the other gains, or as an opposite pair (control/treatment, in vitro/in vivo, before/after,
   toxic/safe, male/female, 对照/治疗 ...). I15 fires only on a real swap of one side of a known pair for its own partner
   ("low" -> "small" is a different axis and is not a contrast swap). Entity identifiers (I16) cover acronyms and
   letter+digit codes (`TP53`), lower-case protein/sample codes (`p53`), metal symbols in a formula (`Pd/C`) and
   standalone element symbols from a closed set (`Au`, `Pt`, `Ni`). Deleting a whole sentence is its own failure (I17):
   its claims, data and citations leave the text with it.
3. **Termbase sweep** over the whole revised text, tolerant to case, hyphen/space variation and plurals; termbase terms are
   masked before the meaning checks (so 首次库伦效率 is not a novelty claim). Internal termbase conflicts are reported and not
   enforced. Abbreviations: definitions "long form (ABBR)" / "中文（ABBR）", first use vs definition, redefinition, different
   expansions, termbase abbreviations never defined.
4. **Translation mode** compares the same profiles across languages with tolerance (hedge level ±1, negation, universal
   quantifiers and direction words warn) and checks that source terms appear with their target term. A dropped condition
   stays a fail in translation too: a translated claim must keep its condition.
5. **Honest status.** Unreviewed chunks stay original and are listed; fails block `success`; accepted overrides are
   visible to the author. Only an explicit `"status": "done"` declares a chunk reviewed - a missing status is not a
   review - and `--reviewed-all` lets the editor declare the review complete at the end, recorded in `uncertainty`. When
   every chunk file has edits but none is marked done, the build says so instead of just reporting `partial`.
6. **No null deliverables.** `ap_init.py` writes a "NOT POLISHED YET" marker into the contract text field(s), never the original text, and says so in
   `status_reason`; every later build replaces them with the polished text. An interrupted run therefore still returns
   the whole manuscript plus an honest reason instead of an empty field.
7. **Some flags cannot be waived.** `I01` (numbers/units), `I02` (citations), `I04` (math/LaTeX), `I16` (identifiers),
   `R01`/`R02` (record coverage) refuse an `accept` reason: the sentence or the record itself has to be fixed. Every other
   code can be accepted with a written reason, and the reason is shown to the author.

## Self-evaluation (author-written cases; not the platform's fixed cases)

Six cases written by the author: English abstract + introduction (Markdown, termbase), Chinese thesis section (txt,
Chinese termbase), LaTeX methods section, Chinese grant paragraph -> English (inline JSON glossary) [dev set, rules tuned on
it]; clinical English abstract (British English, TSV glossary) and Chinese grant paragraph [held-out, written after a code
freeze; `tests/FREEZE_holdout.sha256`]. Gold edits by the author; defects are bad edits disguised with plausible records.

| set | planted defects caught (fail) | caught incl. warn | benign edits passed | clean gold edits failing | baseline: numbers+citations only | baseline: record coverage only |
|---|---:|---:|---:|---:|---:|---:|
| dev (tuned) | 42/42 | 42/42 | — | 0/27 | 10/42 | 3/42 |
| held-out, at freeze | 13/18 | 15/18 | 3/4 | 0/10 | 5/18 | 1/18 |
| held-out, after post-freeze lexicon fix | 17/18 | 18/18 | 4/4 | 0/10 | 5/18 | 1/18 |

Held-out misses at freeze: association -> "increased the risk of" (causal), "after adjusting for ..." dropped, "在高电流密度下"
dropped (caught as a number change, not as a condition), 以期 dropped (hedge not in the lexicon); benign false positive:
不理想 -> 有待提高 (negation count). Remaining miss after the fix: a promotional phrase the polish failed to remove gets a
warning (R04), not a fail - by design. 8 of 37 clean gold edits needed an explicit `accept` (judgement calls such as removing
"完全"/"huge"). Candidate finder recall on planted language errors: dev 30/32, held-out 4/13 at freeze, 10/13 after the fix.
Robustness (13 checks) all pass: missing case.json, empty manuscript, mojibake repair, GB18030, termbase conflict, 600-sentence
input (20 chunks; one chunk edited -> partial, 570 unreviewed sentences listed), broken edit JSON, unknown sid, Japanese sentence, DOCX in/out, PDF-only
input, deterministic rebuild, standalone audit of a full-paragraph rewrite.

Adversarial suites (`tests/adversarial/`, `python tests/adversarial/run_all.py`): 162 checks, all green, built from
their own documents rather than the author's cases - no-op fidelity (byte-identical polished file, CRLF/BOM kept), edit
locality, determinism and re-init idempotency, 40-name contract-field fuzz, the accept/non-waivable matrix, 28 benign
rewrites that must not fail, a 31-case meaning-change matrix, 3000-sentence scale (2.8 s), CLI/path robustness (unicode
paths, missing/invalid case.json, missing manuscript), LaTeX and DOCX fidelity, integrity/boundary wiring, duplicate
sentences, edit edge cases (duplicate sid, non-consecutive merge, blank revision), an encoding matrix (UTF-8 BOM, UTF-16,
GB18030, CP1252, CRLF, lone CR), pathological inputs (empty, headings only, emoji, RTL, zero-width), five contract shapes,
six termbase formats, mode/genre detection, change-log completeness, document-level accept, translation end to end,
multi-document edits, status semantics, fact-map consistency, incremental rebuild and the section filter.

Meaning probes (`tests/semantic_probes.py`, run by `tests/run_eval.py` and reported in `metrics.json` /
`characterization.json`): 33/33 as expected - 24 damage probes that must fail (entity swap mice->rats, group swap,
in vitro->in vivo, significant->notable, all->most, increase->decrease, before->after, toxic->safe, author-name swap,
number word, unit mg/kg->mg/L, time 2 h->2 days, gene swap TP53->BRCA1, p<0.05->p>0.05, sex swap, five Chinese probes,
an added unsupported superlative, a deleted sentence, a dropped condition in translation), 7 benign copy-edits that must
not fail (agreement, acronym expansion, `p<0.05` -> `p < 0.05`, article insertion, `IL-6` -> `IL6`, `1,248` -> `1248`,
`n = 5` -> `n=5`) and 2 accept reasons that must be refused (`I01`, `I16`). CLI form:
`python tests/semantic_probes.py` (exit 0 = all as expected).

Fresh-directory check (only `submission/` copied to `skills/weekly-skill`, new reviewer-response case written after the
evaluation, `execution/results/fresh_response/`): init + build in < 1 s, status success, all three contract fields filled,
Markdown bold labels kept. That run exposed one bug, fixed afterwards: `Table S2` and `Table 2` normalised to the same
reference key, so a supplementary -> main reference swap was not flagged; supplementary prefixes are now kept
(`table:s2` vs `table:2`, `附图2` -> `suppfig:2`). The evaluation numbers above are unchanged after that fix.

## Limits

- The checks are lexical. They see that a hedge, number or condition disappeared, not whether a paraphrase kept the
  meaning; legitimate paraphrases can be flagged (accept them with a reason) and novel phrasings can slip through
  (e.g. a condition expressed without a listed cue word, causal claims without causal vocabulary).
- Lexicons cover English and Chinese academic prose; other languages get only number/citation/reference/math checks.
- Grammar is the agent's job; the candidate finder is a set of regex hints with modest recall on unseen text.
- Merged sentences are checked as one unit; moving a clause to another sentence shows as a loss in one and a gain in the other.
- DOCX output keeps paragraph text only (no run formatting, tables, comments or tracked changes); PDF input loses layout.
- Termbase matching is surface-based (case, hyphen, plural); inflected Chinese compounds or synonyms outside the list are not found.
- The self-evaluation uses the author's own cases, gold edits and defects; it measures the checker, not a model's polishing quality.
- Measured lexical limits (`tests/adversarial/`): a single-letter sample label (`Sample A` -> `Sample B`) is not tracked;
  a swap inside one quantifier class (`some` -> `few`) keeps the class, so it is not flagged; adding a condition is a warn
  (I13) by design, not a fail; a clause dropped inside a merged sentence is only caught when it takes a number, citation or
  reference with it.
- A termbase variant that differs from the preferred form only by hyphen/space is not a "variant" (the matcher treats the
  two as the same term); it is reported as a D04 hyphen/space-drift warning instead, and only for the exact spelling.

## Maintenance

- Add discipline vocabulary in `rules/lexicon.json` (keep class names; add `exclude_*` entries for false hits) and style rules
  in `rules/style_rules.json` (`residual: true` re-checks them on the revised text). Re-run `python tests/run_eval.py` in the
  bundle to see the effect on detection and false positives.
- Version: 0.2.2 (2026-11-30). Scripts and rules are deterministic: same inputs and edits -> same outputs (timestamps aside).
  Changes since 0.1.0 (all covered by `tests/run_eval.py` + `tests/semantic_probes.py`, metrics unchanged): contract fields
  are never null and never downgrade the status; `result.json` leads with `headline`/`status_reason` and the contract fields
  and carries the `integrity` and `boundary` blocks; a translate mode that does not fit the manuscript language falls back to
  `polish`; only an explicit `status: "done"` marks a chunk reviewed and `--reviewed-all` declares a complete review;
  `ap_init.py` writes a "NOT POLISHED YET" marker into the text field (never the original text), `--reviewed-all` is ignored
  without edits, and a zero-edit build is always `partial`; SKILL.md is
  shorter and states the `$SKILL_DIR` / `/skills/weekly-skill` path rule explicitly; new checks I15 (opposite pair traded),
  I16 (entity identifier swapped), I17 (sentence deleted) and a comparison-operator check under I01, with a non-waivable set;
  unit-spacing (`10-nm` -> `10 nm`) and subscript notation (`CO2` -> `CO$_2$`) no longer read as content changes, and the
  promotional lexicon no longer fires on a plain "best fit".
  Since 0.2.1 (found by `tests/adversarial/`): the polished file keeps the input's line endings and BOM; a contract field
  named `case_id`/`status`/`headline`/`status_reason` can no longer overwrite the run's own keys (its value is kept under
  `contract_field_values`); I15 only fires on a real pair swap; I16 also reads element symbols and lower-case protein
  codes; `I11u` is a warning when a distributive 均/都 is added next to 大部分/部分 (the claim is still "most"); a
  hyphen/space-only termbase variant is reported as a D04 warning; and a build with no edited sentence is a `partial`,
  never a `success`.
