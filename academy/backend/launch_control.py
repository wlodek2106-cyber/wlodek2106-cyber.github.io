"""Owner-only launch snapshot; no configuration writes, payments or release approval."""
import os
from datetime import datetime,timezone
from payment_policy import PRICES,course_amount
LANGUAGES=("en","ru","uk","pl")
def packages(inventory):
    rows=[]
    for plan,price in PRICES.items():
        days=45 if plan in ("vip","elite") else 30
        languages={}
        for lang in LANGUAGES:
            languages[lang]={kind:days-sum(1 for d in inventory["coverage"][lang][kind]["missing"] if 1<=d<=days) for kind in ("lesson","exam")}
        rows.append({"plan":plan,"days":days,"price_usdc":price,"discount_atomic":str(course_amount(plan,True)),
            "languages":languages,"private_slots":sum(sum(v.values()) for v in languages.values()),"target":days*8})
    return rows

def module_configuration():
    from ai_models import status
    from certificate_mail import configured
    from marketplace_release import readiness
    from account_recovery import configured as recovery_configured
    from checkout import sol_issuance_ready
    from server import ga4_measurement_id,google_verification_tag,seo_origin,MARKETING_ORIGIN
    return {
        "registration_open":os.getenv("ACADEMY_REGISTRATION_ENABLED")=="true",
        "course_checkout_configured":all(os.getenv(k)=="true" for k in ("ACADEMY_CHECKOUT_READY","ACADEMY_PAYMENTS_ENABLED")),
        "marketplace":readiness(),
        "remote_ai_roles":[r["role"] for r in status() if r["available"]],
        "local_ai_requires_device_check":True,
        "certificate_email_configured":configured(),
        "account_recovery_configured":recovery_configured(),
        "sol_checkout_ready":sol_issuance_ready(),
        "google_verification_tag_configured":bool(google_verification_tag()),
        "ga4_configured":bool(ga4_measurement_id()),
        "custom_domain_configured":seo_origin()==MARKETING_ORIGIN,
        "legal_draft":True,
        "external_services_verified":False,
    }

def certificate_queue(cur):
    cur.execute("""SELECT count(*) FILTER(WHERE sent_at IS NOT NULL),
        count(*) FILTER(WHERE sent_at IS NULL AND attempts<5 AND created_at>now()-interval '23 hours'),
        count(*) FILTER(WHERE sent_at IS NULL AND (attempts>=5 OR created_at<=now()-interval '23 hours'))
        FROM certificate_email_outbox""")
    accepted,pending,attention=cur.fetchone()
    return {"provider_accepted":accepted,"pending":pending,"support_required":attention,"delivery_verified":False}

def payment_evidence(cur):
    # Stored finalized payment records are evidence, not proof of an independent live test.
    cur.execute("""SELECT count(*) FILTER(WHERE asset='USDC' AND paid_at IS NOT NULL AND signature IS NOT NULL),
        count(*) FILTER(WHERE asset='SOL' AND paid_at IS NOT NULL AND signature IS NOT NULL)
        FROM payment_invoices""")
    usdc,sol=cur.fetchone()
    cur.execute("SELECT count(*) FROM sol_owner_pilot WHERE verified_at IS NOT NULL")
    return {"recorded_usdc":usdc,"recorded_sol":sol,"verified_owner_pilots":cur.fetchone()[0]}

def collect(cur):
    from security_center import inspect
    from content_vault import inventory
    from launch_readiness import summarize
    from system_monitor import table_status
    tables=table_status(cur)
    cur.execute("SELECT count(*) FROM system_incidents WHERE state<>'resolved'")
    incidents=cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM system_incidents WHERE state<>'resolved' AND severity='urgent'")
    urgent=cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM support_tickets WHERE status='open'")
    support=cur.fetchone()[0]
    diag=inspect(cur)
    inv=inventory(cur)
    launch=summarize(diag,inv)
    checkout=os.getenv("ACADEMY_CHECKOUT_READY")=="true" and os.getenv("ACADEMY_PAYMENTS_ENABLED")=="true"
    return {"as_of":datetime.now(timezone.utc).isoformat(),"packages":packages(inv),
        "tables":tables,"integrity_pass":diag["database_checks_pass"],
        "integrity":diag["checks"],"launch":launch,"checkout_configured":checkout,
        "incidents":incidents,"urgent_incidents":urgent,"open_support":support,
        "module_configuration":module_configuration(),"certificate_queue":certificate_queue(cur),
        "payment_evidence":payment_evidence(cur),"live_payment_tested":False,"commercial_approved":False,"read_only":True}

def report(token):
    from partners import owner
    from database import transaction
    owner(token)
    with transaction() as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        cur.execute("SET LOCAL statement_timeout='5s'")
        return collect(cur)

def startup_summary(cur):
    """Aggregate release evidence only: no identities, content, keys or payment data."""
    from content_vault import inventory
    from certificate_mail import configured
    inv=inventory(cur)
    coverage=inv["coverage"]
    return {
        "curriculum":{lang:{kind:coverage[lang][kind]["count"] for kind in ("lesson","exam")} for lang in LANGUAGES},
        "registration_open":os.getenv("ACADEMY_REGISTRATION_ENABLED")=="true",
        "checkout_configured":all(os.getenv(k)=="true" for k in ("ACADEMY_CHECKOUT_READY","ACADEMY_PAYMENTS_ENABLED")),
        "certificate_email_configured":configured(),
    }

def log_startup_summary():
    """Diagnostic failures must not stop an otherwise healthy application."""
    import json
    from database import transaction
    try:
        with transaction() as cur:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            cur.execute("SET LOCAL statement_timeout='5s'")
            summary=startup_summary(cur)
        print("Academy release summary: "+json.dumps(summary,sort_keys=True),flush=True)
    except Exception as exc:
        print("Academy release summary unavailable: "+type(exc).__name__,flush=True)
