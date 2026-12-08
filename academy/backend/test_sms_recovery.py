"""Defensive regressions on synthetic accounts only. No real SMS is sent."""
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

import accounts
import sms_recovery as sms
from database import transaction
from mfa import code_at

ENV = {
    "ACADEMY_SMS_RECOVERY_ENABLED": "true",
    "ACADEMY_SMS_ENROLL_SERVICE": "VA" + "0"*32,
    "ACADEMY_SMS_RESET_SERVICE": "VA" + "1"*32,
    "ACADEMY_SMS_KEY_ID": "test-not-a-key",
    "ACADEMY_SMS_KEY_SECRET": "not-a-production-secret",
    "ACADEMY_SMS_LOOKUP_SECRET": "synthetic-tests-only-different-secret",
    "ACADEMY_PARTNER_ADMIN_IDS": "",
}


class SMSUnit(unittest.TestCase):
    def test_flag_and_separate_verify_services_required(self):
        for change in ({"ACADEMY_SMS_RECOVERY_ENABLED": "false"},
                       {"ACADEMY_SMS_RESET_SERVICE": ENV["ACADEMY_SMS_ENROLL_SERVICE"]},
                       {"ACADEMY_SMS_LOOKUP_SECRET": ""}):
            with patch.dict(os.environ, ENV | change, clear=True):
                self.assertEqual(sms.dispatch("/sms-recovery/availability", {}, None),
                                 (200, {"available": False}))
                with self.assertRaises(PermissionError):
                    sms.dispatch("/sms-recovery/request", {}, None)

    def test_phone_format_and_no_account_status_in_response(self):
        self.assertEqual(sms.phone_number("+48 500-000-333"), "+48500000333")
        for value in ("500000333", "+00000000", "+48500000333 ext. 1", "＋48500000333", None):
            with self.assertRaises(ValueError):
                sms.phone_number(value)
        with patch.object(sms, "QUEUE") as queue:
            a = sms.request_reset({"phone": "not a number"})
            b = sms.request_reset({"phone": "+48500000333", "email": "Nobody@example.invalid"})
            self.assertEqual(set(a), set(b))
            self.assertTrue(a["accepted"] and b["accepted"])
            self.assertEqual(len(a["ticket"]), len(b["ticket"]))
            queue.put_nowait.assert_called_once_with(("nobody@example.invalid",
                                                    "+48500000333", sms.ticket_key(b["ticket"])))

    def test_provider_approval_must_be_for_requested_verification(self):
        sid = "VE" + "2"*32
        with patch.object(sms, "provider", return_value={"status": "approved", "sid": sid}):
            sms.check("reset", sid, "123456")
            with self.assertRaises(PermissionError):
                sms.check("reset", "VE" + "3"*32, "123456")
        with patch.object(sms, "provider", return_value={"status": "pending", "sid": sid}):
            with self.assertRaises(PermissionError):
                sms.check("reset", sid, "123456")


@unittest.skipUnless(os.getenv("ACADEMY_TEST_DISPOSABLE_DB") == "true", "requires disposable test DB")
class SMSIntegration(unittest.TestCase):
    def test_confirm_then_reset_same_student_without_disabling_mfa(self):
        email = f"sms-{uuid4().hex}@example.invalid"
        old, new = "synthetic-old-password", "synthetic-new-password"
        phone = "+48500000333"
        student = accounts.register(email, old, "Synthetic", "Student")
        try:
            token = accounts.login(email, old)
            cfg = accounts.mfa_begin(token, old)
            with patch("mfa.time.time", return_value=6000):
                backups = accounts.mfa_confirm(token, old, code_at(cfg["secret"], 200))["recovery_codes"]
            token = accounts.login(email, old, backups[0])
            with patch.dict(os.environ, ENV), patch.object(sms,"start", side_effect=["VE"+"0"*32,"VE"+"1"*32]) as send, patch.object(sms,"check",wraps=sms.check) as checked, patch.object(sms,"provider") as provider:
                provider.side_effect = lambda purpose, action, fields: {
                    "status": "approved", "sid": fields["VerificationSid"]}
                self.assertTrue(sms.configured())
                self.assertFalse(sms.status(token)["verified"])
                ticket = sms.secrets.token_urlsafe(32)
                hashed = sms.ticket_key(ticket)
                sms.issue_reset(email, phone, hashed)
                send.assert_not_called()
                with self.assertRaises(PermissionError):
                    sms.enroll(token, {"phone": phone, "password": old})
                sms.enroll(token, {"phone": phone, "password": old, "mfa_code": backups[1]})
                self.assertTrue(sms.confirm(token, "123456")["verified"])
                self.assertTrue(sms.status(token)["verified"])
                sms.issue_reset(email, phone, hashed)
                self.assertEqual(send.call_count, 1)
                with transaction() as cur:
                    cur.execute("UPDATE student_sms_recovery SET recovery_ready=now()-interval '1 minute' WHERE student_id=%s", (student,))
                sms.issue_reset(email, "+48500000334", hashed)
                self.assertEqual(send.call_count, 1)
                sms.issue_reset(email, phone, hashed)
                sms.issue_reset(email, phone, hashed)
                self.assertEqual(send.call_count, 2)
                payload = {"ticket": ticket, "code": "123456", "new_password": new}
                with self.assertRaises(PermissionError):
                    sms.reset(payload)
                self.assertEqual(checked.call_count, 1)
                self.assertEqual(accounts.authenticate(token), student)
                self.assertTrue(sms.reset(payload | {"mfa_code": backups[2]})["changed"])
                self.assertIsNone(accounts.authenticate(token))
                with self.assertRaises(PermissionError):
                    sms.reset(payload | {"mfa_code": backups[3]})
                with self.assertRaises(ValueError):
                    accounts.login(email, old, backups[3])
                with self.assertRaises(PermissionError):
                    accounts.login(email, new)
                fresh = accounts.login(email, new, backups[3])
                self.assertEqual(accounts.authenticate(fresh), student)
                self.assertTrue(accounts.mfa_status(fresh)["enabled"])
        finally:
            with transaction() as cur:
                cur.execute("DELETE FROM students WHERE id=%s", (student,))
                cur.execute("DELETE FROM sms_recovery_budget")
                cur.execute("DELETE FROM sms_recovery_destination_limits")
