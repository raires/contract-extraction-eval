from datetime import date

import pytest

from contract_extraction_eval.normalize import date_is_written, normalize, parse_date, stated_in


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("5/8/2014", date(2014, 5, 8)),
        ("5/8/14", date(2014, 5, 8)),
        ("2014-05-08", date(2014, 5, 8)),
        ("1/1/49", date(2049, 1, 1)),
        ("1/1/50", date(1950, 1, 1)),
        ("31/01/2025", date(2025, 1, 31)),
        ("2/30/2014", None),
        ("May 2014", None),
    ],
)
def test_parse_date(text, expected):
    assert parse_date(text) == expected


@pytest.mark.parametrize(
    ("text", "written"),
    [
        ("made this 8th day of May 2014", True),
        ("May 8,  2014", True),
        ("8 May 2014", True),
        ("on 05/08/14", True),
        ("five years after May 8, 2009", False),
        ("May 18, 2014", False),
    ],
)
def test_date_is_written(text, written):
    assert date_is_written(date(2014, 5, 8), text) is written


def test_unreadable_date_is_an_answer_not_a_blank():
    assert normalize("agreement_date", "May 2014") == {"may 2014"}
    assert normalize("expiration_date", "Perpetual") == {"perpetual"}


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("Province of Ontario, Canada", "Ontario"),
        ("British Columbia,Canada", "British Columbia, Canada"),
        ("England; Wales", "England and Wales, UK"),
        ("England, United Kingdom; Wales, United Kingdom", "England"),
        ("State of New York", "New York"),
        ("People's Republic of China", "China"),
        ("PRC", "China"),
        ("California; United States", "State of California"),
        ("New York; Massachussets", "Massachusetts and New York"),
    ],
)
def test_same_place(left, right):
    assert normalize("governing_law", left) == normalize("governing_law", right)


def test_different_places():
    assert normalize("governing_law", "United States") == {"united states"}
    assert normalize("governing_law", "Delaware, Illinois") == {"delaware", "illinois"}
    assert normalize("governing_law", "California; Hong Kong") != {"california"}


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ('iBio Inc.; Beijing CC-Pharming Ltd. ("CC-Pharming")', {"ibio", "beijing cc pharming"}),
        (
            "Novo Integrated Sciences Inc. (“NVOS”); Harvest Gold Farms Inc. (“HGF”); "
            "NVOS and HGF (collectively as the “Parties”)",
            {"novo integrated sciences", "harvest gold farms"},
        ),
        ('(IBM Corp. ("IBM"); MSL, Inc. ("MSL"))', {"ibm", "msl"}),
        ('Hertz, L.L.C.; individually as a "Party"', {"hertz"}),
        ("AT&T Corp.; The Babcock and Wilcox Company", {"at and t", "babcock and wilcox"}),
        ('MP3.com Inc. "MP3.com"', {"mp3com"}),
        ("Football Museum, Inc. d/b/a Hall of Fame", {"football museum"}),
        ("CNS, Inc.; WPD Pharma SP. z o.o.", {"cns", "wpd pharma"}),
        ("Natural Gas Company, a division of Western Gas Company", {"natural gas"}),
        ("Jaguar, Inc. and its affiliates", {"jaguar"}),
        ("Merck & Co., Inc.; Telco Pte, Ltd.; Merck and Telco Pte, Ltd.", {"merck", "telco"}),
        ('Stremick\'s Foods, LLC ("Heritage"); Franchisee', {"stremicks foods"}),
        (
            'DATEC (PNG) LIMITED ("Datec"); Telia AB (publ); Acme Inc.',
            {"datec png", "telia ab", "acme"},
        ),
        (
            "Dialog Semiconductor (UK) Ltd.; Dynamic (Pty) Ltd",
            {"dialog semiconductor uk", "dynamic"},
        ),
        (
            "Acme (the Company) Holdings; Votocast (dba newkleus) Inc.",
            {"acme holdings", "votocast"},
        ),
        ('Party City Corp.; each a "Party"; Zed Inc.', {"party city", "zed"}),
        ("Acme Inc.; ______________ (“you”)", {"acme"}),
    ],
)
def test_parties(text, names):
    assert normalize("parties", text) == names


def test_yes_no():
    assert normalize("cap_on_liability", "No") == normalize("cap_on_liability", None) == set()
    assert normalize("cap_on_liability", "Yes") == {"yes"}


@pytest.mark.parametrize(
    ("field", "value", "quote", "stated"),
    [
        ("governing_law", "China", "governed by PRC Laws.", True),
        ("governing_law", "Ohio", "governed by the laws of Texas", False),
        ("agreement_date", "2019-08-01", "effective as of1 August 2019", True),
        ("agreement_date", "2019-08-01", "2 August 2019", False),
        (
            "parties",
            "AT&T Corp.; Dialog (UK) Ltd.",
            "between AT&T Corp. and Dialog (UK) Ltd.",
            True,
        ),
        ("parties", "Acme Inc.; Zed LLC", "Acme Inc.", False),
        ("expiration_date", "2019-08-01", "five years", None),
        ("cap_on_liability", "Yes", "anything", None),
    ],
)
def test_stated_in(field, value, quote, stated):
    assert stated_in(field, normalize(field, value), quote) is stated
