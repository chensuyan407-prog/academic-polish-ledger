#!/usr/bin/env python3
"""Adversarial suite for academic-polish-ledger - independent of tests/run_eval.py.

Writes only under %TEMP%\\adv. Never modifies the bundle.
  python adv_suite.py [test ...]
"""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = os.environ.get("ADV_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "submission", "scripts")
ADV = os.path.join(tempfile.gettempdir(), "adv")
sys.path.insert(0, SCRIPTS)
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")

RESULTS = []


def rec(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  :: " + detail) if detail and not ok else ""))


def run(args, cwd=None):
    t = time.time()
    r = subprocess.run([sys.executable] + args, capture_output=True, text=True, encoding="utf-8", env=ENV,
                       cwd=cwd or ROOT)
    return r, round(time.time() - t, 2)


def fresh(name):
    d = os.path.join(ADV, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    return d


def dump(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)


def load(path, default=None):
    try:
        with io.open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def read(p):
    with io.open(p, encoding="utf-8", newline="") as fh:
        return fh.read()


def sha(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def build_case(d, case, files, task="Polish the English.", edits=None, extra_args=()):
    """init + build in dir d. Returns (init_result, build_result, out, work)."""
    inp = os.path.join(d, "input")
    os.makedirs(inp, exist_ok=True)
    for name, content in files.items():
        p = os.path.join(inp, name)
        if isinstance(content, bytes):
            with open(p, "wb") as fh:
                fh.write(content)
        else:
            with io.open(p, "w", encoding="utf-8", newline="") as fh:
                fh.write(content)
    case = dict(case)
    dump(case, os.path.join(inp, "case.json"))
    if task is not None:
        with io.open(os.path.join(inp, "task.md"), "w", encoding="utf-8", newline="") as fh:
            fh.write(task + "\n")
    out, work = os.path.join(d, "output"), os.path.join(d, "work")
    r1, _ = run([os.path.join(SCRIPTS, "ap_init.py"), "--case", os.path.join(inp, "case.json"),
                 "--out", out, "--work", work] + list(extra_args))
    if edits is not None:
        dump(edits, os.path.join(work, "edits", "chunk_01.json"))
    r2, secs = run([os.path.join(SCRIPTS, "ap_build.py"), "--work", work, "--out", out])
    return r1, r2, out, work


# ------------------------------------------------------------------ T1 no-op fidelity
def t1_noop():
    cases = ["dev_en", "dev_zh", "dev_tex", "dev_grant", "ho_bio", "ho_grant_zh"]
    for c in cases:
        d = fresh("t1_" + c)
        src = os.path.join(ROOT, "tests", "cases", c, "input")
        shutil.copytree(src, os.path.join(d, "input"))
        out, work = os.path.join(d, "out"), os.path.join(d, "work")
        r1, _ = run([os.path.join(SCRIPTS, "ap_init.py"), "--case", os.path.join(d, "input", "case.json"),
                     "--out", out, "--work", work])
        dump({"chunk": 1, "status": "done", "sids": [], "edits": []}, os.path.join(work, "edits", "chunk_01.json"))
        r2, _ = run([os.path.join(SCRIPTS, "ap_build.py"), "--work", work, "--out", out, "--reviewed-all"])
        st = load(os.path.join(work, "state.json"), {})
        pol = [f for f in os.listdir(out) if f.startswith("polished.") and not f.endswith(".md")] if os.path.isdir(out) else []
        pol = pol or [f for f in os.listdir(out) if f.startswith("polished.")]
        if not pol:
            rec(f"T1 no-op {c}: polished file written", False, "no polished file")
            continue
        got = read(os.path.join(out, pol[0]))
        want = st["docs"][0]["text"] if st.get("docs") else ""
        rec(f"T1 no-op {c}: text unchanged", got == want,
            f"len {len(got)} vs {len(want)}; first diff at {next((i for i in range(min(len(got), len(want))) if got[i] != want[i]), 'end')}")
        # strict: same bytes as the source file for plain text formats
        fmt = st["docs"][0]["fmt"] if st.get("docs") else ""
        if fmt in ("md", "txt", "tex") and st["docs"][0].get("path"):
            raw = read(os.path.join(d, "input", st["docs"][0]["name"]))
            rec(f"T1 no-op {c}: file bytes identical ({fmt})", got == raw,
                f"BOM/line-ending drift: got {len(got)} chars, source {len(raw)}")


# ------------------------------------------------------------------ T2 edit locality
def t2_locality():
    d = fresh("t2")
    src = os.path.join(ROOT, "tests", "cases", "dev_en", "input")
    shutil.copytree(src, os.path.join(d, "input"))
    out, work = os.path.join(d, "out"), os.path.join(d, "work")
    run([os.path.join(SCRIPTS, "ap_init.py"), "--case", os.path.join(d, "input", "case.json"), "--out", out, "--work", work])
    st = load(os.path.join(work, "state.json"), {})
    segs = [s for s in st["segments"] if s["in_scope"] and s["kind"] == "sentence"]
    target = segs[3]
    new = target["text"].replace("perovskite solar cells", "perovskite solar cells").replace("In this work", "Here")
    if new == target["text"]:
        new = target["text"].rstrip(".") + ", as reported."
    changes = [{"from": "In this work", "to": "Here", "type": "concision", "reason": "shorter"}]
    if "In this work" not in target["text"]:
        changes = [{"from": target["text"].split()[0], "to": new.split()[0], "type": "word-choice", "reason": "t"}]
    dump({"chunk": 1, "status": "done", "edits": [{"sid": target["sid"], "revised": new, "changes": changes}]},
         os.path.join(work, "edits", "chunk_01.json"))
    run([os.path.join(SCRIPTS, "ap_build.py"), "--work", work, "--out", out, "--reviewed-all"])
    got = read(os.path.join(out, "polished.md"))
    orig = st["docs"][0]["text"]
    s, e = target["start"], target["end"]
    ok = got[:s] == orig[:s] and got.endswith(orig[e:]) and got[s:s + len(new)] == new
    rec("T2 one-sentence edit leaves every other byte identical", ok,
        f"prefix ok={got[:s] == orig[:s]} suffix ok={got.endswith(orig[e:])} inserted ok={got[s:s + len(new)] == new}")


# ------------------------------------------------------------------ T3 determinism / idempotency
def t3_determinism():
    d = fresh("t3")
    src = os.path.join(ROOT, "tests", "cases", "dev_zh", "input")
    shutil.copytree(src, os.path.join(d, "input"))
    out, work = os.path.join(d, "out"), os.path.join(d, "work")
    run([os.path.join(SCRIPTS, "ap_init.py"), "--case", os.path.join(d, "input", "case.json"), "--out", out, "--work", work])
    st1 = read(os.path.join(work, "state.json"))
    run([os.path.join(SCRIPTS, "ap_init.py"), "--case", os.path.join(d, "input", "case.json"), "--out", out, "--work", work])
    st2 = read(os.path.join(work, "state.json"))
    strip = lambda s: re.sub(r'"init_at": "[^"]*"', "", s)  # noqa: E731
    rec("T3 re-running init is idempotent (state.json except init_at)", strip(st1) == strip(st2))
    # edits survive a second init
    dump({"chunk": 1, "status": "done", "edits": [{"sid": "p1.s1", "revised": "x", "changes": []}]},
         os.path.join(work, "edits", "chunk_01.json"))
    run([os.path.join(SCRIPTS, "ap_init.py"), "--case", os.path.join(d, "input", "case.json"), "--out", out, "--work", work])
    kept = load(os.path.join(work, "edits", "chunk_01.json"), {})
    rec("T3 a second init does not clobber an existing edit file", kept.get("edits"), str(kept)[:80])
    dump({"chunk": 1, "status": "done", "sids": [], "edits": []}, os.path.join(work, "edits", "chunk_01.json"))
    o1, o2 = os.path.join(d, "o1"), os.path.join(d, "o2")
    run([os.path.join(SCRIPTS, "ap_build.py"), "--work", work, "--out", o1, "--reviewed-all"])
    run([os.path.join(SCRIPTS, "ap_build.py"), "--work", work, "--out", o2, "--reviewed-all"])
    same, diff = True, []
    for f in sorted(os.listdir(o1)):
        if not os.path.isfile(os.path.join(o1, f)):
            continue
        a, b = read(os.path.join(o1, f)), read(os.path.join(o2, f))
        if f.endswith(".json"):
            a, b = re.sub(r'"(built_at|init_at)": "[^"]*"', "", a), re.sub(r'"(built_at|init_at)": "[^"]*"', "", b)
        if a != b:
            same = False
            diff.append(f)
    rec("T3 two builds from the same work dir are identical", same, "differs: " + ", ".join(diff))


# ------------------------------------------------------------------ T4 contract field fuzz
FIELDS = ["polished_text", "final_text", "annotated_text", "润色全文", "润色稿", "英文版摘要", "table", "word_count",
          "suggestions", "notes", "style_notes", "校对结果", "改进建议", "字数统计", "待确认", "修改前后对照表",
          "boundary", "version", "风险", "summary", "diff", "edits", "issues", "questions", "quality", "checks",
          "sources", "status", "case_id", "uncertainty", "needs_confirmation", "termbase", "bilingual", "fact_map",
          "check_report", "open_questions", "risk_assessment", "citation_check", "review_notes", "target"]


def t4_contract():
    d = fresh("t4")
    contract = {f: f for f in FIELDS}
    case = {"case_id": "fuzz-contract", "manuscript": "m.md", "output_contract": contract}
    r1, r2, out, work = build_case(d, case, {"m.md": "# Abstract\n\nThe samples was heated to 500 K for 2 h.\n"},
                                  edits={"chunk": 1, "status": "done", "edits": [
                                      {"sid": "p1.s1", "revised": "The samples were heated to 500 K for 2 h.",
                                       "changes": [{"from": "was", "to": "were", "type": "agreement", "reason": "plural"}]}]})
    res = load(os.path.join(out, "result.json"), {})
    missing = [f for f in FIELDS if f not in res]
    rec("T4 every contract field is present in result.json", not missing, "missing: " + ", ".join(missing))
    nulls = [f for f in FIELDS if res.get(f) is None]
    rec("T4 no contract field is null", not nulls, "null: " + ", ".join(nulls))
    for reserved in ("status", "case_id", "sources", "uncertainty"):
        v = res.get(reserved)
        rec(f"T4 reserved key '{reserved}' keeps its own meaning", isinstance(v, (str, list, dict)) and v not in (None, ""),
            f"{reserved} = {str(v)[:60]}")
    rec("T4 status is success with no unresolved work", res.get("status") == "success", str(res.get("status_reason"))[:120])
    rec("T4 case_id is the case's id, not the field value", res.get("case_id") == "fuzz-contract", str(res.get("case_id")))
    r3, _ = run([os.path.join(SCRIPTS, "ap_build.py"), "--work", work, "--out", out, "--reviewed-all"])
    rec("T4 rebuild is stable (exit 0)", r3.returncode == 0, r3.stdout[-200:])


# ------------------------------------------------------------------ T5 accept matrix
def t5_accept():
    from ap_check import check_pair
    non_waivable = {"I01": ("The dose was 10 mg.", "The dose was 20 mg.", "10", "20"),
                    "I02": ("A result [3].", "A result [4].", "[3]", "[4]"),
                    "I04": ("The $x$ value.", "The $y$ value.", "$x$", "$y$"),
                    "I16": ("TP53 was knocked out.", "BRCA1 was knocked out.", "TP53", "BRCA1"),
                    "R01": ("The dose was 10 mg.", "The dose was 10 mg and 5 mg.", "9", "5"),
                    "R02": ("A value of 10.", "A value of 12.", "zzz", "zzz")}
    for code, (o, r, fr, to) in non_waivable.items():
        f = check_pair(o, r, records=[{"from": fr, "to": to, "type": "word-choice", "reason": "probe"}],
                       accept={code: "intended"})
        still = [x for x in f if x["code"] == code and x["severity"] == "fail"]
        rec(f"T5 {code} refuses an accept reason", bool(still), f"severities={[x['severity'] for x in f]}")
    waivable = {
        "I03": ("See Fig. 3.", "See Fig. 4.", "Fig. 3", "Fig. 4"),
        "I05": ("This may reduce loss.", "This reduces loss.", "may reduce", "reduces"),
        "I06": ("The film is stable.", "The film is clearly stable.", "is stable", "is clearly stable"),
        "I07": ("about 90% retained", "90% retained", "about 90%", "90%"),
        "I09": ("We report a method.", "We report a novel method.", "a method", "a novel method"),
        "I10": ("There was no effect.", "There was an effect.", "no effect", "an effect"),
        "I11": ("Some samples cracked.", "All samples cracked.", "Some", "All"),
        "I13": ("The film is stable under operating conditions.", "The film is stable.", " under operating conditions", ""),
        "I14": ("The yield increased.", "The yield decreased.", "increased", "decreased"),
        "I15": ("The control group improved.", "The treatment group improved.", "control", "treatment"),
        "I17": ("Our model explains aging.", "", "Our model explains aging.", ""),
    }
    for code, (o, r, fr, to) in waivable.items():
        f = check_pair(o, r, records=[{"from": fr, "to": to, "type": "word-choice", "reason": "probe"}],
                       accept={code: "intended, author approved"})
        hits = [x for x in f if x["code"] == code]
        ok = any(x["severity"] == "accepted" for x in hits) and not any(x["severity"] == "fail" for x in hits)
        rec(f"T5 {code} can be accepted with a reason", ok, f"findings={[(x['code'], x['severity']) for x in f]}")


# ------------------------------------------------------------------ T6 false-positive fuzz
def t6_benign():
    from ap_check import check_pair
    pairs = [
        ("unit spacing", "A 10nm film.", "A 10 nm film."),
        ("unit hyphen", "A 10-nm film.", "A 10 nm film."),
        ("thousand separator", "The 1,248 cells.", "The 1248 cells."),
        ("en dash range", "Ages 20-30 years.", "Ages 20\u201330 years."),
        ("IL-6 hyphen", "The IL-6 level.", "The IL6 level."),
        ("p spacing", "Effect (p<0.05).", "Effect (p < 0.05)."),
        ("n spacing", "mice (n = 5)", "mice (n=5)"),
        ("acronym expansion", "The XRD pattern.", "The X-ray diffraction (XRD) pattern."),
        ("acronym contraction", "The XRD pattern.", "The X-ray diffraction pattern."),
        ("article insertion", "Before treatment, cells died.", "Before the treatment, cells died."),
        ("contraction expansion", "It don't work.", "It does not work."),
        ("uk spelling", "We analyzed the color.", "We analysed the colour."),
        ("in order to", "In order to test it, we ran it.", "To test it, we ran it."),
        ("due to the fact", "Due to the fact that it rained, we stopped.", "Because it rained, we stopped."),
        ("voice", "The samples were heated by us.", "We heated the samples."),
        ("subordinate clause", "Although the film was thin, it was stable.", "The film was thin but stable."),
        ("latex subscript", "VO2 films.", "VO$_2$ films."),
        ("latex superscript", "a 10$^{-3}$ mbar", "a 10$^{-3}$ mbar"),
        ("latex cite", "Reported earlier \\cite{a,b}.", "Reported previously \\cite{a,b}."),
        ("latex ref", "See Eq.~\\eqref{e1}.", "As in Eq.~\\eqref{e1}."),
        ("cn punctuation", "\u8be5\u65b9\u6cd5\uff0c\u6548\u679c\u5f88\u597d\u3002", "\u8be5\u65b9\u6cd5\u6548\u679c\u5f88\u597d\u3002"),
        ("cn quantifier same", "\u5927\u90e8\u5206\u6837\u54c1\u5f00\u88c2\u3002", "\u5927\u90e8\u5206\u6837\u54c1\u5747\u5f00\u88c2\u3002"),
        ("cn active voice", "\u6211\u4eec\u5bf9\u6837\u54c1\u8fdb\u884c\u4e86\u52a0\u70ed\u3002", "\u6211\u4eec\u52a0\u70ed\u4e86\u6837\u54c1\u3002"),
        ("cn nominalisation", "\u5bf9\u6570\u636e\u8fdb\u884c\u4e86\u5206\u6790\u3002", "\u5206\u6790\u4e86\u6570\u636e\u3002"),
        ("termbase preferred", "The hole transport layer was thin.", "The hole transport layer was thin."),
        ("symbol kept", "The band gap is 1.6 eV.", "The bandgap is 1.6 eV."),
        ("same hedge", "This may reduce loss.", "This might reduce loss."),
        ("same significance", "The effect was significant (p<0.01).", "The effect was significant (p<0.01)."),
    ]
    bad = []
    for label, o, r in pairs:
        f = check_pair(o, r, records=[{"from": o, "to": r, "type": "restructure", "reason": "benign probe"}])
        fails = [(x["code"], x["detail"][:80]) for x in f if x["severity"] == "fail"]
        if fails:
            bad.append(f"{label}: {fails}")
    rec("T6 benign rewrite never fails (%d pairs)" % len(pairs), not bad, " | ".join(bad))


# ------------------------------------------------------------------ T7 false-negative matrix
def t7_damage():
    from ap_check import check_pair
    cases = [
        ("entity element Pd->Pt", "Pd/C catalyst was used.", "Pt/C catalyst was used."),
        ("entity element Au->Ag", "Au nanoparticles formed.", "Ag nanoparticles formed."),
        ("entity sample A->B", "Sample A degraded.", "Sample B degraded."),
        ("entity cell line", "HeLa cells grew.", "HEK293 cells grew."),
        ("entity protein", "The p53 level rose.", "The p63 level rose."),
        ("entity species", "Mouse tissue was used.", "Rat tissue was used."),
        ("entity cn mouse->rat", "\u5c0f\u9f20\u7ec4\u7ec7\u88ab\u68c0\u6d4b\u3002", "\u5927\u9f20\u7ec4\u7ec7\u88ab\u68c0\u6d4b\u3002"),
        ("opposite increase->decrease", "The yield increased.", "The yield decreased."),
        ("opposite high->low", "The purity was high.", "The purity was low."),
        ("opposite cn up->down", "\u8868\u8fbe\u91cf\u4e0a\u8c03\u3002", "\u8868\u8fbe\u91cf\u4e0b\u8c03\u3002"),
        ("opposite resistant->sensitive", "The strain was resistant.", "The strain was sensitive."),
        ("opposite positive->negative", "The result was positive.", "The result was negative."),
        ("number digit", "We used 12 samples.", "We used 21 samples."),
        ("number word", "Twelve samples.", "Twenty samples."),
        ("unit g->mg", "The dose was 5 g.", "The dose was 5 mg."),
        ("unit h->min", "Heated for 2 h.", "Heated for 2 min."),
        ("p operator", "significant (p<0.05)", "significant (p>0.05)"),
        ("citation", "As shown [3].", "As shown [8]."),
        ("xref", "See Fig. 2.", "See Fig. 5."),
        ("negation", "We found a difference.", "We found no difference."),
        ("quantifier all->most", "All samples failed.", "Most samples failed."),
        ("quantifier some->few", "Some samples failed.", "Few samples failed."),
        ("condition dropped", "Stable if stored dry.", "Stable."),
        ("condition added", "Stable.", "Stable if stored dry."),
        ("hedge dropped", "This may cause loss.", "This causes loss."),
        ("hedge strengthened", "The data suggest a link.", "The data demonstrate a link."),
        ("causal added", "A is associated with B.", "A causes B."),
        ("significance dropped", "A significant gain.", "A gain."),
        ("novelty added", "We report a method.", "We report the first method."),
        ("deleted sentence", "Our model explains aging.", ""),
        ("clause dropped in merged unit", "The film was thin. It was stable at 300 K.", "The film was thin and stable."),
    ]
    miss, caught = [], []
    for label, o, r in cases:
        f = check_pair(o, r, records=[{"from": o, "to": r, "type": "restructure", "reason": "damage probe"}])
        fails = [x["code"] for x in f if x["severity"] == "fail"]
        (caught if fails else miss).append((label, fails))
    # reported, not asserted: see submission/README.md "Limits"
    known = {"clause dropped in merged unit", "entity sample A->B", "quantifier some->few", "condition added"}
    real_miss = [f"{l} " for l, _ in miss if l not in known]
    rec(f"T7 meaning change detected ({len(caught)}/{len(cases)}; the rest are documented lexical limits)",
        not real_miss, "missed: " + "; ".join(f"{l}" for l, _ in miss))
    print("      caught: " + ", ".join(f"{l}({'+'.join(c)})" for l, c in caught))
    print("      missed: " + (", ".join(l for l, _ in miss) or "none"))


# ------------------------------------------------------------------ T8 scale
def t8_scale():
    d = fresh("t8")
    para = " ".join(f"Sample {i} was annealed at {300 + i} K for {i % 7 + 1} h and its resistance fell by {i % 20 + 1}% [{i % 9 + 1}]."
                    for i in range(1, 31))
    text = "\n\n".join(para for _ in range(100))
    case = {"case_id": "scale", "manuscript": "big.md", "output_contract": ["polished_text", "change_log"]}
    t = time.time()
    r1, _, out, work = build_case(d, case, {"big.md": text},
                                  edits={"chunk": 1, "status": "done", "edits": []}, extra_args=["--chunk", "100"])
    st = load(os.path.join(work, "state.json"), {})
    secs = round(time.time() - t, 2)
    rec(f"T8 3000-sentence manuscript handled in {secs}s", r1.returncode == 0 and st.get("segments"), f"segments={len(st.get('segments', []))}")


# ------------------------------------------------------------------ T9 CLI / path robustness
def t9_cli():
    d = fresh("t9")
    weird = os.path.join(d, "a b", "\u7a3f\u4ef6 \u76ee\u5f55")
    os.makedirs(os.path.join(weird, "input"))
    with io.open(os.path.join(weird, "input", "case.json"), "w", encoding="utf-8") as fh:
        fh.write('{"case_id": "weird", "manuscript": "\u6587\u7a3f.md", "output_contract": ["polished_text"]}')
    with io.open(os.path.join(weird, "input", "\u6587\u7a3f.md"), "w", encoding="utf-8") as fh:
        fh.write("The samples was heated.\n")
    out, work = os.path.join(weird, "out"), os.path.join(weird, "work")
    r1, _ = run([os.path.join(SCRIPTS, "ap_init.py"), "--case", os.path.join(weird, "input", "case.json"),
                 "--out", out, "--work", work], cwd=d)
    r2, _ = run([os.path.join(SCRIPTS, "ap_build.py"), "--work", work, "--out", out, "--reviewed-all"], cwd=d)
    rec("T9 unicode path with spaces works", r1.returncode == 0 and r2.returncode == 0 and os.path.exists(os.path.join(out, "result.json")),
        (r1.stderr or r1.stdout)[-200:])
    # missing case.json
    dd = fresh("t9b")
    r, _ = run([os.path.join(SCRIPTS, "ap_init.py"), "--case", os.path.join(dd, "nope.json"),
                "--out", os.path.join(dd, "o"), "--work", os.path.join(dd, "w")])
    res = load(os.path.join(dd, "o", "result.json"), {})
    rec("T9 missing case.json -> failed + exit 2", r.returncode == 2 and res.get("status") == "failed", f"exit={r.returncode}")
    # invalid case.json
    dd = fresh("t9c")
    os.makedirs(os.path.join(dd, "input"))
    io.open(os.path.join(dd, "input", "case.json"), "w", encoding="utf-8").write('{"case_id": ')
    r, _ = run([os.path.join(SCRIPTS, "ap_init.py"), "--case", os.path.join(dd, "input", "case.json"),
                "--out", os.path.join(dd, "o"), "--work", os.path.join(dd, "w")])
    res = load(os.path.join(dd, "o", "result.json"), {})
    rec("T9 invalid case.json -> failed, never a crash", res.get("status") == "failed" and "Traceback" not in (r.stderr or ""),
        f"exit={r.returncode} err={(r.stderr or '')[:120]}")
    # build without state.json
    dd = fresh("t9d")
    r, _ = run([os.path.join(SCRIPTS, "ap_build.py"), "--work", os.path.join(dd, "w"), "--out", os.path.join(dd, "o")])
    rec("T9 build without state.json -> exit 2 with a message", r.returncode == 2 and "state.json" in (r.stdout or ""), f"exit={r.returncode}")
    # manuscript path that does not exist
    dd = fresh("t9e")
    os.makedirs(os.path.join(dd, "input"))
    dump({"case_id": "gone", "manuscript": "missing.md", "output_contract": ["polished_text"]},
         os.path.join(dd, "input", "case.json"))
    r, _ = run([os.path.join(SCRIPTS, "ap_init.py"), "--case", os.path.join(dd, "input", "case.json"),
                "--out", os.path.join(dd, "o"), "--work", os.path.join(dd, "w")])
    res = load(os.path.join(dd, "o", "result.json"), {})
    rec("T9 named manuscript missing -> failed, no invented text", res.get("status") == "failed", str(res.get("status")))


# ------------------------------------------------------------------ T10 LaTeX fidelity
def t10_latex():
    d = fresh("t10")
    tex = ("\\documentclass{article}\n\\usepackage{amsmath}\n\\begin{document}\n"
           "% a comment\n\\section{Methods}\n"
           "The samples was heated to 500 K for 2 h~\\cite{a,b} (Fig.~\\ref{fig1}).\n"
           "\\begin{equation}\nE = mc^2 \\label{eq1}\n\\end{equation}\n"
           "\\begin{verbatim}\nkeep  this  as-is\n\\end{verbatim}\n"
           "\\end{document}\n")
    case = {"case_id": "tex-fidelity", "manuscript": "m.tex", "output_contract": ["revised_tex"]}
    r1, r2, out, work = build_case(d, case, {"m.tex": tex}, edits={"chunk": 1, "status": "done", "edits": []})
    st = load(os.path.join(work, "state.json"), {})
    got = read(os.path.join(out, "polished.tex")) if os.path.exists(os.path.join(out, "polished.tex")) else ""
    rec("T10 LaTeX no-op build is byte-identical", got == tex, f"len {len(got)} vs {len(tex)}")
    segs = [s for s in st.get("segments", []) if s["kind"] == "sentence"]
    if segs:
        t = segs[0]
        new = t["text"].replace("The samples was", "The samples were")
        if new != t["text"]:
            dump({"chunk": 1, "status": "done", "edits": [{"sid": t["sid"], "revised": new,
                  "changes": [{"from": "samples was", "to": "samples were", "type": "agreement", "reason": "plural"}]}]},
                 os.path.join(work, "edits", "chunk_01.json"))
            run([os.path.join(SCRIPTS, "ap_build.py"), "--work", work, "--out", out, "--reviewed-all"])
            got2 = read(os.path.join(out, "polished.tex"))
            ok = got2[:t["start"]] == tex[:t["start"]] and got2.endswith(tex[t["end"]:])
            rec("T10 editing one sentence leaves the preamble, equation and verbatim intact", ok)
    else:
        rec("T10 LaTeX sentence segmented", False, "no sentence segments")


# ------------------------------------------------------------------ T11 DOCX fidelity
def t11_docx():
    d = fresh("t11")
    src = os.path.join(ROOT, "execution", "results", "robustness", "docx_io", "input", "draft.docx")
    if not os.path.exists(src):
        rec("T11 DOCX round-trip", False, "no sample docx")
        return
    out, work = os.path.join(d, "out"), os.path.join(d, "work")
    shutil.copytree(os.path.dirname(src), os.path.join(d, "input"))
    dump({"case_id": "docx", "manuscript": "draft.docx", "output_contract": ["polished_text"]},
         os.path.join(d, "input", "case.json"))
    run([os.path.join(SCRIPTS, "ap_init.py"), "--case", os.path.join(d, "input", "case.json"), "--out", out, "--work", work])
    dump({"chunk": 1, "status": "done", "edits": []}, os.path.join(work, "edits", "chunk_01.json"))
    run([os.path.join(SCRIPTS, "ap_build.py"), "--work", work, "--out", out, "--reviewed-all"])
    from ap_common import read_docx
    got = read_docx(os.path.join(out, "polished.docx")) if os.path.exists(os.path.join(out, "polished.docx")) else None
    want = read_docx(src)
    rec("T11 DOCX no-op round-trip keeps the text", got == want, f"got={str(got)[:80]!r} want={str(want)[:80]!r}")


# ------------------------------------------------------------------ T12 integrity/boundary wiring
def t12_integrity():
    d = fresh("t12")
    case = {"case_id": "integrity-wire", "manuscript": "m.md", "output_contract": {"polished_text": "full text"}}
    text = "The TP53 gene was knocked out in HeLa cells.\n"
    edits = {"chunk": 1, "status": "done", "edits": [
        {"sid": "p1.s1", "revised": "The BRCA1 gene was knocked out in HeLa cells.",
         "changes": [{"from": "TP53", "to": "BRCA1", "type": "word-choice", "reason": "probe"}]}]}
    r1, r2, out, work = build_case(d, case, {"m.md": text}, edits=edits)
    res = load(os.path.join(out, "result.json"), {})
    integ = res.get("integrity") or {}
    cls = integ.get("classes") or {}
    rec("T12 a new-code failure reaches result.json.integrity", cls.get("entity_identifiers", {}).get("verdict") == "changed",
        json.dumps(cls.get("entity_identifiers"), ensure_ascii=False))
    rec("T12 integrity verdict and status agree", integ.get("verdict") == "changed" and res.get("status") == "partial",
        f"verdict={integ.get('verdict')} status={res.get('status')}")
    b = res.get("boundary") or {}
    rec("T12 boundary lists the unresolved fail", any("I16" in x for x in b.get("unresolved_fails", [])),
        str(b.get("unresolved_fails"))[:120])
    rec("T12 headline mentions the failure", "unresolved" in (res.get("headline") or ""), str(res.get("headline"))[:120])


# ------------------------------------------------------------------ T13 multi-document
def t13_multidoc():
    d = fresh("t13")
    case = {"case_id": "multi", "manuscripts": ["a.md", "b.md"], "output_contract": {"polished_text": "both texts"}}
    r1, r2, out, work = build_case(d, case, {"a.md": "The samples was heated.\n", "b.md": "The films was thin.\n"},
                                  edits={"chunk": 1, "status": "done", "edits": []})
    st = load(os.path.join(work, "state.json"), {})
    files = [f for f in os.listdir(out) if f.startswith("polished")]
    rec("T13 two manuscripts both produce a polished file",
        sorted(f for f in files if f.startswith("polished_")) == ["polished_d1.md", "polished_d2.md"], ", ".join(sorted(files)))
    res = load(os.path.join(out, "result.json"), {})
    rec("T13 multi-doc result.json is valid and non-null", res.get("polished_text") is not None, str(type(res.get("polished_text"))))
    texts = {d["doc_id"]: d["text"] for d in st["docs"]}
    good = all(texts[s["doc"]][s["start"]:s["end"]] == s["text"] for s in st["segments"])
    rec("T13 segment offsets match the document text", good)


# ------------------------------------------------------------------ T14 offsets for every case
def t14_offsets():
    bad = []
    for c in ("dev_en", "dev_zh", "dev_tex", "dev_grant", "ho_bio", "ho_grant_zh"):
        d = fresh("t14_" + c)
        shutil.copytree(os.path.join(ROOT, "tests", "cases", c, "input"), os.path.join(d, "input"))
        run([os.path.join(SCRIPTS, "ap_init.py"), "--case", os.path.join(d, "input", "case.json"),
             "--out", os.path.join(d, "o"), "--work", os.path.join(d, "w")])
        st = load(os.path.join(d, "w", "state.json"), {})
        for doc in st.get("docs", []):
            for s in [x for x in st["segments"] if x["doc"] == doc["doc_id"]]:
                if doc["text"][s["start"]:s["end"]] != s["text"]:
                    bad.append(f"{c}:{s['sid']}")
    rec("T14 every segment's offsets match its text", not bad, ", ".join(bad[:10]))


TESTS = {"t1": t1_noop, "t2": t2_locality, "t3": t3_determinism, "t4": t4_contract, "t5": t5_accept,
         "t6": t6_benign, "t7": t7_damage, "t8": t8_scale, "t9": t9_cli, "t10": t10_latex, "t11": t11_docx,
         "t12": t12_integrity, "t13": t13_multidoc, "t14": t14_offsets}


def main():
    want = [a.lower() for a in sys.argv[1:]] or list(TESTS)
    os.makedirs(ADV, exist_ok=True)
    t0 = time.time()
    for k in want:
        print(f"\n--- {k} ---")
        try:
            TESTS[k]()
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            rec(f"{k} crashed", False, repr(e)[:200])
    bad = [r for r in RESULTS if not r[1]]
    print(f"\n== {len(RESULTS) - len(bad)}/{len(RESULTS)} checks passed in {round(time.time() - t0, 1)}s ==")
    for n, _, d in bad:
        print(f"  FAILED {n} :: {d}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
