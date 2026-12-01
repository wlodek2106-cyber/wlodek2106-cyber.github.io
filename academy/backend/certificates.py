import secrets
from accounts import authenticate
from database import transaction

def core_program(plan):
    """Single source of truth for the core credential and its emailed copy."""
    if plan in ("starter", "pro"):
        return {"program": "AI Creator Professional Program", "lessons": 30}
    if plan in ("vip", "elite"):
        return {"program": "AI Creator, Developer & Agent Program", "lessons": 45}
    raise ValueError("Unknown certificate plan")

def issue_completed(cur,eid):
    cur.execute("""SELECT s.first_name,s.last_name,max(p.passed_at),count(p.lesson),e.plan
        FROM enrollments e JOIN students s ON s.id=e.student_id
        JOIN lesson_progress p ON p.enrollment_id=e.id
        WHERE e.id=%s AND e.paid_at IS NOT NULL AND p.score>=80
        AND p.lesson BETWEEN 1 AND CASE WHEN e.plan IN ('vip','elite') THEN 45 ELSE 30 END
        GROUP BY s.first_name,s.last_name,e.plan""",(eid,))
    row=cur.fetchone()
    if not row or row[3]!=core_program(row[4])["lessons"] or not row[0] or not row[1]:
        return None
    name=row[0]+" "+row[1]
    cur.execute("INSERT INTO certificates(enrollment_id,verification_code,issued_at,recipient_name) VALUES (%s,%s,%s,%s) ON CONFLICT(enrollment_id) DO NOTHING",(eid,secrets.token_urlsafe(24),row[2],name))
    cur.execute("UPDATE certificates SET recipient_name=%s,issued_at=%s WHERE enrollment_id=%s AND recipient_name IS NULL",(name,row[2],eid))
    cur.execute("INSERT INTO certificate_email_outbox(enrollment_id) VALUES (%s) ON CONFLICT DO NOTHING",(eid,))
    cur.execute("SELECT verification_code,issued_at,recipient_name FROM certificates WHERE enrollment_id=%s",(eid,))
    code,issued,recipient=cur.fetchone()
    return {"code":code,"issued_at":issued.isoformat(),"recipient_name":recipient,**core_program(row[4])}

def delivery_status_for_student(cur,student):
    """Internal helper: caller must authenticate the student before querying."""
    from certificate_mail import configured
    cur.execute("""SELECT c.enrollment_id,o.sent_at,o.attempts,
        o.created_at>now()-interval '23 hours'
        FROM enrollments e JOIN certificates c ON c.enrollment_id=e.id
        LEFT JOIN certificate_email_outbox o ON o.enrollment_id=c.enrollment_id
        WHERE e.student_id=%s AND e.paid_at IS NOT NULL""",(student,))
    row=cur.fetchone()
    if not row:
        return {"certificate_ready":False,"email_status":"not_issued"}
    _,sent,attempts,within_window=row
    status=("provider_accepted" if sent else "not_configured" if not configured() else
            "support_required" if attempts is None or attempts>=5 or not within_window else "pending")
    return {"certificate_ready":True,"email_status":status,"attempts":attempts or 0,
            "accepted_at":sent.isoformat() if sent else None}

def delivery_status(token):
    student=authenticate(token)
    if student is None: raise PermissionError("Authentication required")
    with transaction() as cur:
        return delivery_status_for_student(cur,student)

def issue_certificate(token):
    student=authenticate(token)
    if student is None:
        raise PermissionError("Authentication required")
    with transaction() as cur:
        cur.execute("SELECT id FROM enrollments WHERE student_id=%s AND paid_at IS NOT NULL FOR UPDATE",(student,))
        row=cur.fetchone()
        result=issue_completed(cur,row[0]) if row else None
        if not result:
            raise PermissionError("Complete all required lessons and provide your name")
        return result

ELITE_PROGRAM="AI Studio & Business | ELITE"
def issue_elite_certificate(token):
    student=authenticate(token)
    if student is None: raise PermissionError("Authentication required")
    with transaction() as cur:
        cur.execute("""SELECT e.id,s.first_name,s.last_name FROM enrollments e
            JOIN students s ON s.id=e.student_id
            WHERE e.student_id=%s AND e.plan='elite' AND e.paid_at IS NOT NULL FOR UPDATE OF e""",(student,))
        row=cur.fetchone()
        if not row or not row[1] or not row[2]:
            raise PermissionError("Paid ELITE enrollment and full name required")
        eid,first,last=row
        cur.execute("SELECT count(*) FROM lesson_progress WHERE enrollment_id=%s AND lesson BETWEEN 1 AND 45 AND score>=80",(eid,))
        if cur.fetchone()[0]!=45:raise PermissionError("Complete all 45 core lessons")
        cur.execute("""SELECT count(*),round(avg(review_score),2) FROM elite_projects
            WHERE student_id=%s AND review_status='approved' AND review_score>=80 AND reviewed_at IS NOT NULL""",(student,))
        count,average=cur.fetchone()
        if count!=5:raise PermissionError("All five ELITE projects must be approved")
        cur.execute("""INSERT INTO elite_certificates(enrollment_id,verification_code,recipient_name,average_score)
            VALUES (%s,%s,%s,%s) ON CONFLICT(enrollment_id) DO NOTHING""",(eid,"ELITE-"+secrets.token_urlsafe(24),first+" "+last,average))
        cur.execute("SELECT verification_code,issued_at,recipient_name,average_score FROM elite_certificates WHERE enrollment_id=%s",(eid,))
        code,issued,name,score=cur.fetchone()
        return {"code":code,"issued_at":issued.isoformat(),"recipient_name":name,"program":ELITE_PROGRAM,
                "lessons":45,"projects":5,"average_score":float(score),"credential":"elite"}

def verify_certificate(code):
    with transaction() as cur:
        if code.startswith("ELITE-"):
            cur.execute("SELECT issued_at FROM elite_certificates WHERE verification_code=%s",(code,))
            row=cur.fetchone()
            return {"valid":bool(row),"issued_at":row[0].isoformat() if row else None,
                    **({"credential":"elite","program":ELITE_PROGRAM,"projects":5,"lessons":45} if row else {})}
        cur.execute("SELECT issued_at FROM certificates WHERE verification_code=%s",(code,))
        row=cur.fetchone()
        return {"valid":bool(row),"issued_at":row[0].isoformat() if row else None,**({"credential":"core"} if row else {})}

def certificate_pdf(record):
    from io import BytesIO
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import landscape,A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.utils import simpleSplit
    import os
    font_path=os.getenv("ACADEMY_CERT_FONT","/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    pdfmetrics.registerFont(TTFont("AcademyCertificate",font_path))
    buf=BytesIO()
    w,h=landscape(A4)
    c=canvas.Canvas(buf,pagesize=(w,h))
    c.setTitle("ZER0LIFE Academy Certificate")
    c.setStrokeColorRGB(.65,.50,.25)
    c.setLineWidth(3)
    c.rect(30,30,w-60,h-60)
    c.rect(38,38,w-76,h-76)
    def line(value,y,size):
        c.setFont("AcademyCertificate",size)
        c.drawCentredString(w/2,y,value)
    line("ZER0LIFE AI CREATOR ACADEMY",h-100,18)
    line("ELITE Professional Certificate" if record.get("credential")=="elite" else "Certificate of Completion",h-165,32)
    line("Presented to",h-215,16)
    for i,name in enumerate(simpleSplit(record["recipient_name"],"AcademyCertificate",25,w-120)):
        line(name,h-255-i*32,25)
    line(record["program"],170,18)
    if record.get("credential")=="elite":
        line("45 lessons | 5 approved projects | Average: "+str(record["average_score"])+"/100",135,14)
        line("Issued "+record["issued_at"][:10]+" | Academy-issued credential",112,11)
    else:
        line(str(record.get("lessons",30))+" lessons completed | "+record["issued_at"][:10],135,14)
    line("Verification: "+record["code"],90,11)
    line("zer0life-academy.onrender.com",65,10)
    c.showPage()
    c.save()
    return buf.getvalue()
