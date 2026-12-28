# Mini Clinical Data Platform

My entry for Dumroo Hackathon 2026, Problem 3. It takes the four raw CSV files, cleans them, removes
identifying details and lets you count patients without ever seeing an individual record.

**Research question answer on the provided data: 66**

## Setup

    pip install -r requirements.txt

## Run the pipeline

    python pipeline.py --data path/to/coherent-clinical-data-csv

This one command works on any folder with the same layout. It prints the answer and writes three files to `out/`:

- `clinical.duckdb`: the clean, de-identified data
- `report.csv`: how many rows each rule affected
- `audit.csv`: every rejected or changed row, with the reason

## Try the rest

    python test_bad_inputs.py        # bad inputs, blocked queries, date-shift check
    python -m streamlit run app.py   # web app
    python -m uvicorn api:app        # API, open http://127.0.0.1:8000/docs

The "Ask in English" tab needs a `GEMINI_API_KEY` environment variable (or `.streamlit/secrets.toml`).
Please don't commit the key. The other features work without it.

See `DESIGN.md` for my choices and their limits, and `DEMO.md` for sample output.

Data: Coherent Data Set by MITRE, CC BY 4.0. It is not included here.