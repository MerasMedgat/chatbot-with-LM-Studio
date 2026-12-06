# PII masking. Called on user text before it goes into the prompt,
# and again on the model answer.
# mask_pii() returns masked text + counter of found types (no real values),
# the counter is what we write to the audit log.

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Optional

DATE_RE = re.compile(r"^\d{1,4}[-./]\d{1,2}[-./]\d{1,4}$")


def only_digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def is_phone(raw: str) -> bool:
    # 7-15 digits (max length in E.164), skip dates like 2024-05-17
    if DATE_RE.match(raw.strip()):
        return False
    return 7 <= len(only_digits(raw)) <= 15


def luhn_check(raw: str) -> bool:
    digits = only_digits(raw)
    if len(digits) < 13 or len(digits) > 19:
        return False
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def iin_check(raw: str) -> bool:
    # kazakhstan IIN: 12 digits, last one is control digit
    # first try weights 1..11, if result is 10 use 3..11,1,2
    if len(raw) != 12:
        return False
    d = [int(c) for c in raw]
    w1 = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
    w2 = [3, 4, 5, 6, 7, 8, 9, 10, 11, 1, 2]
    k = sum(a * b for a, b in zip(w1, d)) % 11
    if k == 10:
        k = sum(a * b for a, b in zip(w2, d)) % 11
        if k == 10:
            return False
    return k == d[11]


@dataclass(frozen=True)
class Detector:
    label: str
    pattern: re.Pattern
    check: Optional[Callable[[str], bool]] = None

    def apply(self, text: str, found: Counter, keep=frozenset()) -> str:
        def repl(m):
            value = m.group(0)
            if self.check and not self.check(value):
                return value
            if value.lower() in keep or only_digits(value) in keep:
                return value
            found[self.label] += 1
            if "val" in m.re.groupindex:
                # replace only the secret part, keep "password:" text
                start = m.start("val") - m.start()
                end = m.end("val") - m.start()
                return value[:start] + "[" + self.label + "]" + value[end:]
            return "[" + self.label + "]"

        return self.pattern.sub(repl, text)


# people often send passwords to tech support, so we mask them too
def password_check(raw: str) -> bool:
    # "my password is hunter2" -> mask, "my password is wrong" -> do not mask
    m = re.search(r"\bis\s+(\S+)$", raw, re.IGNORECASE)
    if m:
        return bool(re.search(r"[\d\W_]", m.group(1)))
    return True


PASSWORD = Detector(
    "PASSWORD",
    re.compile(r"\b(?:password|passwd|pwd|pass|пароль)\b(?:\s*[:=]\s*|\s+is\s+)(?P<val>[^\s,;]{3,})",
               re.IGNORECASE),
    password_check,
)
EMAIL = Detector(
    "EMAIL",
    re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}\b"),
)
CARD = Detector("CARD", re.compile(r"(?<!\d)(?:\d[ \-]?){12,18}\d(?!\d)"), luhn_check)
KZ_IIN = Detector("IIN", re.compile(r"(?<!\d)\d{12}(?!\d)"), iin_check)
# +123456789, +7 (701) 123-45-67, 8 701 1234567 etc
PHONE = Detector("PHONE", re.compile(r"(?<![\w@+])\+?\(?\d[\d \-()]{5,18}\d(?![\w@])"), is_phone)

# order matters: card and IIN before PHONE, otherwise PHONE eats them
DEFAULT_DETECTORS = (PASSWORD, EMAIL, CARD, KZ_IIN, PHONE)


@dataclass
class MaskResult:
    text: str
    findings: Counter = field(default_factory=Counter)

    @property
    def has_pii(self) -> bool:
        return sum(self.findings.values()) > 0


def mask_pii(text: str, detectors=DEFAULT_DETECTORS, keep=frozenset()) -> MaskResult:
    # keep = values that are not personal (company email/phone), stored as
    # lowercase email or digits only
    found = Counter()
    for det in detectors:
        text = det.apply(text, found, keep)
    return MaskResult(text, found)


def contains_pii(text: str) -> bool:
    return mask_pii(text).has_pii
