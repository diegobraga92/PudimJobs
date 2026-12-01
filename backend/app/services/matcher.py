"""Matching engine: decide whether a job satisfies an alert rule."""

from scrapers.utils import REMOTE_MARKERS, location_allowed, matches_keywords

from app.models.alert_rule import AlertRule
from app.models.job import Job


def _rule_locations(rule: AlertRule) -> list[str]:
    """Configured location terms (empty for a rule that predates the column)."""
    terms = getattr(rule, "locations", None) or []
    return [str(term) for term in terms if str(term).strip()]


def job_matches_rule(job: Job, rule: AlertRule) -> bool:
    """Return True when a job satisfies every criterion of an alert rule.

    ``job.location`` is part of the keyword haystack (a rule for "sao paulo"
    should match the posting's city) and the dedicated ``locations`` criterion
    reuses the feed's accent/case-insensitive gate. A posting that reports no
    location is kept, matching the rest of the app's fail-open posture.
    """
    haystack = " ".join(
        filter(None, [job.title, job.description, job.company, job.location, " ".join(job.tags)])
    )

    if rule.keywords and not matches_keywords(haystack, rule.keywords):
        return False

    if rule.companies and not any(
        job.company and company.lower() in job.company.lower() for company in rule.companies
    ):
        return False

    if rule.tags and not (
        {tag.lower() for tag in rule.tags} & {tag.lower() for tag in job.tags}
    ):
        return False

    if rule.remote_only and not matches_keywords(haystack, REMOTE_MARKERS):
        return False

    locations = _rule_locations(rule)
    if locations and not location_allowed(job.location, locations):
        return False

    if rule.min_years_experience is not None:
        years = (job.parsed_jd or {}).get("years_experience")
        # Fail-open: when the JD doesn't state experience, don't exclude the
        # job — a false positive can be eyeballed, a false negative is lost.
        if years is not None and years < rule.min_years_experience:
            return False

    return True
