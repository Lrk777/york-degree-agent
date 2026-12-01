"""Load test: many students at once. Each simulated student picks a program, looks at the streams, runs a check
a few times while editing their course list, and opens one "every course that counts" list.

    locust -f tests/load/locustfile.py --host http://localhost:8080 --headless -u 500 -r 50 -t 90s \
           --csv load --exit-code-on-error 1
CI fails the job if more than 1% of requests fail or the 95th percentile of /check is over the budget
(tests/load/check_budget.py).
"""
import random

from locust import HttpUser, between, task

YEAR = "FW25/26"
POOL = ["SC/MATH 1013", "SC/MATH 1014", "SC/MATH 1025", "SC/MATH 2030", "SC/MATH 2022", "LE/EECS 1012", "AP/HIST 1010",
        "HH/PSYC 1010", "SC/BIOL 1000", "SC/CHEM 1000", "AP/ECON 1000", "SC/MATH 3090", "SC/MATH 2041"]


def body():
    picked = random.sample(POOL, random.randint(4, len(POOL)))
    courses = [{"course": c, "status": random.choice(["passed"] * 8 + ["in_progress", "failed"])} for c in picked]
    if random.random() < 0.2:
        courses.append({"course": "AP/ECON 1XXX", "credits": 3, "source": "transfer"})
    return {"courses": courses, "options": [random.choice(["Computation", "Optimization", "Business"])]}


class Student(HttpUser):
    wait_time = between(3, 10)           # people read the page between clicks

    def on_start(self):
        self.client.get("/v1/years")
        self.client.get(f"/v1/years/{YEAR}/programs")
        self.client.get(f"/v1/years/{YEAR}/programs/P-DS/options")

    @task(6)
    def check(self):
        self.client.post(f"/v1/years/{YEAR}/programs/P-DS/check", json=body(), name="/check")

    @task(1)
    def eligible(self):
        self.client.post(f"/v1/years/{YEAR}/programs/P-DS/eligible", name="/eligible",
                         json={**body(), "rule_id": "General Education:A.1.1"})

    @task(2)
    def reference(self):
        self.client.get(f"/v1/years/{YEAR}/programs", name="/programs")
