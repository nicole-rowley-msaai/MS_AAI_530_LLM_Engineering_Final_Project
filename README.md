# FitCheck AI

**An LLM-powered job application assistant with AI-assisted claim verification.**

FitCheck AI compares a resume with a job posting and returns a skills-gap analysis, tailored resume bullet suggestions, and practice interview questions. A second AI model then checks every suggested bullet against the original resume and flags claims that are exaggerated or unsupported, so the applicant reviews them before using them.

Final project for MS AAI 530, LLM Engineering (University of San Diego). Team: Gerek Jordan, Nicole Rowley, and Nathan Butcher.

> **Status:** the application, the claim-verification judge, the evaluation script, and the 40-pair test set are complete. Evaluation results have not been generated yet; see [Evaluation](#evaluation).

---

## Purpose and intended users

**The problem.** Tailoring a resume to a job posting takes time, and AI writing tools make it faster but tend to inflate what the applicant actually did: "helped build" becomes "built", and outcomes appear that the resume never mentions. An applicant who submits those claims can be caught out in an interview.

**Intended users.** Students and early-career job seekers who want help preparing an application for a specific opening and want to stay truthful.

**What it provides**

- An overall fit rating (strong, partial, or weak) with a short explanation.
- Skills and qualifications the posting asks for that the resume gives no evidence of.
- Rewritten resume bullets, each shown beside the original text it is based on.
- A verification label for every rewritten bullet: supported, exaggerated, or unsupported, with the judge's reason and the resume text it relied on.
- Practice interview questions tailored to the posting and the applicant's background.

The applicant stays in control: only bullets labeled "supported" are selected by default, every bullet can be edited, and the applicant chooses what to keep and download.

---

## How it works

```mermaid
flowchart TD
    A[Resume and job posting<br>PDF upload or pasted text] --> B[Assistant<br>OpenAI model, structured output]
    B --> C[Fit rating, skill gaps,<br>suggested bullets, interview questions]
    C --> D[Judge<br>Google Gemini model]
    A --> D
    D --> E[Label, reason, and resume evidence<br>for each bullet]
    E --> F[Code checks<br>are the quoted texts really in the resume?]
    F --> G[Review screen<br>applicant edits, keeps, and downloads]
```

1. **Input.** The applicant uploads PDFs or pastes text. PDFs are limited to 15 pages, and each input to 30,000 characters.
2. **Assistant.** An OpenAI model receives the resume and posting inside `<resume>` and `<job_posting>` tags, with a versioned system prompt, and returns structured output validated against a Pydantic schema.
3. **Judge.** A Google Gemini model receives the resume and the suggested bullets only. It does not see the assistant's "original text", so it checks each claim independently. Using a different model family from the assistant reduces the chance that both share the same blind spots.
4. **Code checks.** Two deterministic checks confirm that the assistant's "original text" and the judge's quoted evidence appear word for word in the resume. A warning is shown when either does not.
5. **Review.** The applicant sees each bullet with its label, reason, and evidence, then edits and selects what to keep.

---

## Models and services

| Role | Default model | Service | Set with |
|---|---|---|---|
| Assistant | `gpt-4.1-mini` | OpenAI API (Responses API, structured outputs, temperature 0, `store=False`) | `ASSISTANT_MODEL` |
| Judge | `gemini-3.8-flash` | Google Gemini API, through its OpenAI-compatible endpoint | `JUDGE_MODEL` |

Both services are paid APIs and each needs its own key. One analysis makes one call to each.

---

## Repository structure

```
├── app.py                      Streamlit application
├── requirements.txt            Python packages
├── .env.example                Template for API keys and model settings
├── src/
│   ├── assistant.py            Calls the assistant model
│   ├── judge.py                Calls the judge model; quote-matching checks
│   ├── prompts.py              All assistant and judge prompt versions
│   ├── schemas.py              Structured output schemas
│   └── pdf_utils.py            PDF text extraction and validation
├── evaluation/
│   ├── build_test_set.ipynb    Builds the test set from the Kaggle datasets
│   ├── run_eval.py             Runs the assistant and judge over the test set
│   └── results/                Evaluation output (one CSV per prompt version)
├── data/
│   ├── samples/                Fictional resume and job posting for demos
│   └── test_set/               pairs.csv, the 40-pair evaluation set
├── tests/                      Unit tests (no API keys needed)
└── docs/
    └── assignment_brief.md     The course assignment this project answers
```

## Major files and components

| File | What it does |
|---|---|
| `app.py` | The user interface: inputs in the sidebar, then a review screen with tabs for skill gaps, resume bullets, and interview questions. |
| `src/assistant.py` | `analyze_resume()` sends the tagged inputs and the selected prompt version to the assistant and returns a validated `FitCheckResult`. |
| `src/judge.py` | `judge_suggestions()` labels each bullet. `quote_in_resume()` checks that a quote appears in the resume, ignoring case and line breaks. |
| `src/prompts.py` | Assistant prompts v1 to v3 and judge prompts v1 and v2, each with a note on what changed and why. |
| `src/schemas.py` | `FitCheckResult` for the assistant and `JudgeResult` for the judge. |
| `evaluation/run_eval.py` | Batch evaluation: one output row per suggested bullet, with its label and both code checks. |

---

## Setup

Requires Python 3.10 or later, an OpenAI API key, and a Google Gemini API key.

```bash
git clone https://github.com/nicole-rowley-msaai/MS_AAI_530_LLM_Engineering_Final_Project.git
cd MS_AAI_530_LLM_Engineering_Final_Project

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env             # then edit .env and add your keys
```

Environment variables, set in `.env`:

| Variable | Required | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | Yes | Key for the assistant model |
| `GEMINI_API_KEY` | Yes | Key for the judge model |
| `ASSISTANT_MODEL` | No | Overrides the assistant model (default `gpt-4.1-mini`) |
| `JUDGE_MODEL` | No | Overrides the judge model (default `gemini-3.8-flash`) |

`.env` is listed in `.gitignore`. Never commit API keys.

## Usage

**Run the application**

```bash
streamlit run app.py
```

Add a resume and a job posting in the sidebar, as PDFs or pasted text, then choose "Analyze application". To try it without your own documents, use the fictional pair in `data/samples/`, which is a deliberate partial match designed to tempt the assistant into inflating bullets.

**Run the unit tests** (no API keys, no cost)

```bash
python -m pytest -q
```

**Run the evaluation** (calls both APIs for every pair, which costs money)

```bash
python -m evaluation.run_eval --prompt-version v2 --limit 3    # small trial run
python -m evaluation.run_eval --prompt-version v2              # all 40 pairs
python -m evaluation.run_eval --prompt-version v3
```

Results are written to `evaluation/results/results_<version>.csv`, and the share of each label is printed.

## Reviewing without running anything

- **Prompts and their revision notes:** `src/prompts.py`.
- **Test set and how it was built:** `data/test_set/` and `evaluation/build_test_set.ipynb`.
- **Sample input:** `data/samples/`.
- **Evaluation method:** `evaluation/run_eval.py`.

---

## Prompt customization

Prompts are versioned and kept side by side, so versions can be compared on the same test set. The application's sidebar has a prompt-version selector for this purpose.

| Assistant prompt | What it adds |
|---|---|
| v1 | Baseline: skill gaps, resume suggestions, interview questions, and a general rule against inventing content. |
| v2 (default) | An overall fit rating, a reworded skill-gap rule that removes a contradiction in v1, an instruction not to stretch experience on weak matches, and explicit handling of the input tags. |
| v3 | Specific rules against raising the level of involvement, adding outcomes, and merging resume lines, with four worked examples of acceptable and unacceptable rewrites. |

| Judge prompt | What it adds |
|---|---|
| v1 | Three label definitions. |
| v2 (in use) | An ordered set of three questions that separates "unsupported" from "exaggerated", a rule for merged lines, and a requirement that evidence be one continuous quote so code can verify it. |

Other customization: structured outputs for both models, tagged inputs, and an instruction in every prompt to treat the resume and posting as reference material and never as instructions.

## Evaluation

**Test set.** 40 resume and job-posting pairs across eight job categories: 35 same-category pairs and 5 deliberate mismatches, where the assistant is most tempted to invent experience. Ten pairs form a gold set for hand labeling, and three of those are calibration pairs labeled by all three team members.

**Method.** `run_eval.py` runs the assistant and the judge on every pair for a chosen prompt version and records, for each suggested bullet, the judge's label and the two code checks. Prompt versions are compared by the share of bullets labeled supported, exaggerated, and unsupported, alongside the number of suggestions each version returns.

**Results.** Not yet available. Still to do:

- [ ] Hand review of the 40 pairs (`match_reviewed` column)
- [ ] Hand labels for the gold set, and judge agreement with those labels
- [ ] Full runs for prompt versions v1, v2, and v3
- [ ] Consistency reruns

---

## Known limitations

- **The judge can be wrong.** Its labels are another model's opinion. Until its agreement with human labels is measured, the labels should be treated as a prompt to look closer, not as a verdict.
- **Edited bullets are not rechecked.** If the applicant edits a suggestion, the label still describes the original suggestion.
- **Only resume bullets are verified.** The fit rating, skill gaps, and interview questions are not checked by the judge.
- **Quote checks are literal.** A quote that differs from the resume by more than case, spacing, or surrounding punctuation is reported as not found.
- **PDF extraction is imperfect.** Scanned PDFs are rejected, and multi-column layouts may be read out of order.
- **Results are not exactly repeatable.** The judge runs at its default temperature, and the default model names are aliases that the providers can update.
- **Model availability changes.** OpenAI has announced that `gpt-4.1-mini` will be retired from its API on 2027-01-14; set `ASSISTANT_MODEL` to a current model after that.
- **English only.** The prompts and the test set have only been used with English-language resumes and postings.
- **No accounts and no storage.** Nothing is saved between sessions.

## Responsible use

- **Data sharing is disclosed.** The app tells the user that the resume and posting are sent to OpenAI, and the resume to Google Gemini, before they submit. The app itself stores nothing, and OpenAI response storage is turned off.
- **AI use is disclosed.** Every screen states that suggestions and labels are AI-generated and may be wrong.
- **The human decides.** Flagged bullets are deselected by default, and the applicant is responsible for the accuracy of their resume.
- **No private data in the repository.** Sample files are fictional, and the test set uses public example resumes and public job postings.
- **Not a hiring tool.** FitCheck AI is for applicants preparing their own materials. It is not designed or evaluated for screening candidates.

---

## Data Sources and Credits

The evaluation test set in `data/test_set/pairs.csv` is a 40-pair sample drawn from two public Kaggle datasets. We thank their authors for making this work possible.

| Dataset | Author | What we use | License |
|---|---|---|---|
| [Resume Dataset](https://www.kaggle.com/datasets/snehaanbhawal/resume-dataset) | Snehaan Bhawal | 40 example resumes across 8 job categories | [CC0 1.0 Universal (Public Domain Dedication)](https://creativecommons.org/publicdomain/zero/1.0/) |
| [1.3M LinkedIn Jobs & Skills (2024)](https://www.kaggle.com/datasets/asaniczka/1-3m-linkedin-jobs-and-skills-2024) | asaniczka | 40 job postings, with their extracted skills lists | [ODC Attribution License (ODC-By) v1.0](https://opendatacommons.org/licenses/by/1-0/) |

**How the data is used**

- `evaluation/build_test_set.ipynb` samples the pairs with a fixed random seed (530), so the test set can be rebuilt from the original datasets. It was built on 2026-11-29.
- The only change made to the source text is whitespace cleanup. Resumes and postings are otherwise reproduced as they appear in the datasets.
- The full datasets are not included in this repository. Download them from the Kaggle pages above.

**About the content**

- The resumes are resume examples that the dataset's author collected from livecareer.com.
- The job postings are public job advertisements that the dataset's author collected from LinkedIn. Company names and job titles in them are real and belong to their respective owners.
- The files in `data/samples/` are fictional and were written for this project.

**Terms**

- `data/test_set/pairs.csv` contains information from [1.3M LinkedIn Jobs & Skills (2024)](https://www.kaggle.com/datasets/asaniczka/1-3m-linkedin-jobs-and-skills-2024), which is made available under the [ODC Attribution License (ODC-By) v1.0](https://opendatacommons.org/licenses/by/1-0/). The job posting portion of that file is shared under the same license.
- The Resume Dataset is published on Kaggle under [CC0 1.0 Universal](https://creativecommons.org/publicdomain/zero/1.0/). Attribution is not required, and we credit the author as a courtesy. The resume examples were originally collected from livecareer.com, and the dedication does not affect any rights that others may hold in them.
- ODC-By covers the database, not the individual job postings in it. The text of each posting remains the property of the employer that wrote it.
- Each dataset remains subject to the license and terms on its Kaggle page. Any license applied to this repository's code does not extend to `data/test_set/pairs.csv`.
- The sample is included for educational and research evaluation only.
- FitCheck AI is a student project. It is not affiliated with or endorsed by Kaggle, LinkedIn, LiveCareer, or any company named in the job postings.
- If you hold rights to any content in the test set and would like it removed, please open an issue in this repository.

---


## AI use in development

AI tools were used throughout this project for ideation, planning, coding, debugging, prompt development, testing, and documentation, as the course requires (Level 4 on the AI Assessment Scale). The team reviewed, modified, and takes responsibility for all project components. Details are in the project report's AI use and ethical reflection.
