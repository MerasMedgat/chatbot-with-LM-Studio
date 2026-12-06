import unittest

from app.assistant import SupportAssistant
from app.audit_logger import AuditLogger
from app.human_review import HOLD_MESSAGE, ReviewQueue, ReviewStatus, assess
from tests.helpers import temp_log_path


class ReviewTriggers(unittest.TestCase):
    def test_must_go_to_human(self):
        cases = {
            "Should this customer receive a loan?": "FIN_DECISION",
            "I want a refund for last month": "REFUND_COMP",
            "Please close my account today": "ACCOUNT_ACTION",
            "I will contact my lawyer about this": "LEGAL",
            "Одобрите ли заявку на кредит?": "FIN_DECISION",
            "Хочу закрыть мой счёт": "ACCOUNT_ACTION",
            "Transfer 5000 USD to my sister": "AMOUNT_OVER_LIMIT",
            "Please cancel my subscription": "ACCOUNT_ACTION",
            "I want my money back": "REFUND_COMP",
            "Can you give me a discount on managed IT?": "PRICE_EXCEPTION",
        }
        for text, rule in cases.items():
            with self.subTest(text=text):
                d = assess(text)
                self.assertTrue(d.required)
                self.assertIs(d.status, ReviewStatus.PENDING_REVIEW)
                self.assertIn(rule, d.reasons)

    def test_routine_questions_stay_automatic(self):
        for text in ("How do I reset my password?",
                     "What are your opening hours?",
                     "How do I activate my credit card?",
                     "Как активировать кредитную карту?",
                     "Pay 200 USD bill, where is the button?",
                     "What is your refund policy?",
                     "Do you have a money-back guarantee?",
                     "How much is remote support per hour?"):
            with self.subTest(text=text):
                d = assess(text)
                self.assertFalse(d.required, d.reasons)
                self.assertIs(d.status, ReviewStatus.NOT_REQUIRED)


class AssistantDoesNotDecide(unittest.TestCase):
    def setUp(self):
        self.calls = 0

        def model(_prompt):
            self.calls += 1
            return "Yes, approved."

        self._ctx = temp_log_path()
        path = self._ctx.__enter__()
        self.bot = SupportAssistant(model=model, audit=AuditLogger(path), queue=ReviewQueue())

    def tearDown(self):
        self._ctx.__exit__(None, None, None)

    def test_loan_question_returns_hold_message_and_skips_model(self):
        reply = self.bot.handle("Should this customer receive a loan?")
        self.assertTrue(reply.text.startswith(HOLD_MESSAGE))
        self.assertIs(reply.status, ReviewStatus.PENDING_REVIEW)
        self.assertEqual(self.calls, 0, "model must not be called for review cases")
        self.assertNotIn("approved", reply.text.lower())

    def test_ticket_is_queued_with_masked_text_only(self):
        reply = self.bot.handle("Refund me please, my email is a@b.com")
        ticket = self.bot.queue.get(reply.ticket_id)
        self.assertIs(ticket.status, ReviewStatus.PENDING_REVIEW)
        self.assertNotIn("a@b.com", ticket.masked_text)
        self.assertEqual([t.ticket_id for t in self.bot.queue.pending()], [reply.ticket_id])

    def test_operator_can_resolve_once(self):
        reply = self.bot.handle("Should this customer receive a loan?")
        t = self.bot.resolve_review(reply.ticket_id, approve=True, reviewer="op-7")
        self.assertIs(t.status, ReviewStatus.APPROVED)
        self.assertEqual(self.bot.queue.pending(), [])
        with self.assertRaises(ValueError):
            self.bot.resolve_review(reply.ticket_id, approve=False, reviewer="op-8")


if __name__ == "__main__":
    unittest.main()
