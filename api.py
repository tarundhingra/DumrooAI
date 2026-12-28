"""Run: uvicorn api:app   (then open http://127.0.0.1:8000/docs)"""
import os
from threading import Lock
import duckdb
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from query import MIN_COUNT, cohort

app = FastAPI(title="Private cohort counts")
answered: list[frozenset] = []  # overlap guard: cohorts already released
lock = Lock()

class Query(BaseModel):
    model_config = ConfigDict(extra="forbid")  # no patient-id or free-form filters
    diagnosis: str | None = None
    drug: str | None = None
    min_age: int | None = Field(None, description="Age at first drug start: 18, 40 or 65")
    lab: str | None = None
    above: float | None = Field(None, description="Lab threshold, one decimal", allow_inf_nan=False)
    after_drug: bool = False

@app.post("/count")
def count_patients(q: Query):
    return run(q, os.getenv("CLINICAL_DB", "out/clinical.duckdb"))

def run(q: Query, path: str):
    """All checks live here, shared by the API and the Streamlit app."""
    if q.min_age not in (None, 18, 40, 65) or (q.min_age and not q.drug):
        raise HTTPException(422, "min_age must be 18, 40 or 65 and needs a drug")
    if (q.lab is None) != (q.above is None) or (q.after_drug and not (q.drug and q.lab)):
        raise HTTPException(422, "lab needs above; after_drug needs drug and lab")
    if q.above is not None and round(q.above, 1) != q.above:
        raise HTTPException(422, "threshold allows one decimal only")
    db = duckdb.connect(path, read_only=True)
    try:
        people = cohort(db, **q.model_dump())
    finally:
        db.close()
    with lock:
        if len(people) < MIN_COUNT or any(0 < len(people ^ old) < MIN_COUNT for old in answered):
            raise HTTPException(403, "Refused: result could identify individuals")
        answered.append(people)
    return {"patients": len(people)}
