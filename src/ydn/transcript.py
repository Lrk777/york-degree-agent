"""Read a student's course history from whatever they upload: York's grade report copied
or printed to PDF, a screenshot read by OCR, a CSV, or lines typed by hand.

The reader doesn't assume a layout. It finds every course code, then reads the credits,
grade and term around it:

  - columns can be in any order; titles can wrap onto the next line
  - session headings ("FALL/WINTER 2023-2024", "Summer 2024", "2023 FW") apply to the rows under them
  - OCR slips in codes and grades are repaired ("MATH 1O13" -> 1013, "At" -> A+, "3,0" -> 3.00)
  - grades: A+ ... F, P/pass, IP / in progress / blank, W, NCR, NGR, transfer credit (TR, TRF, CR)
    and percentages (85% -> A)
  - generic transfer credit such as "MATH 1XXX" is kept as 1000-level MATH credit
  - repeated courses: the latest attempt counts (York's rule); withdrawn and NCR attempts never
    replace a real one

Privacy: names, student numbers, emails, addresses and dates of birth are removed first,
and only course rows are returned. Nothing is written anywhere.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass
from typing import Callable, Iterable, Optional

from . import reference as _ref
from .codes import CourseCode

PASS_GRADES = {"A+", "A", "B+", "B", "C+", "C", "D+", "D", "P", "TR", "CR"}
FAIL_GRADES = {"E", "F"}
YORK_FACULTIES = {"AP", "SC", "LE", "HH", "GL", "FA", "ED", "EU", "SB", "ES", "AS", "AK", "GS", "LW", "BU", "EN"}

# token (already upper-cased) -> normalised grade
_GRADE_TOKENS = {g: g for g in ["A+", "A", "B+", "B", "C+", "C", "D+", "D", "E", "F", "P"]}
_GRADE_TOKENS.update({
    "PASS": "P", "PASSED": "P", "CR": "CR", "FAIL": "F", "FAILED": "F",
    "IP": "IP", "INP": "IP", "INPROGRESS": "IP", "ENROLLED": "IP", "REGISTERED": "IP",
    "W": "W", "WD": "W", "WDR": "W", "WITHDRAWN": "W", "DROPPED": "W", "DRP": "W", "DNW": "W",
    "NCR": "NCR", "NGR": "NGR", "INC": "NGR", "DEF": "NGR", "DEFERRED": "NGR", "AUD": "AUD", "AUDIT": "AUD",
    "TR": "TR", "TRF": "TR", "TRN": "TR", "TC": "TR", "XC": "TR", "TCR": "TR",
    # OCR slips of a plus sign
    "AT": "A+", "A4": "A+", "A*": "A+", "A++": "A+", "BT": "B+", "B4": "B+", "B*": "B+", "CT": "C+", "C4": "C+",
    "C*": "C+", "DT": "D+", "D4": "D+", "D*": "D+",
})
# letters OCR commonly makes of a grade cell
_OCR_GRADE = {"BR": "B+", "CG": "C+", "€": "C", "G": "C", "(": "C", "©": "C", "€+": "C+", "8+": "B+", "8": "B",
              "AH": "A+", "BH": "B+", "CH": "C+", "DH": "D+"}
# OCR slips that are also ordinary words: accepted only where a grade column is expected
_RISKY = {"AT", "PASS", "W", "E", "P", "C", "A", "D", "F", "CR", "TC"}
_IP_WORDS = re.compile(r"\bIN[\s-]*PROGRESS\b|\bNOT\s+(?:YET\s+)?GRADED\b|\bNO\s+GRADE(?:\s+YET)?\b|\bGRADE\s+PENDING\b")

def _status_of(grade: str) -> str:
    """What a grade means for the degree check: passed / failed / in_progress / withdrawn / no_credit / ...
    The mapping is York's grading scheme, kept as data in rules/lists.yaml (grade_status)."""
    if not grade or grade == "IP":
        return "in_progress"
    return _ref.as_map("grade_status").get(grade, "in_progress")

_STOP = {"FALL", "FW", "SU", "WI", "WIN", "SUM", "YEAR", "TERM", "PRIOR", "NOTE", "AND", "OR", "THE", "OF", "TO",
         "IN", "AT", "ON", "BY", "FOR", "CR", "NCR", "GPA", "LEVEL", "PAGE", "DATE", "YORK", "FROM", "SINCE", "UNTIL",
         "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "SEPT", "OCT", "NOV", "DEC", "JUNE", "JULY",
         "ID", "NO", "TEL", "FAX", "BOX", "ROOM", "APT", "UNIT", "RM", "AY", "SESS", "SES", "CLASS", "WK",
         "TOTAL", "SUMM", "AVG", "MAX", "MIN", "PTS", "CRED", "GRADE", "MARK", "FWS", "IP", "W", "TR"}

_PII = [
    (re.compile(r"\b\d{9}\b"), "[STUDENT#]"),                         # York student numbers
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[EMAIL]"),
    (re.compile(r"(?im)^\s*(name|student name|student|full name|legal name)\s*[:\-].*$"), "[NAME LINE]"),
    (re.compile(r"(?im)^\s*(address|date of birth|dob|birth date|birthdate|sin|phone)\s*[:\-].*$"), "[PII LINE]"),
]


@dataclass
class Attempt:
    code: CourseCode
    credits: float
    grade: str
    status: str            # passed | failed | in_progress | withdrawn | no_credit | no_grade | audit
    term: str = ""
    pass_fail: bool = False
    grade_missing: bool = False        # no grade found: treated as in progress, shown with a "?"
    credits_guessed: bool = False      # credits not on the line: taken from the calendar (or 3.00)
    line: str = ""                     # the text the row was read from (redacted), for "check what we read"
    order: float = 0.0                 # term order (year + fraction), for repeats

    @property
    def counts(self) -> bool:
        return self.status in ("passed", "in_progress")

    @property
    def source(self) -> str:
        """'transfer' for transfer credit / advanced standing, else 'york'."""
        return "transfer" if self.grade == "TR" or self.term == "Transfer credit" else "york"


def redact(text: str) -> str:
    for pat, rep in _PII:
        text = pat.sub(rep, text)
    return text


# ---------------------------------------------------------------- clean-up
_DIGIT_FIX = str.maketrans({"O": "0", "Q": "0", "D": "0", "U": "0", "I": "1", "L": "1", "|": "1", "!": "1",
                            "J": "1", "S": "5", "Z": "2", "B": "8", "G": "6", "T": "7"})


def _clean(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace(" ", " ").replace("​", "").replace("\t", "   ").replace("\r", "")
    text = re.sub("[‐-―−]", "-", text)        # dashes
    text = re.sub("[‘’“”`]", "'", text)
    return text


def _fix_codes(line: str, known: Optional[set] = None) -> str:
    """Repair OCR slips inside things that look like course codes, credits and grades (line is upper-case)."""
    line = re.sub(r"(?:^|(?<=\s))[|¦](?=\s|$)", "   ", line)       # table borders
    line = re.sub(r"\b([A-Z]{2,4})[.,:;](?=\s?[0-9OIL]{4}\b)", r"\1", line)            # 'PHYS. 1010'
    # the faculty slash read as a letter: 'APIHIST 3500', 'API/ITEC', 'GL/IPSYC', 'GUMATH 1670', 'APFR1081'
    line = re.sub(r"\b([A-Z]{2})[I1L|]/(?=[A-Z]{2,4}\s?\d{4})", r"\1/", line)
    line = re.sub(r"\b([A-Z]{2})/[I1L|]([A-Z]{4})(?=\s?\d{4})", r"\1/\2", line)

    def glued(m):
        fac, sep, subj = m.group(1), m.group(2), m.group(3)
        if known is not None and subj not in known:
            return m.group(0)
        if known is not None and (fac + sep + subj) in known:
            return m.group(0)
        if known is None and fac not in YORK_FACULTIES:
            return m.group(0)
        return (fac if fac in YORK_FACULTIES else "") + "/" + subj if fac in YORK_FACULTIES else " " + subj
    line = re.sub(r"\b([A-Z]{2})([I1L|UJ]?)([A-Z]{2,4})(?=\s?\d{4}(?!\d))", glued, line)
    line = re.sub(r"\b([A-Z]{2,3})[!|1](?=\s?\d{4}\b)", r"\1I", line)                    # 'SOC! 1010'
    line = re.sub(r"\b([A-Z]{2,4}\s{0,3}[1-6]\d{3})(\d{1,2}\.\d{2})\b", r"\1 \2", line)  # '10816.00'
    line = re.sub(r"\b([A-Z]{2,4}\s{0,3}[1-6]\d{3})(\d)\b", r"\1 \2", line)            # '10814' (stray digit)
    line = re.sub(r"(\d\.\d{2})(A\+|B\+|C\+|D\+|[A-Z]|IP)(?![A-Z0-9+])", r"\1 \2", line)  # '3.00D', '3.00A' (section)
    line = re.sub(r"(?<![\d.])(\d{1,2}\.\d{2})\d(?=\s)", r"\1", line)        # '3.008': a section letter read as a digit
    line = re.sub(r"[$5§]U\s?(\d{2})\b", r"SU\1", line)                          # '$U24'
    line = re.sub(r"\bF[VW]{2,3}\s?(\d{2})\b", r"FW\1", line)                   # 'FWW26'
    line = re.sub(r"\b([A-Z]{2})\s*[|\\/]\s*(?=[A-Z]{2,4}\s?-?\s?[0-9OQDUILJ|!SZBGT]{4})", r"\1/", line)

    def num(m):
        raw = m.group(3)
        fixed = raw.translate(_DIGIT_FIX)
        if not re.fullmatch(r"[1-6]\d{3}", fixed) or sum(ch.isdigit() for ch in raw) < 2:
            return m.group(0)
        return f"{m.group(1)}{m.group(2)}{fixed}"
    line = re.sub(r"\b([A-Z]{2,4})(\s{0,10}-?\s?)(?=[0-9OQDUILJ|!SZBGT]{0,3}\d)([0-9OQDUILJ|!SZBGT]{4})(?![0-9A-Z])", num, line)
    line = re.sub(r"\b([A-Z]{2,4}\s{0,10})[L1I|!J]XXX\b", r"\g<1>1XXX", line)
    # years: '2O23' -> '2023'
    line = re.sub(r"\b2[0O][0-9OIL]{2}\b", lambda m: m.group(0).translate(_DIGIT_FIX), line)
    line = line.replace("|", "   ").replace("¦", "   ")
    # credits: '3,00' '3.0' '3.O0' '3 .00' '3.00.' -> '3.00'
    line = re.sub(r"(?<![\d.])(\d{1,2})\s?[.,]\s?([0O]{1,2})(?![\d])", lambda m: f"{m.group(1)}.00", line)
    line = re.sub(r"(?<![\d.])(\d)\s?[.,]\s?(5|50)(?![\d])", lambda m: f"{m.group(1)}.50", line)
    # grades: 'A +' -> 'A+'
    line = re.sub(r"(?<![A-Z])([ABCD])\s\+(?![A-Z0-9])", r"\1+", line)
    return line


# ---------------------------------------------------------------- terms
_SESS = r"(FALL\s*/\s*WINTER|FALL\s*-\s*WINTER|FALL\s*&\s*WINTER|FALL|WINTER|SUMMER|FW|SU|SUM)"
_YEAR = r"((?:19|20)\d{2})(?:\s*[-/]\s*(?:(?:19|20)?\d{2}))?"
_TERM_RES = [re.compile(rf"(?<![A-Z]){_SESS}\s*(?:TERM|SESSION)?\s*[,:]?\s*{_YEAR}(?!\d)"),
             re.compile(rf"(?<![\d.]){_YEAR}\s*[,:]?\s*{_SESS}(?![A-Z])"),
             re.compile(r"(?<![A-Z])(FW|SU)\s?(\d{2})(?:\s*/\s*\d{2})?(?![\d.])")]


def _norm_term(sess: str, year: int) -> tuple[str, float]:
    s = re.sub(r"\s+", "", sess.upper())
    if s.startswith(("FALL/WINTER", "FALL-WINTER", "FALL&WINTER")) or s == "FW":
        return f"FW {year}", year + 0.70
    if s == "FALL":
        return f"FW {year}", year + 0.70
    if s == "WINTER":
        return f"FW {year - 1}", year + 0.05
    if s in ("SUMMER", "SU", "SUM"):
        return f"SU {year}", year + 0.40
    return "", 0.0


def find_term(line: str) -> tuple[str, float, tuple[int, int]]:
    """('FW 2023', 2023.7, (start, end)) for the first session in a line, or ('', 0, (-1, -1))."""
    best = None
    for i, rx in enumerate(_TERM_RES):
        m = rx.search(line.upper())
        if not m:
            continue
        if i == 0:
            sess, year = m.group(1), int(m.group(2))
        elif i == 1:
            sess, year = m.group(2), int(m.group(1))
        else:
            sess, year = m.group(1), 2000 + int(m.group(2))
        t, order = _norm_term(sess, year)
        if t and (best is None or m.start() < best[2][0]):
            best = (t, order, (m.start(), m.end()))
    return best or ("", 0.0, (-1, -1))


# ---------------------------------------------------------------- course codes
_CODE = re.compile(
    r"(?<![A-Z0-9/])"
    r"(?:(?P<pre>[A-Z]{2})\s*/\s*(?=[A-Z]{2}\s*/))?"   # an older second prefix: 'AS/SC/MATH'
    r"(?:(?P<fac>[A-Z]{2})(?:\s*/\s*|\s+))?"           # faculty 'SC/', 'SC ', 'LE/'
    r"(?P<subj>[A-Z]{2,4})\s{0,10}-?\s?"               # subject
    r"(?P<num>[1-6]\d{3}|[1-4]XXX)(?P<suf>[A-Z]?)"     # number (or generic transfer credit '1XXX')
    r"(?![0-9])"
    r"(?:\s*(?:CR\s*=\s*)?\(?(?P<cr>\d{1,2}\.\d{2})\)?)?")
_HEADER_WORDS = re.compile(r"\b(GPA|GRADE POINT AVERAGE|ACADEMIC DECISION|DECISION|CUMULATIVE|SESSIONAL|TOTAL CREDITS|"
                           r"CREDITS EARNED|PAGE \d|ELIGIBLE TO PROCEED|DEAN'?S HONOUR|STANDING|TRANSCRIPT|"
                           r"STUDENT NUMBER|DEGREE PROGRESS|SESSION:)\b")


def _valid(subj: str, fac: Optional[str], known: Optional[set]) -> bool:
    if subj in _STOP:
        return False
    if known is None:
        return True
    return subj in known or (fac in YORK_FACULTIES and len(subj) >= 3)


def _codes_in(line: str, known: Optional[set]) -> list[tuple[CourseCode, int, int, Optional[float]]]:
    out = []
    for m in _CODE.finditer(line):
        fac, subj = m.group("fac"), m.group("subj")
        if fac and (fac in _STOP or fac not in YORK_FACULTIES):
            if fac in _STOP or (known is not None and fac not in YORK_FACULTIES):
                fac = None
        if not _valid(subj, fac, known):
            continue
        cr = float(m.group("cr")) if m.group("cr") else None
        if cr is not None and not (0 < cr <= 12):
            cr = None
        num = m.group("num") + (m.group("suf") or "")
        out.append((CourseCode(subj=subj, num=num, fac=fac, credits=cr), m.start(), m.end(), cr))
    return out


# ---------------------------------------------------------------- one row
def _tokens(s: str) -> list[str]:
    return [t for t in re.split(r"[\s,;:()\[\]{}]+", s) if t]


def _pct_grade(p: float) -> str:
    for cut, g in ((90, "A+"), (80, "A"), (75, "B+"), (70, "B"), (65, "C+"), (60, "C"), (55, "D+"), (50, "D"), (40, "E")):
        if p >= cut:
            return g
    return "F"


def _grade_of(tok: str, strict: bool) -> Optional[str]:
    raw = tok.upper().strip(".'\"_,")
    m = re.fullmatch(r"([ABCD])(?:T\+|\+T|\+\+|\+4|4\+|T4|\+\*)", raw)        # 'At+', 'B+t', 'C++' -> plus
    if m:
        return m.group(1) + "+"
    m = re.fullmatch(r"([ABCDEFWP])\1{1,2}", raw)                            # 'Cc', 'WwW', 'Pp' -> C, W, P
    if m:
        return _GRADE_TOKENS.get(m.group(1))
    if raw in _OCR_GRADE:
        return _OCR_GRADE[raw]
    if 2 <= len(raw) <= 3 and raw[0] in "I|L!([{\\J" and raw != "IP" and raw[1:] in _GRADE_TOKENS \
            and raw[1:] in ("A+", "B+", "C+", "D+", "A", "B", "C", "D", "E", "F", "P", "W"):
        return raw[1:]           # a cell border left in front of the grade: 'Ic', '|B+'
    if raw in ("A+", "B+", "C+", "D+"):
        return raw
    if raw in ("--", "-", "---", "N/A", "TBA", "TBD") and strict:
        return "IP"
    m = re.fullmatch(r"(\d{2,3})(?:\.\d)?%", raw)
    if m:
        return _pct_grade(float(m.group(1)))
    g = _GRADE_TOKENS.get(raw) or _GRADE_TOKENS.get(raw.strip("*-"))
    if g is None:
        return None
    if not strict and raw in _RISKY:
        return None
    return g


_NOISE_TAIL = re.compile(r"^(\d{1,3}(\.\d+)?|Y|N|YES|NO|[*#†‡✓✔]+|EN|FR|ENG|FRE|-{4,}|COMPLETED?|COMPLETE|"
                         r"GRADED|FINAL|OFFICIAL|ATTEMPTED|EARNED|ON|LINE|ONLINE|BLENDED|LECT|LEC|SEM|TUTR|TUT|LAB|TRANSFER|TRANSFERRED|"
                         r"AWARDED|CREDIT|CREDITS)$")


def _norm_words(s: str) -> str:
    return " ".join(re.sub(r"[^A-Z0-9 ]", " ", s.upper()).split())


def _strip_tail(U: str) -> str:
    """Drop trailing numbers / flags so the text ends at the last word."""
    toks = U.rstrip().split(" ")
    while toks and (not toks[-1] or _NOISE_TAIL.match(toks[-1])):
        toks.pop()
    return " ".join(toks)


def _ends_inside_title(rest: str, title: str) -> bool:
    """True when the text ends exactly where the course title (or a wrapped piece of it) ends with a lone letter."""
    r, t = _norm_words(rest), _norm_words(title)
    if not r or not t:
        return False
    words = t.split(" ")
    for k in range(2, len(words) + 1):
        if len(words[k - 1]) == 1:
            piece = " ".join(words[:k])
            if r.endswith(piece) and (len(r) == len(piece) or r[-len(piece) - 1] == " "):
                return True
    return False


def _strip_terms(s: str) -> str:
    for _ in range(3):
        t, _, (a, b) = find_term(s)
        if not t:
            break
        s = s[:a] + " " * (b - a) + s[b:]
    return s


def _read_fields(after: str, before: str, full: str = "", title: str = "") -> tuple[Optional[float], str, bool, bool]:
    """(credits, grade, grade_found, pass_fail) from the text after (and before) a course code."""
    U = _strip_terms(after.upper())
    B = _strip_terms(before.upper())
    pf = bool(re.search(r"\bP\s*/\s*F\b|PASS\s*/\s*FAIL", U + " " + B))
    U = re.sub(r"\bP\s*/\s*F\b|PASS\s*/\s*FAIL", " ", U)
    U = _IP_WORDS.sub(" IP ", U)
    toks = _tokens(U)
    cr, cr_idx = None, None
    for i, t in enumerate(toks):
        m = re.fullmatch(r"(\d{1,2}\.\d{2})", t)
        if m:
            v = float(m.group(1))
            if 0 < v <= 12 and (v * 2).is_integer():
                cr, cr_idx = v, i
                break
    if cr is None:
        m = re.search(r"(?<![\d.])(\d{1,2})\s*(?:CR|CREDITS?|CRS)\b", U)
        if m and 0 < int(m.group(1)) <= 12:
            cr = float(m.group(1))
    grade, found = "", False
    # (a) a labelled grade: 'Grade: A+'
    m = re.search(r"\bGRADE\s*[:=]?\s*([A-F][+]?|IP|W|NCR|P|TR)(?![A-Z+])", U)
    if m:
        return cr, _GRADE_TOKENS.get(m.group(1), m.group(1)), True, pf
    # (b) the trailing grade column: scan from the end past numbers / flags
    columns = bool(re.search(r"\S {2,}\S", (full or U).strip()))
    for t in reversed(toks):
        if _NOISE_TAIL.match(t):
            continue
        g = _grade_of(t, strict=True)
        if g is None and title and len(t) > 2:
            for gs in ("A+", "B+", "C+", "D+", "A", "B", "C", "D", "E", "F", "P", "W"):
                if t.endswith(gs) and _norm_words(title).endswith(_norm_words(t[:-len(gs)])):
                    g = gs       # 'SCIENCEB': the title and the grade ran together
                    break
        if g and len(t) == 1:
            m = re.search(rf"([A-Z]{{2,}}[:,.]?) {re.escape(t)}(?=[^A-Z0-9]*$)", _strip_tail(U))
            if m and title:
                if _ends_inside_title(_strip_tail(U), title):
                    g = None   # 'LITERATURE AND CULTURE A' with a blank grade: the calendar title ends in 'A'
            elif m and columns and not re.search(rf" {{2,}}{re.escape(t)}(?=\s|$)", U):
                g = None       # no calendar title to check: a single-spaced letter in a column layout is the title
        if g:
            grade, found = g, True
        break
    # (c) right after the credits column ('3.00 A  Applied Calculus I')
    # (York's grade report puts the SECTION letter right after the credits: 'SC MATH 1013 3.00 A Applied
    #  Calculus I', so a lone letter there is a section, not a grade; only multi-character grades count)
    if not found and cr_idx is not None and cr_idx + 1 < len(toks):
        nxt = toks[cr_idx + 1]
        g = _grade_of(nxt, strict=True)
        if g and len(nxt) > 1 and nxt not in ("AT", "CR", "TC"):
            grade, found = g, True
    # (d) right before the credits column ('A 3.00')
    if not found and cr_idx is not None and cr_idx > 0:
        g = _grade_of(toks[cr_idx - 1], strict=False)
        if g:
            grade, found = g, True
    # (e) grade written before the code ('A+  SC/MATH 1013'): only an unambiguous grade token
    if not found:
        bt = _tokens(B)
        if bt:
            g = _grade_of(bt[-1], strict=True)
            if g and bt[-1] not in ("A", "I", "W", "F", "S", "Y", "P", "E", "C", "D", "AT", "TR", "CR"):
                grade, found = g, True
    return cr, grade, found, pf


# ---------------------------------------------------------------- whole document
def parse_transcript_text(text: str, known_subjects: Optional[Iterable[str]] = None,
                          credit_lookup: Optional[Callable[[CourseCode], Optional[float]]] = None,
                          title_lookup: Optional[Callable[[CourseCode], Optional[str]]] = None) -> list[Attempt]:
    """Every course attempt in a transcript, in any layout; then York's repeat rule."""
    raw = redact(_clean(text))
    if _looks_like_csv(raw):
        rows = _csv_rows(raw)
        if rows:
            raw = "\n".join(rows)
    known = {s.strip().upper() for s in known_subjects} if known_subjects else None
    lines = [_fix_codes(l.upper(), known) for l in raw.splitlines()]
    codes_by_line = [_codes_in(l, known) for l in lines]
    found: list[Attempt] = []
    term, order, seq = "", 0.0, 0
    withdrawn_section = False
    for i, line in enumerate(lines):
        codes = codes_by_line[i]
        if not codes:
            if re.search(r"\bWITHDRAWN\b|\bDROPPED COURSES\b", line) and len(_tokens(line)) <= 5:
                withdrawn_section = True
                continue
            if re.search(r"\bTRANSFER\b|\bIN PROGRESS\b|\bCURRENT\b|\bCOMPLETED COURSES\b", line) and len(_tokens(line)) <= 5:
                withdrawn_section = False
            t, o, _ = find_term(line)
            if t and len(_tokens(line)) <= 9:
                term, order = t, o
            elif re.search(r"\bTRANSFER\b|\bADVANCED STANDING\b", line) and len(_tokens(line)) <= 7:
                term, order = "Transfer credit", 1000.0
            continue
        line_term = find_term(line)
        for k, (code, s, e, cr_attached) in enumerate(codes):
            end = codes[k + 1][1] if k + 1 < len(codes) else len(line)
            after = line[e:end]
            before = line[(codes[k - 1][2] if k else 0):s]
            title = re.sub(r"\s+", " ", ((title_lookup(code) if title_lookup else None) or "").upper())
            cr, grade, gfound, pf = _read_fields(after, before, line, title)
            # a wrapped row: borrow following lines that hold no code, session heading or summary line
            j, used = i + 1, 0
            while (not gfound or (cr is None and cr_attached is None)) and k == len(codes) - 1 \
                    and j < len(lines) and used < 2:
                nxt = lines[j]
                j += 1
                if not nxt.strip():
                    continue
                if codes_by_line[j - 1] or find_term(nxt)[0] or _HEADER_WORDS.search(nxt):
                    break
                after = after + "   " + nxt
                used += 1
                cr2, g2, f2, pf2 = _read_fields(after, before, line, title)
                cr, pf = (cr if cr is not None else cr2), (pf or pf2)
                if f2:
                    grade, gfound = g2, True
            # 'SELF AND SOCIETY: A' + next line 'CRITICAL INTRODUCTION   D+': the 'A' was the title
            mt = re.search(rf"([A-Z]{{2,}}[:,]?) {grade}\s*$", after) if gfound and len(grade) == 1 else None
            if mt and title and not _ends_inside_title(after, title):
                mt = None      # the calendar title doesn't end '... WORD A' here, so the letter is a grade
            if mt and grade in ("A", "C", "D", "E", "P", "W") and k == len(codes) - 1 and j == i + 1 and i + 1 < len(lines):
                nxt = lines[i + 1]
                if nxt.strip() and not codes_by_line[i + 1] and not find_term(nxt)[0] and not _HEADER_WORDS.search(nxt):
                    cr2, g2, f2, _ = _read_fields(nxt, "", nxt)
                    grade, gfound = (g2, True) if f2 else ("", False)     # the title wrapped; its row has no grade
                    cr = cr if cr is not None else cr2
            if line_term[0] and len(codes) == 1:
                row_term, row_order = line_term[0], line_term[1]
            else:
                rt, ro, _ = find_term(before + " " + after)
                row_term, row_order = (rt, ro) if rt else (term, order)
            if withdrawn_section and grade in ("", "IP"):
                grade, gfound = "W", True
            if not gfound and re.search(r"\bTRANSFER", after + before):
                grade, gfound = "TR", True
            if term == "Transfer credit" and not gfound and not line_term[0]:
                grade, gfound = "TR", True
            credits = cr_attached if cr_attached is not None else cr
            guessed = credits is None
            if guessed:
                credits = (credit_lookup(code) if credit_lookup else None) or 3.0
            code = CourseCode(code.subj, code.num, code.fac, credits)
            seq += 1
            found.append(Attempt(code, float(credits), grade, _status_of(grade), row_term, pf,
                                 grade_missing=not gfound, credits_guessed=guessed,
                                 line=re.sub(r"\s+", " ", lines[i]).strip()[:180], order=row_order + seq * 1e-6))
    return _dedupe(found)


def parse_transcript_csv(text: str) -> list[Attempt]:
    return parse_transcript_text(text)


# ---------------------------------------------------------------- CSV
_HEAD = {
    "course": re.compile(r"^(course|course code|code|course id|class|catalog|course #|course no\.?)$", re.I),
    "faculty": re.compile(r"^(faculty|fac|prefix)$", re.I),
    "subject": re.compile(r"^(subject|subj|rubric|dept|department)$", re.I),
    "number": re.compile(r"^(number|no\.?|num|catalog (number|nbr)|course number|catalog nbr|#)$", re.I),
    "credits": re.compile(r"^(credits?|credit value|cr|units?|weight|credit hours|cr\.)$", re.I),
    "grade": re.compile(r"^(grade|final grade|letter grade|mark|result|letter)$", re.I),
    "term": re.compile(r"^(term|session|semester|period|academic session)$", re.I),
    "year": re.compile(r"^(year|academic year|session year)$", re.I),
    "title": re.compile(r"^(title|course title|name|course name|description)$", re.I),
    "status": re.compile(r"^(status|enrolment status|enrollment status)$", re.I),
}


def _looks_like_csv(text: str) -> bool:
    first = next((l for l in text.splitlines() if l.strip()), "")
    for d in (",", ";", "\t"):
        cells = [c.strip().strip('"') for c in first.split(d)]
        if len(cells) >= 2 and sum(any(rx.match(c) for rx in _HEAD.values()) for c in cells) >= 2:
            return True
    return False


def _csv_rows(text: str) -> list[str]:
    first = next(l for l in text.splitlines() if l.strip())
    delim = max((",", ";", "\t"), key=first.count)
    rows = list(csv.reader(io.StringIO(text.strip()), delimiter=delim))
    head = [h.strip().strip('"') for h in rows[0]]
    col: dict[str, int] = {}
    for i, h in enumerate(head):
        for k, rx in _HEAD.items():
            if k not in col and rx.match(h):
                col[k] = i
                break
    out = []
    for r in rows[1:]:
        def get(k):
            return r[col[k]].strip() if k in col and col[k] < len(r) else ""
        course = get("course")
        if not course:
            fac, subj, num = get("faculty"), get("subject"), get("number")
            course = (f"{fac}/{subj} {num}" if fac else f"{subj} {num}").strip()
        grade = get("grade")
        st = get("status").upper()
        if not grade and st:
            grade = {"ENROLLED": "IP", "IN PROGRESS": "IP", "REGISTERED": "IP", "DROPPED": "W",
                     "WITHDRAWN": "W"}.get(st, "")
        term = " ".join(x for x in (get("term"), get("year")) if x)
        cr = get("credits")
        if re.fullmatch(r"\d{1,2}(\.\d+)?", cr):
            cr = f"{float(cr):.2f}"
        title = re.sub(r"[,;]", " ", get("title"))
        out.append(f"{term}   {course}   {cr}   {title}   {grade or '--'}")
    return out


# ---------------------------------------------------------------- repeats
_KEEP_RANK = {"passed": 5, "in_progress": 4, "failed": 3, "no_grade": 2, "audit": 1, "no_credit": 0, "withdrawn": 0}


def _dedupe(attempts: list[Attempt]) -> list[Attempt]:
    """York rule: for a repeated course only the latest attempt counts. Withdrawn, audit and NCR attempts
    never replace a real one. Without terms on every attempt, the best attempt is kept."""
    groups: dict[str, list[Attempt]] = {}
    for a in attempts:
        groups.setdefault(a.code.key, []).append(a)
    out = []
    for items in groups.values():
        real = [a for a in items if a.status not in ("withdrawn", "no_credit", "audit")] or items
        if len(real) > 1 and all(1900 < a.order < 2100 for a in real):
            pick = max(real, key=lambda a: a.order)
        else:
            pick = max(real, key=lambda a: (_KEEP_RANK.get(a.status, 0), a.order))
        out.append(pick)
    out.sort(key=lambda a: a.order)
    return out
