"""Real postings read on 22 Dec 2026, used as fixtures. No network needed."""
from pipeline import jobs, writer
am=dict(id="az:10627794",company="Amazon",title="SDE I Intern, Amazon University Talent Acquisition",location="Bengaluru, Hyderabad, New Delhi, Pune, Chennai",url="https://www.amazon.jobs/en/jobs/10627794/sde-i-intern-amazon-university-talent-acquisition",posted="2026-12-14",deadline="",check="https://www.amazon.jobs/en/jobs/10627794/x",text="Basic qualifications\n- Knowledge of programming languages such as C/C++, Python, Java or Perl\n- Knowledge of computer science fundamentals such as object-oriented design, operating systems, algorithms, data structures, and complexity analysis\n- Currently enrolled in a Bachelor's or Master's Degree in Computer Science, Computer Engineering, or related field at time of application -Year of Graduation 2028\nSoftware Development Engineer 6 months Internship - 2027 (In-Person). Full-time (40 hours/week) for 24 - 26 consecutive weeks (six months) with start dates between July - December 2027")
vi=dict(id="wd:visa:REF090671W",company="Visa",title="Data Engineer (06 months - 24 months experience in Java / Python / Go, Kafka, Flink, Hadoop)",location="IN - Bengaluru, India",url="https://visa.wd5.myworkdayjobs.com/Visa/job/IN---Bengaluru-India/x_REF090671W",posted="2026-12-17",deadline="",check="",text="Data Engineer, 06 months - 24 months experience in Java / Python / Go, Kafka, Flink, Hadoop")
ad=dict(id="wd:adobe:R173562",company="Adobe",title="Adobe Intern FY27",location="Bangalore",url="https://adobe.wd5.myworkdayjobs.com/external_experienced/job/Bangalore/Adobe-Intern-FY27_R173562",posted="2026-12-22",deadline="2026-12-23",check="",text="Working directly with customers to match business problems to technology.\nWhat you'll need: Good understanding of Java, Java EE, Servlets, JSP, Spring and Hibernate. Exposure to PHP, Python, PySpark. JavaScript, SQL queries. GenAI fundamentals, RAG, Embeddings.")
dc=dict(id="az:10627610",company="Amazon",title="Data Center Security Intern, Data Center Security",location="Mumbai",url="https://www.amazon.jobs/en/jobs/10627610/x",posted="2026-12-14",deadline="",check="",text="Basic qualifications\n- Graduation Year: 2027\n- Degree: B.Tech/B.E include CS, IT and Circuital only\n- 6.5 CGPA and above\n- No active backlogs/arrears\nWork with access control and video surveillance software. Write detailed reports.")
J=[jobs.job(**x) for x in (am,vi,ad,dc)]
for j in J: j["years"]=jobs.years_of(j)
S={"az:10627794":dict(hook="Code at Amazon before you graduate",role="SDE Intern, 6 months",who="2028 graduates, CS or related",skills=["Python","Java","Data structures","Algorithms"],tip="Revise arrays, trees and graphs. Say so in your project lines.",caption="A six-month in-person software internship starting between July and December 2027. It suits CS students who graduate in 2028."),
"wd:visa:REF090671W":dict(hook="Six months of experience is enough",role="Data Engineer",who="6 to 24 months of experience",skills=["Java","Python","Kafka","Hadoop"],tip="Put one Kafka or Hadoop project at the top of your resume.",caption="x"),
"wd:adobe:R173562":dict(hook="Adobe wants interns who know Java",role="Adobe Intern FY27",who="Students, internship role",skills=["Java","SQL","JavaScript","RAG"],tip="Build one small RAG demo and link it on your resume.",caption="x"),
"az:10627610":dict(hook="No coding test vibe here",role="Data Center Security Intern",who="2027 B.Tech or B.E, 6.5 CGPA+",skills=[],tip="Check your CGPA and backlogs before you start the form.",caption="x")}


def by(i): return next(j for j in J if j["id"] == i)


def test_only_early_career_jobs_pass():
    assert all(jobs.title_ok(j, 2) and jobs.fresher_fit(j, 2) for j in J if j["company"] != "x")
    for t in ("Sr. Software Dev Engineer", "Lead Software Engineer", "Manager, Accounting", "Software Engineer - Sr. Consultant level (10+ Yrs)",
              "Sr. SW Engineer ( 3 - 5 years of exp in Java)"):
        assert not jobs.title_ok(dict(title=t), 2), t


def test_experience_is_read_correctly():
    assert jobs.years_of(by("wd:visa:REF090671W")) == 0.5
    assert jobs.min_years("5+ years of experience with a Bachelor's, or at least 2 years of work experience with a Master's") == 5
    assert jobs.min_years("15 years of full time education") is None


def test_closed_jobs_are_dropped():
    from datetime import date
    assert jobs.closed(by("wd:adobe:R173562"), date(2026, 12, 23)) and not jobs.closed(by("wd:adobe:R173562"), date(2026, 12, 22))


def test_ai_cannot_add_facts():
    j = by("az:10627794")
    s = writer.checked(dict(S[j["id"]], who="2026 graduates", tip="Pay is 12 LPA", skills=["Python", "Rust", "Java"]), j, 0)
    assert "2026" not in s["who"] and "LPA" not in s["tip"] and s["skills"] == ["Python", "Java"]


def test_good_scripts_survive():
    s = writer.checked(S["wd:visa:REF090671W"], by("wd:visa:REF090671W"), 0)
    assert s["who"] == "6 to 24 months of experience" and s["hook"] == "Six months of experience is enough"
