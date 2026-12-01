"""Owner-controlled 0.001 SOL compatibility test. No signing, custody or enrollment."""
from datetime import datetime,timezone,timedelta
from uuid import uuid4,UUID
from urllib.parse import urlencode
from database import transaction
from partners import owner
from checkout import reference_key
from native_sol import inspect_sol,mainnet_ready,decode58,rpc_call
from payment_policy import TREASURY

AMOUNT=1000000
class PilotMismatch(ValueError):
    def __init__(self,code):
        self.code=code
        super().__init__(code)
def payload(row,now):
    if not row:return {"pilot":None}
    identifier,reference,recipient,created,expiry,signature,verified,late=row
    status="verified" if verified else "active" if now<expiry else "expired"
    out={"id":str(identifier),"amount_atomic":AMOUNT,"asset":"SOL","recipient":recipient,
         "status":status,"created_at":created.isoformat(),"expires_at":expiry.isoformat(),
         "signature":signature,"verified_at":verified.isoformat() if verified else None,"verified_late":late}
    if status=="active" and recipient==TREASURY:
        out["url"]="solana:"+recipient+"?"+urlencode({"amount":"0.001","reference":reference,
                   "label":"Zer0Life Academy owner test","message":"Real SOL test; no course purchase"})
    return {"pilot":out}

def latest(cur,sid):
    cur.execute("""SELECT id,reference,recipient,created_at,expires_at,signature,verified_at,verified_late
        FROM sol_owner_pilot WHERE owner_id=%s ORDER BY created_at DESC LIMIT 1""",(sid,))
    return cur.fetchone()

def status(token):
    sid=owner(token)
    with transaction() as cur:
        row=latest(cur,sid)
        result=payload(row,datetime.now(timezone.utc))
        if row:
            cur.execute("SELECT signature,acknowledged_at FROM sol_owner_receipt_note WHERE pilot_id=%s",(row[0],))
            note=cur.fetchone()
            if note:result["receipt_note"]={"signature":note[0],"acknowledged_at":note[1].isoformat(),"status":"received_unmatched"}
        return result

def create(token,consent):
    sid=owner(token)
    if consent is not True:raise ValueError("Explicit real payment test consent required")
    if not mainnet_ready():raise RuntimeError("Mainnet RPC unavailable")
    with transaction() as cur:
        cur.execute("SELECT id FROM students WHERE id=%s FOR UPDATE",(sid,))
        if not cur.fetchone():raise PermissionError("Owner unavailable")
        now=datetime.now(timezone.utc)
        row=latest(cur,sid)
        if row:
            cur.execute("SELECT signature,acknowledged_at FROM sol_owner_receipt_note WHERE pilot_id=%s",(row[0],))
            note=cur.fetchone()
            if note:return {**payload(row,now),"receipt_note":{"signature":note[0],"acknowledged_at":note[1].isoformat(),"status":"received_unmatched"}}
            if row[6] or now<row[4]:return payload(row,now)
            if now<row[3]+timedelta(days=1):raise ValueError("One test invoice per 24 hours")
        identifier=str(uuid4());ref=reference_key()
        cur.execute("""INSERT INTO sol_owner_pilot(id,owner_id,reference,recipient,amount_atomic,created_at,expires_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            RETURNING id,reference,recipient,created_at,expires_at,signature,verified_at,verified_late""",
            (identifier,sid,ref,TREASURY,AMOUNT,now,now+timedelta(minutes=5)))
        return payload(cur.fetchone(),now)

def confirm(token,identifier,signature):
    sid=owner(token)
    try:identifier=str(UUID(identifier))
    except (ValueError,TypeError,AttributeError):raise ValueError("Invalid pilot")
    try:valid=len(decode58(signature))==64
    except (ValueError,TypeError):valid=False
    if not valid:raise PilotMismatch("invalid_signature")
    with transaction() as cur:
        cur.execute("""SELECT id,reference,recipient,created_at,expires_at,signature,verified_at,verified_late
            FROM sol_owner_pilot WHERE owner_id=%s AND id=%s""",(sid,identifier))
        row=cur.fetchone()
    if not row:raise PermissionError("Pilot unavailable")
    if row[5]:
        if row[5]!=signature:raise ValueError("Pilot already verified")
        return payload(row,datetime.now(timezone.utc))
    if row[2]!=TREASURY:raise PilotMismatch("wrong_recipient")
    reason=inspect_sol(signature,AMOUNT,row[1],row[3],row[4])
    late=False
    if reason=="outside_invoice_window":
        # Owner pilot only: recover a genuine transfer made up to 24h after expiry.
        # Ordinary course/marketplace deadlines remain unchanged.
        reason=inspect_sol(signature,AMOUNT,row[1],row[3],row[4]+timedelta(hours=24))
        late=reason=="verified"
    if reason!="verified":
        print("SOL pilot verification: "+reason,flush=True)
        raise PilotMismatch(reason)
    return store_verified(sid,row,signature,late)

def store_verified(sid,row,signature,late):
    identifier=str(row[0])
    with transaction() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",("academy:payment:"+signature,))
        cur.execute("""SELECT id,reference,recipient,created_at,expires_at,signature,verified_at,verified_late
            FROM sol_owner_pilot WHERE owner_id=%s AND id=%s FOR UPDATE""",(sid,identifier))
        current=cur.fetchone()
        if not current or current[:5]!=row[:5]:raise PermissionError("Pilot unavailable or changed")
        if current[5]:
            if current[5]!=signature:raise ValueError("Pilot already verified")
            return payload(current,datetime.now(timezone.utc))
        cur.execute("SELECT 1 FROM sol_owner_receipt_note WHERE pilot_id=%s",(identifier,))
        if cur.fetchone():raise ValueError("Unmatched receipt already acknowledged")
        cur.execute("""SELECT 1 FROM payment_invoices WHERE signature=%s
            UNION ALL SELECT 1 FROM academy_job_payments WHERE signature=%s
            UNION ALL SELECT 1 FROM sol_owner_pilot WHERE signature=%s
            UNION ALL SELECT 1 FROM sol_owner_receipt_note WHERE signature=%s LIMIT 1""",(signature,signature,signature,signature))
        if cur.fetchone():raise ValueError("Signature already used")
        cur.execute("""UPDATE sol_owner_pilot SET signature=%s,verified_at=now(),verified_late=%s WHERE id=%s
            RETURNING id,reference,recipient,created_at,expires_at,signature,verified_at,verified_late""",(signature,late,identifier))
        result=payload(cur.fetchone(),datetime.now(timezone.utc))
        print("SOL pilot verification: "+("verified_late" if late else "verified"),flush=True)
        return result

def release_evidence():
    """Only boolean evidence, scoped to current configured owners and treasury."""
    import os
    if os.getenv("ACADEMY_ADMIN_ENABLED")!="true":return False
    ids=[int(x.strip()) for x in os.getenv("ACADEMY_PARTNER_ADMIN_IDS","").split(",")
         if x.strip().isascii() and x.strip().isdigit() and 0<int(x.strip())<2**63]
    if not ids:return False
    with transaction() as cur:
        cur.execute("""SELECT EXISTS (SELECT 1 FROM sol_owner_pilot
            WHERE owner_id=ANY(%s) AND recipient=%s AND signature IS NOT NULL AND verified_at IS NOT NULL)""",(ids,TREASURY))
        return bool(cur.fetchone()[0])

def discover(token):
    """Recover a transfer by the original reference, never initiate a new transfer."""
    sid=owner(token)
    current=status(token)
    if current.get("receipt_note") or not current.get("pilot") or current["pilot"]["status"]=="verified":
        return current
    with transaction() as cur:row=latest(cur,sid)
    if not row:return {"pilot":None}
    now=datetime.now(timezone.utc)
    if row[5]:return payload(row,now)
    if row[2]!=TREASURY or not mainnet_ready():raise RuntimeError("Mainnet verification unavailable")
    entries=rpc_call("getSignaturesForAddress",[row[1],{"commitment":"finalized","limit":10}])
    if not isinstance(entries,list):raise RuntimeError("RPC unavailable")
    for item in entries[:10]:
        if not isinstance(item,dict) or item.get("err") is not None:continue
        sig=item.get("signature")
        if not isinstance(sig,str):continue
        try:return confirm(token,str(row[0]),sig)
        except ValueError:continue
    return {**payload(row,now),"discovery":"not_verified"}

def audit_configured_transfer():
    """Read-only operator-requested lookup. Never logs a signature or writes a payment."""
    import os
    from native_sol import match_reason
    sig=os.getenv("ACADEMY_SOL_PILOT_AUDIT_SIGNATURE","").strip()
    if not sig:return
    try:
        if len(decode58(sig))!=64:
            print("SOL supplied transfer audit: invalid_signature",flush=True);return
        if not mainnet_ready():
            print("SOL supplied transfer audit: mainnet_unavailable",flush=True);return
        tx=rpc_call("getTransaction",[sig,{"encoding":"json","commitment":"finalized","maxSupportedTransactionVersion":0}],15)
        if tx is None:
            print("SOL supplied transfer audit: not_finalized_or_missing",flush=True);return
        ids=[int(x.strip()) for x in os.getenv("ACADEMY_PARTNER_ADMIN_IDS","").split(",")
             if x.strip().isascii() and x.strip().isdigit() and 0<int(x.strip())<2**63]
        with transaction() as cur:
            cur.execute("""SELECT reference,created_at,expires_at FROM sol_owner_pilot
                WHERE owner_id=ANY(%s) AND recipient=%s
                ORDER BY created_at DESC LIMIT 10""",(ids,TREASURY))
            rows=cur.fetchall()
        if not rows:
            print("SOL supplied transfer audit: no_owner_pilot",flush=True);return
        reasons=[pilot_match_reason(tx,sig,ref,created,expiry) for ref,created,expiry in rows]
        print("SOL supplied transfer audit: "+("verified" if "verified" in reasons else ",".join(sorted(set(reasons)))),flush=True)
        # Separate factual receipt from the invoice-reference match.
        try:
            meta=tx["meta"];message=tx["transaction"]["message"]
            loaded=meta.get("loadedAddresses") or {}
            keys=message["accountKeys"]+loaded.get("writable",[])+loaded.get("readonly",[])
            recipient_index=keys.index(TREASURY)
            received=meta["postBalances"][recipient_index]-meta["preBalances"][recipient_index]
            receipt_ok=(meta["err"] is None and tx["transaction"]["signatures"][0]==sig and received==AMOUNT)
            stamp=tx["blockTime"]
            timing="before" if all(stamp<int(created.timestamp()) for _,created,_ in rows) else "after" if all(stamp>int(expiry.timestamp()) for _,_,expiry in rows) else "mixed_or_within"
            print("SOL supplied transfer details: receipt="+("exact" if receipt_ok else "not_exact")+
                  " reference="+("present" if any(ref in keys for ref,_,_ in rows) else "absent")+
                  " timing="+timing,flush=True)
        except (ValueError,TypeError,KeyError,IndexError,AttributeError):
            pass
    except Exception:
        print("SOL supplied transfer audit: unavailable",flush=True)

def pilot_match_reason(tx,sig,ref,created,expiry):
    from native_sol import match_reason
    reason=match_reason(tx,sig,AMOUNT,ref,created,expiry)
    if reason=="outside_invoice_window":
        extended=match_reason(tx,sig,AMOUNT,ref,created,expiry+timedelta(hours=24))
        return "verified_late" if extended=="verified" else extended
    return reason

def receipt(token,signature):
    """Owner-only read-only receipt inquiry, not evidence of invoice settlement."""
    sid=owner(token)
    try:valid=len(decode58(signature))==64
    except (ValueError,TypeError):valid=False
    if not valid:raise PilotMismatch("invalid_signature")
    with transaction() as cur:row=latest(cur,sid)
    if not row:raise PermissionError("Pilot unavailable")
    if row[2]!=TREASURY or not mainnet_ready():raise RuntimeError("Mainnet verification unavailable")
    tx=rpc_call("getTransaction",[signature,{"encoding":"json","commitment":"finalized","maxSupportedTransactionVersion":0}],15)
    result={"pilot_id":str(row[0]),"finalized":False,"exact_receipt":False,"reference_present":False,
            "invoice_match":False,"recorded":row[5]==signature and row[6] is not None}
    if not tx:return result
    try:
        meta=tx["meta"];message=tx["transaction"]["message"]
        if tx["transaction"]["signatures"][0]!=signature:return result
        result["finalized"]=True
        if meta["err"] is not None:return result
        loaded=meta.get("loadedAddresses") or {}
        keys=message["accountKeys"]+loaded.get("writable",[])+loaded.get("readonly",[])
        result["reference_present"]=row[1] in keys
        if type(tx.get("blockTime")) is int:
            stamp=tx["blockTime"]
            result["timing"]="before" if stamp<int(row[3].timestamp()) else "after" if stamp>int(row[4].timestamp()) else "within"
        if TREASURY in keys:
            i=keys.index(TREASURY)
            result["exact_receipt"]=meta["postBalances"][i]-meta["preBalances"][i]==AMOUNT
        reason=pilot_match_reason(tx,signature,row[1],row[3],row[4])
        result["invoice_match"]=reason in ("verified","verified_late")
        result["reason"]=reason
    except (KeyError,ValueError,TypeError,IndexError,AttributeError):
        return {"finalized":False,"exact_receipt":False,"reference_present":False,"invoice_match":False,"recorded":False}
    return result

def acknowledge_receipt(token,signature,consent):
    """Record an owner-acknowledged, exact but unmatched receipt, never a settlement."""
    sid=owner(token)
    if consent is not True:raise ValueError("Explicit acknowledgement required")
    with transaction() as cur:row=latest(cur,sid)
    if not row or row[5]:raise ValueError("No outstanding owner pilot")
    # Recheck on-chain; never accept client-reported success.
    result=receipt(token,signature)
    if not (result.get("pilot_id")==str(row[0]) and result.get("finalized") and result.get("exact_receipt")
            and result.get("reference_present") is False
            and result.get("timing") in ("within","after")
            and result.get("reason")=="missing_reference"):
        raise ValueError("Unmatched receipt not eligible")
    with transaction() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",("academy:payment:"+signature,))
        cur.execute("SELECT id,signature FROM sol_owner_pilot WHERE id=%s AND owner_id=%s FOR UPDATE",(row[0],sid))
        current=cur.fetchone()
        if not current or current[1]:raise ValueError("Pilot changed")
        cur.execute("SELECT signature FROM sol_owner_receipt_note WHERE pilot_id=%s",(row[0],))
        previous=cur.fetchone()
        if previous and previous[0]!=signature:raise ValueError("Receipt already acknowledged")
        if not previous:
            cur.execute("""SELECT 1 FROM payment_invoices WHERE signature=%s
                UNION ALL SELECT 1 FROM academy_job_payments WHERE signature=%s
                UNION ALL SELECT 1 FROM sol_owner_pilot WHERE signature=%s
                UNION ALL SELECT 1 FROM sol_owner_receipt_note WHERE signature=%s LIMIT 1""",(signature,signature,signature,signature))
            if cur.fetchone():raise ValueError("Signature already used")
            cur.execute("INSERT INTO sol_owner_receipt_note(pilot_id,signature) VALUES (%s,%s)",(row[0],signature))
    result=status(token)
    print("SOL owner receipt acknowledgement: recorded",flush=True)
    return result

def qr_matrix(url):
    """Render the complete Solana Pay URI locally, without an external QR service."""
    import qrcode
    qr=qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,border=4,box_size=1)
    qr.add_data(url)
    qr.make(fit=True)
    return [[int(cell) for cell in line] for line in qr.get_matrix()]

def wallet_qr(token,identifier):
    """No new invoice, no signature, no funds movement. Active owner invoice only."""
    data=status(token)
    p=data.get("pilot")
    if data.get("receipt_note") or not p or p["id"]!=identifier or p["status"]!="active" or not p.get("url"):
        raise ValueError("No active owner pilot")
    return {"matrix":qr_matrix(p["url"]),"expires_at":p["expires_at"]}
