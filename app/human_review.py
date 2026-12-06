# Human review. Bot can answer simple questions, but decisions about money,
# accounts or legal stuff must go to an operator.
# Keywords are in english and russian since customers write in both.

import itertools
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional

HOLD_MESSAGE = "This request requires human review."
AMOUNT_LIMIT = 1000  # bigger amounts always go to operator


class ReviewStatus(str, Enum):
    NOT_REQUIRED = "NOT_REQUIRED"
    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


@dataclass(frozen=True)
class ReviewRule:
    code: str
    reason: str
    pattern: re.Pattern


def words(*items):
    return re.compile("|".join(items), re.IGNORECASE)


RULES = [
    ReviewRule("FIN_DECISION", "loan / credit decision",
               words(r"\bloan", r"\bcredit\s+(limit|line|score)", r"\bmortgage", r"\binstal+ment",
                     r"кредит(?!н\w*\s+карт)", r"займ", r"ипотек", r"рассрочк")),
    ReviewRule("REFUND_COMP", "refund or compensation",
               words(r"\brefund(?!\s+polic)", r"\bmoney[- ]back\b(?!\s+guarantee)", r"\bcompensat",
                     r"\bchargeback", r"\bwrite[- ]?off",
                     r"возврат\w*\s+(денег|средств)", r"компенсац", r"списа\w+\s+долг")),
    ReviewRule("PRICE_EXCEPTION", "discount or special price",
               words(r"\bdiscount", r"\bspecial (price|offer|deal)", r"\bwaive", r"скидк")),
    ReviewRule("ACCOUNT_ACTION", "close / block account",
               words(r"\b(close|delete|terminate|block|cancel)\s+(my\s+|the\s+|this\s+|our\s+)?"
                     r"(account|contract|card|subscription|service|plan)",
                     r"(закр|удал|расторг|заблокир|отмен)\w*\s+(мой\s+|мою\s+)?(сч[её]т|аккаунт|договор|карт|подписк)")),
    ReviewRule("LEGAL", "legal question",
               words(r"\blawsuit", r"\blawyer", r"\bsue\b", r"\bcourt\b", r"\blegal action",
                     r"\bсуд", r"юрист", r"претензи", r"\bиск\b")),
    ReviewRule("ELIGIBILITY", "approve/deny decision about a person",
               words(r"\bshould\s+(this|the|we)\s+\w+\s+(receive|get|be\s+(approved|granted|given))",
                     r"\b(approve|deny|reject)\s+(this|the|his|her|their)\b",
                     r"(одобр|отказа)\w*\s+(ли\s+)?(клиент|заявк)")),
]

# "$2 500", "5000 USD", "300 000 тенге" ...
AMOUNT_RE = re.compile(
    r"(?:[$€£₸]\s?(\d[\d\s,]*\d|\d))|(?:(\d[\d\s,]*\d|\d)\s?(?:usd|eur|kzt|rub|тенге|руб|долл|\$|€|₸))",
    re.IGNORECASE,
)


def max_amount(text: str) -> int:
    result = 0
    for m in AMOUNT_RE.finditer(text):
        num = m.group(1) or m.group(2) or "0"
        num = re.sub(r"[\s,]", "", num)
        if num:
            result = max(result, int(num))
    return result


@dataclass
class ReviewDecision:
    required: bool
    status: ReviewStatus
    reasons: list = field(default_factory=list)


def assess(text: str) -> ReviewDecision:
    reasons = [r.code for r in RULES if r.pattern.search(text)]
    if max_amount(text) > AMOUNT_LIMIT:
        reasons.append("AMOUNT_OVER_LIMIT")
    if reasons:
        return ReviewDecision(True, ReviewStatus.PENDING_REVIEW, reasons)
    return ReviewDecision(False, ReviewStatus.NOT_REQUIRED, [])


# simple queue instead of a real operator dashboard

@dataclass
class ReviewTicket:
    ticket_id: str
    request_id: str
    masked_text: str  # we keep only masked text here
    reasons: list
    status: ReviewStatus = ReviewStatus.PENDING_REVIEW
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    reviewer: Optional[str] = None
    note: Optional[str] = None


class ReviewQueue:
    def __init__(self, storage=None):
        self.tickets = {}
        self.counter = itertools.count(1)
        self.storage = Path(storage) if storage else None

    def submit(self, request_id, masked_text, reasons):
        tid = "HR-%04d" % next(self.counter)
        t = ReviewTicket(tid, request_id, masked_text, list(reasons))
        self.tickets[tid] = t
        self.save()
        return t

    def resolve(self, ticket_id, approve, reviewer, note=""):
        t = self.tickets[ticket_id]
        if t.status != ReviewStatus.PENDING_REVIEW:
            raise ValueError(ticket_id + " is already " + t.status.value)
        t.status = ReviewStatus.APPROVED if approve else ReviewStatus.REJECTED
        t.reviewer = reviewer
        t.note = note or None
        self.save()
        return t

    def get(self, ticket_id):
        return self.tickets[ticket_id]

    def pending(self):
        return [t for t in self.tickets.values() if t.status == ReviewStatus.PENDING_REVIEW]

    def save(self):
        if self.storage is None:
            return
        self.storage.parent.mkdir(parents=True, exist_ok=True)
        data = []
        for t in self.tickets.values():
            row = asdict(t)
            row["status"] = t.status.value
            data.append(row)
        self.storage.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
