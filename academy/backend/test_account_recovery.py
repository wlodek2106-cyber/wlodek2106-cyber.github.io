"""Defensive recovery regression with isolated database and mocked mail."""
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

import account_recovery as recovery
import accounts
from database import transaction
from mfa import code_at

@unittest.skipUnless(os.getenv("ACADEMY_TEST_DISPOSABLE_DB") == "true", "requires disposable test DB")
class RecoveryIntegration(unittest.TestCase):
    def test_confirm_mail_reset_with_mfa_and_keep_student(self):
        email = f"synthetic-{uuid4().hex}@example.invalid"
        original, replacement = "synthetic-old-password", "synthetic-new-password"
        sid = accounts.register(email, original, "Synthetic", "Student")
        try:
            token = accounts.login(email, original)
            with patch.dict(os.environ, {"ACADEMY_RECOVERY_ENABLED":"true","ACADEMY_EMAIL_FROM":"test@example.invalid",
                                        "ACADEMY_RESEND_API_KEY":"synthetic-only","ACADEMY_PARTNER_ADMIN_IDS":""}), patch.object(recovery,"send_code") as mail:
                self.assertEqual(recovery.status(token), {"available": True, "verified": False})
                recovery.issue_reset(email)
                mail.assert_not_called()
                cfg = accounts.mfa_begin(token, original)
                with patch("mfa.time.time", return_value=6000):
                    backups = accounts.mfa_confirm(token, original, code_at(cfg["secret"], 200))["recovery_codes"]
                token = accounts.login(email, original, backups[0])
                recovery.enroll(token, original, backups[1])
                target, verify_code, purpose = mail.call_args.args
                self.assertEqual((target,purpose), (email,"verify"))
                self.assertTrue(recovery.verify(token, verify_code)["verified"])
                self.assertTrue(recovery.status(token)["verified"])
                mail.reset_mock()
                recovery.issue_reset(email)
                target, reset_code, purpose = mail.call_args.args
                self.assertEqual((target,purpose), (email,"reset"))
                self.assertNotEqual(reset_code,verify_code)
                recovery.issue_reset(email)
                self.assertEqual(mail.call_count,1)
                with self.assertRaises(PermissionError):
                    recovery.reset(reset_code, replacement, None)
                self.assertEqual(accounts.authenticate(token),sid)
                self.assertEqual(recovery.reset(reset_code, replacement, backups[2]), {"changed":True,"sign_in_required":True})
                self.assertIsNone(accounts.authenticate(token))
                with self.assertRaises(PermissionError):
                    recovery.reset(reset_code, replacement, backups[3])
                with self.assertRaises(ValueError):
                    accounts.login(email, original, backups[3])
                with self.assertRaises(PermissionError):
                    accounts.login(email, replacement)
                fresh = accounts.login(email, replacement, backups[3])
                self.assertEqual(accounts.authenticate(fresh),sid)
                self.assertTrue(accounts.mfa_status(fresh)["enabled"])
                self.assertTrue(recovery.status(fresh)["verified"])
        finally:
            with transaction() as cur:
                cur.execute("DELETE FROM students WHERE id=%s", (sid,))

class RecoveryUnit(unittest.TestCase):
    def test_disabled_without_mail_configuration(self):
        with patch.dict(os.environ, {"ACADEMY_RECOVERY_ENABLED":"true"}, clear=True):
            self.assertEqual(recovery.dispatch("/recovery/availability",{},None),(200,{"available":False}))
            with self.assertRaises(PermissionError):
                recovery.request_reset("test@example.invalid")
    def test_request_response_is_generic_and_only_valid_mail_is_queued(self):
        with patch.object(recovery,"configured",return_value=True), patch.object(recovery,"QUEUE") as queue:
            self.assertEqual(recovery.request_reset("INVALID"),recovery.request_reset("Test@example.invalid"))
            queue.put_nowait.assert_called_once_with("test@example.invalid")
    def test_privileged_accounts_are_not_eligible_even_without_admin_switch(self):
        with patch.dict(os.environ, {"ACADEMY_PARTNER_ADMIN_IDS":"1001, 2002","ACADEMY_ADMIN_ENABLED":"false"}):
            self.assertTrue(recovery.privileged(1001))
            self.assertTrue(recovery.privileged(2002))
            self.assertFalse(recovery.privileged(1003))
