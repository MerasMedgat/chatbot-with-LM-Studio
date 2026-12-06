import unittest

from app.assistant import SupportAssistant
from app.audit_logger import AuditLogger
from app.privacy import contains_pii, mask_pii
from tests.helpers import temp_log_path


class EmailMasking(unittest.TestCase):
    def test_reference_example_from_assignment(self):
        out = mask_pii("My name is John. Contact me at john@example.com or +123456789.")
        self.assertEqual(out.text, "My name is John. Contact me at [EMAIL] or [PHONE].")
        self.assertEqual(out.findings["EMAIL"], 1)
        self.assertEqual(out.findings["PHONE"], 1)

    def test_subdomain_and_plus_tag(self):
        self.assertEqual(mask_pii("write to a.b+support@mail.kz.example.org").text, "write to [EMAIL]")

    def test_several_emails_counted(self):
        out = mask_pii("cc: x@y.com, z@w.io")
        self.assertEqual(out.findings["EMAIL"], 2)
        self.assertNotIn("@", out.text)


class PhoneMasking(unittest.TestCase):
    def test_common_formats(self):
        samples = [
            "+7 (701) 123-45-67",
            "8 701 123 4567",
            "+44 20 7946 0958",
            "555-0199-12",
        ]
        for raw in samples:
            with self.subTest(raw=raw):
                self.assertEqual(mask_pii(f"call {raw} now").text, "call [PHONE] now")

    def test_short_numbers_and_dates_are_kept(self):
        for text in ("order 4521 is late", "since 2024-05-17", "I have 3 cards"):
            with self.subTest(text=text):
                self.assertEqual(mask_pii(text).text, text)
                self.assertFalse(contains_pii(text))


class ExtraIdentifiers(unittest.TestCase):
    def test_card_number_with_valid_luhn(self):
        self.assertEqual(mask_pii("card 4111 1111 1111 1111").text, "card [CARD]")

    def test_kz_iin_with_valid_checksum(self):
        self.assertEqual(mask_pii("my IIN 950107400124").text, "my IIN [IIN]")

    def test_invalid_iin_is_not_labelled_iin(self):
        self.assertNotIn("[IIN]", mask_pii("950107400121").text)


class Passwords(unittest.TestCase):
    def test_password_value_is_masked(self):
        cases = {
            "my password is Qwerty123!": "my password is [PASSWORD]",
            "pass=hunter2": "pass=[PASSWORD]",
            "пароль: abcdefgh": "пароль: [PASSWORD]",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(mask_pii(raw).text, expected)

    def test_normal_sentences_about_passwords_are_kept(self):
        for text in ("I forgot my password", "my password is not working", "What is the password policy?"):
            with self.subTest(text=text):
                self.assertEqual(mask_pii(text).text, text)


class PublicContacts(unittest.TestCase):
    def test_company_contacts_are_not_hidden_in_answers(self):
        with temp_log_path() as path:
            bot = SupportAssistant(
                model=lambda _: "Write to support@techsupportpro.com or call 1-800-832-4435",
                audit=AuditLogger(path))
            reply = bot.handle("how can I contact you?")
        self.assertIn("support@techsupportpro.com", reply.text)
        self.assertIn("1-800-832-4435", reply.text)
        self.assertNotIn("OUTPUT_PII_FILTER", reply.controls)


class MaskingHappensBeforeModel(unittest.TestCase):
    def test_model_never_sees_raw_pii(self):
        seen = []

        def spy_model(prompt):
            seen.append(prompt)
            return "ok"

        with temp_log_path() as path:
            bot = SupportAssistant(model=spy_model, audit=AuditLogger(path))
            bot.handle("Reach me at anna.k@corp.kz or +7 777 000 11 22")
        self.assertEqual(len(seen), 1)
        self.assertNotIn("anna.k@corp.kz", seen[0])
        self.assertNotIn("777 000", seen[0])
        self.assertIn("[EMAIL]", seen[0])
        self.assertIn("[PHONE]", seen[0])

    def test_pii_in_model_output_is_filtered(self):
        with temp_log_path() as path:
            bot = SupportAssistant(model=lambda _: "Call our manager at +7 701 555 44 33",
                                   audit=AuditLogger(path))
            reply = bot.handle("who is my manager?")
        self.assertIn("[PHONE]", reply.text)
        self.assertIn("OUTPUT_PII_FILTER", reply.controls)


if __name__ == "__main__":
    unittest.main()
