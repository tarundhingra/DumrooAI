# Design, limits and AI log

## How it works
I load the CSVs into DuckDB in memory, clean them there, and save only the columns that are needed.
I chose DuckDB because it handles 1.4 million rows quickly and needs no server.

- **Removed:** exact duplicates, unknown or conflicting patient IDs, missing required fields, and dates that
  are impossible, in the future or before birth. Bad stop and death dates are cleared, but the row stays.
- **Drugs:** reduced to ingredient names. A small table covers products listed only by brand.
- **Units:** HbA1c in mmol/mol is converted to %. Other HbA1c units, or values outside 1-20%, are rejected.
  Some labels for the same unit are merged. Globulin marked g/L has g/dL-sized values, so I treat it as g/dL.
- **Privacy:** names, addresses and ID numbers become keyed made-up IDs. Each patient's dates move by one
  offset. Age is worked out before shifting, so the answer can't change.
- **Queries:** only counts come out, and anything under 10 is refused. Gemini only turns a question into
  filters and never sees patient data.

## Queries that together reveal one person
Two allowed counts can be subtracted to isolate someone. As my own feature, the API remembers the groups it
has released and refuses a new one that differs from any of them by 1-9 patients. The idea came from asking
how I would get around the under-10 rule. It can still be beaten by combining three or more queries, and it
forgets on restart. Next I would store the history, limit queries per user and add noise to counts.This defends against differencing attacks. Claude suggested it while we were building the project.

## What I left out
- Login and rate limits.
- RxNorm lookup. My text rules work offline but could miss unusual drug names.
- Resolving two different results for the same test and day. Both are kept.
- Shifted dates still show the gaps between a patient's events.

## AI log
I used Claude to write the pipeline, API, web app, tests and drafts of these documents. I ran them on my
machine and checked the results (66 for the research question, 215 for diabetes patients on metformin).

What it got wrong:
- A DuckDB query failed on its first run.
- Its 3-20% HbA1c range rejected 4,547 valid synthetic results.
- Its unit rule threw away 14,680 rows that were mostly just labelled differently.
- It first deleted names and IDs, though the task asks for made-up replacements.
- A missing import broke the web app's demo data.
- The Gemini call raised a RuntimeError until the client was kept open in a `with` block.

What changed: the range and unit rules were replaced, made-up IDs were added and the Gemini call was fixed.
I chose Streamlit and gemini-3.5-flash-lite.