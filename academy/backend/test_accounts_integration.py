import os
import unittest
import uuid
from unittest.mock import patch
from contextlib import contextmanager
from cryptography.fernet import Fernet
import accounts
from database import transaction

@unittest.skipUnless(os.getenv("ACADEMY_DATABASE_URL"),"Database not configured")
class AccountIntegration(unittest.TestCase):
    @patch.dict(os.environ, {'ACADEMY_SECURITY_WRITE_V2':'true', 'ACADEMY_MFA_ENCRYPTION_KEY':Fernet.generate_key().decode('ascii')})
    def test_registration_login_logout(self):
        class Rollback(Exception): pass
        email=f"test-{uuid.uuid4().hex}@example.invalid"
        password="Test-only-"+uuid.uuid4().hex
        try:
            with transaction() as cur:
                @contextmanager
                def shared():
                    yield cur
                with patch.object(accounts,"transaction",shared):
                    from registration_validation import validate
                    valid={"email":email,"password":password,"first_name":"  Test  ","last_name":"Student"}
                    for key,value in (("first_name"," "),("last_name",None),("email","invalid"),("password","short"),("referral","bad")):
                        self.assertEqual(validate(dict(valid,**{key:value}))[1],key)
                    values,error=validate(valid)
                    self.assertIsNone(error)
                    self.assertEqual(values["first_name"],"Test")
                    student=accounts.register(**values)
                    from referrals import attribute,normalize
                    code=uuid.uuid4().hex[:24]
                    cur.execute("INSERT INTO referral_codes(student_id,code) VALUES (%s,%s)",(student,code))
                    invited=accounts.register("invite-"+email,password,referral=code)
                    cur.execute("SELECT referrer_id FROM referrals WHERE student_id=%s",(invited,))
                    self.assertEqual(cur.fetchone()[0],student)
                    from network_admin import query
                    branch=query(cur,parent=student)
                    self.assertEqual([x["id"] for x in branch["items"]],[invited])
                    self.assertEqual(branch["items"][0]["parent_id"],student)
                    self.assertEqual(query(cur,search="invite-"+email)["items"][0]["id"],invited)
                    attribute(cur,student,code)
                    cur.execute("SELECT count(*) FROM referrals WHERE student_id=%s",(student,))
                    self.assertEqual(cur.fetchone()[0],0)
                    with self.assertRaises(ValueError): normalize("invalid")
                    with self.assertRaises(ValueError):
                        accounts.register(email,password)
                    with self.assertRaises(ValueError):
                        accounts.login(email,"wrong-password")
                    token=accounts.login(email,password)
                    self.assertEqual(accounts.authenticate(token),student)
                    info=accounts.profile(token)
                    self.assertEqual(info["name"],"Test Student")
                    self.assertIsNone(info["badge"])
                    handle_token=accounts.login("@"+info["username"],password)
                    self.assertEqual(accounts.authenticate(handle_token),student)
                    accounts.logout(handle_token)
                    from admin import directory_query
                    rows=directory_query(cur,{"search":info["username"]})["items"]
                    self.assertEqual([x["id"] for x in rows],[student])
                    self.assertIsNone(rows[0]["purchase_atomic"])
                    other=accounts.login(email,password)
                    with self.assertRaises(PermissionError): accounts.change_password(token,"incorrect-password",password+"new")
                    self.assertEqual(accounts.authenticate(token),student)
                    self.assertTrue(accounts.change_password(token,password,password+"new")["changed"])
                    self.assertIsNone(accounts.authenticate(token))
                    self.assertIsNone(accounts.authenticate(other))
                    with self.assertRaises(ValueError): accounts.login(email,password)
                    fresh=accounts.login(email,password+"new")
                    self.assertEqual(accounts.authenticate(fresh),student)
                    from mfa import code_at
                    from time import time
                    setup=accounts.mfa_begin(fresh,password+"new")
                    counter=int(time())//30
                    with patch("mfa.time.time",return_value=counter*30):
                        enabled=accounts.mfa_confirm(fresh,password+"new",code_at(setup["secret"],counter))
                        cur.execute("SELECT secret FROM student_mfa WHERE student_id=%s",(student,))
                        self.assertTrue(cur.fetchone()[0].startswith("fernet-v1:"))
                        self.assertIsNone(accounts.authenticate(fresh))
                        with self.assertRaises(PermissionError): accounts.login(email,password+"new")
                        with self.assertRaises(PermissionError): accounts.login(email,password+"new",code_at(setup["secret"],counter))
                        # Simulate a pre-upgrade account without changing the authenticator.
                        cur.execute("UPDATE student_mfa SET secret=%s WHERE student_id=%s",(setup["secret"],student))
                        recovered=accounts.login(email,password+"new",enabled["recovery_codes"][0])
                        cur.execute("SELECT secret FROM student_mfa WHERE student_id=%s",(student,))
                        self.assertTrue(cur.fetchone()[0].startswith("fernet-v1:"))
                        self.assertEqual(accounts.mfa_status(recovered)["recovery_remaining"],7)
                        with self.assertRaises(PermissionError): accounts.login(email,password+"new",enabled["recovery_codes"][0])
                        self.assertFalse(accounts.mfa_disable(recovered,password+"new",enabled["recovery_codes"][1])["enabled"])
                        self.assertIsNone(accounts.authenticate(recovered))
                    fresh=accounts.login(email,password+"new")
                    accounts.logout(fresh)
                    self.assertIsNone(accounts.authenticate(fresh))
                raise Rollback()
        except Rollback:
            pass


class AccessPolicyRegression(unittest.TestCase):
    @patch.dict(os.environ, {"ACADEMY_ADMIN_ENABLED": "true", "ACADEMY_PARTNER_ADMIN_IDS": "81"})
    def test_owner_reports_require_owner_session(self):
        import api

        endpoints = (
            ("GET", "/admin/acquisition"),
            ("GET", "/admin/content"),
            ("GET", "/admin/security"),
            ("GET", "/admin/statistics"),
            ("POST", "/admin/directory"),
            ("POST", "/admin/launch-control"),
            ("POST", "/admin/system-monitor"),
            ("POST", "/admin/payment-support"),
            ("POST", "/admin/privacy"),
            ("POST", "/admin/elite/reviews"),
        )
        with patch.object(api, "ready", return_value=True):
            for sid in (None, 42):
                with patch.object(accounts, "authenticate", return_value=sid):
                    for method, route in endpoints:
                        with self.subTest(sid=sid, route=route):
                            with self.assertRaises(PermissionError):
                                api.dispatch(method, route, {}, "synthetic-session")
                    # This endpoint reports a capability, never owner data.
                    self.assertEqual(api.dispatch("GET", "/admin/network-access", {}, "synthetic-session"),
                                     (200, {"allowed": False}))
            with patch.object(accounts, "authenticate", return_value=81):
                self.assertEqual(api.dispatch("GET", "/admin/network-access", {}, "synthetic-session"),
                                 (200, {"allowed": True}))
                with patch.dict(os.environ, {"ACADEMY_ADMIN_ENABLED": "false"}):
                    self.assertEqual(api.dispatch("GET", "/admin/network-access", {}, "synthetic-session"),
                                     (200, {"allowed": False}))

    def test_support_ticket_access_follows_student_ownership(self):
        from unittest.mock import Mock
        from support_center import access

        cur = Mock()
        own_ticket = (42, "Test-only subject", "account", "open")
        cur.fetchone.return_value = own_ticket
        self.assertEqual(access(cur, 42, 17), own_ticket)
        with self.assertRaises(PermissionError):
            access(cur, 43, 17)
        cur.fetchone.return_value = None
        with self.assertRaises(PermissionError):
            access(cur, 42, 17)

if __name__=="__main__":
    unittest.main()
