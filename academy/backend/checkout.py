import secrets
import os
import uuid
from accounts import authenticate
from database import transaction
from payment_policy import quote,course_amount,PRICES,TREASURY
from native_sol import quote_lamports,payment_url as sol_url
from sol_market_data import invoice_observations
from referrals import discount_eligible
from solana_pay import payment_url

def reference_key():
    alphabet="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    raw=secrets.token_bytes(32)
    n=int.from_bytes(raw,"big")
    out=""
    while n:
        n,i=divmod(n,58)
        out=alphabet[i]+out
    return "1"*(len(raw)-len(raw.lstrip(b"\x00")))+out

def sol_issuance_ready():
    # Explicit release gate: wallet, UI and live-price acceptance tests are still required.
    return False

def create_invoice(token,plan,asset="USDC"):
    student=authenticate(token)
    if student is None:
        raise PermissionError("Authentication required")
    if os.getenv("ACADEMY_CHECKOUT_READY")!="true":
        raise PermissionError("Checkout not ready")
    quote(plan,"USDC")
    if asset not in ("USDC","SOL"): raise ValueError("Unsupported payment asset")
    if asset=="SOL" and not sol_issuance_ready():
        raise PermissionError("SOL checkout not ready")
    observations=invoice_observations() if asset=="SOL" else None
    ref=reference_key()
    invoice=str(uuid.uuid4())
    with transaction() as cur:
        cur.execute("SELECT id FROM students WHERE id=%s FOR UPDATE",(student,))
        cur.execute("SELECT 1 FROM enrollments WHERE student_id=%s AND paid_at IS NOT NULL",(student,))
        if cur.fetchone():
            raise ValueError("Already enrolled")
        cur.execute("SELECT 1 FROM payment_invoices WHERE student_id=%s AND paid_at IS NULL AND expires_at>now()",(student,))
        if cur.fetchone():
            raise ValueError("An active invoice already exists")
        discount=discount_eligible(cur,student)
        if asset=="SOL":
            q=quote_lamports(plan,discount,observations)
            cur.execute("""INSERT INTO payment_invoices
                (id,student_id,plan,asset,amount_atomic,reference,recipient,created_at,expires_at,
                 sol_quote_usdc_atomic,sol_quote_rate,sol_quoted_at)
                VALUES (%s,%s,%s,'SOL',%s,%s,%s,clock_timestamp(),%s,%s,%s,%s)
                RETURNING expires_at""",(invoice,student,plan,q["amount_atomic"],ref,TREASURY,
                q["expires_at"],q["usdc_equivalent_atomic"],q["sol_usdc_rate"],q["quoted_at"]))
            return {"id":invoice,"asset":"SOL","expires_at":cur.fetchone()[0].isoformat(),
                    "url":sol_url(ref,q["amount_atomic"]),"amount_atomic":q["amount_atomic"],
                    "usdc_equivalent_atomic":q["usdc_equivalent_atomic"],"sol_usdc_rate":q["sol_usdc_rate"]}
        q=quote(plan,"USDC",discount)
        cur.execute("INSERT INTO payment_invoices(id,student_id,plan,asset,amount_atomic,reference,recipient,expires_at) VALUES (%s,%s,%s,'USDC',%s,%s,%s,now()+interval '15 minutes') RETURNING expires_at",(invoice,student,plan,q["amount_atomic"],ref,q["recipient"]))
        expiry=cur.fetchone()[0].isoformat()
        return {"id":invoice,"expires_at":expiry,"url":payment_url(plan,ref,q["amount_atomic"]),"amount_atomic":q["amount_atomic"]}

def active_invoice(token):
    student=authenticate(token)
    if student is None:
        raise PermissionError("Authentication required")
    with transaction() as cur:
        cur.execute("SELECT id,plan,reference,amount_atomic,expires_at,asset,sol_quote_usdc_atomic,sol_quote_rate,recipient FROM payment_invoices WHERE student_id=%s AND paid_at IS NULL AND expires_at>now() ORDER BY created_at DESC LIMIT 1",(student,))
        row=cur.fetchone()
    if not row:
        return {"invoice":None}
    invoice,plan,ref,amount,expiry,asset,usd,rate,recipient=row
    if asset=="SOL":
        if usd is None or rate is None or recipient!=TREASURY: raise ValueError("SOL invoice requires support")
        return {"invoice":{"id":str(invoice),"asset":"SOL","url":sol_url(ref,amount),"amount_atomic":amount,
                           "expires_at":expiry.isoformat(),"usdc_equivalent_atomic":usd,"sol_usdc_rate":str(rate)}}
    if asset!="USDC":raise ValueError("Unsupported invoice")
    return {"invoice":{"id":str(invoice),"url":payment_url(plan,ref,amount),"amount_atomic":amount,"expires_at":expiry.isoformat()}}

def prices(token):
    student=authenticate(token)
    if student is None: raise PermissionError("Authentication required")
    with transaction() as cur:
        discount=discount_eligible(cur,student)
    return {"discount_percent":5 if discount else 0,"prices":{p:course_amount(p,discount) for p in PRICES}}

def history(token,offset=0):
    student=authenticate(token)
    if student is None: raise PermissionError("Authentication required")
    if type(offset) is not int or not 0<=offset<=1000000: raise ValueError("Invalid offset")
    with transaction() as cur:
        cur.execute("""SELECT id,plan,asset,amount_atomic,created_at,expires_at,paid_at,signature,
                       CASE WHEN paid_at IS NOT NULL THEN 'paid' WHEN expires_at<=now() THEN 'expired' ELSE 'active' END
                       ,sol_quote_usdc_atomic,sol_quote_rate,sol_quoted_at
                       FROM payment_invoices WHERE student_id=%s ORDER BY created_at DESC,id DESC LIMIT 51 OFFSET %s""",(student,offset))
        rows=cur.fetchall()
    return {"items":[{"id":str(i),"plan":p,"asset":a,"amount_atomic":str(n),"created_at":c.isoformat(),
            "expires_at":e.isoformat(),"paid_at":t.isoformat() if t else None,"signature":sig,"status":status,
            "usdc_equivalent_atomic":str(n if a=="USDC" else usd) if a=="USDC" or usd is not None else None,
            "sol_usdc_rate":str(rate) if rate is not None else None,"quoted_at":qt.isoformat() if qt else None}
            for i,p,a,n,c,e,t,sig,status,usd,rate,qt in rows[:50]],"next_offset":offset+50 if len(rows)>50 else None}
