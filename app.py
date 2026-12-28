"""Run: streamlit run app.py"""
import os, subprocess, sys, tempfile
from pathlib import Path
import streamlit as st
from fastapi import HTTPException

ROOT = Path(__file__).parent
os.chdir(ROOT)

def run_tests(demo_out=None):
    env = {**os.environ, "PSEUDONYM_KEY": "demo-only"}
    if demo_out:
        env["DEMO_OUT"] = str(demo_out)
    done = subprocess.run([sys.executable, "test_bad_inputs.py"], env=env, capture_output=True, text=True)
    return done.stdout if done.returncode == 0 else done.stderr

@st.cache_resource
def database():
    """Real de-identified store if the pipeline was run here, otherwise made-up demo data."""
    real = ROOT / "out" / "clinical.duckdb"
    if real.exists():
        return str(real), False
    demo = Path(tempfile.mkdtemp()) / "demo.duckdb"
    run_tests(demo)
    return str(demo), True

path, is_demo = database()
os.environ["CLINICAL_DB"] = path
from api import Query, count_patients
from llm import MODEL, to_query

def show(query):
    try:
        st.metric("Patients", count_patients(query)["patients"])
    except HTTPException as e:
        st.error(e.detail)

st.title("Mini Clinical Data Platform")
if is_demo:
    st.info("Running on made-up demo patients. No challenge data is deployed.")
research, ask, tests = st.tabs(["Research question", "Ask in English", "Bad input tests"])

with research:
    st.write("How many patients aged 18 or over when they started metformin, with type 2 diabetes, "
             "had at least one HbA1c above 5.7% after their first metformin date?")
    if st.button("Answer"):
        show(Query(diagnosis="44054006", drug="metformin", min_age=18,
                   lab="4548-4", above=5.7, after_drug=True))

with ask:
    question = st.text_input("Question (do not type names or IDs)", max_chars=300)
    if st.button("Ask Gemini") and question:
        key = os.getenv("GEMINI_API_KEY")
        try:
            key = key or st.secrets["GEMINI_API_KEY"]
        except (KeyError, FileNotFoundError):
            pass
        if not key:
            st.warning("Set GEMINI_API_KEY first.")
        else:
            try:
                query = to_query(question, key)
            except ValueError:
                st.warning("I can't turn that into a supported count.")
            except Exception as e:  # network, key or quota problems
                st.error(f"Gemini call failed ({type(e).__name__})")
            else:
                st.caption(f"Filters chosen by {MODEL}; check they match your question:")
                st.json(query.model_dump(exclude_none=True))
                show(query)

with tests:
    st.write("Wrong unit, impossible date, unknown patient, duplicate row and identifying queries.")
    if st.button("Run tests"):
        st.code(run_tests())
