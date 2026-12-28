"""Plain English -> query filters. Gemini sees only the question, never any patient data."""
from google import genai
from api import Query

MODEL = "gemini-3.5-flash-lite"
PROMPT = """Turn the question into JSON filters for a patient count. Keys (omit unused ones):
diagnosis: SNOMED code as string (type 2 diabetes = "44054006")
drug: lowercase generic name
min_age: 18, 40 or 65, age when the drug was first started
lab: LOINC code as string (HbA1c = "4548-4")
above: number, count results strictly greater than this
after_drug: true if the lab must be after the first drug date
If the question needs anything else (below, between, names, IDs, lists), return {"unsupported": true}."""

def to_query(question: str, api_key: str) -> Query:
    with genai.Client(api_key=api_key) as client:
        	reply = client.models.generate_content(
            		model=MODEL, contents=question,
            		config={"system_instruction": PROMPT, "response_mime_type": "application/json"})
    query = Query.model_validate_json(reply.text)  # unknown keys are rejected
    if not (query.diagnosis or query.drug or query.lab):
        raise ValueError("no filter found")
    return query
