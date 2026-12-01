import os
import unittest
import uuid
from contextlib import contextmanager
from unittest.mock import patch
import accounts
import checkout
from database import transaction

@unittest.skipUnless(os.getenv("ACADEMY_DATABASE_URL"),"Database not configured")
class CheckoutIntegration(unittest.TestCase):
    def test_invoice_recovery(self):
        class Rollback(Exception): pass
        try:
            with transaction() as cur:
                @contextmanager
                def shared():
                    yield cur
                with patch.object(accounts,"transaction",shared), patch.object(checkout,"transaction",shared), patch.dict(os.environ,{"ACADEMY_PAYMENTS_ENABLED":"true","ACADEMY_CHECKOUT_READY":"true"}):
                    email=f"checkout-{uuid.uuid4().hex}@example.invalid"
                    password="Test-only-"+uuid.uuid4().hex
                    student=accounts.register(email,password)
                    token=accounts.login(email,password)
                    with patch.dict(os.environ,{"ACADEMY_CHECKOUT_READY":"false"}):
                        with self.assertRaises(PermissionError):
                            checkout.create_invoice(token,"starter")
                        self.assertIsNone(checkout.active_invoice(token)["invoice"])
                    invoice=checkout.create_invoice(token,"starter")
                    self.assertEqual(invoice["amount_atomic"],199000000)
                    self.assertTrue(invoice["url"].startswith("solana:"))
                    self.assertEqual(checkout.active_invoice(token)["invoice"],invoice)
                    # Recovery must never silently reconstruct a URL for a different stored recipient.
                    from unittest.mock import Mock
                    from datetime import datetime,timezone
                    with patch.object(checkout,"transaction") as mocked_transaction:
                        fake=Mock()
                        mocked_transaction.return_value.__enter__.return_value=fake
                        fake.fetchone.return_value=(invoice["id"],"starter","1"*32,199000000,datetime.now(timezone.utc),"USDC",None,None,"1"*32)
                        with patch.object(checkout,"authenticate",return_value=student):
                            with self.assertRaisesRegex(ValueError,"USDC invoice requires support"):
                                checkout.active_invoice(token)
                    # Existing invoices remain recoverable even when new issuance is closed.
                    with patch.dict(os.environ,{"ACADEMY_CHECKOUT_READY":"false"}):
                        self.assertEqual(checkout.active_invoice(token)["invoice"],invoice)
                        with self.assertRaises(PermissionError):
                            checkout.create_invoice(token,"pro")
                    with self.assertRaises(ValueError):
                        checkout.create_invoice(token,"vip")
                    cur.execute("DELETE FROM payment_invoices WHERE student_id=%s",(student,))
                    code=uuid.uuid4().hex[:24]
                    cur.execute("INSERT INTO referral_codes(student_id,code) VALUES (%s,%s)",(student,code))
                    invited=accounts.register("invite-"+email,password,referral=code)
                    self.assertEqual(checkout.prices(token)["discount_percent"],0)
                    cur.execute("INSERT INTO enrollments(student_id,plan,paid_at,payment_signature) VALUES (%s,%s,now(),%s)",(invited,"starter","test-"+uuid.uuid4().hex))
                    self.assertEqual(checkout.prices(token)["discount_percent"],5)
                    discounted=checkout.create_invoice(token,"starter")
                    self.assertEqual(discounted["amount_atomic"],189050000)
                    self.assertIn("amount=189.05",discounted["url"])
                    self.assertEqual(checkout.active_invoice(token)["invoice"],discounted)
                    self.assertEqual(checkout.history(token)["items"][0]["id"],discounted["id"])
                    cur.execute("UPDATE payment_invoices SET expires_at=now()-interval '1 second',created_at=now()-interval '20 minutes' WHERE id=%s",(discounted["id"],))
                    self.assertIsNone(checkout.active_invoice(token)["invoice"])
                    self.assertEqual(checkout.history(token)["items"][0]["status"],"expired")
                    stranger=accounts.login("invite-"+email,password)
                    self.assertEqual(checkout.history(stranger)["items"],[])
                    with self.assertRaises(PermissionError): checkout.history(None)
                    from founder import report
                    summary=report(cur,7)
                    self.assertEqual(len(summary["period"]["series"]),7)
                    self.assertIn("unpaid_reserve_atomic",summary["alltime"])
                    # Exercise staged SOL checkout with fake market observations, no funds or RPC.
                    from datetime import datetime,timezone
                    import settlement
                    with self.assertRaises(PermissionError):
                        checkout.create_invoice(token,"starter","SOL")
                    stamp=datetime.now(timezone.utc)
                    with patch.object(checkout,"sol_issuance_ready",return_value=True),patch.object(checkout,"invoice_observations",return_value=[("a","100",stamp),("b","100",stamp)]):
                        sol=checkout.create_invoice(token,"starter","SOL")
                    sol_id=sol["id"]
                    self.assertEqual(sol["asset"],"SOL")
                    self.assertIn("amount=1.8905",sol["url"])
                    self.assertNotIn("spl-token",sol["url"])
                    self.assertEqual(checkout.active_invoice(token)["invoice"],sol)
                    self.assertIsNone(checkout.active_invoice(stranger)["invoice"])
                    cur.execute("SELECT asset,amount_atomic,received_atomic FROM course_payment_accounting WHERE id=%s",(sol_id,))
                    self.assertEqual(cur.fetchone(),("SOL",189050000,1890500000))
                    sol_item=next(i for i in checkout.history(token)["items"] if i["id"]==sol_id)
                    self.assertEqual(sol_item["asset"],"SOL")
                    self.assertEqual(sol_item["amount_atomic"],"1890500000")
                    self.assertEqual(sol_item["usdc_equivalent_atomic"],"189050000")
                    self.assertEqual(checkout.history(stranger)["items"],[])
                    from psycopg.errors import CheckViolation
                    with self.assertRaises(CheckViolation):
                        with cur.connection.transaction():
                            cur.execute("UPDATE payment_invoices SET amount_atomic=1 WHERE id=%s",(sol_id,))
                    with self.assertRaises(CheckViolation):
                        with cur.connection.transaction():
                            cur.execute("UPDATE payment_invoices SET expires_at=sol_quoted_at+interval '10 minutes' WHERE id=%s",(sol_id,))
                    with self.assertRaises(CheckViolation):
                        with cur.connection.transaction():
                            cur.execute("UPDATE payment_invoices SET sol_quote_rate=NULL WHERE id=%s",(sol_id,))
                    sig="synthetic-sol-"+uuid.uuid4().hex
                    with patch.object(settlement,"transaction",shared),patch.object(settlement,"verify_sol",return_value=False):
                        with self.assertRaises(ValueError):settlement.settle(token,sol_id,sig)
                    with patch.object(settlement,"transaction",shared),patch.object(settlement,"verify_sol",return_value=True) as verify:
                        with self.assertRaises(ValueError):settlement.settle(stranger,sol_id,sig)
                        self.assertTrue(settlement.settle(token,sol_id,sig)["paid"])
                        self.assertTrue(settlement.settle(token,sol_id,sig)["paid"])
                        self.assertEqual(verify.call_count,1)
                    self.assertEqual(checkout.history(token)["items"][0]["status"],"paid")
                    cur.execute("SELECT plan,paid_at IS NOT NULL FROM enrollments WHERE student_id=%s",(student,))
                    self.assertEqual(cur.fetchone(),("starter",True))
                    # Isolated owner pilot; all mutations rolled back and RPC mocked.
                    import sol_owner_pilot as pilot
                    with patch.object(pilot,"owner",side_effect=PermissionError("Owner only")),patch.object(pilot,"mainnet_ready") as rpc:
                        with self.assertRaises(PermissionError):pilot.create(stranger,True)
                        rpc.assert_not_called()
                    with patch.object(pilot,"owner",return_value=student),patch.object(pilot,"transaction",shared),patch.object(pilot,"mainnet_ready",return_value=True),patch.object(pilot,"inspect_sol",side_effect=["outside_invoice_window","verified"]) as verify:
                        with self.assertRaises(ValueError):pilot.create(token,False)
                        before=report(cur,7)["alltime"]["gross_atomic"]
                        test=pilot.create(token,True)["pilot"]
                        self.assertEqual(test["amount_atomic"],1000000)
                        self.assertIn("amount=0.001",test["url"])
                        self.assertEqual(pilot.create(token,True)["pilot"]["id"],test["id"])
                        sig="1"*64
                        with patch.object(pilot,"inspect_sol",return_value="missing_reference"):
                            with self.assertRaises(ValueError):pilot.confirm(token,test["id"],sig)
                        with patch.object(pilot,"rpc_call",return_value=[{"signature":sig,"err":None}]) as discover_rpc:
                            done=pilot.discover(token)["pilot"]
                            discover_rpc.assert_called_once()
                        with patch.dict(os.environ,{"ACADEMY_ADMIN_ENABLED":"true","ACADEMY_PARTNER_ADMIN_IDS":str(student)}):
                            self.assertTrue(pilot.release_evidence())
                        with patch.dict(os.environ,{"ACADEMY_ADMIN_ENABLED":"false"}):
                            self.assertFalse(pilot.release_evidence())
                        self.assertEqual(done["status"],"verified")
                        self.assertTrue(done["verified_late"])
                        self.assertNotIn("url",done)
                        self.assertEqual(pilot.confirm(token,test["id"],sig)["pilot"],done)
                        self.assertEqual(verify.call_count,2)
                        from datetime import timedelta
                        self.assertEqual(verify.call_args_list[1].args[4]-verify.call_args_list[0].args[4],timedelta(hours=24))
                        self.assertEqual(report(cur,7)["alltime"]["gross_atomic"],before)
                        self.assertEqual(pilot.create(token,True)["pilot"]["status"],"verified")
                        self.assertEqual(len(checkout.history(token)["items"]),2)
                    # A second fixture owner acknowledges an unmatched exact receipt.
                    with patch.object(pilot,"owner",return_value=invited),patch.object(pilot,"transaction",shared),patch.object(pilot,"mainnet_ready",return_value=True):
                        test2=pilot.create(stranger,True)["pilot"]
                        receipt_sig="2"+"1"*86
                        evidence={"pilot_id":test2["id"],"finalized":True,"exact_receipt":True,"reference_present":False,"timing":"after","reason":"missing_reference"}
                        before=report(cur,7)["alltime"]["gross_atomic"]
                        with patch.object(pilot,"receipt",return_value=evidence):
                            with self.assertRaises(ValueError):pilot.acknowledge_receipt(stranger,receipt_sig,False)
                            result=pilot.acknowledge_receipt(stranger,receipt_sig,True)
                            self.assertEqual(result["receipt_note"]["status"],"received_unmatched")
                            self.assertEqual(result["receipt_note"]["signature"],receipt_sig)
                            self.assertNotEqual(result["pilot"]["status"],"verified")
                            self.assertEqual(pilot.acknowledge_receipt(stranger,receipt_sig,True),result)
                        with patch.dict(os.environ,{"ACADEMY_ADMIN_ENABLED":"true","ACADEMY_PARTNER_ADMIN_IDS":str(invited)}):
                            self.assertFalse(pilot.release_evidence())
                        self.assertEqual(report(cur,7)["alltime"]["gross_atomic"],before)
                        self.assertEqual(pilot.create(stranger,True)["receipt_note"],result["receipt_note"])
                        with patch.object(pilot,"rpc_call") as rpc:
                            self.assertEqual(pilot.discover(stranger)["receipt_note"],result["receipt_note"])
                            rpc.assert_not_called()




                raise Rollback()
        except Rollback:
            pass
