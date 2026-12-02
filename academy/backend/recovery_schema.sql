-- Opt-in recovery, independent of login and existing enrollments.
SET LOCAL lock_timeout = '5s';
SELECT pg_advisory_xact_lock(hashtextextended('academy:recovery-schema-v1',0));
CREATE TABLE IF NOT EXISTS student_recovery (
 student_id bigint PRIMARY KEY REFERENCES students(id) ON DELETE CASCADE,
 verified_email text,
 verify_digest char(64),
 verify_session char(64),
 verify_email text,
 verify_expires timestamptz,
 reset_digest char(64) UNIQUE,
 reset_expires timestamptz,
 reset_sent_at timestamptz
);
