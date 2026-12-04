import pytest

from app.matching import matches, parse_rule, search_query


@pytest.mark.parametrize(
    "rule,text,expected",
    [
        ("rocket launch", "Launch of the ROCKET today", True),
        ("rocket launch", "rocket only", False),
        ("cat", "category news", False),
        ('"rocket launch"', "rocket launch live", True),
        ('"rocket launch"', "launch rocket", False),
        ("starship -crash", "starship crash video", False),
        ("starship -crash", "starship flight", True),
        ("#starship", "watching starship now", True),
        ("starship", "#starship clip", True),
        ("C++", "learning C++ today", True),
        ("pokémon", "Pokémon Day", True),
        ("AT&T", "AT&T outage", True),
        ("C++", "C", False),
        ("starship", "", False),
        ("starship", None, False),
        ("-crash", "starship flight", False),
        ("", "starship flight", False),
    ],
)
def test_matches(rule, text, expected):
    assert matches(parse_rule(rule), text) is expected


def test_parse_rule_structure():
    rule = parse_rule('a "b c" -d #e')
    assert rule.words == ("a", "e")
    assert rule.phrases == ("b c",)
    assert rule.excluded == ("d",)


def test_search_query():
    assert search_query(parse_rule('a "b c" -d')) == 'a "b c"'
