"""Opt-in student recovery. Twilio Verify never authorizes a password change alone."""
import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
from queue import Full, Queue
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from account_recovery import _NoRedirect, active_student, privileged
from accounts import lock_account, verify_mfa
from database import transaction
from security import hash_password, session_digest

QUEUE = Queue(maxsize=30)
PHONE = re.compile(r"\+[1-9][0-9]{7,14}")
SERVICE = re.compile(r"VA[0-9A-Fa-f]{32}")
VERIFY = re.compile(r"VE[0-9A-Fa-f]{32}")
CODE = re.compile(r"[0-9]{6}")
TICKET = re.compile(r"[A-Za-z0-9_-]{43}")


def configured():
    enroll = os.getenv("ACADEMY_SMS_ENROLL_SERVICE", "")
    reset = os.getenv("ACADEMY_SMS_RESET_SERVICE", "")
    return (os.getenv("ACADEMY_SMS_RECOVERY_ENABLED") == "true"
            and bool(SERVICE.fullmatch(enroll) and SERVICE.fullmatch(reset))
            and enroll != reset and bool(os.getenv("ACADEMY_SMS_KEY_ID"))
            and bool(os.getenv("ACADEMY_SMS_KEY_SECRET"))
            and len(os.getenv("ACADEMY_SMS_LOOKUP_SECRET", "")) >= 32)


def phone_number(value):
    phone = re.sub(r"[ ()-]", "", value) if isinstance(value, str) and len(value) <= 32 else ""
    if not PHONE.fullmatch(phone):
        raise ValueError("Use an international phone number")
    return phone


def phone_key(phone):
    return hmac.new(os.environ["ACADEMY_SMS_LOOKUP_SECRET"].encode(),
                    phone.encode("ascii"), hashlib.sha256).hexdigest()


def ticket_key(ticket):
    if not isinstance(ticket, str) or not TICKET.fullmatch(ticket):
        raise PermissionError("Unable to verify")
    return hashlib.sha256(ticket.encode("ascii")).hexdigest()


def spend_send(cur, digest):
    # A persistent cap across workers and restarts. Count attempts, not deliveries.
    cur.execute("""INSERT INTO sms_recovery_budget (id,window_start,sends) VALUES (1,now(),1)
        ON CONFLICT(id) DO UPDATE SET
          window_start=CASE WHEN sms_recovery_budget.window_start<=now()-interval '24 hours'
                            THEN now() ELSE sms_recovery_budget.window_start END,
          sends=CASE WHEN sms_recovery_budget.window_start<=now()-interval '24 hours'
                     THEN 1 ELSE sms_recovery_budget.sends+1 END
        WHERE sms_recovery_budget.window_start<=now()-interval '24 hours'
           OR sms_recovery_budget.sends<50 RETURNING sends""")
    if not cur.fetchone():
        return False
    cur.execute("DELETE FROM sms_recovery_destination_limits WHERE window_start<=now()-interval '24 hours'")
    cur.execute("""INSERT INTO sms_recovery_destination_limits(phone_digest,window_start,sends) VALUES (%s,now(),1)
        ON CONFLICT(phone_digest) DO UPDATE SET sends=sms_recovery_destination_limits.sends+1
        WHERE sms_recovery_destination_limits.sends<3 RETURNING sends""", (digest,))
    return bool(cur.fetchone())


def provider(purpose, action, fields):
    service = os.environ["ACADEMY_SMS_" + purpose.upper() + "_SERVICE"]
    if not SERVICE.fullmatch(service):
        raise RuntimeError("SMS provider unavailable")
    credentials = os.environ["ACADEMY_SMS_KEY_ID"] + ":" + os.environ["ACADEMY_SMS_KEY_SECRET"]
    req = Request("https://verify.twilio.com/v2/Services/" + service + "/" + action,
                  data=urlencode(fields).encode(), method="POST",
                  headers={"Authorization": "Basic " + base64.b64encode(credentials.encode()).decode(),
                           "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with build_opener(_NoRedirect()).open(req, timeout=7) as reply:
            return json.loads(reply.read(65536))
    except Exception:
        # Never log phone numbers, OTPs, credentials or provider response bodies.
        if action == "VerificationCheck":
            raise PermissionError("Unable to verify") from None
        raise RuntimeError("SMS provider unavailable") from None


def start(purpose, phone):
    answer = provider(purpose, "Verifications", {"To": phone, "Channel": "sms"})
    sid = answer.get("sid", "")
    if answer.get("status") != "pending" or not VERIFY.fullmatch(sid):
        raise RuntimeError("SMS provider unavailable")
    return sid


def check(purpose, sid, code):
    if not isinstance(code, str) or not CODE.fullmatch(code) or not sid:
        raise PermissionError("Unable to verify")
    answer = provider(purpose, "VerificationCheck", {"VerificationSid": sid, "Code": code})
    if answer.get("status") != "approved" or answer.get("sid") != sid:
        raise PermissionError("Unable to verify")


def status(token):
    with transaction() as cur:
        student = active_student(cur, token)
        if privileged(student):
            return {"available": False, "verified": False}
        cur.execute("SELECT phone_digest IS NOT NULL FROM student_sms_recovery WHERE student_id=%s", (student,))
        row = cur.fetchone()
    return {"available": True, "verified": bool(row and row[0])}


def enroll(token, body):
    phone = phone_number(body.get("phone"))
    digest = phone_key(phone)
    session = session_digest(token) if token else None
    with transaction() as cur:
        student, _ = lock_account(cur, token, body.get("password"))
        if privileged(student):
            raise PermissionError("SMS recovery unavailable")
        cur.execute("""SELECT 1 FROM student_sms_recovery WHERE student_id=%s
                        AND enroll_sent>now()-interval '10 minutes'""", (student,))
        if cur.fetchone():
            return {"accepted": True}
        verify_mfa(cur, student, body.get("mfa_code"))
        if not spend_send(cur, digest):
            raise RuntimeError("SMS temporarily unavailable")
        cur.execute("""INSERT INTO student_sms_recovery(student_id,pending_digest,enrollment_session,enroll_until,enroll_sent)
                       VALUES (%s,%s,%s,now()+interval '10 minutes',now())
                       ON CONFLICT(student_id) DO UPDATE SET pending_digest=EXCLUDED.pending_digest,
                       enrollment_session=EXCLUDED.enrollment_session,enroll_until=EXCLUDED.enroll_until,
                       enroll_sent=EXCLUDED.enroll_sent,enroll_sid=NULL""", (student, digest, session))
    sid = start("enroll", phone)
    with transaction() as cur:
        cur.execute("""UPDATE student_sms_recovery SET enroll_sid=%s WHERE student_id=%s
                       AND pending_digest=%s AND enrollment_session=%s AND enroll_until>now()""",
                    (sid, student, digest, session))
    return {"accepted": True}


def confirm(token, code):
    if not token:
        raise PermissionError("Sign in required")
    session = session_digest(token)
    with transaction() as cur:
        student = active_student(cur, token)
        if privileged(student):
            raise PermissionError("SMS recovery unavailable")
        cur.execute("SELECT id FROM students WHERE id=%s FOR UPDATE", (student,))
        if not cur.fetchone() or active_student(cur, token) != student:
            raise PermissionError("Sign in required")
        cur.execute("""SELECT enroll_sid FROM student_sms_recovery WHERE student_id=%s
                       AND enrollment_session=%s AND enroll_until>now() FOR UPDATE""", (student, session))
        row = cur.fetchone()
        check("enroll", row[0] if row else None, code)
        cur.execute("""UPDATE student_sms_recovery SET phone_digest=pending_digest,pending_digest=NULL,
                       enrollment_session=NULL,enroll_sid=NULL,enroll_until=NULL,
                       recovery_ready=now()+interval '24 hours',reset_sid=NULL,reset_ticket=NULL,reset_until=NULL
                       WHERE student_id=%s""", (student,))
    return {"verified": True}


def remove(token, body):
    with transaction() as cur:
        student, _ = lock_account(cur, token, body.get("password"))
        if privileged(student):
            raise PermissionError("SMS recovery unavailable")
        verify_mfa(cur, student, body.get("mfa_code"))
        clear_pending(cur, student)
        cur.execute("""UPDATE student_sms_recovery SET phone_digest=NULL,recovery_ready=NULL
                       WHERE student_id=%s""", (student,))
    return {"removed": True}


def request_reset(body):
    ticket = secrets.token_urlsafe(32)
    try:
        phone = phone_number(body.get("phone"))
        email = body.get("email", "")
        if isinstance(email, str) and len(email) <= 254 and "@" in email:
            QUEUE.put_nowait((email.strip().lower(), phone, ticket_key(ticket)))
    except (ValueError, Full):
        pass
    return {"accepted": True, "ticket": ticket}


def issue_reset(email, phone, ticket):
    if not configured():
        return
    digest = phone_key(phone)
    with transaction() as cur:
        cur.execute("SELECT id FROM students WHERE email=%s FOR UPDATE", (email,))
        row = cur.fetchone()
        if not row or privileged(row[0]):
            return
        student = row[0]
        cur.execute("""SELECT 1 FROM student_sms_recovery WHERE student_id=%s AND phone_digest=%s
                       AND recovery_ready<=now() AND (reset_sent IS NULL OR reset_sent<=now()-interval '10 minutes')""",
                    (student, digest))
        if not cur.fetchone() or not spend_send(cur, digest):
            return
        cur.execute("""UPDATE student_sms_recovery SET reset_ticket=%s,reset_sid=NULL,
                       reset_until=now()+interval '10 minutes',reset_sent=now(),reset_attempts=0 WHERE student_id=%s""",
                    (ticket, student))
    sid = start("reset", phone)
    with transaction() as cur:
        cur.execute("""UPDATE student_sms_recovery SET reset_sid=%s WHERE student_id=%s
                       AND reset_ticket=%s AND reset_until>now()""", (sid, student, ticket))


def run():
    while True:
        job = QUEUE.get()
        try:
            issue_reset(*job)
        except Exception as exc:
            logging.warning("SMS recovery worker error: %s", type(exc).__name__)
        finally:
            QUEUE.task_done()


def reset(body):
    ticket = ticket_key(body.get("ticket"))
    new_hash = hash_password(body.get("new_password"))
    # Reserve an attempt in a separate transaction so failed code or 2FA checks
    # do not restore the try. Serialize the actual change against the account.
    with transaction() as cur:
        cur.execute("""UPDATE student_sms_recovery SET reset_attempts=reset_attempts+1
                       WHERE reset_ticket=%s AND reset_until>now() AND reset_sid IS NOT NULL
                       AND reset_attempts<5 RETURNING student_id""", (ticket,))
        row = cur.fetchone()
    if not row or privileged(row[0]):
        raise PermissionError("Unable to verify")
    student = row[0]
    with transaction() as cur:
        cur.execute("SELECT id FROM students WHERE id=%s FOR UPDATE", (student,))
        if not cur.fetchone():
            raise PermissionError("Unable to verify")
        cur.execute("""SELECT reset_sid FROM student_sms_recovery WHERE student_id=%s AND reset_ticket=%s
                       AND reset_until>now() FOR UPDATE""", (student, ticket))
        row = cur.fetchone()
        # If OTP fails, the transaction rolls back any consumed 2FA counter/code.
        verify_mfa(cur, student, body.get("mfa_code"))
        check("reset", row[0] if row else None, body.get("code"))
        cur.execute("UPDATE students SET password_hash=%s WHERE id=%s", (new_hash, student))
        cur.execute("DELETE FROM student_passkeys WHERE student_id=%s", (student,))
        cur.execute("DELETE FROM passkey_challenges WHERE student_id=%s", (student,))
        cur.execute("UPDATE student_sessions SET revoked_at=now() WHERE student_id=%s AND revoked_at IS NULL", (student,))
        cur.execute("""UPDATE student_recovery SET reset_digest=NULL,reset_expires=NULL,
                       verify_digest=NULL,verify_email=NULL,verify_session=NULL,verify_expires=NULL WHERE student_id=%s""", (student,))
        clear_pending(cur, student)
    return {"changed": True, "sign_in_required": True}


def clear_pending(cur, student):
    cur.execute("""UPDATE student_sms_recovery SET reset_sid=NULL,reset_ticket=NULL,reset_until=NULL,
                   pending_digest=NULL,enrollment_session=NULL,enroll_sid=NULL,enroll_until=NULL WHERE student_id=%s""",
                (student,))


def dispatch(path, body, token):
    if path == "/sms-recovery/availability":
        return 200, {"available": configured()}
    if not configured():
        raise PermissionError("SMS recovery unavailable")
    if path == "/account/sms-recovery/status":
        return 200, status(token)
    if path == "/account/sms-recovery/enroll":
        return 202, enroll(token, body)
    if path == "/account/sms-recovery/confirm":
        return 200, confirm(token, body.get("code"))
    if path == "/account/sms-recovery/remove":
        return 200, remove(token, body)
    if path == "/sms-recovery/request":
        return 202, request_reset(body)
    if path == "/sms-recovery/reset":
        return 200, reset(body)
    raise ValueError("Unknown action")
