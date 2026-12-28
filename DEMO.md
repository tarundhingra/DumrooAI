# Demo output

## Real data: python pipeline.py --data <folder>
```

Rows affected by each rule:
  conditions    kept      blank_stop_means_ongoing      22007
  conditions    rejected  blank_required_field          0
  conditions    rejected  date_before_birth             0
  conditions    rejected  exact_duplicate               0
  conditions    rejected  invalid_date                  0
  conditions    rejected  malformed_csv_line            0
  conditions    rejected  unknown_patient               0
  medications   adjusted  bad_stop_date_cleared         70
  medications   kept      blank_stop_means_ongoing      11819
  medications   rejected  blank_required_field          0
  medications   rejected  date_before_birth             0
  medications   rejected  exact_duplicate               0
  medications   rejected  invalid_date                  0
  medications   rejected  malformed_csv_line            0
  medications   rejected  unknown_patient               0
  observations  adjusted  text_value_not_kept           108308
  observations  adjusted  unit_relabelled               27443
  observations  rejected  blank_required_field          0
  observations  rejected  date_before_birth             0
  observations  rejected  exact_duplicate               1249
  observations  rejected  invalid_date                  0
  observations  rejected  malformed_csv_line            0
  observations  rejected  unknown_patient               0
  patients      rejected  exact_duplicate               0
  patients      rejected  malformed_csv_line            0

Research question answer: 66
```

## Bad inputs (made-up data): python test_bad_inputs.py
Cases: wrong unit, impossible date, unknown patient, duplicate row, same-day test, two identifying queries.
```

Rows affected by each rule:
  conditions    kept      blank_stop_means_ongoing      25
  conditions    rejected  blank_required_field          0
  conditions    rejected  date_before_birth             0
  conditions    rejected  exact_duplicate               0
  conditions    rejected  invalid_date                  0
  conditions    rejected  malformed_csv_line            0
  conditions    rejected  unknown_patient               0
  medications   kept      blank_stop_means_ongoing      25
  medications   rejected  blank_required_field          0
  medications   rejected  date_before_birth             0
  medications   rejected  exact_duplicate               0
  medications   rejected  invalid_date                  0
  medications   rejected  malformed_csv_line            0
  medications   rejected  unknown_patient               0
  observations  rejected  blank_required_field          0
  observations  rejected  date_before_birth             0
  observations  rejected  exact_duplicate               1
  observations  rejected  invalid_date                  1
  observations  rejected  malformed_csv_line            0
  observations  rejected  unknown_patient               1
  observations  rejected  wrong_unit                    1
  patients      rejected  exact_duplicate               0
  patients      rejected  malformed_csv_line            0

Research question answer: 20
all metformin users (25) -> {'patients': 25}
differencing: HbA1c subset differs by 5 -> 403 Refused: result could identify individuals
single-out query -> 403 Refused: result could identify individuals
date shifting with two different keys -> same answer
```
