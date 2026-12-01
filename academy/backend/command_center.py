"""Read-only command center: own learning and authorized agency summaries."""
from datetime import datetime,timezone
from accounts import authenticate
from database import transaction
from learning import owner_preview
from support_diagnostics import learning_state

def agency_snapshot(cur,sid):
    cur.execute("""SELECT a.id,a.name,a.owner_id=m.student_id,
      (SELECT count(*) FROM creator_agency_projects p WHERE p.agency_id=a.id),
      (SELECT count(*) FROM creator_agency_tasks t WHERE t.agency_id=a.id),
      (SELECT count(*) FROM creator_agency_tasks t WHERE t.agency_id=a.id AND t.status='done'),
      (SELECT count(*) FROM creator_agency_tasks t WHERE t.agency_id=a.id AND t.status<>'done' AND t.assignee_id=%s)
      FROM creator_agencies a JOIN creator_agency_members m ON m.agency_id=a.id
      WHERE m.student_id=%s ORDER BY a.id LIMIT 50""",(sid,sid))
    agencies=[{"id":i,"name":n,"owner":o,"projects":p,"tasks":t,"done":d,"assigned_open":x} for i,n,o,p,t,d,x in cur.fetchall()]
    cur.execute("""SELECT t.id,t.agency_id,t.title,t.status,t.due_date,
        t.depends_on IS NOT NULL AND NOT EXISTS
          (SELECT 1 FROM creator_agency_tasks p WHERE p.id=t.depends_on AND p.agency_id=t.agency_id AND p.status='done')
        FROM creator_agency_tasks t JOIN creator_agency_members m ON m.agency_id=t.agency_id
        WHERE m.student_id=%s AND t.assignee_id=%s AND t.status<>'done'
        ORDER BY t.due_date ASC NULLS LAST,t.id ASC LIMIT 20""",(sid,sid))
    tasks=[{"id":i,"agency":a,"title":t,"status":s,"due":d.isoformat() if d else None,"blocked":b} for i,a,t,s,d,b in cur.fetchall()]
    return {"agencies":agencies,"tasks":tasks}

def learning_snapshot(cur,sid,preview,now):
    cur.execute("SELECT id,plan,paid_at FROM enrollments WHERE student_id=%s",(sid,))
    row=cur.fetchone()
    eid,plan,paid=row if row else (None,None,None)
    passed={}
    if eid is not None:
        cur.execute("SELECT lesson,passed_at FROM lesson_progress WHERE enrollment_id=%s",(eid,))
        passed=dict(cur.fetchall())
    state=learning_state(plan,paid,passed,preview,now)
    # Keep existing API fields; distinguish a locked next lesson from graduation.
    return {"completed":state["completed"],"total":state["total"],"available":state["unlocked"],
            "next":state["next"] if state["reason"]=="available" else None,
            "next_unfinished":state["next"],"reason":state["reason"],"earliest":state["earliest"],
            "plan":state["plan"],"access":preview or paid is not None,
            "trial":not preview and paid is None,"owner_preview":preview}

def report(token):
    sid=authenticate(token)
    if sid is None: raise PermissionError("Authentication required")
    preview=owner_preview(sid)
    now=datetime.now(timezone.utc)
    with transaction() as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        learning=learning_snapshot(cur,sid,preview,now)
        from certificates import delivery_status_for_student
        certificate=delivery_status_for_student(cur,sid)
        data=agency_snapshot(cur,sid)
        from support_center import counters
        data["support_unread"]=counters(cur,sid)["unread"]
        from notifications import count as notification_count
        data["marketplace_unread"]=notification_count(cur,sid)["unread"]
    return {"private":True,"as_of":now.isoformat(),
        "learning":learning,"certificate":certificate,**data}
