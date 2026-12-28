"""Raw CSVs -> one de-identified DuckDB file.  Usage: python pipeline.py --data FOLDER"""
import argparse, csv, hashlib, hmac, os, re, secrets
from pathlib import Path
import duckdb
from query import count

# Only these columns are read into the clean store (allowlist = privacy by default).
FILES = {
    "patients": ["id", "birthdate", "gender"],
    "conditions": ["start", "stop", "patient", "code"],
    "medications": ["start", "stop", "patient", "code", "description"],
    "observations": ["date", "patient", "code", "value", "units", "type"],
}
HBA1C = "4548-4"
# Same quantity under another label (checked in the data): (LOINC code, from, to). Values are unchanged.
RELABEL = [("1742-6", "[iU]/L", "U/L"), ("1920-8", "[iU]/L", "U/L"), ("6768-6", "[iU]/L", "U/L"),
           ("33914-3", "mL/min", "mL/min/{1.73_m2}"), ("10834-0", "g/L", "g/dL")]
DATE_RE = r"^\d{4}-\d{2}-\d{2}($|[T ])"

def load_key():
    """Secret for stable fake IDs: env var, else a local file that is never submitted."""
    if os.getenv("PSEUDONYM_KEY"):
        return os.environ["PSEUDONYM_KEY"].encode()
    path = Path(".secret")
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text().encode()

def digest(key, text):
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()

# Products listed only by brand or shorthand, mapped to ingredients.
BRANDS = {
    "camila": "norethindrone", "errin": "norethindrone", "jolivette": "norethindrone",
    "mirena": "levonorgestrel", "kyleena": "levonorgestrel", "liletta": "levonorgestrel",
    "yaz": "drospirenone / ethinyl estradiol", "levora": "ethinyl estradiol / levonorgestrel",
    "seasonique": "ethinyl estradiol / levonorgestrel", "trinessa": "ethinyl estradiol / norgestimate",
    "ortho tri-cyclen": "ethinyl estradiol / norgestimate", "natazia": "dienogest / estradiol valerate",
    "norinyl": "mestranol / norethindrone", "nuvaring": "ethinyl estradiol / etonogestrel",
    "estrostep": "ethinyl estradiol / ferrous fumarate / norethindrone", "verzenio": "abemaciclib",
    "pulmozyme": "dornase alfa", "vitamin b 12": "vitamin b12", "24hr nicotine": "nicotine",
}
PREFIX = r"^(nda\d+\s+|abuse-deterrent\s+|[\d.]+\s*(hr|ml|actuat)\s+)+"
SALTS = r"\b(hydrochloride|hydrocholoride|bitartrate)\b"

def generic_name(description):
    """'24 HR Metformin hydrochloride 500 MG Tablet [Brand]' -> 'metformin'"""
    text = re.sub(r"\[.*?\]", "", (description or "").lower()).strip()
    for brand, ingredients in BRANDS.items():
        if text.startswith(brand):
            return ingredients
    found = []
    for part in text.split(" / " if re.search(r"\d", text) else "/"):
        part = re.sub(PREFIX, "", part.strip())
        match = re.search(r"([a-z][a-z ,\-]*?)\s+[\d.]+\s*(mg|mcg|ml|unt|unit|meq|g\b|%)", part)
        name = re.sub(SALTS, "", match.group(1) if match else part)
        found.append(" ".join(name.split()))
    return " / ".join(sorted(set(found)))

def log(db, table, action, reason, where):
    """Record the affected rows (file, row number, reason: never values)."""
    db.execute(f"INSERT INTO audit SELECT '{table}', _row, '{action}', '{reason}' FROM {table} WHERE {where}")

def reject(db, table, reason, where):
    log(db, table, "rejected", reason, where)
    db.execute(f"DELETE FROM {table} WHERE {where}")

def columns(db, table):
    return {r[0].lower() for r in db.execute(f"DESCRIBE {table}").fetchall()}

def ingest(db, folder):
    db.execute("CREATE TABLE audit(file VARCHAR, row_no BIGINT, action VARCHAR, reason VARCHAR)")
    for name, needed in FILES.items():
        path = str(folder / f"{name}.csv").replace("'", "''")
        db.execute(f"""CREATE TABLE {name} AS SELECT row_number() OVER () AS _row, *
            FROM read_csv('{path}', header=true, all_varchar=true, store_rejects=true,
                          rejects_table='bad_{name}', rejects_scan='scan_{name}')""")
        columns = [r[0] for r in db.execute(f"DESCRIBE {name}").fetchall()]
        missing = set(needed) - {c.lower() for c in columns}
        if missing:
            raise SystemExit(f"{name}.csv is missing columns: {sorted(missing)}")
        db.execute(f"INSERT INTO audit SELECT '{name}', line, 'rejected', 'malformed_csv_line' FROM bad_{name}")
        # Exact repeats: every source column identical.
        same = ", ".join(f'"{c}"' for c in columns if c != "_row")
        reject(db, name, "exact_duplicate",
               f"_row NOT IN (SELECT min(_row) FROM {name} GROUP BY {same})")

def clean_patients(db):
    reject(db, "patients", "blank_patient_id", "id IS NULL")
    reject(db, "patients", "conflicting_patient_id",
           "id IN (SELECT id FROM patients GROUP BY id HAVING count(*) > 1)")
    reject(db, "patients", "invalid_birthdate",
           f"""birthdate IS NULL OR NOT regexp_matches(birthdate, '{DATE_RE}')
               OR try_cast(left(birthdate,10) AS DATE) IS NULL
               OR try_cast(left(birthdate,10) AS DATE) > current_date""")
    db.execute("ALTER TABLE patients ADD COLUMN born DATE")
    db.execute("UPDATE patients SET born = left(birthdate,10)::DATE")
    db.execute("ALTER TABLE patients ADD COLUMN died DATE")
    if "deathdate" in columns(db, "patients"):
        db.execute("UPDATE patients SET died = try_cast(left(deathdate,10) AS DATE)")
        bad = "deathdate IS NOT NULL AND (died IS NULL OR died < born OR died > current_date)"
        log(db, "patients", "adjusted", "bad_death_date_cleared", bad)
        db.execute(f"UPDATE patients SET died = NULL WHERE {bad}")

def clean_events(db, table, date_col):
    reject(db, table, "blank_required_field", f'patient IS NULL OR code IS NULL OR "{date_col}" IS NULL')
    reject(db, table, "unknown_patient", "patient NOT IN (SELECT id FROM patients)")
    db.execute(f"ALTER TABLE {table} ADD COLUMN day DATE")
    # Calendar date exactly as written: first 10 characters, no timezone conversion.
    db.execute(f"""UPDATE {table} SET day = try_cast(left("{date_col}",10) AS DATE)
                   WHERE regexp_matches("{date_col}", '{DATE_RE}')""")
    reject(db, table, "invalid_date", "day IS NULL OR day > current_date")
    reject(db, table, "date_before_birth",
           f"day < (SELECT born FROM patients p WHERE p.id = {table}.patient)")

def clean_stop(db, table):
    db.execute(f"ALTER TABLE {table} ADD COLUMN end_day DATE")
    db.execute(f"UPDATE {table} SET end_day = try_cast(left(stop,10) AS DATE)")
    bad = "stop IS NOT NULL AND (end_day IS NULL OR end_day < day)"
    log(db, table, "adjusted", "bad_stop_date_cleared", bad)
    db.execute(f"UPDATE {table} SET end_day = NULL WHERE {bad}")

def clean_observations(db):
    db.execute("ALTER TABLE observations ADD COLUMN num DOUBLE")
    db.execute("UPDATE observations SET num = try_cast(value AS DOUBLE), units = trim(units)")
    reject(db, "observations", "blank_value", "value IS NULL")
    reject(db, "observations", "non_numeric_lab_value",
           f"(lower(type) = 'numeric' OR code = '{HBA1C}') AND (num IS NULL OR NOT isfinite(num))")
    log(db, "observations", "adjusted", "text_value_not_kept", "num IS NULL")
    # HbA1c: convert the one other standard unit, reject anything else.
    mmol = f"code = '{HBA1C}' AND lower(units) = 'mmol/mol'"
    log(db, "observations", "adjusted", "hba1c_mmol_mol_to_percent", mmol)
    db.execute(f"UPDATE observations SET num = num*0.09148 + 2.152, units = '%' WHERE {mmol}")
    reject(db, "observations", "wrong_unit", f"code = '{HBA1C}' AND units IS DISTINCT FROM '%'")
    reject(db, "observations", "implausible_hba1c", f"code = '{HBA1C}' AND (num < 1 OR num > 20)")
    for code, old, new in RELABEL:
        where = f"code = '{code}' AND units = '{old}'"
        log(db, "observations", "adjusted", "unit_relabelled", where)
        db.execute(f"UPDATE observations SET units = '{new}' WHERE {where}")
    # Other tests: no safe conversion known, so keep only each test's most common unit.
    db.execute("""CREATE TABLE main_unit AS SELECT code, coalesce(units,'') AS u FROM observations
        WHERE num IS NOT NULL GROUP BY code, u
        QUALIFY row_number() OVER (PARTITION BY code ORDER BY count(*) DESC, u) = 1""")
    reject(db, "observations", "minority_unit",
           """num IS NOT NULL AND coalesce(units,'') <>
              (SELECT u FROM main_unit m WHERE m.code = observations.code)""")

def publish(db, key, out):
    """Write only de-identified columns to disk; raw data stays in memory."""
    db.execute("CREATE TABLE ids(id VARCHAR, pid VARCHAR, shift INTEGER)")
    rows = []
    for (pid,) in db.execute("SELECT id FROM patients").fetchall():
        rows.append((pid, "P-" + digest(key, pid)[:20], -(int(digest(key, "shift" + pid)[:8], 16) % 365 + 1)))
    db.executemany("INSERT INTO ids VALUES (?,?,?)", rows)

    db.execute("CREATE TABLE drugs(description VARCHAR, drug VARCHAR)")
    names = db.execute("SELECT DISTINCT description FROM medications").fetchall()
    db.executemany("INSERT INTO drugs VALUES (?,?)", [(d, generic_name(d)) for (d,) in names])

    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    db.execute(f"ATTACH '{out}' AS safe")
    present = columns(db, "patients")
    tokens = {"name_id": ["first", "last", "maiden"], "address_id": ["address", "city", "zip"],
              "ssn_id": ["ssn"], "drivers_id": ["drivers"], "passport_id": ["passport"]}
    db.create_function("token", lambda kind, text: f"{kind}-{digest(key, kind + text)[:16]}",
                       ["VARCHAR", "VARCHAR"], "VARCHAR")
    made_up = []
    for name, sources in tokens.items():
        used = [f'p."{c}"' for c in sources if c in present]
        if used:  # blank stays blank
            joined = f"nullif(concat_ws('|', {', '.join(used)}), '')"
            made_up.append(f"token('{name[:-3]}', {joined}) AS {name}")
    extra = "".join(", " + m for m in made_up)
    db.execute(f"""CREATE TABLE safe.patients AS SELECT i.pid, p.gender, p.born + i.shift AS birth_date,
        p.died + i.shift AS death_date{extra} FROM patients p JOIN ids i USING(id)""")
    # Age is computed from real dates BEFORE shifting, so shifting cannot change it.
    age = """least(90, year(t.day) - year(p.born) -
             CAST(month(t.day)*100+day(t.day) < month(p.born)*100+day(p.born) AS INTEGER)) AS age"""
    joins = "JOIN patients p ON p.id = t.patient JOIN ids i ON i.id = t.patient"
    base = f"i.pid, t.code, t.day + i.shift AS day, {age}"
    db.execute(f"CREATE TABLE safe.conditions AS SELECT {base}, t.end_day + i.shift AS end_day FROM conditions t {joins}")
    db.execute(f"""CREATE TABLE safe.medications AS SELECT {base}, t.end_day + i.shift AS end_day, d.drug
        FROM medications t {joins} LEFT JOIN drugs d ON d.description IS NOT DISTINCT FROM t.description""")
    db.execute(f"CREATE TABLE safe.observations AS SELECT {base}, t.num AS value, t.units FROM observations t {joins}")
    db.execute("CREATE TABLE safe.audit AS SELECT * FROM audit")

def summarise(db):
    """Rows per rule, including rules that matched nothing and blanks that were kept."""
    hits = {(f, a, r): n for f, a, r, n in db.execute("SELECT file, action, reason, count(*) FROM audit GROUP BY ALL").fetchall()}
    for table in FILES:
        for rule in ["exact_duplicate", "malformed_csv_line"]:
            hits.setdefault((table, "rejected", rule), 0)
        if table != "patients":
            for rule in ["unknown_patient", "blank_required_field", "invalid_date", "date_before_birth"]:
                hits.setdefault((table, "rejected", rule), 0)
    for table in ["conditions", "medications"]:
        hits[(table, "kept", "blank_stop_means_ongoing")] = db.execute(
            f"SELECT count(*) FROM {table} WHERE stop IS NULL").fetchone()[0]
    return sorted((*k, n) for k, n in hits.items())

def write_csv(path, header, rows):
    with path.open("w", newline="") as f:
        csv.writer(f).writerows([header, *rows])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--out", default=Path("out/clinical.duckdb"), type=Path)
    args = ap.parse_args()

    db = duckdb.connect()  # in memory
    ingest(db, args.data)
    clean_patients(db)
    clean_events(db, "conditions", "start"); clean_stop(db, "conditions")
    clean_events(db, "medications", "start"); clean_stop(db, "medications")
    clean_events(db, "observations", "date"); clean_observations(db)
    publish(db, load_key(), args.out)

    report = summarise(db)
    print("\nRows affected by each rule:")
    for row in report:
        print("  %-13s %-9s %-29s %d" % row)
    write_csv(args.out.parent / "report.csv", ["file", "action", "rule", "rows"], report)
    write_csv(args.out.parent / "audit.csv", ["file", "row_number", "action", "reason"],
              db.execute("SELECT * FROM audit ORDER BY ALL").fetchall())
    answer = count(db, "safe.", diagnosis="44054006", drug="metformin", min_age=18,
                   lab="4548-4", above=5.7, after_drug=True)
    print("\nResearch question answer:", answer if answer is not None else "refused (under 10)")

if __name__ == "__main__":
    main()
