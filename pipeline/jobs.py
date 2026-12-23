"""Finds fresher jobs in Hyderabad, the rest of India and abroad, from the public job feeds companies publish themselves."""
import html, json, re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import requests
from . import store

HTTP = requests.Session()
HTTP.headers["User-Agent"] = "JobReels/1.0 (personal job page; reads public job feeds)"
HTTP.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=16, max_retries=requests.adapters.Retry(total=2, backoff_factor=1, status_forcelist=(429, 502, 503), respect_retry_after_header=True, raise_on_status=False)))

CITIES = {"bengaluru": "Bengaluru", "bangalore": "Bengaluru", "hyderabad": "Hyderabad", "pune": "Pune",
          "chennai": "Chennai", "mumbai": "Mumbai", "gurgaon": "Gurugram", "gurugram": "Gurugram", "noida": "Noida",
          "new delhi": "Delhi", "delhi": "Delhi", "kolkata": "Kolkata", "coimbatore": "Coimbatore",
          "ahmedabad": "Ahmedabad", "kochi": "Kochi", "jaipur": "Jaipur", "visakhapatnam": "Visakhapatnam",
          "vijayawada": "Vijayawada", "indore": "Indore", "chandigarh": "Chandigarh", "mohali": "Mohali",
          "thiruvananthapuram": "Thiruvananthapuram", "trivandrum": "Thiruvananthapuram", "nagpur": "Nagpur"}
SENIOR = re.compile(r"\b(senior|sr|staff|principal|lead|manager|mgr|director|head|architect|vp|vice president|president|"
                    r"chief|expert|consultant|specialist ii+|ii|iii|iv|v|[2-9](?!\s*(?:-|–|to|months?|years?|yrs?))|l[3-9]|sde[- ]?[23]|avp|fellow|phd)\b", re.I)
EARLY = re.compile(r"\b(intern|internship|graduate|new grad|fresher|trainee|apprentice|entry[- ]level|campus|university|"
                   r"associate|junior|jr|early career|sde[- ]?(1|i)|engineer[- ]?(1|i))\b", re.I)
TECH = re.compile(r"\b(software|developer|sde|sdet|engineer|data|analyst|qa|quality|test|cloud|devops|security|"
                  r"machine learning|ai|ml|web|frontend|backend|full[- ]?stack|product|design|support)\b", re.I)


def clean(t):
    t = html.unescape(html.unescape(t or ""))
    t = re.sub(r"(?i)<\s*(br|/p|/li|/h\d|/div)\s*/?>", "\n", t)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t\xa0]+", " ", t)).strip()


def cities(text):
    low, out = (text or "").lower(), []
    for k, v in CITIES.items():
        if re.search(rf"\b{k}\b", low) and v not in out: out.append(v)
    return out


def in_india(text):
    return bool(cities(text)) or bool(re.search(r"\bindia\b", text or "", re.I))


def region(text):
    return "hyderabad" if "Hyderabad" in cities(text) else "india" if in_india(text) else "international"


def min_years(text):
    """Experience the posting asks for, in years. None when it doesn't say."""
    text, found = text or "", []
    for m in re.finditer(r"(\d{1,2})\s*(?:months?)?\s*(?:-|–|to)\s*\d{1,2}\s*months?\b", text, re.I):
        near = text[max(0, m.start() - 60):m.end() + 60]
        if re.search(r"experience|exp\b", near, re.I): found.append((m.start(), int(m[1]) / 12))
    num = r"(\d{1,2})(?:\.\d)?\s*(?:\+|plus)?\s*(?:(?:-|–|to)\s*\d{1,2}(?:\.\d)?\s*\+?)?\s*(?:years?|yrs?)\b"
    for m in re.finditer(num, text, re.I):
        near = text[max(0, m.start() - 60):m.end() + 60]
        if re.search(r"education|schooling|old\b", text[m.end():m.end() + 25], re.I): continue
        if len(text) < 200 or re.search(r"experience|exp\b|working|professional|hands[- ]on|relevant", near, re.I):
            found.append((m.start(), int(m[1])))
    if not found: return None
    # Requirements sit together. Take the strictest number near the first one, so a job
    # that wants 5 years with a Bachelor's isn't shown to freshers as a 2 year job.
    first = min(p for p, _ in found)
    return max(y for p, y in found if p - first <= 250)


def job(**k):
    k["cities"] = cities(k["location"]); k["region"] = region(k["location"]); k["title"] = re.sub(r"\s+", " ", k["title"]).strip()
    return k


def get(url, **kw):
    r = HTTP.get(url, timeout=25, **kw); r.raise_for_status(); return r.json()


# ---------- one reader per careers system ----------
def greenhouse(c):
    out = []
    for j in get(f"https://boards-api.greenhouse.io/v1/boards/{c['id']}/jobs", params={"content": "true"})["jobs"]:
        loc = (j.get("location") or {}).get("name", "")
        offices = " ".join(o.get("location") or o.get("name") or "" for o in j.get("offices", []))
        out.append(job(id=f"gh:{c['id']}:{j['id']}", company=c["name"], title=j["title"], location=loc or offices,
                       url=j["absolute_url"], text=clean(j.get("content")), posted=(j.get("first_published") or j.get("updated_at") or "")[:10],
                       deadline=(j.get("application_deadline") or "")[:10],
                       check=f"https://boards-api.greenhouse.io/v1/boards/{c['id']}/jobs/{j['id']}"))
    return out


def lever(c):
    out = []
    for j in get(f"https://api.lever.co/v0/postings/{c['id']}", params={"mode": "json"}):
        cat = j.get("categories") or {}
        loc = ", ".join(cat.get("allLocations") or [cat.get("location") or ""])
        if j.get("country") == "IN" and not in_india(loc): loc = f"{loc}, India".strip(", ")
        text = "\n".join([j.get("descriptionPlain") or ""] + [f"{l['text']}\n{clean(l['content'])}" for l in j.get("lists", [])])
        out.append(job(id=f"lv:{c['id']}:{j['id']}", company=c["name"], title=j["text"], location=loc, url=j["hostedUrl"], text=text,
                       posted=datetime.fromtimestamp(j["createdAt"] / 1000).date().isoformat() if j.get("createdAt") else "",
                       deadline="", check=f"https://api.lever.co/v0/postings/{c['id']}/{j['id']}"))
    return out


def smartrecruiters(c):
    base, out, off = f"https://api.smartrecruiters.com/v1/companies/{c['id']}/postings", [], 0
    while off < 1000:
        d = get(base, params={"country": "in", "limit": 100, "offset": off})
        for j in d["content"]:
            level = (j.get("experienceLevel") or {}).get("id", "")
            if level in ("mid_senior_level", "director", "executive"): continue
            loc = j.get("location") or {}
            out.append(job(id=f"sr:{c['id']}:{j['id']}", company=c["name"], title=j["name"],
                           location=loc.get("fullLocation") or loc.get("city") or "India",
                           url=f"https://jobs.smartrecruiters.com/{c['id']}/{j['id']}", text="", posted=(j.get("releasedDate") or "")[:10],
                           deadline="", check=f"{base}/{j['id']}", detail="smartrecruiters"))
        off += 100
        if off >= d.get("totalFound", 0): break
    return out


def amazon(c):
    out = {}
    for q, place in [(q, {"normalized_country_code[]": "IND"}) for q in c["queries"]] + [("software intern", {}), ("university graduate", {})]:
        d = get("https://www.amazon.jobs/en/search.json", params={**place, "base_query": q, "result_limit": 100, "sort": "recent"})
        for j in d.get("jobs", []):
            places = []
            for l in j.get("locations") or []:
                try: places.append(json.loads(l).get("normalizedCityName") or "")
                except (ValueError, AttributeError, TypeError): pass
            try: posted = datetime.strptime(j.get("posted_date", ""), "%B %d, %Y").date().isoformat()
            except ValueError: posted = ""
            text = "\n".join(["Basic qualifications", clean(j.get("basic_qualifications")), clean(j.get("description"))])
            url = "https://www.amazon.jobs" + j["job_path"]
            out[j["id_icims"]] = job(id=f"az:{j['id_icims']}", company=c["name"], title=j["title"],
                                     location=", ".join(p for p in places if p) or j.get("normalized_location") or ("India" if place else ""),
                                     url=url, text=text, posted=posted, deadline="", check=url,
                                     years=min_years(clean(j.get("basic_qualifications"))))
    return list(out.values())


def workday(c):
    base, out = f"https://{c['host']}/wday/cxs/{c['tenant']}/{c['site']}", {}
    for q in ("India intern", "India graduate", "India associate", "India software engineer", "India analyst", "India", "intern", "new graduate"):
        for off in (0, 20, 40):
            r = HTTP.post(f"{base}/jobs", json={"appliedFacets": {}, "limit": 20, "offset": off, "searchText": q}, timeout=25)
            r.raise_for_status(); d = r.json(); posts = d.get("jobPostings") or []
            for j in posts:
                path = j.get("externalPath")
                if not path: continue
                loc = f"{j.get('locationsText') or ''} {path.split('/')[2].replace('-', ' ') if path.count('/') > 2 else ''}"
                if re.fullmatch(r"\s*\d+ Locations\s*", loc) and q.startswith("India"): loc += " India"
                out[path] = job(id=f"wd:{c['tenant']}:{path.rsplit('_', 1)[-1]}", company=c["name"], title=j["title"], location=loc,
                                url=f"https://{c['host']}/{c['site']}{path}", text="", posted=workday_date(j.get("postedOn")),
                                deadline="", check=base + path, detail="workday")
            if len(posts) < 20: break
    return list(out.values())


def workday_date(t):
    t = (t or "").lower()
    days = 0 if "today" in t else 1 if "yesterday" in t else int((re.search(r"\d+", t) or ["30"])[0])
    return (date.today() - timedelta(days=days)).isoformat()


READERS = dict(greenhouse=greenhouse, lever=lever, smartrecruiters=smartrecruiters, amazon=amazon, workday=workday)


def add_detail(j):
    """Some systems only give the description one job at a time, so it is read just for the shortlist."""
    if j.get("text") or not j.get("detail"): return j
    d = get(j["check"])
    if j["detail"] == "workday":
        i = d["jobPostingInfo"]
        j["text"], j["deadline"] = clean(i.get("jobDescription")), (i.get("endDate") or "")[:10]
        j["location"] = ", ".join([i.get("location") or ""] + (i.get("additionalLocations") or []))
        country = (i.get("country") or {}).get("descriptor") or ""
        if country and country.lower() not in j["location"].lower(): j["location"] += f", {country}"
    else:
        s = (d.get("jobAd") or {}).get("sections") or {}
        j["text"] = "\n".join(clean((s.get(k) or {}).get("text")) for k in ("qualifications", "jobDescription", "additionalInformation"))
        j["url"] = d.get("postingUrl") or j["url"]
    j["cities"], j["region"] = cities(j["location"]), region(j["location"])
    return j


# ---------- choosing ----------
def title_ok(j, max_years):
    t = j["title"]
    y = min_years(t)
    if y is not None and y > max_years: return False
    return not SENIOR.search(re.sub(r"\([^)]*\)", " ", t)) or (y is not None and y <= max_years and not re.search(r"\b(senior|sr|lead|manager)\b", t, re.I))


def years_of(j):
    y = min_years(j["title"])
    if y is not None: return y
    if j.get("years") is not None: return j["years"]
    return min_years(j.get("text"))


def fresher_fit(j, max_years):
    y = years_of(j)
    if y is not None: return y <= max_years
    # No number anywhere: only accept it when the title itself says it is an early-career role.
    return bool(EARLY.search(j["title"]))


def score(j):
    y, s = years_of(j), 0
    s += 40 if EARLY.search(j["title"]) else 0
    s += 25 if TECH.search(j["title"]) else 0
    s += {0: 30, 1: 18, 2: 6}.get(int(y), 0) if y is not None else 10
    s += 10 if "Hyderabad" in j["cities"] or "Bengaluru" in j["cities"] else 0
    try: s -= min(40, (date.today() - date.fromisoformat(j["posted"])).days)
    except ValueError: s -= 15
    return s


def closed(j, on=None):
    return bool(j.get("deadline")) and j["deadline"] <= (on or date.today()).isoformat()


def find(progress=lambda m: None):
    """Reads every company, returns (jobs best first, problems)."""
    cfg, companies = store.settings(), json.loads((store.ROOT / "companies.json").read_text(encoding="utf-8"))
    mx, found, problems = cfg["max_years"], [], []

    def one(c):
        try: return c, READERS[c["system"]](c), None
        except Exception as e: return c, [], f"{c['name']}: {type(e).__name__} {str(e)[:120]}"
    with ThreadPoolExecutor(6) as ex:
        for c, js, err in ex.map(one, companies):
            if err: problems.append(err)
            progress(f"Read {c['name']}: {len(js)} jobs")
            found += js
    used = store.history()
    # Jobs abroad must say in the title that they are early-career, which also keeps the number of pages read small.
    short = [j for j in found if j["id"] not in used and title_ok(j, mx) and (j["region"] != "international" or EARLY.search(j["title"]))]

    def detail(j):
        try: return add_detail(j)
        except Exception as e: problems.append(f"{j['company']} {j['title'][:40]}: {type(e).__name__}"); return None
    progress(f"Checking {len(short)} possible fresher jobs")
    with ThreadPoolExecutor(6) as ex: short = [j for j in ex.map(detail, short) if j]
    good, seen = [], set()
    for j in sorted(short, key=score, reverse=True):
        key = (j["company"], re.sub(r"\W+", "", j["title"].lower()))
        if key in seen or closed(j) or not fresher_fit(j, mx): continue
        seen.add(key); j["years"] = years_of(j); good.append(j)
    return good, problems


def still_open(j):
    """True, False, or None when the site can't be reached (so nothing is thrown away over a bad connection)."""
    if closed(j): return False
    try:
        r = HTTP.get(j["check"], timeout=25)
        if r.status_code in (404, 410): return False
        if r.status_code != 200: return None
        if j["id"].startswith("wd:"):
            i = r.json().get("jobPostingInfo") or {}
            return bool(i.get("posted", True) and i.get("canApply", True))
        if j["id"].startswith("sr:"): return r.json().get("active", True) is not False
        if j["id"].startswith("az:"): return j["id"][3:] in r.url and "no longer" not in r.text.lower()
        return True
    except (requests.RequestException, ValueError):
        return None
