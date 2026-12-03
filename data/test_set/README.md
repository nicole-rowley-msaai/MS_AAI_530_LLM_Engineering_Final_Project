# Test set

`pairs.csv` holds the 40 resume and job-posting pairs that
`evaluation/run_eval.py` reads.

## Contents

| Group | Pairs | Description |
|---|---|---|
| Same-category | 35 | A posting paired with a resume from the same job category |
| Mismatch | 5 | A posting paired with a resume from an unrelated category |
| Gold set | 10 of the 40 | One same-category pair per category plus two mismatches, labeled by hand |
| Calibration | 3 of the gold set | Labeled by all three team members to agree on the rubric |

Job categories: Accountant, Chef, Engineering, Healthcare, HR,
Information Technology, Sales, and Teacher.

## Columns

| Column | Contents |
|---|---|
| `pair_id` | Unique ID, `P01` to `P40` |
| `resume` | The full resume text |
| `job_posting` | The full job posting text |
| `match_type` | `same_category` or `mismatch`, assigned when the set was built |
| `match_reviewed` | `strong`, `partial`, or `weak`, filled in by hand during review |
| `gold` | `True` for the 10 hand-labeled pairs |
| `calibration` | `True` for the 3 pairs labeled by the whole team |
| `resume_category` | Category of the resume in the Resume Dataset |
| `posting_category` | Category the posting was sampled for |
| `job_title`, `company` | From the job posting dataset |
| `posting_skills` | Skills list from the job posting dataset (machine-extracted) |
| `resume_id`, `job_link` | Identifiers in the source datasets |

`run_eval.py` uses the first three columns and ignores the rest.

## Sources

| Data | Dataset | Author |
|---|---|---|
| Resumes | [Resume Dataset](https://www.kaggle.com/datasets/snehaanbhawal/resume-dataset) | Snehaan Bhawal |
| Job postings | [1.3M LinkedIn Jobs & Skills (2024)](https://www.kaggle.com/datasets/asaniczka/1-3m-linkedin-jobs-and-skills-2024) | asaniczka |

The Resume Dataset is published under
[CC0 1.0 Universal](https://creativecommons.org/publicdomain/zero/1.0/).
The job postings come from a dataset made available under the
[ODC Attribution License (ODC-By) v1.0](https://opendatacommons.org/licenses/by/1-0/),
and the job posting portion of `pairs.csv` is shared under the same license.
Each dataset remains subject to the license and terms on its Kaggle page.
See "Data Sources and Credits" in the main README for the full notice.

## How it was built

`evaluation/build_test_set.ipynb` built this file in Google Colab on
2026-11-29 with random seed 530. It matches job titles to eight categories,
keeps United States postings (where the dataset records a country) of 800
to 6,000 characters and resumes of 1,500 to 8,000 characters, and samples without reusing any resume or
posting. Rerunning the notebook with the same seed and dataset versions
reproduces the file.

## Change log

- 2026-12-03: replaced the job posting of P13 because reviewers found the original (Senior Account Executive, The Trade Desk) had no job duties or qualifications. The replacement is option 1 in the original sampling order (seed 530), chosen with evaluation/replace_pair.ipynb. The resume is unchanged. The new posting is Account Executive at Tyler Technologies.

Do not add real resumes that contain personal information.
