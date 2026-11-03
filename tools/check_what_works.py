# -*- coding: utf-8 -*-
"""WHAT_WORKS checks (docs/WHAT_WORKS.md, Nov 2 2026). Exit 1 if any FAIL.

    python tools/check_what_works.py --title "..." [--duration 7:45] [--thumb "TEXT"] [--short]
    python tools/check_what_works.py --selftest
"""
import re, sys

SENTENCE = re.compile(r"\b\d+[- ](years?|yrs?|months?|days?)\b|\bprobation\b|\bdeferred\b", re.I)
VERDICT = re.compile(r"\b(gave|gives|give|sentenc\w*|hands?|handed|got|gets)\b", re.I)
THEN = re.compile(r",\s*then\b", re.I)
LF_CAP = 8 * 60 + 30


def secs(d):
    if d is None or d == "":
        return None
    p = [float(x) for x in str(d).split(":")]
    t = 0
    for x in p:
        t = t * 60 + x
    return t


def title_fails(title):
    out = []
    if SENTENCE.search(title) and VERDICT.search(title):
        out.append("sentence in title (e.g. 'Gave Him 4 Years') - loses (WHAT_WORKS #3)")
    elif re.search(r"\b\d+[- ](years?|months?)\b", title, re.I):
        out.append("sentence number in title - loses (WHAT_WORKS #3)")
    if THEN.search(title):
        out.append("', Then' setup in title - loses (WHAT_WORKS #3)")
    if "boyd" not in title.lower():
        out.append("no 'Judge Boyd' in title (WHAT_WORKS #3)")
    return out


def check(title=None, duration=None, thumb=None, short=False):
    f = []
    if title is not None:
        f += title_fails(title)
    s = secs(duration)
    if s is not None and not short and s > LF_CAP:
        f.append(f"long-form {int(s//60)}:{int(s%60):02d} > 8:30 - needs a written reason (WHAT_WORKS #2)")
    if thumb is not None:
        n = len(thumb.split())
        if n > 4 or n < 2:
            f.append(f"thumbnail text is {n} words, must be 2-4 (WHAT_WORKS #5)")
    return f


def selftest():
    cases = [
        (dict(title="He Threatened to Shoot Up a Store Over $63, Then Said Google My Name. Judge Boyd Gave Him 4 Years"), 2),
        (dict(title="Baby Zipped in a Backpack: Judge Gives Two Years Deferred, $1,500 Fine"), 2),
        (dict(title="Judge Boyd Sentences Him to 6 Years"), 1),
        (dict(title="He Showed Up High to Court and Judge Boyd Noticed"), 0),
        (dict(title="Judge Boyd Can't Believe His Excuse", duration="7:45", thumb="HIGH IN COURT"), 0),
        (dict(title="Judge Boyd Can't Believe His Excuse", duration="15:02"), 1),
        (dict(title="Judge Boyd Can't Believe His Excuse", duration="0:58", short=True), 0),
        (dict(thumb="he showed up to court completely high"), 1),
        (dict(thumb="HIGH"), 1),
    ]
    ok = True
    for kw, want in cases:
        got = len(check(**kw))
        good = got == want
        ok &= good
        print(("ok  " if good else "!!  ") + f"want {want} got {got}  {kw}")
    print("WHAT_WORKS_SELFTEST_OK" if ok else "WHAT_WORKS_SELFTEST_FAIL")
    return 0 if ok else 1


def main(a):
    if "--selftest" in a:
        return selftest()
    def opt(k):
        return a[a.index(k) + 1] if k in a else None
    f = check(opt("--title"), opt("--duration"), opt("--thumb"), "--short" in a)
    for x in f:
        print("FAIL  " + x)
    print("WHAT_WORKS_OK" if not f else "WHAT_WORKS_FAIL")
    return 1 if f else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
