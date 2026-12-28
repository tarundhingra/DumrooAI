"""Runs the pipeline and query guard on deliberately bad made-up data."""
import subprocess, sys, os
from pathlib import Path
import demo_data

d = demo_data.build()
out = Path(os.getenv("DEMO_OUT", str(d / "t.duckdb")))
subprocess.run([sys.executable, "pipeline.py", "--data", str(d), "--out", str(out)], check=True)

os.environ["CLINICAL_DB"] = str(out)
from fastapi import HTTPException
from api import Query, count_patients
def ask(label, **q):
    try:
        print(label, "->", count_patients(Query(**q)))
    except HTTPException as e:
        print(label, "->", e.status_code, e.detail)

ask("all metformin users (25)", drug="metformin")
ask("differencing: HbA1c subset differs by 5", drug="metformin", lab="4548-4", above=5.7, after_drug=True)
ask("single-out query", lab="4548-4", above=19.9)

# Date shifting: another key gives other shifts, and the answer must stay the same.
answers = []
for key in ["key-a", "key-b"]:
    done = subprocess.run([sys.executable, "pipeline.py", "--data", str(d), "--out", str(d / key / "c.duckdb")],
                          env={**os.environ, "PSEUDONYM_KEY": key}, capture_output=True, text=True, check=True)
    answers.append(done.stdout.strip().splitlines()[-1])
assert answers[0] == answers[1], answers
print("date shifting with two different keys -> same answer")
