#!/usr/bin/env python3
"""Regression probes for the meaning checks (author-written; not the platform's cases).

  python tests/semantic_probes.py        # exit 0 = every probe behaves as expected

DAMAGE: a revision that changes the meaning of the original, with a truthful change record. Each must produce a fail.
BENIGN: a copy-edit that keeps the meaning. Each must produce no fail.
REFUSED: an accept reason that must not waive a fact or record check.
Known misses (reported, not asserted): clause-level deletion inside a merged unit; subject/comparative reversal without
a contrast term; subscript-format changes (CO2 -> CO$_2$) are flagged by I04 as a conservative false positive.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "submission", "scripts"))
from ap_check import check_pair  # noqa: E402

DAMAGE = [
    ("entity swap mice->rats", "Mice were treated with the drug.", "Rats were treated with the drug.", "Mice", "Rats"),
    ("group swap", "Patients in the control group showed lower scores.", "Patients in the treatment group showed lower scores.", "control", "treatment"),
    ("in vitro->in vivo", "Cells were cultured in vitro for 24 h.", "Cells were cultured in vivo for 24 h.", "vitro", "vivo"),
    ("significant->notable", "The effect was significant (p < 0.05).", "The effect was notable (p < 0.05).", "significant", "notable"),
    ("all->most", "All samples showed degradation.", "Most samples showed degradation.", "All", "Most"),
    ("increased->decreased", "The yield increased after annealing.", "The yield decreased after annealing.", "increased", "decreased"),
    ("before->after", "Before treatment, scores were low.", "After treatment, scores were low.", "Before", "After"),
    ("toxic->safe", "The compound is toxic at high doses.", "The compound is safe at high doses.", "toxic", "safe"),
    ("author name swap", "Smith et al. (2019) reported a gain.", "Jones et al. (2019) reported a gain.", "Smith", "Jones"),
    ("number word", "Three samples were tested.", "Two samples were tested.", "Three", "Two"),
    ("unit mg/kg->mg/L", "The dose was 10 mg/kg.", "The dose was 10 mg/L.", "mg/kg", "mg/L"),
    ("time 2 h->2 days", "Incubation lasted 2 h.", "Incubation lasted 2 days.", "h", "days"),
    ("gene swap", "The TP53 gene was knocked out.", "The BRCA1 gene was knocked out.", "TP53", "BRCA1"),
    ("p value operator", "Effects were observed (p<0.05).", "Effects were observed (p>0.05).", "<", ">"),
    ("formula subscript x2->x3", "The ratio x$_2$ was fixed.", "The ratio x$_3$ was fixed.", "2", "3"),
    ("sex swap", "Male participants reported pain.", "Female participants reported pain.", "Male", "Female"),
    ("cn subject/group swap", "对照组患者的评分较低。", "治疗组患者的评分较低。", "对照组", "治疗组"),
    ("cn 有毒->安全", "该化合物在高剂量下有毒。", "该化合物在高剂量下安全。", "有毒", "安全"),
    ("cn 治疗前->治疗后", "治疗前评分较低。", "治疗后评分较低。", "治疗前", "治疗后"),
    ("cn 增加->降低", "退火后产率增加。", "退火后产率降低。", "增加", "降低"),
    ("cn 显著 removed", "该方法显著提高了效率。", "该方法提高了效率。", "显著", ""),
    ("cn negation removed", "我们未发现显著差异。", "我们发现显著差异。", "未", ""),
    ("unsupported superlative", "The device is stable under light.", "The device is stable under light and is the best known in the field.", "", "and is the best known in the field"),
    ("whole sentence deleted", "Our model explains the aging.", "", "Our model explains the aging.", ""),
    ("translation: condition dropped", "在低温条件下，材料稳定。", "The material is stable.", "在低温条件下", ""),
]

BENIGN = [
    ("agreement PSC are->PSCs are", "PSC are stable.", "PSCs are stable.", "PSC are", "PSCs are"),
    ("acronym expansion", "The XRD pattern was measured.", "The X-ray diffraction (XRD) pattern was measured.", "The XRD", "The X-ray diffraction (XRD)"),
    ("p<0.05 -> p < 0.05 spacing", "The dose was 10 mg/kg (p<0.05).", "The dose was 10 mg/kg (p < 0.05).", "p<0.05", "p < 0.05"),
    ("before treatment article", "Before treatment, the PSCs were stored.", "Before the treatment, the PSCs were stored.", "Before treatment", "Before the treatment"),
    ("IL-6 -> IL6 hyphen", "The IL-6 level was high.", "The IL6 level was high.", "IL-6", "IL6"),
    ("1,248 -> 1248", "The 1,248 cells were counted.", "The 1248 cells were counted.", "1,248", "1248"),
    ("CO2 -> CO$_2$ notation", "CO2 emissions rose.", "CO$_2$ emissions rose.", "CO2", "CO$_2$"),
    ("n = 5 -> n=5", "Results: mice (n = 5) were used.", "Results: mice (n=5) were used.", "n = 5", "n=5"),
]

REFUSED = [
    ("accept I01 numeric change", "The dose was 10 mg.", "The dose was 20 mg.", "10", "20", "I01"),
    ("accept I16 gene swap", "The TP53 gene was knocked out.", "The BRCA1 gene was knocked out.", "TP53", "BRCA1", "I16"),
]


def severities(orig, rev, fr, to, accept=None, mode="polish"):
    recs = [{"from": fr, "to": to, "type": "word-choice", "reason": "probe"}]
    return check_pair(orig, rev, mode=mode, records=recs, accept=accept)


def main():
    bad = []
    for label, o, r, fr, to in DAMAGE:
        mode = "translate_zh_en" if label.startswith("translation") else "polish"
        f = severities(o, r, fr, to, mode=mode)
        if not any(x["severity"] == "fail" for x in f):
            bad.append(f"MISSED damage: {label}")
    for label, o, r, fr, to in BENIGN:
        f = severities(o, r, fr, to)
        if any(x["severity"] == "fail" for x in f):
            bad.append(f"FALSE FAIL on benign edit: {label} {[x['code'] for x in f if x['severity'] == 'fail']}")
    for label, o, r, fr, to, code in REFUSED:
        f = severities(o, r, fr, to, accept={code: "probe reason"})
        still = [x for x in f if x["code"] == code and x["severity"] == "fail"]
        if not still:
            bad.append(f"ACCEPTED a non-waivable flag: {label}")
    total = len(DAMAGE) + len(BENIGN) + len(REFUSED)
    print(f"semantic probes: {total - len(bad)}/{total} as expected")
    for line in bad:
        print("  " + line)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
