# Academy SMS recovery
Disabled until the owner authorizes a provider/budget and controlled delivery passes. This
does not replace 2FA, restore an unverified number, or support administrator recovery.

- Configure two distinct Twilio Verify Services with six-digit codes, 10-minute TTL, Fraud Guard,
  and only the pilot's authorized destination countries. Assign a least-privilege API key
  permitting only Verify start/check for these services. Use test numbers approved by the owner.
- Set secret environment variables in the host, never in the repository or chat:
  `ACADEMY_SMS_KEY_ID`, `ACADEMY_SMS_KEY_SECRET`, `ACADEMY_SMS_ENROLL_SERVICE`,
  `ACADEMY_SMS_RESET_SERVICE`, `ACADEMY_SMS_LOOKUP_SECRET` (generate at least 32 random bytes).
  The lookup secret is stable and independent from other keys; rotating it requires phone re-enrollment.
- Keep `ACADEMY_SMS_RECOVERY_ENABLED=false` on production until the isolated pilot confirms
  real delivery, correct phone enrollment, reset with MFA, session invalidation and preservation
  of progress. The two services prevent using enrollment codes for resets. Check the provider's
  charges and limits, add a billing alert, and confirm terms and updated privacy notice before launch.
- A signed-in student reauthenticates with their password and any enabled 2FA to add or remove a number.
  A newly confirmed number cannot reset a password for 24 hours. An anonymous student provides
  account email and phone; the response never confirms an account match. A successful reset
  revokes existing sessions and requires re-enrolling passkeys.
- Academy stores a keyed digest of the phone number, not the number in plain text. The SMS provider
  receives the number when sending a code. Existing enrollment, lessons, payments and email recovery
  configuration are not changed. The application allows at most 50 send attempts globally and
  three to one destination over its respective 24-hour window.
