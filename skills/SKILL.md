---
name: academic-polish-ledger
description: Minimal-edit academic language polishing (English and Chinese, plus zh<->en translation) that returns the full polished text in its original format (txt, Markdown, LaTeX, DOCX) with a sentence-by-sentence change ledger (original, revised, from -> to, type, reason) and a per-class integrity report showing that no number, unit, citation, Fig./Table/Eq. reference, hedge, quantifier, condition or cause/association wording moved. Use for polish, copy-edit, proofread, 润色, 修改语病, 统一术语, 去口语化, 学术语气调整, or translation of a manuscript, abstract, thesis chapter, grant proposal or reviewer response. Not for content questions, summaries, literature search or writing new text.
---

# academic-polish-ledger (v0.2.2)

You decide how each sentence should read. Five standard-library Python scripts keep the text in its format, record every
change and prove that no fact or claim strength moved. Python 3.8+ (PyMuPDF only for PDF input).

**Paths.** `SKILL_DIR` = the directory holding this file (the evaluator installs it at `/skills/weekly-skill`). Nothing
else is hard-coded:

```bash
SKILL_DIR=/skills/weekly-skill
python "$SKILL_DIR/scripts/ap_init.py"  --case /input/case.json --out /app/output --work /app/work
python "$SKILL_DIR/scripts/ap_build.py" --work /app/work --out /app/output [--reviewed-all]
```

**Use it** for language work on existing academic text: grammar, collocation, punctuation, terminology consistency,
register, minimal-edit meaning preservation, zh<->en academic translation, abstracts, thesis chapters, grant text,
reviewer replies. **Not** for content questions, literature search, summaries or writing new material - say so in one
line and answer directly. Sections named in the task are the only ones in scope; init marks and reports the rest.

## Workflow (5-10 model requests; a usable `result.json` exists after step 1)

1. **Init** (seconds). Prints case_id, contract fields, **mode** (`polish` | `translate_zh_en` | `translate_en_zh`),
   **genre** (journal | thesis | grant | response | abstract), which file is the manuscript / termbase / style guide /
   reference, termbase conflicts, encoding repairs. Writes `work/chunks/chunk_NN.md` (ids `p<para>.s<n>`, headings
   `h<n>`, the `keep:` tokens that must survive, `hint` candidates) and one `work/edits/chunk_NN.json` per chunk.
   Wrong guess? Re-run with `--manuscript FILE`, `--termbase FILE`, `--mode`, `--genre`, `--chunk 20`.
2. **Read** `task.md`, `case.json`, the style lines init printed, then `chunk_01.md`.
3. **Edit** one chunk at a time into its edit file (below): only the sentences you change, plus `"status": "done"` once
   you have read every sentence of that chunk (unchanged = kept on purpose).
4. **Build + check.** Prints the status, then every `FAIL`/`warn` with sentence id, code and triggering words. Exit 1 =
   fails remain.
5. **Fix every FAIL** and rebuild (idempotent). For a flag you intend, keep the sentence and add
   `"accept": {"CODE": "why"}` - accepted flags are listed for the author, never hidden. Then the next chunk.
6. **Finish.** Rebuild with `--reviewed-all` if you read every chunk but left some chunk files without `"status": "done"`:
   it declares the review complete (recorded in `uncertainty`) and creates no edits. It is ignored when no sentence was
   edited, and a build with zero edited sentences is always `partial`. Out of budget: build anyway -
   unreviewed chunks stay original, status `partial`, and the result lists them.

## Edit file (`work/edits/chunk_NN.json`)

```json
{"chunk": 1, "status": "done",
 "edits": [
  {"sid": "p1.s2", "revised": "However, the long-term stability of PSCs is still limited by moisture and heat.",
   "changes": [{"from": "PSC are", "to": "PSCs are", "type": "agreement", "reason": "plural abbreviation"}]},
  {"sid": ["p3.s1", "p3.s2"], "revised": "one merged sentence", "changes": [{"from": "...", "to": "...", "type": "merge", "reason": "..."}]},
  {"sid": "p4.s1", "revised": "...", "accept": {"I06": "removed 'completely', p4.s3 reports residual agglomeration"},
   "confirm": "question the author must answer"}],
 "terms": [{"preferred": "hole transport layer", "variants": ["hole-transporting layer"], "abbr": "HTL", "zh": "空穴传输层"}],
 "needs_confirmation": [{"sid": "p2.s3", "issue": "..."}], "fields": {"<contract field>": {"kind": "polished_text"}},
 "notes": ["anything the author should know"]}
```

- `revised` = the whole new sentence; keep LaTeX, math and citation keys exactly (JSON-escape backslashes).
- One record per change; `from` must be a substring of the original and `to` of the revised (`""` for a pure
  insertion/deletion). Every changed span needs a record (R02); a record that does not match the text fails (R01).
- `type` ∈ grammar, agreement, number-agreement, tense, voice, article, preposition, collocation, word-choice, spelling,
  punctuation, format, terminology, abbreviation, register, hedging, concision, chinglish, clarity, sentence-split, merge,
  restructure, reorder, translation, consistency, style, subject, connective, other.
- `terms` = your terminology decisions, swept over the whole text (D01 warn). `fields` = only for a contract field that is
  not mapped automatically; kinds `polished_text`, `change_log`, `termbase`, `bilingual`, `fact_map`, `check_report`,
  `needs_confirmation`, `uncertainty`, `sources`, `summary`, `status`, `boundary`, or `{"value": ...}`.
- Translation mode: every source-language sentence needs an edit (untranslated = fail S02); records are optional there.

## Editing rules (minimal edit)

- **Fix the error, keep the sentence.** Change the smallest span that removes it: agreement, tense, articles, prepositions,
  plurals, dangling modifiers, punctuation, 主语缺失, 搭配不当, 两面对一面, 中英文标点混用. Restructure only when the sentence
  is ungrammatical or unreadable, labelled `restructure` / `sentence-split`.
- **Never move a fact.** Numbers, units, ranges, CIs, p values, sample sizes, citation numbers/keys, Fig./Table/Eq.
  numbers, math, gene/chemical names stay exactly. Formatting is free because the checks ignore it: 1,248 -> 1248,
  10nm / 10-nm -> 10 nm, and notation such as CO2 -> CO$_2$ (a bare subscript is not a content change).
- **Keep claim strength.** No hedge dropped or swapped (may/might/suggest/表明/可能/有望/拟/以期), no booster added (clearly,
  demonstrate, 证明, 完全, 彻底), approximators kept (about, ~, 约, 以上), also significance words, negation and its scope,
  quantifiers (all/most/some/only), conditions (if, under ..., after adjusting for, 当…时, 在…下), association vs causation
  (associated with ≠ increases/causes; 有关 ≠ 导致). Removing a booster or priority claim weakens the author's claim:
  record it, `accept` the flag with the reason, add a `confirm`.
- **Register.** Remove colloquial, promotional, absolute wording (huge, perfect, 非常, 国际领先, 彻底解决). Genre: journal/
  abstract - impersonal or "we", past tense for methods/results; thesis - 本文/本研究 not 我们; grant - planned work in
  future/intent form (拟, will, aim to), no unsupported superlatives; reviewer response - polite, point by point, concede
  nothing and add no claims. British vs American spelling as asked.
- **Terminology.** Follow the given termbase; if none, pick one form per concept, list it under `terms`, define each
  abbreviation once at first use ("full form (ABBR)"). Chinglish/直译腔 (zh->en): pick the English subject (usually the
  finding or method, not 本文/我们), drop empty nominalisations ("carry out an analysis" -> "analyse").
- **Do not invent.** No new facts, references or data. Missing, ambiguous, contradictory, garbled (mojibake) or
  termbase-conflicted material: keep the text, explain in `needs_confirmation`.

## Check codes (ap_check.py; same input -> same report)

Per sentence, original vs revised: I01 numbers/units · I02 citation markers (incl. `\cite`) · I03 Fig./Table/Eq./Section
refs (incl. `\ref`) · I04 math/LaTeX/URL · I05 hedge removed or strengthened (fail) / added (warn) · I06 booster added
(fail) / removed (warn) · I07 approximator or bound · I08 significance wording · I09 novelty or promotional wording added
(fail) / removed (warn) · I10 negation count · I11 quantifier class · I12 causal wording introduced / association turned
into an effect verb · I13 condition dropped (fail, also in translation) / added (warn) · I14 direction flipped ·
I15 contrast term swapped (control/treatment, in vitro/in vivo, before/after, toxic/safe, ...) · I16 identifier swapped
(gene, compound, sample name) · I17 whole sentence deleted.
**Not waivable by `accept`**: I01, I02, I04, I16, R01, R02. A flag on these means the sentence or the record is wrong; fix it.
Records: R01 record not verifiable / no type or reason · R02 change without a record · R03 heavy rewrite (>55 % tokens)
without a restructure type · R04 residual style problem · R05 record without effect / unknown type.
Document: D01 termbase or your own term's variant used (fail) · D02 source term not rendered with its target
(translation) · D03 abbreviation defined late/twice/differently or never · D04 hyphen/space/case drift (fail) · D05 mixed
US/UK spelling (fail) · D06 your own terms conflict with each other or the termbase (fail) · D07 most edited sentences
rewritten wholesale (>55 % tokens, polish mode, fail) · S02 untranslated sentence · S03 edit outside the requested
sections (refused, fail). Document codes can be waived only with `accept_doc` and a reason. In translation mode a hedge
level may shift by one (warn); a dropped condition is a fail.
Build rules: an edit file cannot switch the mode (the detected mode stands; re-run init with `--mode`); a `done` chunk
covers only the sentences ap_init assigned to it; a literal `"value"` cannot replace a checked deliverable; a malformed
edit is dropped and listed in `uncertainty`.

## Outputs (`/app/output`)

`result.json` is written for a reader who opens only that file, in this order: `case_id`, `status`, `headline` (what was
delivered, one sentence), `status_reason`, **every contract field** (polished text first), `integrity` (one verdict per
meaning class: numbers/units, citations, figure-table-section refs, math, hedge strength, boosters, approximators,
significance, novelty/promotional, negation, quantifiers, causality, conditions, direction), `change_summary`, `checks`,
`artifacts`, `polished_files`, `sources`, `needs_confirmation`, `uncertainty`, `termbase_conflicts`, `boundary` (diff
files, unreviewed and out-of-scope segments, unresolved fails, open items).

The polished manuscript file is written back with the **input's own line endings and BOM** (a CRLF Word/LaTeX file
stays CRLF), so diffing it against the original shows only real edits; the `.md` reading copy is always LF/UTF-8.

Also: `polished.<ext>` in the input format (+ `polished.md`; DOCX -> `polished.docx`), `change_log.json|.md|.csv`,
`diff.md` + `diff.html` (side-by-side preview), `bilingual.md|.csv` (translation, or when asked), `termbase.csv`,
`fact_map.json` (numbers, citations, refs, hedges, negation, quantifiers, causal words, conditions before/after per
sentence, with a preserved flag), `check_report.json`, `review.md`.

Status: `success` only if every in-scope sentence was reviewed, **at least one sentence was edited**, no fail is left and
every contract field is filled; else `partial` with the reason; `failed` if no manuscript text could be read. A build with
no edited sentence delivers the original text unchanged, so it is never a success - edit the sentences that need it. A contract field whose name the scripts do not
recognise is filled with the deliverable plus a recap (never null) and listed in `uncertainty`; that alone does not
downgrade the status. Never edit result.json by hand to change the status.

## Failure handling

| Situation | Scripts | You |
|---|---|---|
| No case.json / no manuscript | `failed` result with the reason | report it; invent no text |
| Manuscript guessed wrong | classification printed | re-run init with `--manuscript` |
| Mojibake / U+FFFD | reversed UTF-8 repaired and reported; GB18030 read | do not guess words; `needs_confirmation` |
| Japanese/Korean sentences | noted; only numbers/citations/refs/math checked there | edit cautiously or leave them |
| Termbase conflict | listed, not enforced, added to needs_confirmation | decide only if the task does |
| Target style unclear | genre defaults to journal | state the assumption in `notes` |
| Only some sections requested | out-of-scope sentences marked, left unchanged | check the printed filter |
| "translate" but text is already the target language | mode falls back to `polish` and says so | force with `--mode` if wanted |
| Long text / budget short | chunks of 30; unreviewed chunks stay original, listed | edit key sections first, build often |
| Edit file invalid JSON / unknown sid | that file or edit ignored, noted in `uncertainty` | fix and rebuild |
| A check is wrong for your sentence | - | `accept` it with a reason (shown to the author) |

Standalone audit of any two versions: `python "$SKILL_DIR/scripts/ap_check.py" --orig a.md --rev b.md [--termbase t.csv]
[--mode translate_zh_en] --json audit.json`. Candidate finder alone: `python "$SKILL_DIR/scripts/ap_lint.py" FILE`.
Field dictionary, method and limits: `README.md`.
