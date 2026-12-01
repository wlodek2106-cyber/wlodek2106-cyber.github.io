"""Regression tests for certificate metadata and delivery; no network or DB writes."""
import base64
import json
import os
import unittest
from contextlib import contextmanager
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

class CertificateMailTests(unittest.TestCase):
    def setUp(self):
        # Render installs dependencies in test_progression.load_tests, after
        # test discovery imports this module. Delay database-dependent imports.
        import certificate_mail
        from certificates import core_program
        self.mail = certificate_mail
        self.core_program = core_program

    def test_plan_metadata(self):
        for plan, lessons, program in (
            ("starter",30,"AI Creator Professional Program"),
            ("pro",30,"AI Creator Professional Program"),
            ("vip",45,"AI Creator, Developer & Agent Program"),
            ("elite",45,"AI Creator, Developer & Agent Program"),
        ):
            with self.subTest(plan=plan):
                self.assertEqual(self.core_program(plan),{"program":program,"lessons":lessons})
        with self.assertRaises(ValueError):
            self.core_program("unknown")

    def exercise_delivery(self, plan, accepted=True):
        cur=MagicMock()
        cur.fetchone.return_value=(42,"test-code",datetime(2026,12,1,tzinfo=timezone.utc),"Test Student","student@example.invalid",plan)
        @contextmanager
        def tx():
            yield cur
        response=MagicMock()
        response.__enter__.return_value.read.return_value=json.dumps({"id":"mock"} if accepted else {}).encode()
        with patch.dict(os.environ,{"ACADEMY_EMAIL_ENABLED":"true","ACADEMY_RESEND_API_KEY":"test-only","ACADEMY_EMAIL_FROM":"academy@example.invalid"}),patch.object(self.mail,"transaction",tx),patch.object(self.mail,"certificate_pdf",return_value=b"%PDF-test") as pdf,patch.object(self.mail,"urlopen",return_value=response) as send:
            self.assertTrue(self.mail.deliver_one())
            record=pdf.call_args.args[0]
            request=send.call_args.args[0]
            payload=json.loads(request.data)
            self.assertIn("e.plan",cur.execute.call_args_list[0].args[0])
            self.assertEqual(payload["to"],["student@example.invalid"])
            self.assertEqual(record["recipient_name"],"Test Student")
            self.assertEqual(record["issued_at"],"2026-12-01T00:00:00+00:00")
            self.assertEqual(record["code"],"test-code")
            self.assertEqual(base64.b64decode(payload["attachments"][0]["content"]),b"%PDF-test")
            self.assertEqual(request.get_header("Idempotency-key"),"academy-certificate-test-code")
            self.assertEqual(send.call_count,1)
            update=cur.execute.call_args_list[-1].args[0]
            self.assertIn("attempts=attempts+1",update)
            self.assertEqual("sent_at=now()" in update,accepted)
            return record,payload

    def test_email_matches_program_for_every_plan(self):
        for plan, lessons, program in (
            ("starter",30,"AI Creator Professional Program"),
            ("pro",30,"AI Creator Professional Program"),
            ("vip",45,"AI Creator, Developer & Agent Program"),
            ("elite",45,"AI Creator, Developer & Agent Program"),
        ):
            with self.subTest(plan=plan):
                record,payload=self.exercise_delivery(plan)
                self.assertEqual(record["lessons"],lessons)
                self.assertEqual(record["program"],program)
                self.assertIn(f"{lessons}-day {program}",payload["text"])
                self.assertNotIn(f"{75-lessons}-day",payload["text"])
                self.assertNotIn("credential",record)

    def test_provider_rejection_does_not_mark_sent(self):
        self.exercise_delivery("vip",accepted=False)

    def test_disabled_email_never_opens_connection(self):
        with patch.dict(os.environ,{"ACADEMY_EMAIL_ENABLED":"false"}),patch.object(self.mail,"transaction") as tx,patch.object(self.mail,"urlopen") as send:
            self.assertFalse(self.mail.deliver_one())
            tx.assert_not_called()
            send.assert_not_called()
