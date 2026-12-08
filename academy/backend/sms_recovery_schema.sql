CREATE TABLE IF NOT EXISTS student_sms_recovery (
 student_id bigint PRIMARY KEY REFERENCES students(id) ON DELETE CASCADE,
 phone_digest char(64) UNIQUE,
 pending_digest char(64),
 enrollment_session char(64),
 enroll_sid text,
 enroll_until timestamptz,
 enroll_sent timestamptz,
 recovery_ready timestamptz,
 reset_ticket char(64) UNIQUE,
 reset_sid text,
 reset_until timestamptz,
 reset_sent timestamptz,
 reset_attempts smallint NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sms_recovery_budget (
 id smallint PRIMARY KEY CHECK(id=1), window_start timestamptz NOT NULL, sends integer NOT NULL
);
CREATE TABLE IF NOT EXISTS sms_recovery_destination_limits (
 phone_digest char(64) PRIMARY KEY,
 window_start timestamptz NOT NULL,
 sends integer NOT NULL
);
