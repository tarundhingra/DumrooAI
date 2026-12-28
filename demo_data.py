"""Made-up patients with deliberate bad rows (no real or supplied data)."""
import tempfile
from pathlib import Path

def build():
    d = Path(tempfile.mkdtemp())
    def write(name, header, rows):
        (d / f"{name}.csv").write_text("\n".join([header, *rows]) + "\n")

    ids = [f"test-{i}" for i in range(25)]
    write("patients", "Id,BIRTHDATE,GENDER,FIRST,SSN", [f"{p},1970-01-01,F,Fake,000-{i}" for i, p in enumerate(ids)])
    write("conditions", "START,STOP,PATIENT,CODE", [f"2010-01-01,,{p},44054006" for p in ids])
    met = "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet"
    write("medications", "START,STOP,PATIENT,CODE,DESCRIPTION",
          [f"2011-01-01T10:00:00Z,,{p},860975,{met}" for p in ids])
    good = [f"2012-01-01T00:00:00Z,{p},4548-4,6.5,%,numeric" for p in ids[:20]]
    bad = ["2012-01-01,test-20,4548-4,140,mg/dL,numeric",   # wrong unit
           "2012-02-30,test-21,4548-4,6.5,%,numeric",       # impossible date
           "2012-01-01,nobody,4548-4,6.5,%,numeric",        # unknown patient
           "2011-01-01,test-22,4548-4,6.5,%,numeric",       # same day as metformin: not counted
           good[0]]                                         # duplicate
    write("observations", "DATE,PATIENT,CODE,VALUE,UNITS,TYPE", good + bad)
    return d
