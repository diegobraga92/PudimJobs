"""Unit tests for the matching engine (job vs alert rule)."""

from app.models.alert_rule import AlertRule
from app.models.job import Job
from app.services.matcher import job_matches_rule

USER_ID = "11111111-1111-1111-1111-111111111111"


def _job(**overrides) -> Job:
    data = dict(
        user_id=USER_ID,
        title="Senior Python Engineer",
        company="Acme",
        description="Building FastAPI services with PostgreSQL.",
        tags=["python"],
        parsed_jd={"years_experience": 5},
    )
    data.update(overrides)
    return Job(**data)


def _rule(**overrides) -> AlertRule:
    data = dict(
        user_id=USER_ID,
        name="Python jobs",
        keywords=["python"],
        companies=[],
        tags=[],
        locations=[],
        remote_only=False,
        min_years_experience=None,
        channels=["in_app"],
    )
    data.update(overrides)
    return AlertRule(**data)


def test_matches_by_keyword():
    assert job_matches_rule(_job(), _rule(keywords=["python"]))


def test_no_match_when_keyword_absent():
    assert not job_matches_rule(_job(), _rule(keywords=["rust"]))


def test_matches_by_company():
    assert job_matches_rule(_job(), _rule(keywords=[], companies=["acme"]))


def test_company_filter_is_substring():
    assert job_matches_rule(_job(company="Acme Inc."), _rule(keywords=[], companies=["acme"]))


def test_matches_by_tags():
    assert job_matches_rule(_job(), _rule(keywords=[], tags=["python"]))


def test_tag_matching_is_case_insensitive():
    assert job_matches_rule(_job(tags=["Python"]), _rule(keywords=[], tags=["python"]))
    assert job_matches_rule(_job(tags=["python"]), _rule(keywords=[], tags=["PYTHON"]))


def test_tag_mismatch_blocks_match():
    assert not job_matches_rule(_job(), _rule(keywords=[], tags=["java"]))


def test_remote_only_requires_remote():
    assert not job_matches_rule(_job(), _rule(keywords=[], remote_only=True))
    assert job_matches_rule(
        _job(description="Remote friendly FastAPI role"), _rule(keywords=[], remote_only=True)
    )


def test_remote_only_accepts_a_remote_tag():
    assert job_matches_rule(
        _job(description="FastAPI role", tags=["Remote"]),
        _rule(keywords=[], remote_only=True),
    )


def test_min_years_experience_filter():
    assert job_matches_rule(_job(), _rule(keywords=[], min_years_experience=3))
    assert not job_matches_rule(_job(), _rule(keywords=[], min_years_experience=7))


def test_min_years_unknown_passes():
    """A JD that doesn't state experience passes the min-years gate (fail-open)."""
    assert job_matches_rule(
        _job(parsed_jd={"years_experience": None}),
        _rule(keywords=[], min_years_experience=7),
    )
    assert not job_matches_rule(
        _job(parsed_jd={"years_experience": 3}),
        _rule(keywords=[], min_years_experience=7),
    )


def test_empty_rule_matches_everything():
    rule = _rule(keywords=[], companies=[], tags=[], remote_only=False, min_years_experience=None)
    assert job_matches_rule(_job(), rule)


def test_remote_only_accepts_portuguese_markers():
    assert job_matches_rule(
        _job(description="Vaga remota para pessoa desenvolvedora backend"),
        _rule(keywords=[], remote_only=True),
    )
    assert job_matches_rule(
        _job(description="Regime de home office", title="Pessoa Engenheira"),
        _rule(keywords=[], remote_only=True),
    )


def test_remote_only_reads_the_detected_location():
    """Boards report the workplace type as the location, not in the text."""
    assert job_matches_rule(
        _job(description=None, location="Remote - Brazil"), _rule(keywords=[], remote_only=True)
    )


def test_remote_only_still_rejects_hybrid_and_onsite():
    assert not job_matches_rule(
        _job(description="Híbrido, 2x por semana no escritório", location="São Paulo, SP"),
        _rule(keywords=[], remote_only=True),
    )


def test_keyword_matches_the_detected_location():
    assert job_matches_rule(
        _job(title="Backend Engineer", description="", location="São Paulo, SP"),
        _rule(keywords=["sao paulo"]),
    )


def test_keyword_matching_folds_accents():
    assert job_matches_rule(
        _job(description="Modelo híbrido com idas ao escritório"),
        _rule(keywords=["hibrido"]),
    )


def test_locations_criterion_matches_folded_text():
    rule = _rule(keywords=[], locations=["sao paulo"])
    assert job_matches_rule(_job(location="São Paulo, SP"), rule)
    assert job_matches_rule(_job(location="SAO PAULO"), rule)
    assert not job_matches_rule(_job(location="Rio de Janeiro, RJ"), rule)


def test_locations_criterion_is_term_bounded():
    assert not job_matches_rule(_job(location="Santos"), _rule(keywords=[], locations=["sao"]))
    assert job_matches_rule(_job(location="São Paulo"), _rule(keywords=[], locations=["sao"]))


def test_locations_criterion_keeps_postings_without_location():
    """Fail-open: a board that reports no location must not be filtered out."""
    assert job_matches_rule(
        _job(location=None), _rule(keywords=[], locations=["sao jose dos campos"])
    )


def test_locations_criterion_matches_a_remote_location():
    assert job_matches_rule(_job(location="Remote"), _rule(keywords=[], locations=["remote"]))


def test_rule_without_locations_keeps_every_location():
    assert job_matches_rule(_job(location="Lisbon, Portugal"), _rule(keywords=[]))


# The term list the live "Remoto" rules carry after the post-deploy audit
# (ADR 032): the workplace labels boards print plus the country/region labels
# they store instead of a city.
REMOTE_TERMS = [
    "remote",
    "remoto",
    "home office",
    "home-office",
    "teletrabalho",
    "anywhere",
    "worldwide",
    "global",
    "qualquer lugar",
    "brazil",
    "brasil",
    "latam",
    "latin america",
    "south america",
    "americas",
]

# Same shape as the stored corpus: tags-only boards, city labels, country-only
# labels and the aggregators' wording ("Anywhere in the World", "Remote - X").
STORED_LOCATION_LABELS = [
    "Remote",
    "Remoto",
    "Home office",
    "Anywhere in the World",
    "Worldwide",
    "Global",
    "Remote - Americas",
    "Latin America, Remote",
    "Brazil",
    "Brasil, BR",
    "Brazil, Uruguay, Peru",
]


def _located(location, terms: list[str]) -> bool:
    return job_matches_rule(_job(location=location), _rule(keywords=[], locations=terms))


def test_locations_criterion_matches_the_labels_boards_actually_store():
    for label in STORED_LOCATION_LABELS:
        assert _located(label, REMOTE_TERMS), label


def test_locations_criterion_still_rejects_an_unlisted_city():
    assert not _located("Hybrid - São Paulo, SP", REMOTE_TERMS)
    assert not _located("Lisbon, Portugal", REMOTE_TERMS)


def test_locations_criterion_does_not_translate_country_spellings():
    """`brazil` and `brasil` are different terms, and `Worldwide` is not `global`."""
    assert _located("Remote - Brazil", ["brazil"])
    assert not _located("Brasil, BR", ["brazil"])
    assert _located("Brasil, BR", ["brazil", "brasil"])
    assert not _located("Worldwide", ["global"])
    assert _located("Worldwide", ["worldwide"])


def test_locations_criterion_matches_a_hyphenated_home_office():
    assert _located("Home-office", ["home-office"])
    assert not _located("Home office", ["home-office"])


def test_a_located_rule_only_ever_narrows_its_keyword_only_twin():
    """Why the shipped rules carry a keyword-only catch-all (ADR 032).

    Adding `locations` cannot widen a rule, and on the measured corpus it
    dropped 84 of 779 keyword hits — so the catch-all, not the located rule,
    is what guarantees a job is not missed.
    """
    jobs = [
        _job(title="Rust Engineer", location="Remote"),
        _job(title="Rust Engineer", location="Brazil"),
        _job(title="Rust Engineer", location="Latin America"),
        _job(title="Rust Engineer", location="Lisbon, Portugal"),
        _job(title="Rust Engineer", location=None),
    ]
    keyword_only = _rule(keywords=["rust"], locations=[])
    located = _rule(keywords=["rust"], locations=REMOTE_TERMS)

    dropped = [
        job
        for job in jobs
        if job_matches_rule(job, keyword_only) and not job_matches_rule(job, located)
    ]
    # The invariant: every located match is also a keyword-only match...
    for job in jobs:
        if job_matches_rule(job, located):
            assert job_matches_rule(job, keyword_only)
    # ...and the fixture contains what the located rule loses (the foreign city).
    assert len(dropped) == 1
    assert dropped[0].location == "Lisbon, Portugal"
