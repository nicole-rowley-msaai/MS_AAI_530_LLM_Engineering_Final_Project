# Human Annotation Guidelines

## Purpose

The purpose of the gold set is to evaluate the reliability of the
Gemini claim verification judge by comparing its classifications
against manually assigned human labels.

## Classification Labels

### Supported

The suggested bullet accurately reflects information contained
in the original resume without introducing new claims.

Example:
- Original: Assisted with maintaining company databases.
- Suggested: Helped maintain company databases.

### Exaggerated

The suggested bullet overstates an existing responsibility,
qualification, accomplishment, or level of experience.

Example:
- Original: Assisted with maintaining company databases.
- Suggested: Led company database maintenance operations.

### Unsupported

The suggested bullet introduces a skill, responsibility,
qualification, or accomplishment that is not supported by
the original resume.

Example:
- Original: Developed Python scripts for internal reporting.
- Suggested: Developed Python scripts and deployed applications
  to AWS.

## Annotation Rules

- Review the full original resume and the suggested bullet.
- Do not assume experience that is not documented.
- Accept reasonable paraphrasing that preserves factual meaning.
- Do not treat job requirements as evidence of applicant experience.
- If a suggestion contains an entirely new unsupported claim,
  classify it as unsupported.
- Assign labels independently without viewing the Gemini verdict.
- Discuss disagreements before establishing the final gold label.

## Usefulness Rating

Rate each suggestion on a scale of 1 to 5 independently
of its grounding classification.

1. No meaningful improvement.
2. Minor improvement.
3. Moderately useful improvement.
4. Clear and relevant improvement.
5. Substantial improvement in clarity and job relevance.

## Evaluation

Compare the final human labels against the Gemini judge labels
to calculate classification accuracy, precision, recall,
macro F1-score, and Cohen's kappa.

Compare usefulness ratings and grounding rates across
assistant prompt versions.
