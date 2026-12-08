"""Opt-in account recovery. Mail never replaces 2FA or enables admin recovery."""
import hashlib
import json
import logging
import os
import re
import secrets
from queue import Full, Queue
from urllib.request import HTTPRedirectHandler, Request, build_opener

from accounts import lock_account, verify_mfa
from database import transaction
from security import hash_password, session_digest

QUEUE = Queue(maxsize=30)
_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")

def configured():
    return (os.getenv("ACADEMY_RECOVERY_ENABLED") == "true"
            and bool(os.getenv("ACADEMY_RESEND_API_KEY"))
            and bool(os.getenv("ACADEMY_EMAIL_FROM")))

def require_config():
    if not configured():
        raise PermissionError("Recovery unavailable")

def privileged(student):
    return str(student) == "24" or str(student) in {
        item.strip() for item in os.getenv("ACADEMY_PARTNER_ADMIN_IDS", "").split(",")
    }

def digest(code):
    if not isinstance(code, str) or not _TOKEN.fullmatch(code):
        raise ValueError("Invalid recovery code")
    return hashlib.sha256(code.encode("ascii")).hexdigest()

def active_student(cur, token):
    if not token:
        raise PermissionError("Sign in required")
    cur.execute("""SELECT student_id FROM student_sessions WHERE token_digest=%s
                   AND revoked_at IS NULL AND expires_at>now()""", (session_digest(token),))
    row = cur.fetchone()
    if not row:
        raise PermissionError("Sign in required")
    return row[0]

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def send_code(email, code, purpose):
    action = "confirm recovery email" if purpose == "verify" else "reset your password"
    payload = {"from": os.environ["ACADEMY_EMAIL_FROM"], "to": [email],
               "subject": "Zer0Life Academy: " + action,
               "text": ("Your one-time code to " + action + " is:\n\n" + code
                        + "\n\nIt expires in 15 minutes. Enter it only in Zer0Life Academy. "
                        "Do not share this code, even with support. If you did not request it, ignore this email.")}
    req = Request("https://api.resend.com/emails", data=json.dumps(payload).encode(),
                  headers={"Authorization": "Bearer " + os.environ["ACADEMY_RESEND_API_KEY"],
                           "Content-Type": "application/json"}, method="POST")
    try:
        with build_opener(_NoRedirect()).open(req, timeout=8) as response:
            if not json.loads(response.read(65536)).get("id"):
                raise RuntimeError("Missing acceptance")
    except Exception:
        # Never log recipient, code, payload, headers or a provider response.
        raise RuntimeError("Recovery mail unavailable") from None

def status(token):
    if not configured():
        return {"available": False, "verified": False}
    with transaction() as cur:
        student = active_student(cur, token)
        if privileged(student):
            return {"available": False, "verified": False}
        cur.execute("""SELECT 1 FROM student_recovery r JOIN students s ON s.id=r.student_id
                       WHERE r.student_id=%s AND r.verified_email=s.email""", (student,))
        return {"available": True, "verified": bool(cur.fetchone())}

def enroll(token, password, mfa_code):
    require_config()
    code = secrets.token_urlsafe(32)
    with transaction() as cur:
        student, email = lock_account(cur, token, password)
        if privileged(student):
            raise PermissionError("Recovery unavailable")
        cur.execute("""SELECT 1 FROM student_recovery WHERE student_id=%s
                       AND (verified_email=%s OR verify_expires>now()+interval '13 minutes')""",
                    (student, email))
        if cur.fetchone():
            return {"accepted": True}
        verify_mfa(cur, student, mfa_code)
        cur.execute("""INSERT INTO student_recovery
                       (student_id,verify_digest,verify_session,verify_email,verify_expires)
                       VALUES (%s,%s,%s,%s,now()+interval '15 minutes')
                       ON CONFLICT(student_id) DO UPDATE SET verify_digest=EXCLUDED.verify_digest,
                       verify_session=EXCLUDED.verify_session,verify_email=EXCLUDED.verify_email,
                       verify_expires=EXCLUDED.verify_expires""",
                    (student, digest(code), session_digest(token), email))
    try:
        send_code(email, code, "verify")
    except RuntimeError:
        # Clear only this request so the signed-in user can retry delivery.
        with transaction() as cur:
            cur.execute("""UPDATE student_recovery SET verify_digest=NULL,verify_session=NULL,
                           verify_email=NULL,verify_expires=NULL
                           WHERE student_id=%s AND verify_digest=%s""", (student, digest(code)))
        raise
    return {"accepted": True}

def verify(token, code):
    require_config()
    hashed = digest(code)
    with transaction() as cur:
        student = active_student(cur, token)
        if privileged(student):
            raise PermissionError("Recovery unavailable")
        cur.execute("SELECT id FROM students WHERE id=%s FOR UPDATE", (student,))
        if not cur.fetchone() or active_student(cur, token) != student:
            raise PermissionError("Sign in required")
        cur.execute("""UPDATE student_recovery r SET verified_email=s.email,
                       verify_digest=NULL,verify_session=NULL,verify_email=NULL,verify_expires=NULL,
                       reset_digest=NULL,reset_expires=NULL,reset_sent_at=NULL
                       FROM students s WHERE s.id=r.student_id AND r.student_id=%s
                         AND r.verify_email=s.email AND r.verify_digest=%s AND r.verify_session=%s
                         AND r.verify_expires>now() RETURNING r.student_id""",
                    (student, hashed, session_digest(token)))
        if not cur.fetchone():
            raise PermissionError("Invalid or expired code")
    return {"verified": True}

def request_reset(email):
    require_config()
    if isinstance(email, str):
        email = email.strip().lower()
        if len(email) <= 254 and _EMAIL.fullmatch(email):
            try:
                QUEUE.put_nowait(email)
            except Full:
                pass
    return {"accepted": True}

def issue_reset(email):
    if not configured():
        return
    code = secrets.token_urlsafe(32)
    hashed = digest(code)
    with transaction() as cur:
        cur.execute("SELECT id FROM students WHERE email=%s FOR UPDATE", (email,))
        row = cur.fetchone()
        if not row or privileged(row[0]):
            return
        student = row[0]
        cur.execute("""UPDATE student_recovery SET reset_digest=%s,
                       reset_expires=now()+interval '15 minutes',reset_sent_at=now()
                       WHERE student_id=%s AND verified_email=%s
                         AND (reset_sent_at IS NULL OR reset_sent_at<now()-interval '10 minutes')
                       RETURNING student_id""", (hashed, student, email))
        if not cur.fetchone():
            return
    send_code(email, code, "reset")

def run():
    while True:
        email = QUEUE.get()
        try:
            issue_reset(email)
        except Exception as exc:
            logging.warning("Recovery worker error: %s", type(exc).__name__)
        finally:
            QUEUE.task_done()

def reset(code, new_password, mfa_code):
    require_config()
    hashed = digest(code)
    with transaction() as cur:
        cur.execute("""SELECT s.id FROM students s JOIN student_recovery r ON s.id=r.student_id
                       WHERE reset_digest=%s AND reset_expires>now() AND verified_email=s.email
                       FOR UPDATE OF s""", (hashed,))
        row = cur.fetchone()
        if not row or privileged(row[0]):
            raise PermissionError("Invalid or expired code")
        student = row[0]
        # Check again under the student lock: concurrent submissions cannot reuse a code.
        cur.execute("""SELECT 1 FROM student_recovery WHERE student_id=%s AND reset_digest=%s
                       AND reset_expires>now() FOR UPDATE""", (student, hashed))
        if not cur.fetchone():
            raise PermissionError("Invalid or expired code")
        new_hash = hash_password(new_password)
        verify_mfa(cur, student, mfa_code)
        from sms_recovery import clear_pending
        clear_pending(cur, student)
        cur.execute("UPDATE students SET password_hash=%s WHERE id=%s", (new_hash, student))
        cur.execute("DELETE FROM student_passkeys WHERE student_id=%s", (student,))
        cur.execute("DELETE FROM passkey_challenges WHERE student_id=%s", (student,))
        cur.execute("UPDATE student_sessions SET revoked_at=now() WHERE student_id=%s AND revoked_at IS NULL", (student,))
        cur.execute("""UPDATE student_recovery SET reset_digest=NULL,reset_expires=NULL,
                       verify_digest=NULL,verify_email=NULL,verify_session=NULL,verify_expires=NULL
                       WHERE student_id=%s""", (student,))
    return {"changed": True, "sign_in_required": True}

def dispatch(path, body, token):
    if path == "/account/recovery/status":
        return 200, status(token)
    if path == "/recovery/availability":
        return 200, {"available": configured()}
    if path == "/account/recovery/enroll":
        return 202, enroll(token, body["password"], body.get("mfa_code"))
    if path == "/account/recovery/verify":
        return 200, verify(token, body["code"])
    if path == "/recovery/request":
        return 202, request_reset(body.get("email"))
    if path == "/recovery/reset":
        return 200, reset(body["code"], body["new_password"], body.get("mfa_code"))
    raise ValueError("Unknown action")
