"""Numbers, compass directions and names in Hebrew and English. Only facts that stand in the data; nothing here praises."""
import re

HE_M = ("", "אחד", "שני", "שלושה", "ארבעה", "חמישה", "שישה", "שבעה", "שמונה", "תשעה", "עשרה"); HE_F = ("", "אחת", "שתי", "שלוש", "ארבע", "חמש", "שש", "שבע", "שמונה", "תשע", "עשר")
EN = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
SIDES8 = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
NAME = dict(N=("North", "צפון"), NE=("North-east", "צפון־מזרח"), E=("East", "מזרח"), SE=("South-east", "דרום־מזרח"), S=("South", "דרום"), SW=("South-west", "דרום־מערב"), W=("West", "מערב"), NW=("North-west", "צפון־מערב"))
ADJ_HE = dict(N="הצפונית", NE="הצפון־מזרחית", E="המזרחית", SE="הדרום־מזרחית", S="הדרומית", SW="הדרום־מערבית", W="המערבית", NW="הצפון־מערבית")

point = lambda bearing: SIDES8[round(bearing / 45) % 8]                                                      # compass bearing -> one of eight names


def many(n, one, more, fem=False):
    """Hebrew: a number with its noun, as one says it: משרד אחד, שני משרדים, 16 משרדים"""
    w = HE_F if fem else HE_M; return f"{one} {w[1]}" if n == 1 else f"{w[n]} {more}" if n < 11 else f"{n} {more}"


def some(n, one, more, cap=False):
    t = f"{EN[n]} {one if n == 1 else more}" if n < 11 else f"{n} {more}"; return t[0].upper() + t[1:] if cap else t


def join(L, lang):
    """a, b and c"""
    L = [x for x in L if x]
    if len(L) < 2: return "".join(L)
    return ", ".join(L[:-1]) + (f" ו{L[-1]}" if lang == "he" and re.match("[א-ת]", L[-1]) else f" ו־{L[-1]}" if lang == "he" else f" and {L[-1]}")


def street_of(address):
    """name of the street in an address: without house number and town"""
    t = (address or "").split(",")[0]; t = re.sub(r"\b\d+[א-תa-zA-Z]?\b", " ", t); return re.sub(r"\s+", " ", t).strip(" -־") or None


def both(d): return dict(en=(d or {}).get("en") or (d or {}).get("he") or "", he=(d or {}).get("he") or (d or {}).get("en") or "")
