"""Convert Hindi typed in the old Kruti Dev / DevLys fonts into ordinary (Unicode) Hindi.

Many Rajasthan government PDFs use these fonts: the page looks like Hindi but the file stores Latin letters
("tuvk/kkj" is जनआधार). This is a fixed letter-for-letter mapping, no guessing.
"""
from __future__ import annotations

import re

# order matters: longer and special sequences first
_MAP = [
    ("—", "कृ"), ("–", "दृ"), ("ñ", "॰"),
    ("‘", "\u0001"), ("’", "\u0002"), ("“", "ष्"), ("”", "ष्"),
    ("\u0001", "“"), ("\u0002", "श्"),
    ("å", "०"), ("ƒ", "१"), ("„", "२"), ("…", "३"), ("†", "४"), ("‡", "५"), ("ˆ", "६"), ("‰", "७"), ("Š", "८"), ("‹", "९"),
    ("¶+", "फ़्"), ("d+", "क़"), ("[k+", "ख़"), ("x+", "ग़"), ("t+", "ज़"), ("M+", "ड़"), ("<+", "ढ़"), ("Q+", "फ़"),
    (";+", "य़"), ("j+", "ऱ"), ("u+", "ऩ"),
    ("Ùk", "त्त"), ("Ù", "त्त्"), ("ä", "क्त"), ("–", "दृ"), ("—", "कृ"),
    ("é", "न्न"), ("™", "न्न्"), ("=kk", "=k"), ("f=k", "f="),
    ("à", "ह्न"), ("á", "ह्य"), ("â", "हृ"), ("ã", "ह्म"), ("ºz", "ह्र"), ("º", "ह्"), ("í", "द्द"),
    ("{k", "क्ष"), ("{", "क्ष्"), ("=", "त्र"), ("«", "त्र्"),
    ("Nî", "छ्य"), ("Vî", "ट्य"), ("Bî", "ठ्य"), ("Mî", "ड्य"), ("<î", "ढ्य"), ("|", "द्य"), ("K", "ज्ञ"), ("}", "द्व"),
    ("J", "श्र"), ("Vª", "ट्र"), ("Mª", "ड्र"), ("<ªª", "ढ्र"), ("Nª", "छ्र"), ("Ø", "क्र"), ("Ý", "फ्र"),
    ("nzZ", "र्द्र"), ("æ", "द्र"), ("ç", "प्र"), ("Á", "प्र"), ("xz", "ग्र"), ("#", "रु"), (":", "रू"),
    ("v‚", "ऑ"), ("vks", "ओ"), ("vkS", "औ"), ("vk", "आ"), ("v", "अ"), ("b±", "ईं"), ("Ã", "ई"), ("bZ", "ई"),
    ("b", "इ"), ("m", "उ"), ("Å", "ऊ"), (",s", "ऐ"), (",", "ए"), ("_", "ऋ"),
    ("ô", "क्क"), ("d", "क"), ("Dk", "क"), ("D", "क्"), ("[k", "ख"), ("[", "ख्"),
    ("x", "ग"), ("Xk", "ग"), ("X", "ग्"), ("Ä", "घ"), ("?k", "घ"), ("?", "घ्"), ("³", "ङ"),
    ("pkS", "चै"), ("p", "च"), ("Pk", "च"), ("P", "च्"), ("N", "छ"), ("t", "ज"), ("Tk", "ज"), ("T", "ज्"),
    (">", "झ"), ("÷", "झ्"), ("¥", "ञ"),
    ("ê", "ट्ट"), ("ë", "ट्ठ"), ("V", "ट"), ("B", "ठ"), ("ì", "ड्ड"), ("ï", "ड्ढ"), ("M", "ड"), ("<", "ढ"),
    (".k", "ण"), (".", "ण्"), ("r", "त"), ("Rk", "त"), ("R", "त्"), ("Fk", "थ"), ("F", "थ्"), (")", "द्ध"),
    ("n", "द"), ("/k", "ध"), ("èk", "ध"), ("/", "ध्"), ("Ë", "ध्"), ("è", "ध्"), ("u", "न"), ("Uk", "न"), ("U", "न्"),
    ("i", "प"), ("Ik", "प"), ("I", "प्"), ("Q", "फ"), ("¶", "फ्"), ("c", "ब"), ("Ck", "ब"), ("C", "ब्"),
    ("Hk", "भ"), ("H", "भ्"), ("e", "म"), ("Ek", "म"), ("E", "म्"),
    (";", "य"), ("¸", "य्"), ("j", "र"), ("y", "ल"), ("Yk", "ल"), ("Y", "ल्"), ("G", "ळ"), ("o", "व"), ("Ok", "व"), ("O", "व्"),
    ("'k", "श"), ("'", "श्"), ('"k', "ष"), ('"', "ष्"), ("l", "स"), ("Lk", "स"), ("L", "स्"), ("g", "ह"),
    ("È", "ीं"), ("Ê", "ीZ"), ("saz", "्रें"), ("z", "्र"), ("Ì", "द्द"), ("Í", "ट्ट"), ("Î", "ट्ठ"), ("Ï", "ड्ड"), ("Ñ", "कृ"),
    ("Ò", "भ"), ("Ó", "्य"), ("Ô", "ड्ढ"), ("Ö", "झ्"), ("Ü", "श्"),
    ("‚", "ॉ"), ("kas", "ों"), ("ks", "ो"), ("kS", "ौ"), ("kW", "ॉ"), ("k", "ा"), ("h", "ी"), ("q", "ु"), ("w", "ू"),
    ("`", "ृ"), ("s", "े"), ("S", "ै"), ("a", "ं"), ("¡", "ँ"), ("%", "ः"), ("W", "ॅ"), ("•", "ऽ"), ("·", "ऽ"), ("∙", "ऽ"),
    ("~j", "्र"), ("~", "्"), ("\\", "?"), ("+", "़"), ("^", "‘"), ("*", "’"), ("Þ", "“"), ("ß", "”"), ("¼", "("), ("½", ")"),
    ("¿", "{"), ("À", "}"), ("¾", "="), ("A", "।"), ("&", "-"), ("Œ", "॰"), ("]", ","), ("@", "/"),
]
_CONSONANTS = "कखगघङचछजझञटठडढणतथदधनपफबभमयरलळवशषसहक़ख़ग़ज़ड़ढ़फ़य़ऱऩ"
_MARKERS = ("dh", "ds", "dk", "esa", "gS", "ls", "gsrq", "dks", "ij", "vkSj", ";kstuk")


def looks_like_legacy_hindi(text: str) -> bool:
    words = re.findall(r"\S+", text)
    if len(words) < 20:
        return False
    hits = sum(w.strip(".,()¼½A") in _MARKERS for w in words)
    return hits / len(words) > 0.06


def _convert_line(line: str) -> str:
    # web and e-mail addresses are typed in a normal font; leave them alone
    kept: list[str] = []

    def keep(match: re.Match) -> str:
        kept.append(match.group())
        return f"\x00{len(kept) - 1}\x00"

    line = re.sub(r"(?:https?://|www\.)\S+|[\w.-]+@[\w.-]+\.\w+|[\w-]+(?:\.[\w-]+)*\.(?:gov|nic)\.in\S*", keep, line)
    for old, new in _MAP:
        line = line.replace(old, new)
    # the short-i sign is typed before its consonant cluster; Unicode wants it after
    line = line.replace("Æ", "f\u0003").replace("Ç", "f\u0003").replace("É", "f\u0004")
    line = re.sub(rf"f(\u0003|\u0004)?((?:[{_CONSONANTS}]़?्)*[{_CONSONANTS}]़?)", lambda m: (
        ("र्" if m.group(1) == "\u0004" else "") + m.group(2) + "ि" + ("ं" if m.group(1) == "\u0003" else "")), line)
    line = line.replace("fa", "िं").replace("f", "ि")
    # the "reph" is typed after its syllable; Unicode wants र् before it
    line = re.sub(rf"((?:[{_CONSONANTS}]़?्)*[{_CONSONANTS}]़?[ािीुूृेैोौंँॅॉ]*)Z", r"र्\1", line)
    line = line.replace("±", "Zं").replace("Z", "र्")
    return re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m.group(1))], line)


def to_unicode(text: str) -> str:
    """Convert only the lines that are not already Unicode Hindi or plain English."""
    lines = []
    for line in text.splitlines():
        if re.search(r"[\u0900-\u097F]", line) or _is_english(line):
            lines.append(line)
        else:
            lines.append(_convert_line(line))
    return "\n".join(lines)


def _is_english(line: str) -> bool:
    words = re.findall(r"[A-Za-z]+", line.lower())
    common = {"the", "of", "and", "to", "for", "in", "is", "by", "or", "on", "with", "scheme", "department", "application"}
    return len(words) >= 3 and sum(w in common for w in words) >= 2


def fix_legacy_hindi(text: str) -> str:
    return to_unicode(text) if looks_like_legacy_hindi(text) else text
