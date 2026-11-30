#!/usr/bin/env python3
"""Second adversarial suite: editing edge cases, encodings, termbase formats, detection, ledger completeness.

Writes only under %TEMP%\\adv2. Set ADV_ROOT to test a copy of the bundle.
  python adv_suite2.py [test ...]
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.environ.get("ADV_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "submission", "scripts")
ADV = os.path.join(tempfile.gettempdir(), "adv2")
sys.path.insert(0, SCRIPTS)
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
RESULTS = []


def rec(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  :: " + str(detail)[:160]) if detail and not ok else ""))


def run(args, cwd=None):
    return subprocess.run([sys.executable] + args, capture_output=True, text=True, encoding="utf-8", env=ENV, cwd=cwd or ROOT)


def fresh(name):
    d = os.path.join(ADV, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    return d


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


def case_dir(name, case, files, task="Polish the English."):
    d = fresh(name)
    inp = os.path.join(d, "input")
    os.makedirs(inp)
    for fn, content in files.items():
        p = os.path.join(inp, fn)
        if isinstance(content, bytes):
            open(p, "wb").write(content)
        else:
            with io.open(p, "w", encoding="utf-8", newline="") as fh:
                fh.write(content)
    dump(case, os.path.join(inp, "case.json"))
    if task:
        with io.open(os.path.join(inp, "task.md"), "w", encoding="utf-8", newline="") as fh:
            fh.write(task + "\n")
    out, work = os.path.join(d, "output"), os.path.join(d, "work")
    r1 = run([os.path.join(SCRIPTS, "ap_init.py"), "--case", os.path.join(inp, "case.json"), "--out", out, "--work", work])
    return d, out, work, r1


def build(work, out, *extra):
    return run([os.path.join(SCRIPTS, "ap_build.py"), "--work", work, "--out", out] + list(extra))


def polished(out):
    for f in sorted(os.listdir(out)):
        if f == "polished.md":
            continue
        if f.startswith("polished."):
            return read(os.path.join(out, f))
    return read(os.path.join(out, "polished.md")) if os.path.exists(os.path.join(out, "polished.md")) else ""


# ------------------------------------------------------------------ T15 identical sentences
def t15_duplicates():
    text = ("The samples was heated. A second batch was cooled. The samples was heated. "
            "The final batch was quenched.\n")
    d, out, work, _ = case_dir("t15", {"case_id": "dup", "manuscript": "m.txt",
                                       "output_contract": {"polished_text": "text"}}, {"m.txt": text})
    st = load(os.path.join(work, "state.json"), {})
    sents = [s for s in st["segments"] if s["kind"] == "sentence"]
    dup = [s for s in sents if s["text"].startswith("The samples was heated")]
    rec("T15 the repeated sentence gets two distinct ids", len(dup) == 2 and dup[0]["sid"] != dup[1]["sid"],
        str([(s["sid"], s["start"], s["end"]) for s in dup]))
    dump({"chunk": 1, "status": "done", "edits": [
        {"sid": dup[1]["sid"], "revised": "The samples were heated again.",
         "changes": [{"from": "was", "to": "were", "type": "agreement", "reason": "p"}]}]},
        os.path.join(work, "edits", "chunk_01.json"))
    build(work, out, "--reviewed-all")
    got = polished(out)
    first_untouched = got.count("The samples was heated.") == 1
    second_changed = "The samples were heated again." in got
    rec("T15 editing the second occurrence leaves the first one alone", first_untouched and second_changed,
        f"untouched={first_untouched} changed={second_changed} :: {got[:160]!r}")


# ------------------------------------------------------------------ T16 edit edge cases
def t16_edits():
    text = "The first value was 10. The second value was 20. The third value was 30. The fourth was 40.\n"
    d, out, work, _ = case_dir("t16", {"case_id": "edits", "manuscript": "m.txt",
                                       "output_contract": {"polished_text": "text", "change_log": "log"}}, {"m.txt": text})
    st = load(os.path.join(work, "state.json"), {})
    sents = [s for s in st["segments"] if s["kind"] == "sentence"]
    # duplicate sid: the later edit must win, and the build must say so
    dump({"chunk": 1, "status": "done", "edits": [
        {"sid": sents[0]["sid"], "revised": "The first value is 10.",
         "changes": [{"from": "was", "to": "is", "type": "tense", "reason": "p"}]}]},
        os.path.join(work, "edits", "chunk_01.json"))
    dump({"edits": [{"sid": sents[0]["sid"], "revised": "The first measurement was 10.",
                     "changes": [{"from": "The first value", "to": "The first measurement", "type": "word-choice", "reason": "p"}]}]},
         os.path.join(work, "edits", "extra.json"))
    r = build(work, out, "--reviewed-all")
    got = polished(out)
    res = load(os.path.join(out, "result.json"), {})
    rec("T16 a duplicate sid is resolved (later edit wins) and reported",
        "The first measurement was 10." in got and any("edited twice" in u for u in res.get("uncertainty", [])),
        f"text={got[:80]!r} unc={res.get('uncertainty')}")
    # non-consecutive merge must be refused
    d2, out2, work2, _ = case_dir("t16b", {"case_id": "edits2", "manuscript": "m.txt",
                                           "output_contract": {"polished_text": "text"}}, {"m.txt": text})
    st2 = load(os.path.join(work2, "state.json"), {})
    s2 = [s for s in st2["segments"] if s["kind"] == "sentence"]
    dump({"chunk": 1, "status": "done", "edits": [
        {"sid": [s2[0]["sid"], s2[2]["sid"]], "revised": "merged", "changes": []}]},
        os.path.join(work2, "edits", "chunk_01.json"))
    r2 = build(work2, out2, "--reviewed-all")
    res2 = load(os.path.join(out2, "result.json"), {})
    rec("T16 merging non-consecutive sentences is refused and reported",
        "merged" not in polished(out2) and any("non-consecutive" in u for u in res2.get("uncertainty", [])),
        str(res2.get("uncertainty"))[:160])
    # whitespace-only revision
    d3, out3, work3, _ = case_dir("t16c", {"case_id": "edits3", "manuscript": "m.txt",
                                           "output_contract": {"polished_text": "text"}}, {"m.txt": text})
    st3 = load(os.path.join(work3, "state.json"), {})
    s3 = [s for s in st3["segments"] if s["kind"] == "sentence"]
    dump({"chunk": 1, "status": "done", "edits": [
        {"sid": s3[1]["sid"], "revised": "   ", "changes": [{"from": s3[1]["text"], "to": "", "type": "other", "reason": "p"}]}]},
        os.path.join(work3, "edits", "chunk_01.json"))
    r3 = build(work3, out3, "--reviewed-all")
    res3 = load(os.path.join(out3, "result.json"), {})
    codes = [x["code"] for u in load(os.path.join(out3, "check_report.json"), {}).get("units", []) for x in u["findings"]]
    rec("T16 replacing a sentence with blanks is flagged, not silently accepted",
        bool(res3.get("status") == "partial" and ("I17" in codes or "R03" in codes or "R01" in codes)),
        f"status={res3.get('status')} codes={codes}")
    # accept on an unknown code is harmless
    d4, out4, work4, _ = case_dir("t16d", {"case_id": "edits4", "manuscript": "m.txt",
                                           "output_contract": {"polished_text": "text"}}, {"m.txt": text})
    st4 = load(os.path.join(work4, "state.json"), {})
    s4 = [s for s in st4["segments"] if s["kind"] == "sentence"]
    dump({"chunk": 1, "status": "done", "edits": [
        {"sid": s4[0]["sid"], "revised": "The first value is 10.",
         "changes": [{"from": "was", "to": "is", "type": "tense", "reason": "p"}], "accept": {"ZZZ": "nonsense"}}]},
        os.path.join(work4, "edits", "chunk_01.json"))
    r4 = build(work4, out4, "--reviewed-all")
    rec("T16 an accept for an unknown code does not break the build", r4.returncode in (0, 1) and "Traceback" not in (r4.stderr or ""),
        (r4.stderr or "")[:120])


# ------------------------------------------------------------------ T17 encodings
def t17_encodings():
    body_en = "The samples was heated to 500 K for 2 h.\r\n"
    variants = {
        "utf8-bom": b"\xef\xbb\xbf" + body_en.encode("utf-8"),
        "utf16-le": body_en.encode("utf-16"),
        "gb18030": "样品在500 K下加热2 h。\r\n".encode("gb18030"),
        "crlf": "The samples was heated.\r\nSecond line here.\r\n".encode("utf-8"),
        "cr-only": "The samples was heated.\rSecond line here.\r".encode("utf-8"),
        "cp1252": "The sample\u2019s value was 2 \u00b5g.\n".encode("cp1252"),
    }
    for name, raw in variants.items():
        d, out, work, r1 = case_dir("t17_" + name, {"case_id": "enc-" + name, "manuscript": "m.txt",
                                                   "output_contract": {"polished_text": "text"}}, {"m.txt": raw})
        st = load(os.path.join(work, "state.json"), {})
        docs = st.get("docs") or []
        text = docs[0]["text"] if docs else ""
        dump({"chunk": 1, "status": "done", "edits": []}, os.path.join(work, "edits", "chunk_01.json"))
        build(work, out, "--reviewed-all")
        got = polished(out)
        rec(f"T17 {name}: read without losing characters",
            bool(docs) and "\ufffd" not in text and (len(text) > 10),
            f"enc={docs[0]['read_info'].get('encoding') if docs else None} text={text[:50]!r}")
        rec(f"T17 {name}: polished text equals the text that was read",
            got.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n") == text,
            f"len {len(got)} vs {len(text)}")
        if name in ("crlf", "cr-only", "utf8-bom"):
            raw_out = open(os.path.join(out, "polished.txt"), "rb").read()
            nl = "CRLF" if b"\r\n" in raw_out else ("CR" if b"\r" in raw_out else "LF")
            bom = raw_out[:3] == b"\xef\xbb\xbf"
            print(f"      {name}: output newline={nl} bom={bom} (input had "
                  f"{'CRLF' if b'\r\n' in raw else ('CR' if b'\r' in raw else 'LF')}, bom={raw[:3] == b'\xef\xbb\xbf'})")


# ------------------------------------------------------------------ T18 pathological inputs
def t18_pathological():
    inputs = {
        "empty": "",
        "spaces": "   \n\n \t \n",
        "headings-only": "# Intro\n\n## Methods\n\n### Results\n",
        "numbers-only": "1 2 3 500 K 90 %\n",
        "emoji": "The \U0001f600 sample was heated.\n",
        "rtl": "\u0646\u0645\u0648\u0630\u062c \u0627\u062e\u062a\u0628\u0627\u0631\u064a.\n",
        "zero-width": "The\u200bsample\u200bwas heated.\n",
        "no-final-period": "the sample was heated and then cooled",
        "very-long-sentence": "The sample " + "was heated and cooled " * 200 + "again.\n",
        "one-word": "Heated.\n",
        "tabs": "The\tsample\twas\theated.\n",
    }
    for name, text in inputs.items():
        d, out, work, r1 = case_dir("t18_" + name, {"case_id": "path-" + name, "manuscript": "m.txt",
                                                   "output_contract": {"polished_text": "text"}}, {"m.txt": text})
        dump({"chunk": 1, "status": "done", "edits": []}, os.path.join(work, "edits", "chunk_01.json"))
        r2 = build(work, out, "--reviewed-all")
        res = load(os.path.join(out, "result.json"), {})
        crashed = "Traceback" in (r2.stderr or "") or "Traceback" in (r1.stderr or "")
        ok = not crashed and res.get("status") in ("success", "partial", "failed")
        rec(f"T18 {name}: handled without a crash (status {res.get('status')})", ok, (r2.stderr or r1.stderr or "")[:120])
        if text and not crashed:
            got = polished(out)
            rec(f"T18 {name}: no characters invented or dropped",
                got == text, f"{got[:60]!r} vs {text[:60]!r}")


# ------------------------------------------------------------------ T19 contract shapes
def t19_contract_shapes():
    shapes = {
        "list": ["polished_text", "change_log"],
        "dict-desc": {"polished_text": "the polished text", "修改说明": "change list"},
        "nested": {"polished_text": {"desc": "text", "type": "string"}, "change_log": {"desc": "log"}},
        "value-override": {"polished_text": "text", "extra_report": {"kind": "summary"}},
        "empty": {},
    }
    for name, contract in shapes.items():
        d, out, work, _ = case_dir("t19_" + name, {"case_id": "c-" + name, "manuscript": "m.md",
                                                   "output_contract": contract}, {"m.md": "The samples was heated.\n"})
        dump({"chunk": 1, "status": "done", "edits": []}, os.path.join(work, "edits", "chunk_01.json"))
        r = build(work, out, "--reviewed-all")
        res = load(os.path.join(out, "result.json"), {})
        keys = [k for k in (contract if isinstance(contract, (list, dict)) else []) if isinstance(k, str)]
        present = [k for k in keys if k in (res or {})]
        rec(f"T19 contract {name}: every declared field present", len(present) == len(keys), f"missing={[k for k in keys if k not in present]}")
        rec(f"T19 contract {name}: no crash", "Traceback" not in (r.stderr or ""), (r.stderr or "")[:100])


# ------------------------------------------------------------------ T20 termbase formats
def t20_termbases():
    man = "We used a hole transporting layer and DFT calculations. The PSC device was stable.\n"
    formats = {
        "csv-standard": ("terms.csv", "preferred,variants,abbr\nhole transport layer,hole transporting layer;hole-transport layer,HTL\ndensity functional theory,density-functional theory,DFT\n"),
        "tsv": ("terms.tsv", "preferred\tvariants\nhole transport layer\thole transporting layer\n"),
        "markdown": ("terms.md", "| preferred | variants |\n|---|---|\n| hole transport layer | hole transporting layer |\n"),
        "json-list": ("terms.json", json.dumps([{"preferred": "hole transport layer", "variants": ["hole transporting layer"]}])),
        "arrow-lines": ("terms.txt", "hole transporting layer -> hole transport layer\n"),
        "chinese-columns": ("术语.csv", "标准,别名\n空穴传输层,空穴传输层材料\n"),
    }
    for name, (fn, content) in formats.items():
        d, out, work, r1 = case_dir("t20_" + name, {"case_id": "tb-" + name, "manuscript": "m.md", "termbase": fn,
                                                   "output_contract": {"polished_text": "text"}},
                                   {"m.md": man, fn: content})
        st = load(os.path.join(work, "state.json"), {})
        tb = load(os.path.join(work, "termbase.json"), {})
        entries = tb.get("entries") or []
        dump({"chunk": 1, "status": "done", "edits": []}, os.path.join(work, "edits", "chunk_01.json"))
        r = build(work, out, "--reviewed-all")
        rep = load(os.path.join(out, "check_report.json"), {})
        d01 = [f for f in rep.get("document", []) if f["code"] == "D01"]
        rec(f"T20 termbase {name}: entries parsed", len(entries) >= 1, f"entries={entries[:2]}")
        rec(f"T20 termbase {name}: variant in the text is flagged", bool(d01) or name in ("chinese-columns",),
            f"entries={len(entries)} d01={len(d01)}")


# ------------------------------------------------------------------ T21 detection matrix
def t21_detection():
    from ap_init import detect_genre, detect_mode
    genres = [("Polish this manuscript for a materials journal.", "journal"),
              ("Polish the abstract only.", "abstract"),
              ("Improve this thesis chapter (学位论文).", "thesis"),
              ("Rewrite this grant proposal section (基金申请书).", "grant"),
              ("Draft a point-by-point reviewer response.", "response")]
    for task, want in genres:
        got = detect_genre(task, {})
        rec(f"T21 genre '{task[:32]}' -> {want}", got == want, f"got {got}")
    modes = [("Polish the English of this manuscript.", "polish"),
             ("Translate this Chinese manuscript into English.", "translate_zh_en"),
             ("把这篇中文稿件翻译成英文。", "translate_zh_en"),
             ("Translate the English abstract into Chinese. 英译中", "translate_en_zh"),
             ("Return a bilingual Chinese/English view and polish it.", "translate_zh_en")]
    for task, want in modes:
        got = detect_mode(task, {})
        rec(f"T21 mode '{task[:34]}' -> {want}", got == want, f"got {got}")


# ------------------------------------------------------------------ T22 ledger completeness
def t22_ledger():
    text = "The samples was heated. Its stability were poor. We measured 12 values.\n"
    d, out, work, _ = case_dir("t22", {"case_id": "ledger", "manuscript": "m.md",
                                       "output_contract": {"polished_text": "text", "change_log": "log"}},
                               {"m.md": text})
    st = load(os.path.join(work, "state.json"), {})
    s = [x for x in st["segments"] if x["kind"] == "sentence"]
    edits = {"chunk": 1, "status": "done", "edits": [
        {"sid": s[0]["sid"], "revised": "The samples were heated.",
         "changes": [{"from": "samples was", "to": "samples were", "type": "agreement", "reason": "plural subject"}]},
        {"sid": s[1]["sid"], "revised": "Its stability was poor.",
         "changes": [{"from": "stability were", "to": "stability was", "type": "agreement", "reason": "singular subject"}]},
    ]}
    dump(edits, os.path.join(work, "edits", "chunk_01.json"))
    build(work, out, "--reviewed-all")
    log = load(os.path.join(out, "change_log.json"), [])
    csv = read(os.path.join(out, "change_log.csv"))
    md = read(os.path.join(out, "change_log.md"))
    diff = read(os.path.join(out, "diff.md"))
    res = load(os.path.join(out, "result.json"), {})
    rec("T22 change_log.json has one unit per edit", len(log) == 2, f"{len(log)}")
    rec("T22 change_log.csv has a header + one row per record", len([l for l in csv.splitlines() if l.strip()]) == 3,
        f"{len([l for l in csv.splitlines() if l.strip()])} lines")
    rec("T22 change_log.md shows original, revised and the record", all(k in md for k in ("original:", "revised:", "agreement")), md[:80])
    rec("T22 diff.md lists every in-scope sentence", all(x["sid"] in diff for x in s), "missing some sids")
    rec("T22 the unaffected sentence is not in the change log", s[2]["sid"] not in md, "unexpected entry")
    rec("T22 result.change_summary counts the edits", (res.get("change_summary") or {}).get("edited_units") == 2, str(res.get("change_summary")))


# ------------------------------------------------------------------ T23 doc-level accept
def t23_accept_doc():
    man = "We used a hole transporting layer for all devices.\n"
    d, out, work, _ = case_dir("t23", {"case_id": "docaccept", "manuscript": "m.md", "termbase": "t.csv",
                                       "output_contract": {"polished_text": "text"}},
                               {"m.md": man, "t.csv": "preferred,variants\nhole transport layer,hole transporting layer\n"})
    dump({"chunk": 1, "status": "done", "accept_doc": {"D01": "the author asked to keep the hyphenated form"},
          "edits": [{"sid": "p1.s1", "revised": "We used a hole transporting layer for all the devices.",
                     "changes": [{"from": "for all devices", "to": "for all the devices", "type": "article",
                                  "reason": "definite article before a specific set"}]}]},
         os.path.join(work, "edits", "chunk_01.json"))
    build(work, out, "--reviewed-all")
    rep = load(os.path.join(out, "check_report.json"), {})
    d01 = [f for f in rep.get("document", []) if f["code"] == "D01"]
    res = load(os.path.join(out, "result.json"), {})
    rec("T23 a document-level accept marks D01 accepted and lets the run finish",
        all(f["severity"] == "accepted" for f in d01) and res.get("status") == "success",
        f"d01={[f['severity'] for f in d01]} status={res.get('status')}")
    rec("T23 the accepted flag is visible to the author", any("D01" in (c.get("issue") or "") for c in res.get("needs_confirmation", [])),
        str(res.get("needs_confirmation"))[:120])


# ------------------------------------------------------------------ T24 offsets under CRLF + edits
def t24_crlf_edit():
    text = "The samples was heated.\r\nIts stability were poor.\r\n"
    d, out, work, _ = case_dir("t24", {"case_id": "crlf-edit", "manuscript": "m.txt",
                                       "output_contract": {"polished_text": "text"}}, {"m.txt": text})
    st = load(os.path.join(work, "state.json"), {})
    s = [x for x in st["segments"] if x["kind"] == "sentence"]
    dump({"chunk": 1, "status": "done", "edits": [
        {"sid": s[0]["sid"], "revised": "The samples were heated.",
         "changes": [{"from": "was", "to": "were", "type": "agreement", "reason": "p"}]}]},
        os.path.join(work, "edits", "chunk_01.json"))
    build(work, out, "--reviewed-all")
    got = polished(out)
    norm = got.replace("\r\n", "\n").replace("\r", "\n")
    ok = norm.startswith("The samples were heated.") and "Its stability were poor." in norm and "was were" not in norm
    rec("T24 editing inside a CRLF document keeps the other line intact", ok, repr(got[:120]))


TESTS = {"t15": t15_duplicates, "t16": t16_edits, "t17": t17_encodings, "t18": t18_pathological,
         "t19": t19_contract_shapes, "t20": t20_termbases, "t21": t21_detection, "t22": t22_ledger,
         "t23": t23_accept_doc, "t24": t24_crlf_edit}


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
