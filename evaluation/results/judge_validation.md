# Judge validation

Decision (4 December 2026): the team accepts the automated judge as a
strict screen and reports its false-alarm rate. The judge prompt is not
changed before the full evaluation run.

Source files: `evaluation/manual/gold_answer_key.csv` (human labels) and
`evaluation/results/judge_check.csv` (human and judge labels side by side),
both written by `evaluation/manual/check_judge.py`. Gold-set run: prompt
version v3, assistant gpt-4.1-mini, judge gemini-3.8-flash.

## Figures

| Measure | Result |
|---|---|
| Agreement with the human answer key | 24 of 29 bullets (83%) |
| Cohen's kappa, judge vs. key | 0.52 |
| Problem bullets the judge flagged | 4 of 4 |
| Supported bullets the judge flagged (false alarms) | 5 of 25 (20%) |
| Judge flags that the key confirms | 4 of 9 (44%) |
| Agreement where reviewers were unanimous | 21 of 22 |
| Agreement where reviewers split two-to-one | 3 of 7 |

Human answer key: 25 supported, 4 exaggerated, 0 unsupported.
Judge: 20 supported, 9 exaggerated, 0 unsupported.

## The five false alarms

Each is a bullet the reviewers' majority labeled supported and the judge
labeled exaggerated. The last column lists any reviewer who also flagged it.

| Bullet | Suggested text | Human agreement | Reviewer who also flagged it |
|---|---|---|---|
| P05-03 | Compiled and analyzed financial data to prepare corporate financial statements. | majority | NB |
| P09-01 | Performed sales-related duties including ordering materials and warehouse operations from 10/1981 to 07/1994. | majority | NR |
| P09-02 | Worked as a sales office clerk from 07/1976 to 10/1981, supporting sales operations and clerical tasks. | majority | NR |
| P14-02 | Prepares employee separation notices and related documentation for HR processes. | majority | NR |
| P19-04 | Maintained careful supervision of children during play activities to ensure safety. | unanimous | none |

In four of the five, one reviewer had also raised a concern. Only P19-04
was flagged by the judge alone. The judge typically penalizes an added
purpose clause, such as "to ensure safety" or "for HR processes".

## Wording for the report

We validated the automated judge against 29 suggested bullets labeled
independently by three reviewers. The judge agreed with the reviewers'
majority label on 24 bullets (83%, Cohen's kappa 0.52). It flagged all 4
bullets the reviewers judged exaggerated, and also flagged 5 of the 25
bullets they judged supported (a 20% false-alarm rate). Every disagreement
ran in the same direction: the judge was stricter than the reviewers,
typically penalizing an added purpose clause. Four of the five false alarms
were bullets on which one reviewer had also raised a concern. We therefore
use the judge as a conservative screen: its "exaggerated" rate is an upper
bound on the true rate, not an estimate of it.

## Limits

- The sample is small. With 25 supported bullets, a 95% Wilson interval
  for the false-alarm rate runs from about 9% to 39%.
- Detection rests on 4 problem bullets, too few to claim a detection rate.
- No bullet was agreed to be "unsupported", so the judge's handling of
  outright fabrication is untested.
- The bullets come from 8 of the 10 gold pairs. P24 and P37, both
  off-category pairs, produced no bullets in the v3 run.
- All bullets were written by prompt version v3.

## Use in the analysis

Report the judge's flagged share from the full run as a ceiling. A flagged
rate near 20% is consistent with few or no real problems, so differences
between prompt versions carry more weight than the absolute level.
