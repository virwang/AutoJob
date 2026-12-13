"""Skill dictionary for all job fields. "Display name|alias|alias" per entry."""
import re

_RAW = {
"Software and IT": """Python;Java;JavaScript|js;TypeScript;C#|c sharp;C++;PHP;SQL;HTML|html5;CSS|css3;React|react.js|reactjs;Angular;Vue|vue.js;Node.js|nodejs;Spring Boot|spring framework;.NET|dotnet|asp.net;Django;Flask;REST API|rest apis|restful;Git|github|gitlab;Docker;Kubernetes;AWS|amazon web services;Azure;Google Cloud|gcp;Linux;CI/CD;Agile|scrum;Unit Testing|junit|pytest;MySQL;PostgreSQL|postgres;MongoDB;Networking|tcp/ip;Active Directory;Technical Support|help desk|helpdesk;Cybersecurity|information security""",
"Data and AI": """Machine Learning;Deep Learning;Computer Vision;NLP|natural language processing;LLM|large language model|large language models;PyTorch;TensorFlow;Pandas;Power BI|powerbi;Tableau;Data Analysis|data analytics|data analyst;Statistics|statistical analysis;ETL|data pipeline|data pipelines;SPSS""",
"Office and admin": """Microsoft Office|ms office|office 365|microsoft 365;Excel;PowerPoint;Outlook;Data Entry;Scheduling|calendar management;Bookkeeping;Filing|record keeping|records management;Reception|front desk;Minute Taking|meeting minutes;SharePoint""",
"Finance and accounting": """Accounting;QuickBooks;Payroll;Accounts Payable;Accounts Receivable;Reconciliation|reconciliations;Financial Analysis|financial modelling|financial modeling;Budgeting;Tax Preparation;Sage;SAP""",
"Marketing and sales": """Social Media;SEO|search engine optimization;Google Analytics;Content Creation|content marketing;Copywriting;Canva;Photoshop|adobe photoshop;Illustrator|adobe illustrator;Figma;Email Marketing;Market Research;CRM;Salesforce;Sales|selling;Lead Generation;Account Management""",
"Customer service and retail": """Customer Service|customer support|client service;Cash Handling|cashier;POS|point of sale;Merchandising;Inventory|stock management;Food Safety|food handler;Barista;Call Centre|call center""",
"Operations and trades": """Forklift;Warehouse|warehousing;Shipping and Receiving|shipping/receiving;Supply Chain;Logistics;Procurement|purchasing;Quality Control|quality assurance;WHMIS;Machine Operation|machine operator;AutoCAD;Welding;Electrical;Maintenance""",
"Health and education": """First Aid|cpr;Patient Care;Medical Terminology;Childcare|child care;Lesson Planning;Tutoring;Personal Support|psw""",
"Work skills": """Communication|communicate effectively;Teamwork|team player|collaboration;Leadership|team lead;Problem Solving|problem-solving;Time Management;Attention to Detail|detail-oriented|detail oriented;Organization Skills|organizational skills;Project Management;Training|coaching;Bilingual|french;Multitasking|multi-tasking""",
}

SKILLS = {}  # name -> (category, compiled pattern)
for category, line in _RAW.items():
    for entry in line.split(";"):
        names = entry.strip().split("|")
        alts = "|".join(re.escape(n.lower()) for n in names)
        SKILLS[names[0]] = (category, re.compile(rf"(?<![\w+#])(?:{alts})(?![\w+#])"))

LOOKUP = {n.lower(): n for n in SKILLS}


def find_skills(text):
    low = (text or "").lower()
    return {name for name, (_, pat) in SKILLS.items() if pat.search(low)}


def normalize(user_text):
    """Turn a comma-separated list into canonical skill names (unknown ones kept)."""
    out = []
    for raw in re.split(r"[,\n;]", user_text or ""):
        item = raw.strip()[:50]
        if not item:
            continue
        name = LOOKUP.get(item.lower())
        if not name:
            found = find_skills(item)
            name = found.pop() if len(found) == 1 else item
        if name not in out:
            out.append(name)
    return out[:80]
