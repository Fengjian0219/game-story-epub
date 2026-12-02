# -*- coding: utf-8 -*-
"""GBK / NScripter display-text safety helpers (shared)."""
import re

JP = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff\u3400-\u4dbf]")
KANA = re.compile(r"[\u3041-\u309f\u30a1-\u30fa\u30fd-\u30ff]")

# Characters NOT representable in GBK, with safe replacements.
# Never map ／ to / : a halfwidth '/' in display text is a forced line-break
# token and the engine aborts with "表示文中の / の後に改行がありません".
BADMAP = {
    "\u301C": "～", "\u30FB": "·", "\uFF65": "·", "\uFF70": "－",
    "\u2212": "－", "\u266A": "～", "\u00AB": "《", "\u00BB": "》",
    "\uFEFF": "", "\u39DF": "舀", "\u4837": "挑",
}

# Display-text halfwidth punctuation -> fullwidth. Halfwidth ASCII space is
# NOT rendered by NS 296 1.04.GBK.exe; U+3000 is required as separator.
HALF2FULL = str.maketrans({
    " ": "\u3000", ":": "：", ",": "，", ".": "．", ";": "；",
    "!": "！", "?": "？", "(": "（", ")": "）", "-": "－", "~": "～",
    "/": "／", "%": "％", "#": "＃",
})
ALNUM2FULL = str.maketrans({
    **{chr(i): chr(i + 0xFEE0) for i in range(0x30, 0x3A)},
    **{chr(i): chr(i + 0xFEE0) for i in range(0x41, 0x5B)},
    **{chr(i): chr(i + 0xFEE0) for i in range(0x61, 0x7B)},
})
DISPLAY_SAFE = {"/": "／", "%": "％", "#": "＃"}
# @ (click wait) and a trailing \ (continuation) are genuine engine tokens;
# they MUST stay halfwidth. Everything else in a display line is fullwidth.
CODELINE = re.compile(r'^[a-zA-Z_!$\-<>";*#%]')
SENTP = set("。！？…、，．：；")


def has_jp(s):
    return bool(JP.search(s))


def clean_chars(s):
    return "".join(BADMAP.get(ch, ch) for ch in s)


def sanitize_display(t):
    """Only apply to a translated display unit, never to a whole code line."""
    for a, b in DISPLAY_SAFE.items():
        t = t.replace(a, b)
    return t


def fullwidth_display(v):
    """Convert halfwidth punctuation + alnum to fullwidth in DISPLAY text."""
    if "*label" in v or v.lstrip().startswith('"'):
        return v  # select-menu argument line: real code
    return v.translate(HALF2FULL).translate(ALNUM2FULL)


def to_gbk(s):
    s = clean_chars(s)
    try:
        s.encode("gbk")
        return s, []
    except UnicodeEncodeError:
        out, bad = [], []
        for ch in s:
            try:
                ch.encode("gbk")
                out.append(ch)
            except Exception:
                bad.append(ch)
                out.append("?")
        return "".join(out), bad


def strip_tail(s):
    s = s.rstrip()
    while s.endswith("\\"):
        s = s[:-1].rstrip()
    return s


def trailing_sig(s):
    s2 = strip_tail(s)
    i = len(s2)
    while i > 0 and s2[i - 1] in SENTP:
        i -= 1
    return s2[i:]


def fix_punct(orig, trans):
    """Keep the source's exact sentence-final punctuation (hard-wrap aware)."""
    osig = trailing_sig(orig)
    if not osig:
        t = trans.rstrip()
        sig = trailing_sig(t)
        return t[:-len(sig)] if sig else trans
    t = strip_tail(trans)
    tsig = trailing_sig(t)
    if osig == tsig:
        return trans
    if tsig:
        t = t[:len(t) - len(tsig)]
    while osig and t and t[-1] == osig[0]:
        t = t[:-1]
        osig = osig[1:]
    return t + osig


def read_text(path, encodings=("shift_jis", "cp932", "gbk")):
    raw = open(path, "rb").read()
    for e in encodings:
        try:
            return raw.decode(e), raw, e
        except UnicodeDecodeError:
            continue
    return raw.decode(encodings[0], errors="replace"), raw, encodings[0]
