# Integration test: checks the real Flask app (web_app.py) with governance.
# LM Studio is replaced by a fake function, so no model is needed.
import unittest
from unittest import mock

import web_app
from app.audit_logger import AuditLogger
from app.human_review import ReviewQueue
from tests.helpers import temp_log_path


class WebAppGovernance(unittest.TestCase):
    def setUp(self):
        self._ctx = temp_log_path()
        path = self._ctx.__enter__()
        web_app.assistant.audit = AuditLogger(path)
        web_app.assistant.queue = ReviewQueue()
        self.sent = []

        def fake_lm_studio(messages):
            self.sent.append(messages[-1]["content"])
            return "Sure, we will contact you."

        self._patch = mock.patch.object(web_app, "chat_with_lm_studio", side_effect=fake_lm_studio)
        self.lm = self._patch.start()
        self.client = web_app.app.test_client()

    def tearDown(self):
        self._patch.stop()
        self._ctx.__exit__(None, None, None)

    def post(self, text):
        return self.client.post("/chat", json={"message": text}).get_json()

    def test_model_gets_masked_message(self):
        data = self.post("My PC is broken, mail me at john@example.com or call +123456789")
        self.assertEqual(len(self.sent), 1)
        self.assertNotIn("john@example.com", self.sent[0])
        self.assertNotIn("123456789", self.sent[0])
        self.assertIn("[EMAIL]", self.sent[0])
        self.assertIn("[PHONE]", self.sent[0])
        self.assertTrue(data["response"].startswith("[AI-generated]"))

    def test_password_is_not_sent_to_model(self):
        self.post("cant login, my password is Qwerty123!")
        self.assertNotIn("Qwerty123", self.sent[0])

    def test_refund_goes_to_human(self):
        data = self.post("I want a refund for last month")
        self.assertEqual(self.lm.call_count, 0)
        self.assertEqual(data["review_status"], "PENDING_REVIEW")
        self.assertIn("This request requires human review.", data["response"])
        self.assertTrue(data["ticket"].startswith("HR-"))

    def test_error_text_is_hidden(self):
        self.lm.side_effect = RuntimeError("db password=123 at /srv/app")
        resp = self.client.post("/chat", json={"message": "printer problem"})
        self.assertEqual(resp.status_code, 500)
        self.assertNotIn("password", resp.get_data(as_text=True))

    def test_no_default_secret_key(self):
        self.assertNotEqual(web_app.app.secret_key, "your-secret-key-here")


if __name__ == "__main__":
    unittest.main()
