# AI Governance Policy - Alex, TechSupport Pro Assistant

Version 1.0. Applies to `chat.py`, `web_app.py`, the `app/` package and all deployments of the bot.
Policy is reviewed every 6 months or after any High level incident.
Related file: `governance/risk-register.csv`.

## 1. Purpose and Scope

Alex is a customer service chatbot of TechSupport Pro (IT support company). It works in
the web chat (`web_app.py`) and in the console (`chat.py`). The model runs locally in
LM Studio, the company knowledge base is in `context.txt`.

Alex can:

- answer questions about services, prices, support hours, warranty
- give basic troubleshooting steps (slow computer, internet, printer, email)
- explain the refund and cancellation policy

Alex is NOT allowed to do the following by itself:

- approve refunds, money-back or compensation
- give discounts or special prices
- cancel subscriptions, services or contracts, close accounts
- answer about legal claims
- handle any request with amount more than 1000 (`AMOUNT_LIMIT`)

The controls are based on NIST AI RMF (Govern, Map, Measure, Manage) and ISO/IEC 42001.
This is an internal policy for the project, not a certification.

## 2. Data Protection

1. Every customer message goes through `mask_pii()` in `app/privacy.py` before it is sent
   to LM Studio. The model gets only placeholders:

   | Data | Placeholder | How it is detected |
   |---|---|---|
   | Password | `[PASSWORD]` | text after "password:", "password is", "pass=", "пароль:" |
   | Email | `[EMAIL]` | regex |
   | Phone number (7-15 digits) | `[PHONE]` | regex + number of digits, dates are skipped |
   | Bank card number | `[CARD]` | regex + Luhn check |
   | Kazakhstan IIN | `[IIN]` | 12 digits + control digit check |

2. The model answer is checked too. If it has PII, it is masked and the event
   `GOVERNANCE_CONTROL_TRIGGERED` (control `OUTPUT_PII_FILTER`) is logged. Official company
   contacts from `context.txt` (support@techsupportpro.com, 1-800-832-4435 and others) are
   not personal data and are not masked.
3. The system prompt does not ask the bot to use the customer's name anymore and tells it
   never to ask for passwords.
4. The web session cookie stores only the last 6 masked messages. The system prompt and
   `context.txt` are not stored in the cookie.
5. There is no hardcoded Flask secret key. It is taken from `SECRET_KEY` or generated randomly.
6. Tickets for human review store only masked text. `.env`, `logs/` and `venv/` are in `.gitignore`.

## 3. Human Oversight

`assess()` in `app/human_review.py` sends a request to a human if one of the rules matches:

| Rule | Examples of trigger words |
|---|---|
| `FIN_DECISION` | loan, mortgage, credit limit, кредит, займ, рассрочка |
| `REFUND_COMP` | I want a refund, money back, compensation, chargeback, возврат денег |
| `PRICE_EXCEPTION` | discount, special price, waive the fee, скидка |
| `ACCOUNT_ACTION` | cancel my subscription, close my account, отменить подписку, расторгнуть договор |
| `LEGAL` | lawyer, court, lawsuit, суд, юрист, претензия |
| `ELIGIBILITY` | "should this customer receive", "approve this", одобрить заявку |
| `AMOUNT_OVER_LIMIT` | amount more than 1000 with currency (USD, KZT, $, тенге ...) |

Questions about the policy itself ("What is your refund policy?", "Do you have a money-back
guarantee?") are answered by the bot, because they only give information.

What happens when a rule matches:

1. LM Studio is not called;
2. a ticket `HR-0001`, `HR-0002`, ... with status `PENDING_REVIEW` is added to the queue
   (`logs/review_queue.json`);
3. the customer gets "This request requires human review." and the ticket number;
4. an operator sets the ticket to `APPROVED` or `REJECTED`. A ticket can be closed only once,
   the operator id is written to the log.

The rules are strict on purpose. If a normal question goes to a human, it costs some operator
time. If a refund request is missed, the bot can promise money that the company will not pay.

## 4. Transparency

- Every answer from the model starts with `[AI-generated]`.
- If a request goes to review, the customer is told that an operator will decide.
- If a request is blocked (prompt injection), the customer gets a message that the bot can
  help only with support questions.
- The `/chat` API returns `review_status` and `ticket` fields, so the web page or other
  systems can see that the answer came from review and not from the model.
- This policy and the risk register are stored in the repository.

## 5. Audit Logging

`AuditLogger` (`app/audit_logger.py`) writes events to `logs/audit.jsonl`:

| Event | When it is written |
|---|---|
| `REQUEST_RECEIVED` | new message (channel web/cli and length only) |
| `PII_MASKED` | some PII was masked (only types and count) |
| `HUMAN_REVIEW_REQUESTED` | review rule matched (ticket id, rule codes) |
| `HUMAN_REVIEW_RESOLVED` | operator approved or rejected a ticket |
| `AI_RESPONSE_GENERATED` | model returned an answer (length, model function name) |
| `GOVERNANCE_CONTROL_TRIGGERED` | injection check or output PII filter worked |

Each record has: UTC timestamp, event type, request id, details, `prev_hash` and `hash`
(SHA-256). If someone changes or deletes a line, `verify_chain()` returns False.

Not logged: message text, passwords, API keys, tokens, unmasked PII. Fields with names like
password, token, api_key are replaced with `[REDACTED]`. Errors in `/chat` are logged only by
exception type.

Logs are kept for 12 months.

## 6. Incident Reporting

Incident examples: PII or a password was sent to the model or written to the log; the bot
promised a refund or discount; the audit hash chain is broken; the secret key leaked;
a governance check was turned off in CI.

1. Report: create a GitHub issue with label `ai-incident`. If it is about personal data
   or keys, write directly to the Data Protection Officer. Use the request id from the log,
   do not copy customer data into the issue.
2. Contain: in 4 working hours change leaked keys or switch the chat to operators only.
3. Assess: set the level Low / Medium / High like in the risk register.
4. Fix: add a unit test that reproduces the problem. The fix can be merged only when
   `governance-checks` passes.
5. After the fix update `risk-register.csv` and this policy. High incidents are discussed
   with the Compliance Officer in 5 working days.
