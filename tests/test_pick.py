"""Choosing the day's five jobs, and the Excel file."""
import openpyxl
from datetime import date
from pipeline import jobs, pick


def j(i, company, where, title="Software Engineer Intern", years=None):
    x = jobs.job(id=str(i), company=company, title=title, location=where, url=f"https://x.test/{i}", text="t", posted=date.today().isoformat(), deadline="", check="")
    return {**x, "years": years}


POOL = [j(1, "Amazon", "Hyderabad"), j(2, "NVIDIA", "Hyderabad, India"), j(3, "Visa", "Bengaluru"), j(4, "Groww", "Pune"), j(5, "Adobe", "San Jose, United States"), j(6, "Stripe", "Dublin")]
MIX = {"hyderabad": 2, "india": 2, "international": 1}


def test_regions():
    assert [jobs.region(x) for x in ("Bengaluru, Hyderabad", "Remote, India", "Indiana, United States", "Munich")] == ["hyderabad", "india", "international", "international"]


def test_months_in_a_title_are_not_seniority():
    assert jobs.title_ok(dict(title="Software Engineer Intern - 6 months"), 2)
    assert not jobs.title_ok(dict(title="Software Engineer 3"), 2)


def test_mix_of_places_and_companies():
    out = pick.choose(POOL, MIX, is_open=lambda x: True)
    assert len(out) == 5 and [x["region"] for x in out].count("international") == 1
    assert len({x["company"] for x in out}) == 5


def test_only_jobs_confirmed_open_are_picked():
    out = pick.choose(POOL, MIX, is_open=lambda x: {"1": False, "3": None}.get(x["id"], True))
    assert not {"1", "3"} & {x["id"] for x in out}


def test_never_more_than_two_from_one_company_or_a_repeat():
    out = pick.choose([j(i, "Amazon", "Hyderabad") for i in range(9)], MIX, is_open=lambda x: True)
    assert len(out) == 2 == len({x["id"] for x in out})


def test_excel_opens_and_never_runs_website_text(tmp_path):
    pick.excel([j(1, "Amazon", "Hyderabad", title="=HYPERLINK(\"http://bad\")")], POOL, tmp_path / "a.xlsx")
    wb = openpyxl.load_workbook(tmp_path / "a.xlsx")
    assert wb.sheetnames == ["Top 5", "All good jobs"] and wb["Top 5"]["C2"].data_type == "s" and wb["All good jobs"].max_row == 7
