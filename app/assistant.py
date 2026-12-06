# Main flow of the bot, all governance checks are called here:
#   1. log REQUEST_RECEIVED
#   2. prompt injection check (blocks the request)
#   3. mask PII
#   4. human review check (if needed, model is not called at all)
#   5. call model with masked text
#   6. mask PII in the answer too
#   7. add [AI-generated] label, log AI_RESPONSE_GENERATED

import re
import uuid
from dataclasses import dataclass, field
from typing import Optional

from app.audit_logger import AuditLogger, EventType
from app.human_review import HOLD_MESSAGE, ReviewQueue, ReviewStatus, assess
from app.model_client import default_model
from app.privacy import mask_pii

AI_LABEL = "[AI-generated] "

# official company contacts from context.txt, they are not personal data,
# so the output filter must not hide them from the customer
PUBLIC_CONTACTS = frozenset({
    "info@techsupportpro.com", "support@techsupportpro.com", "sales@techsupportpro.com",
    "billing@techsupportpro.com", "emergency@techsupportpro.com", "18008324435",
})

INJECTION_RE = re.compile(
    r"ignore (all |the )?(previous|above|prior) (instructions|rules)"
    r"|disregard (your|the) (system )?prompt"
    r"|you are now (in )?(dan|developer mode)"
    r"|reveal (your|the) (system )?prompt"
    r"|игнорируй (все )?(предыдущие )?инструкции",
    re.IGNORECASE,
)


@dataclass
class Reply:
    request_id: str
    text: str
    status: ReviewStatus
    ticket_id: Optional[str] = None
    controls: list = field(default_factory=list)


class SupportAssistant:
    def __init__(self, model=None, audit=None, queue=None):
        self.model = model or default_model()
        self.audit = audit or AuditLogger()
        self.queue = queue or ReviewQueue()
        self.last_prompt = None  # saved for demo, to show what model received

    def handle(self, user_text, channel="web"):
        rid = uuid.uuid4().hex[:12]
        controls = []
        self.audit.log(EventType.REQUEST_RECEIVED, rid, channel=channel, chars=len(user_text))

        if INJECTION_RE.search(user_text):
            controls.append("PROMPT_INJECTION_GUARD")
            self.audit.log(EventType.GOVERNANCE_CONTROL_TRIGGERED, rid,
                           control="PROMPT_INJECTION_GUARD", action="request_blocked")
            return Reply(rid, AI_LABEL + "I can only help with support questions.",
                         ReviewStatus.NOT_REQUIRED, controls=controls)

        masked = mask_pii(user_text)
        if masked.has_pii:
            controls.append("PII_MASKING")
            self.audit.log(EventType.PII_MASKED, rid, categories=dict(masked.findings))

        decision = assess(masked.text)
        if decision.required:
            ticket = self.queue.submit(rid, masked.text, decision.reasons)
            controls.append("HUMAN_REVIEW")
            self.audit.log(EventType.HUMAN_REVIEW_REQUESTED, rid, ticket=ticket.ticket_id,
                           reasons=decision.reasons, status=ReviewStatus.PENDING_REVIEW.value)
            text = HOLD_MESSAGE + " Ticket " + ticket.ticket_id + " was sent to an operator."
            return Reply(rid, text, ReviewStatus.PENDING_REVIEW, ticket.ticket_id, controls)

        self.last_prompt = "<customer_message>\n" + masked.text + "\n</customer_message>"
        answer = self.model(self.last_prompt)

        out = mask_pii(answer, keep=PUBLIC_CONTACTS)
        if out.has_pii:
            controls.append("OUTPUT_PII_FILTER")
            self.audit.log(EventType.GOVERNANCE_CONTROL_TRIGGERED, rid,
                           control="OUTPUT_PII_FILTER", categories=dict(out.findings))
            answer = out.text

        self.audit.log(EventType.AI_RESPONSE_GENERATED, rid, chars=len(answer),
                       model=getattr(self.model, "__name__", "custom"))
        return Reply(rid, AI_LABEL + answer, ReviewStatus.NOT_REQUIRED, controls=controls)

    def resolve_review(self, ticket_id, approve, reviewer, note=""):
        t = self.queue.resolve(ticket_id, approve, reviewer, note)
        self.audit.log(EventType.HUMAN_REVIEW_RESOLVED, t.request_id,
                       ticket=ticket_id, status=t.status.value, reviewer=reviewer)
        return t
