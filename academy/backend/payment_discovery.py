import os
from native_sol import mainnet_ready,rpc_call,decode58
from accounts import authenticate
from database import transaction
from settlement import settle

def discover(token, invoice):
    if os.getenv("ACADEMY_PAYMENTS_ENABLED")!="true" or os.getenv("ACADEMY_CHECKOUT_READY")!="true":
        raise PermissionError("Payments closed")
    student=authenticate(token)
    if student is None:
        raise PermissionError("Authentication required")
    with transaction() as cur:
        cur.execute("SELECT reference,signature,plan FROM payment_invoices WHERE id=%s AND student_id=%s",(invoice,student))
        row=cur.fetchone()
    if not row:
        raise ValueError("Invoice not found")
    reference,signature,plan=row
    if signature:
        return {"paid":True,"plan":plan}
    if len(decode58(reference))!=32 or not mainnet_ready():
        raise RuntimeError("Payment network unavailable")
    entries=rpc_call("getSignaturesForAddress",[reference,{"commitment":"finalized","limit":10}],8)
    if not isinstance(entries,list):raise RuntimeError("Payment network unavailable")
    for item in entries[:10]:
        if not isinstance(item,dict) or item.get("err") is not None:continue
        sig=item.get("signature")
        try:
            if len(decode58(sig))!=64:continue
            return settle(token,invoice,sig)
        except ValueError:
            continue
    return {"paid":False,"status":"pending"}
