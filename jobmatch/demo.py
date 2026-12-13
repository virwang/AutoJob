from datetime import date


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
    return [dict(uid=f"demo:{i}", source="demo", title=t, company=c, location=p, description=d,
                 url="https://example.com/job", posted=date.today().isoformat(), partial=0)
            for i, (t, c, p, d) in enumerate(rows, 1)]
