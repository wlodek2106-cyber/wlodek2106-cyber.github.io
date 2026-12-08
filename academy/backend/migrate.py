"""Run with an administrator-provisioned ACADEMY_DATABASE_URL.
Never use another application's credentials.
"""
import os
from pathlib import Path
import psycopg

def sol_schema(cur):
    # Serialized, additive migration compatible with the previous live release.
    cur.execute("SET LOCAL lock_timeout = '5s'")
    cur.execute("SELECT pg_advisory_xact_lock(hashtextextended('academy:sol-schema-v1',0))")
    cur.execute(Path(__file__).with_name("sol_checkout_schema.sql").read_text())
    cur.execute("SELECT to_regclass('academy.course_payment_accounting')")
    if not cur.fetchone()[0]:raise RuntimeError("SOL accounting migration verification failed")

def prepare_release_schema():
    # Build-stage tests need the additive schema before the new service starts.
    # Do not run broad or destructive migrations in this phase.
    with psycopg.connect(os.environ["ACADEMY_DATABASE_URL"],connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL search_path TO academy, pg_catalog")
            cur.execute("SELECT to_regclass('academy.payment_invoices')")
            if not cur.fetchone()[0]:raise RuntimeError("Existing Academy payment schema required")
            sol_schema(cur)
            cur.execute(Path(__file__).with_name("recovery_schema.sql").read_text())
            cur.execute(Path(__file__).with_name("sms_recovery_schema.sql").read_text())

def migrate():
    url=os.environ["ACADEMY_DATABASE_URL"]
    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute("CREATE SCHEMA IF NOT EXISTS academy")
            cur.execute("SET LOCAL search_path TO academy, pg_catalog")
            for name in ("schema.sql","auth_schema.sql"):
                cur.execute(Path(__file__).with_name(name).read_text())
            sol_schema(cur)
            cur.execute(Path(__file__).with_name("recovery_schema.sql").read_text())
            cur.execute(Path(__file__).with_name("sms_recovery_schema.sql").read_text())
            cur.execute("SELECT to_regclass('academy.students'), to_regclass('academy.lesson_progress')")
            if not all(cur.fetchone()):
                raise RuntimeError("Migration verification failed")
if __name__=="__main__":
    migrate()
