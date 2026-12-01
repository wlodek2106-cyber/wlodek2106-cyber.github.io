"""Read-only launch snapshot. No automatic approval or setting change."""
from marketplace_release import readiness

def curriculum_language_audit(inventory):
    """Count original language slots separately from legacy public fallbacks.
    Never infer that a translated lesson implies a translated exam.
    """
    rows={}
    for lang in ("en","ru","uk","pl"):
        row=inventory["coverage"][lang]
        counts={}
        for kind in ("lesson","exam"):
            n=row[kind]["count"]
            if type(n) is not int or not 0<=n<=45:
                raise ValueError("Invalid curriculum coverage")
            counts[kind]=n
        rows[lang]={
            "private_lessons":counts["lesson"],
            "private_exams":counts["exam"],
            "missing_private_lessons":45-counts["lesson"],
            "missing_private_exams":45-counts["exam"],
            "private_language_complete":all(n==45 for n in counts.values())
        }
    return {
        "languages":rows,
        "private_multilingual_complete":all(x["private_language_complete"] for x in rows.values()),
        "legacy_exam_language_coverage":{"en":45,"ru":30,"uk":30,"pl":30},
        "legacy_original_prompt_language_coverage":{"en":45,"ru":6,"uk":6,"pl":6},
        "fallback_localized_practice_guidance":{"en":45,"ru":45,"uk":45,"pl":45},
        "legacy_is_not_private":True,
        "human_quality_verified":False,
    }

def summarize(diagnostics, inventory):
    languages={}
    for lang in ("en","ru","uk","pl"):
        languages[lang]={kind:inventory["coverage"][lang][kind]["count"] for kind in ("lesson","exam")}
    count=sum(sum(x.values()) for x in languages.values())
    strict={kind:bool(inventory["strict"][kind]) for kind in ("lesson","exam")}
    strict_ready={kind:bool(inventory["strict_ready"][kind]) for kind in ("lesson","exam")}
    release=readiness()
    return {
        "curriculum":{"languages":languages,"slots":count,"target":360,
            "all_languages_covered":count==360,"strict":strict,"strict_ready":strict_ready,
            "language_audit":curriculum_language_audit(inventory)},
        "database_checks_pass":diagnostics["database_checks_pass"],
        "open_payment_tickets":diagnostics["counts"]["open_payment_tickets"],
        "open_privacy_requests":diagnostics["counts"]["open_privacy_requests"],
        "unsettled_issued":diagnostics["counts"]["split_pending_issued"],
        "marketplace_payments":release,
        "manual_checks":["owner_identity","content_quality_licenses","physical_devices_mfa","production_backup_restore","commercial_legal_review","independent_security_review","authorized_payment_test"],
        "commercial_approved":False
    }
