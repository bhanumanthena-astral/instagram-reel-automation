"""The daily run: find jobs, keep the 5 most appealing ones, save them for the reels and as an Excel file.

python -m pipeline.pick            once a day, does nothing if today is already picked
python -m pipeline.pick --force    pick today again
"""
import argparse, sys
from datetime import datetime, timedelta, timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from . import jobs, store, writer

IST = timezone(timedelta(hours=5, minutes=30))
# Names people stop scrolling for. This only changes the order, never whether a job qualifies.
WELL_KNOWN = {"Amazon", "Adobe", "NVIDIA", "Visa", "Mastercard", "Stripe", "Databricks", "Bosch", "Cloudflare", "Razorpay", "MongoDB", "CRED", "Groww", "Meesho"}
ORDER = ("hyderabad", "india", "international")


HARD_SELL = jobs.re.compile(r"\b(mba|legal|counsel|level 3|ftc|sme|variable)\b", jobs.re.I)


def appeal(j):
    y, s = j.get("years"), jobs.score(j)
    s += 25 if j["company"] in WELL_KNOWN else 0
    s += 25 if jobs.re.search(r"\bintern", j["title"], jobs.re.I) else 0
    s -= 30 if y is not None and y >= 2 else 0          # most followers are students or freshers
    s -= 20 if not jobs.TECH.search(j["title"]) else 0
    return s - (25 if HARD_SELL.search(j["title"]) else 0)


def choose(found, mix, n=5, is_open=jobs.still_open):
    """Fills each region's share with different companies, then tops up with the best of the rest."""
    ranked, out, checked = sorted(found, key=appeal, reverse=True), [], {}

    def take(pool, limit, per_company=1):
        for j in pool:
            if limit <= 0 or len(out) >= n: return
            if j in out or sum(o["company"] == j["company"] for o in out) >= per_company: continue
            if j["id"] not in checked: checked[j["id"]] = is_open(j) is True
            if checked[j["id"]]: out.append(j); limit -= 1
    for r in ORDER:
        pool, before = [j for j in ranked if j["region"] == r], len(out)
        strong = [j for j in pool if (j.get("years") or 0) < 2]
        take(strong, mix.get(r, 0))
        take(strong, mix.get(r, 0) - (len(out) - before), per_company=2)
    take(ranked, n, per_company=2)
    # Never the same company twice in a row when it can be avoided.
    for i in range(1, len(out)):
        if out[i]["company"] == out[i - 1]["company"]:
            k = next((k for k in range(i + 1, len(out)) if out[k]["company"] != out[i]["company"]), None)
            if k: out[i], out[k] = out[k], out[i]
    return out


def who(j):
    y = j.get("years")
    if jobs.re.search(r"\bintern", j["title"], jobs.re.I): return "Internship"
    return "Not stated" if y is None else "Freshers" if y == 0 else f"{y:g}+ years"


def sheet(ws, rows):
    heads = ["#", "Company", "Role", "Where", "Region", "Experience", "Posted", "Apply by", "Apply link"]
    ws.append(heads)
    for i, j in enumerate(rows, 1):
        ws.append([i, j["company"], j["title"], j["location"], j["region"].title(), who(j), j.get("posted") or "", j.get("deadline") or "Not stated", j["url"]])
        for c in ws[ws.max_row]:
            if isinstance(c.value, str): c.data_type = "s"       # text from websites is never treated as a formula
        link = ws.cell(ws.max_row, 9)
        if j["url"].startswith("https://"): link.hyperlink = j["url"]; link.font = Font(color="2B47D1", underline="single")
    for c in ws[1]: c.font, c.fill = Font(bold=True, color="F8F4EA"), PatternFill("solid", fgColor="1D1A15")
    for i, w in enumerate([5, 16, 52, 36, 15, 14, 13, 13, 70], 1): ws.column_dimensions[get_column_letter(i)].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row: c.alignment = Alignment(vertical="top", wrap_text=c.column in (3, 4))
    ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions


def excel(top, everything, path):
    wb = Workbook(); wb.active.title = "Top 5"; sheet(wb.active, top); sheet(wb.create_sheet("All good jobs"), everything)
    path.parent.mkdir(parents=True, exist_ok=True); wb.save(path)


def wall(everything, limit=26):
    """Real openings shown moving in the background of the reels: company and role only."""
    out = []
    for j in everything:
        role = writer.short_role(j["title"])
        if sum(c == j["company"] for c, _ in out) < 4 and all(role != r for _, r in out) and not jobs.cities(role) and len(role) > 5: out.append((j["company"], role))
        if len(out) == limit: break
    return "|".join("~".join(x).replace("|", " ") for x in out)


def main(force=False):
    today, cfg, used = datetime.now(IST).date().isoformat(), store.settings(), store.history()
    if not force and store.load(store.JOBS / "today.json", {}).get("day") == today: print("Today is already picked."); return 0
    if force: store.save(store.JOBS / "history.json", {k: v for k, v in used.items() if v != today})
    found, problems = jobs.find(print)
    top = choose(found, cfg["mix"])
    for p in problems: print("PROBLEM", p)
    if not top: print("No open jobs found, so nothing was changed."); return 1
    keep = ("id", "company", "title", "location", "cities", "region", "url", "check", "posted", "deadline", "years")
    everything = sorted(found, key=appeal, reverse=True)
    store.save(store.JOBS / "today.json", {"day": today, "wall": wall(everything), "jobs": [{"n": i, **{k: j.get(k) for k in keep}, "text": j["text"][:5000]} for i, j in enumerate(top, 1)], "problems": problems})
    store.save(store.JOBS / "history.json", {**store.history(), **{j["id"]: today for j in top}})
    excel(top, everything, store.JOBS / "jobs.xlsx")
    print(f"\n{len(found)} good jobs, {len(top)} picked for {today}:")
    for j in top: print(f"  {j['region']:<14}{j['company']}: {j['title']} ({j['location'][:60]})")
    return 0


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--force", action="store_true"); sys.exit(main(a.parse_args().force))
