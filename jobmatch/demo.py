"""Everything here is made up: companies, people, jobs and prices."""
from datetime import date, timedelta

PRO_PRICE = "$9.99"

SAMPLE_RESUME = """Alex Sample (fictional person)
alex.sample@example.com  |  London, ON

Summary
Junior developer who enjoys building web apps and small AI tools.

Skills
Java, Spring Boot, Python, JavaScript, React, HTML, CSS, SQL, MySQL,
REST API, Git, Docker, Machine Learning, Agile, Teamwork, Communication

Experience
Junior Developer Intern Jan 2026 - Present
Sample Maple Software, London, ON
- Build REST API features with Java and Spring Boot.
- Work in an Agile team and review code with Git.
IT Help Desk Assistant Sep 2024 - Aug 2025
Test Valley Schools, London, ON
- Gave technical support and customer service to staff.

Projects
Course Planner May 2025 - Aug 2025
Class project
- A Spring Boot and React web app with a MySQL database.
Photo Sorter Jan 2025 - Apr 2025
Class project
- A Python machine learning project.

Education
Software Development Diploma Sep 2023 - Apr 2025
Example College, London, ON
"""

SAMPLE_TRACKED = [(1, "Interview"), (2, "Applied"), (5, "Saved"), (6, "Saved"), (7, "Rejected")]
# (status, days ago) in order, so the demo dashboard has a week of history. The last one must match SAMPLE_TRACKED.
DEMO_HISTORY = {1: [("Saved", 5), ("Applied", 4), ("Interview", 1)], 2: [("Saved", 2), ("Applied", 0)],
                5: [("Saved", 0)], 6: [("Saved", 1)], 7: [("Saved", 6), ("Applied", 5), ("Rejected", 0)]}

MORE_JOBS = [
    ("Java Developer", "Fictional Cedar Systems", "Toronto, ON", 0, "$68,000-$80,000",
     "Java, Spring Boot, REST API, PostgreSQL and Git. Agile team.\nNice to have: Kubernetes, AWS."),
    ("Front End Developer", "Imaginary Pine Studio", "Waterloo, ON", 1, "$62,000-$72,000",
     "React, TypeScript, JavaScript, HTML, CSS and Git.\nNice to have: Figma, Unit Testing."),
    ("Machine Learning Engineer", "Placeholder Orbit AI", "Montreal, QC", 1, "$85,000-$100,000",
     "Python, PyTorch, Deep Learning, Computer Vision and Docker.\nNice to have: AWS, CI/CD."),
    ("Full Stack Developer", "Make-Believe Harbour Tech", "Remote, Canada", 2, "$75,000-$90,000",
     "JavaScript, Node.js, React, MongoDB and REST API.\nNice to have: TypeScript, Docker."),
    ("LLM Application Developer", "Sample Birch Labs", "Ottawa, ON", 2, "$80,000-$95,000",
     "Python, LLM, REST API, SQL and Git.\nNice to have: Azure, Flask."),
    ("Data Analyst", "Example River Insurance", "London, ON", 3, "$58,000-$66,000",
     "SQL, Excel, Power BI, Data Analysis and Communication.\nNice to have: Python, Tableau."),
    ("QA Automation Analyst", "Demo Summit Software", "Kitchener, ON", 3, "$60,000-$70,000",
     "Java, Unit Testing, Git, Agile and Attention to Detail.\nNice to have: CI/CD."),
    ("IT Support Technician", "Test Valley Schools", "London, ON", 4, "$22-$26 per hour",
     "Technical Support, Active Directory, Networking and Customer Service."),
    ("Junior Cloud Developer", "Fictional Lakeshore Cloud", "Mississauga, ON", 4, "$65,000-$78,000",
     "Python, AWS, Linux, Docker and Git.\nNice to have: Kubernetes, CI/CD."),
    ("Marketing Coordinator", "Imaginary Bloom Foods", "Hamilton, ON", 5, "$48,000-$55,000",
     "Social Media, Content Creation, Canva, Email Marketing and Time Management."),
]


def demo_jobs():
    rows = [
        ("Junior Full Stack Developer", "Sample Maple Software", "London, ON",
         "Build web apps with Java, Spring Boot, React and SQL. Use Git and Agile.\nNice to have: Docker, Azure."),
        ("AI Developer", "Example North Labs", "Toronto, ON",
         "Python, Machine Learning, PyTorch, REST API and Docker.\nPreferred qualifications: AWS, Kubernetes."),
        ("Office Administrator", "Demo Lake Inc.", "London, ON",
         "Scheduling, data entry, Excel, bookkeeping, customer service and attention to detail."),
        ("Customer Support Agent", "Test Harbour Group", "Remote, Canada",
         "Customer service and communication. CRM experience."),
    ]
    rows = [(t, c, p, 0, "", d) for t, c, p, d in rows] + MORE_JOBS
    return [dict(uid=f"demo:{i}", source="demo", title=t, company=c, location=p,
                 description=d + (f"\nSalary (fictional): {pay}" if pay else ""),
                 url="https://example.com/job", posted=(date.today() - timedelta(days=age)).isoformat(), partial=0)
            for i, (t, c, p, age, pay, d) in enumerate(rows, 1)]
