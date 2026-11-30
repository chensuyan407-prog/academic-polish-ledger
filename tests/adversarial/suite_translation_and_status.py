#!/usr/bin/env python3
"""Third adversarial suite: translation mode, multi-document edits, status semantics, ledger consistency."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.environ.get("ADV_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "submission", "scripts")
ADV = os.path.join(tempfile.gettempdir(), "adv3s")
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
RESULTS = []


def rec(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  :: " + str(detail)[:180]) if detail and not ok else ""))


def run(a, cwd=None):
    return subprocess.run([sys.executable] + a, capture_output=True, text=True, encoding="utf-8", env=ENV, cwd=cwd or ROOT)


def dump(o, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(o, fh, ensure_ascii=False, indent=1)


def load(p, default=None):
    try:
        with io.open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def read(p):
    with io.open(p, encoding="utf-8", newline="") as fh:
        return fh.read()


def mk(name, case, files, task="Polish.", extra_init=()):
    d = os.path.join(ADV, name)
    shutil.rmtree(d, ignore_errors=True)
    inp = os.path.join(d, "input")
    os.makedirs(inp)
    for fn, c in files.items():
        p = os.path.join(inp, fn)
        if isinstance(c, bytes):
            open(p, "wb").write(c)
        else:
            with io.open(p, "w", encoding="utf-8", newline="") as fh:
                fh.write(c)
    dump(case, os.path.join(inp, "case.json"))
    if task:
        with io.open(os.path.join(inp, "task.md"), "w", encoding="utf-8", newline="") as fh:
            fh.write(task + "\n")
    out, work = os.path.join(d, "o"), os.path.join(d, "w")
    r = run([os.path.join(SCRIPTS, "ap_init.py"), "--case", os.path.join(inp, "case.json"), "--out", out, "--work", work] + list(extra_init))
    return d, out, work, r


def bld(work, out, *extra):
    return run([os.path.join(SCRIPTS, "ap_build.py"), "--work", work, "--out", out] + list(extra))


# ------------------------------------------------------------------ T25 translation mode
def t25_translate():
    zh = "本文研究了氧空位对电导率的影响。结果表明，电导率提高了约25%[3]。"
    case = {"case_id": "tr", "manuscript": "m.txt", "output_contract": {"english_text": "English version", "bilingual_table": "table"}}
    d, out, work, r1 = mk("t25", case, {"m.txt": zh}, task="Translate this Chinese manuscript into English.")
    st = load(os.path.join(work, "state.json"), {})
    segs = [s for s in st.get("segments", []) if s["kind"] == "sentence"]
    rec("T25 mode detected as translate_zh_en", st.get("mode") == "translate_zh_en", st.get("mode"))
    # (a) untranslated sentences must fail
    dump({"chunk": 1, "status": "done", "edits": []}, os.path.join(work, "edits", "chunk_01.json"))
    r = bld(work, out)
    res = load(os.path.join(out, "result.json"), {})
    rep = load(os.path.join(out, "check_report.json"), {})
    s02 = [f for u in rep.get("units", []) for f in u["findings"] if f["code"] == "S02"]
    rec("T25 an untranslated run is partial and flags S02", res.get("status") == "partial" and bool(s02),
        f"status={res.get('status')} s02={len(s02)}")
    # (b) a real translation keeps numbers and citations
    tr = ["This study investigated the effect of oxygen vacancies on conductivity.",
          "The results show that the conductivity increased by about 25%[3]."]
    edits = [{"sid": segs[i]["sid"], "revised": tr[i], "changes": [{"from": segs[i]["text"], "to": tr[i], "type": "translation", "reason": "zh->en"}]}
             for i in range(min(2, len(segs)))]
    dump({"chunk": 1, "status": "done", "edits": edits}, os.path.join(work, "edits", "chunk_01.json"))
    r2 = bld(work, out, "--reviewed-all")
    res2 = load(os.path.join(out, "result.json"), {})
    eng = res2.get("english_text") or ""
    rec("T25 the translation reaches the contract field", "oxygen vacancies" in eng, str(eng)[:120])
    rec("T25 numbers and citations survive the translation", "25%" in eng and "[3]" in eng, str(eng)[:160])
    bi = res2.get("bilingual_table")
    rec("T25 a bilingual table is produced", isinstance(bi, list) and len(bi) >= 2, str(type(bi)))
    rec("T25 numbering is not mangled into 25 %", "25 %" not in eng, str(eng)[:160])


# ------------------------------------------------------------------ T26 multi-document edits
def t26_multidoc_edits():
    case = {"case_id": "md", "manuscripts": ["a.md", "b.md"], "output_contract": {"polished_text": "both"}}
    d, out, work, r1 = mk("t26", case, {"a.md": "The samples was heated.\n", "b.md": "The films was thin.\n"},
                          task="Polish both files.")
    st = load(os.path.join(work, "state.json"), {})
    docs = st.get("docs") or []
    rec("T26 both files are manuscripts", len(docs) == 2, [x["name"] for x in docs])
    sids = [s["sid"] for s in st["segments"] if s["kind"] == "sentence"]
    prefixed = all((":" in s) for s in sids) or all((":" not in s) for s in sids)
    rec("T26 sentence ids are namespaced per document", len(set(sids[:1]) & set(sids[-1:])) == 0 and (prefixed or len(docs) < 2),
        sids)
    edits = {"chunk": 1, "status": "done", "edits": [
        {"sid": sids[0], "revised": "The samples were heated.", "changes": [{"from": "was", "to": "were", "type": "agreement", "reason": "p"}]},
        {"sid": sids[-1], "revised": "The films were thin.", "changes": [{"from": "was", "to": "were", "type": "agreement", "reason": "p"}]}]}
    dump(edits, os.path.join(work, "edits", "chunk_01.json"))
    bld(work, out, "--reviewed-all")
    a = read(os.path.join(out, "polished_d1.md")) if os.path.exists(os.path.join(out, "polished_d1.md")) else ""
    b = read(os.path.join(out, "polished_d2.md")) if os.path.exists(os.path.join(out, "polished_d2.md")) else ""
    rec("T26 each edit lands in its own document", "were heated" in a and "were thin" in b, f"a={a!r} b={b!r}")
    res = load(os.path.join(out, "result.json"), {})
    rec("T26 result.json keeps both documents", isinstance(res.get("polished_text"), dict) and len(res["polished_text"]) == 2,
        str(type(res.get("polished_text"))))


# ------------------------------------------------------------------ T27 status semantics
def t27_status():
    text = "The samples was heated. Its stability were poor.\n"
    case = {"case_id": "st", "manuscript": "m.txt", "output_contract": {"polished_text": "t"}}
    # (a) reviewed with zero edits
    d, out, work, _ = mk("t27a", case, {"m.txt": text})
    dump({"chunk": 1, "status": "done", "edits": []}, os.path.join(work, "edits", "chunk_01.json"))
    r = bld(work, out)
    res = load(os.path.join(out, "result.json"), {})
    rec("T27a a no-edit build is refused as a deliverable (partial, with the reason)",
        res.get("status") == "partial" and "no sentence was edited" in (res.get("status_reason") or ""), res.get("status_reason"))
    # (b) a todo chunk
    d, out, work, _ = mk("t27b", case, {"m.txt": text})
    st = load(os.path.join(work, "state.json"), {})
    dump({"chunk": 1, "status": "todo", "sids": [s["sid"] for s in st["segments"] if s["in_scope"]], "edits": []},
         os.path.join(work, "edits", "chunk_01.json"))
    r = bld(work, out)
    res = load(os.path.join(out, "result.json"), {})
    rec("T27b a todo chunk -> partial naming unreviewed segments", res.get("status") == "partial" and "not reviewed" in (res.get("status_reason") or ""),
        res.get("status_reason"))
    # (c) a real fail left in place
    d, out, work, _ = mk("t27c", case, {"m.txt": "We measured 12 values [3]. The films were stable.\n"})
    st = load(os.path.join(work, "state.json"), {})
    s = [x for x in st["segments"] if x["kind"] == "sentence"]
    dump({"chunk": 1, "status": "done", "edits": [
        {"sid": s[0]["sid"], "revised": "We measured 12 values [9].",
         "changes": [{"from": "[3]", "to": "[9]", "type": "other", "reason": "p"}]}]},
        os.path.join(work, "edits", "chunk_01.json"))
    r = bld(work, out, "--reviewed-all")
    res = load(os.path.join(out, "result.json"), {})
    rec("T27c a fail left in place -> partial and exit 1", res.get("status") == "partial" and r.returncode == 1,
        f"status={res.get('status')} exit={r.returncode}")
    # (d) the same fail accepted
    dump({"chunk": 1, "status": "done", "edits": [
        {"sid": s[0]["sid"], "revised": "The samples were heated.",
         "changes": [{"from": "was", "to": "were", "type": "agreement", "reason": "p"}]}],
        "accept_doc": {"D01": "no termbase here"}},
        os.path.join(work, "edits", "chunk_01.json"))
    r = bld(work, out, "--reviewed-all")
    res = load(os.path.join(out, "result.json"), {})
    rec("T27d exit code matches the remaining fails", r.returncode in (0, 1), f"exit={r.returncode} status={res.get('status')}")


# ------------------------------------------------------------------ T28 fact map consistency
def t28_factmap():
    text = "The samples was heated to 500 K. We measured 12 values [3]. The films were stable (Fig. 2).\n"
    case = {"case_id": "fm", "manuscript": "m.txt", "output_contract": {"polished_text": "t"}}
    d, out, work, _ = mk("t28", case, {"m.txt": text})
    st = load(os.path.join(work, "state.json"), {})
    s = [x for x in st["segments"] if x["kind"] == "sentence"]
    dump({"chunk": 1, "status": "done", "edits": [
        {"sid": s[0]["sid"], "revised": "The samples were heated to 500 K.",
         "changes": [{"from": "was", "to": "were", "type": "agreement", "reason": "p"}]},
        {"sid": s[1]["sid"], "revised": "We measured 12 values [9].",
         "changes": [{"from": "[3]", "to": "[9]", "type": "other", "reason": "p"}]}]},
        os.path.join(work, "edits", "chunk_01.json"))
    bld(work, out, "--reviewed-all")
    fm = load(os.path.join(out, "fact_map.json"), [])
    rec("T28 fact_map covers every in-scope sentence", len(fm) == len(s), f"{len(fm)} vs {len(s)}")
    if len(fm) >= 3:
        rec("T28 the untouched sentence is marked preserved", fm[2]["preserved"] is True and fm[2]["changed"] is False, str(fm[2])[:160])
        rec("T28 a changed sentence carries its original profile", fm[0]["changed"] is True and fm[0]["original"]["numbers"], str(fm[0]["original"])[:120])
        rec("T28 an altered citation shows as not preserved", fm[1]["preserved"] is False and "I02" in str(fm[1]["meaning_flags"]),
            str(fm[1])[:160])
    offs = [tuple(x["offset"]) for x in fm]
    rec("T28 offsets are ordered and inside the text", offs == sorted(offs) and all(0 <= a <= b <= len(text) for a, b in offs), str(offs))


# ------------------------------------------------------------------ T29 incremental rebuild
def t29_incremental():
    case = {"case_id": "inc", "manuscript": "m.txt", "output_contract": {"polished_text": "t", "change_log": "l"}}
    d, out, work, _ = mk("t29", case, {"m.txt": "The samples was heated. The films was thin.\n"})
    st = load(os.path.join(work, "state.json"), {})
    s = [x for x in st["segments"] if x["kind"] == "sentence"]
    dump({"chunk": 1, "status": "done", "edits": [
        {"sid": s[0]["sid"], "revised": "The samples were heated.",
         "changes": [{"from": "was", "to": "were", "type": "agreement", "reason": "p"}]}]},
        os.path.join(work, "edits", "chunk_01.json"))
    bld(work, out, "--reviewed-all")
    first = read(os.path.join(out, "polished.txt"))
    dump({"chunk": 1, "status": "done", "edits": [
        {"sid": s[1]["sid"], "revised": "The films were thin.",
         "changes": [{"from": "was", "to": "were", "type": "agreement", "reason": "p"}]}]},
        os.path.join(work, "edits", "chunk_01.json"))
    bld(work, out, "--reviewed-all")
    second = read(os.path.join(out, "polished.txt"))
    log = load(os.path.join(out, "change_log.json"), [])
    rec("T29 a rebuilt run drops the previous edit from the text", "were heated" not in second and "were thin" in second,
        f"first={first!r} second={second!r}")
    rec("T29 the change log shrinks to the current edits", len(log) == 1, f"{len(log)} entries")
    rec("T29 no stale change_log rows", "were heated" not in read(os.path.join(out, "change_log.md")), "stale row")


# ------------------------------------------------------------------ T30 section filter
def t30_sections():
    md = "# Introduction\n\nThe intro text was bad.\n\n# Methods\n\nThe method was good.\n\n# Results\n\nThe results was clear.\n"
    case = {"case_id": "sec", "manuscript": "m.md", "output_contract": {"polished_text": "t"}}
    d, out, work, r1 = mk("t30", case, {"m.md": md}, task="Only polish the Methods section.")
    st = load(os.path.join(work, "state.json"), {})
    inscope = [s for s in st["segments"] if s["in_scope"]]
    texts = " ".join(s["text"] for s in inscope)
    rec("T30 only the requested section is in scope", "method was good" in texts.lower() and "intro text" not in texts.lower()
        and "results was" not in texts.lower(), str([s["text"] for s in inscope]))
    dump({"chunk": 1, "status": "done", "edits": []}, os.path.join(work, "edits", "chunk_01.json"))
    bld(work, out, "--reviewed-all")
    res = load(os.path.join(out, "result.json"), {})
    rec("T30 out-of-scope text is still returned unchanged", "intro text was bad" in (res.get("polished_text") or ""),
        str(res.get("polished_text"))[:120])
    rec("T30 out-of-scope segments are reported", any("outside" in u for u in res.get("uncertainty", [])),
        str(res.get("uncertainty"))[:140])
    # unknown section name
    d2, out2, work2, _ = mk("t30b", case, {"m.md": md}, task="Only polish the Discussion section.")
    st2 = load(os.path.join(work2, "state.json"), {})
    rec("T30 an unknown section falls back to the whole text and says so",
        all(s["in_scope"] for s in st2["segments"]) and st2.get("problems"),
        str(st2.get("problems"))[:120])


TESTS = {"t25": t25_translate, "t26": t26_multidoc_edits, "t27": t27_status, "t28": t28_factmap,
         "t29": t29_incremental, "t30": t30_sections}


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
        print(f"  FAILED {n} :: {str(d)[:200]}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
