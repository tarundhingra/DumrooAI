"""Cohort counting. Returns patient IDs internally; only counts ever leave."""
MIN_COUNT = 10

def cohort(db, schema="", diagnosis=None, drug=None, min_age=None, lab=None, above=None, after_drug=False):
    sql, args = [f"SELECT pid FROM {schema}patients"], []
    if diagnosis:
        sql.append(f"SELECT pid FROM {schema}conditions WHERE code = ?")
        args.append(diagnosis)
    if drug:  # first start per patient, then the age at that start
        sql.append(f"""SELECT pid FROM {schema}medications
            WHERE list_contains(string_split(drug, ' / '), ?)
            GROUP BY pid HAVING arg_min(age, day) >= ?""")
        args += [drug.lower(), min_age or 0]
    if lab:
        if after_drug:  # strictly a later day than the first drug date
            sql.append(f"""SELECT o.pid FROM {schema}observations o JOIN (
                  SELECT pid, min(day) AS first_day FROM {schema}medications
                  WHERE list_contains(string_split(drug, ' / '), ?) GROUP BY pid) f USING (pid)
                WHERE o.code = ? AND o.value > ? AND o.day > f.first_day""")
            args += [drug.lower(), lab, above]
        else:
            sql.append(f"SELECT pid FROM {schema}observations WHERE code = ? AND value > ?")
            args += [lab, above]
    return frozenset(r[0] for r in db.execute(" INTERSECT ".join(sql), args).fetchall())

def count(db, schema="", **filters):
    n = len(cohort(db, schema, **filters))
    return n if n >= MIN_COUNT else None
