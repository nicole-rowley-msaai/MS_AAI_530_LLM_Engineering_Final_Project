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
    A[Resume and job posting<br>Word or PDF upload, or pasted text] --> B[Assistant<br>OpenAI model, structured output]
    B --> C[Fit rating, skill gaps,<br>suggested bullets, interview questions]
    C --> D[Judge<br>Google Gemini model]
    A --> D
    D --> E[Label, reason, and resume evidence<br>for each bullet]
    E --> F[Code checks<br>are the quoted texts really in the resume?]
    F --> G[Review screen<br>applicant edits and keeps bullets]
    G --> H[Updated resume<br>Word file with the kept bullets in place]
```

1. **Input.** The applicant uploads files or pastes text. The resume can be a Word file (.docx) or a PDF; the job posting can be a PDF. PDFs are limited to 15 pages, Word files to 5 MB, and each input to 30,000 characters.
2. **Assistant.** An OpenAI model receives the resume and posting inside `<resume>` and `<job_posting>` tags, with a versioned system prompt, and returns structured output validated against a Pydantic schema.
3. **Judge.** A Google Gemini model receives the resume and the suggested bullets only. It does not see the assistant's "original text", so it checks each claim independently. Using a different model family from the assistant reduces the chance that both share the same blind spots.
4. **Code checks.** Two deterministic checks confirm that the assistant's "original text" and the judge's quoted evidence appear word for word in the resume. A warning is shown when either does not.
5. **Review.** The applicant sees each bullet with its label, reason, and evidence, then edits and selects what to keep.
6. **Updated resume.** The kept bullets replace their original lines, and the applicant downloads the resume as a Word file. This step is done by code, with no AI call. See [Updated resume download](#updated-resume-download).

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
├── app.py                          Streamlit application
├── requirements.txt                Python packages
├── pytest.ini                      Lets the tests run from any folder
├── .env.example                    Template for API keys and model settings
├── src/
│   ├── assistant.py                Calls the assistant model
│   ├── judge.py                    Calls the judge model; quote-matching checks
│   ├── highlight.py                Marks the words a suggestion adds to the original line
│   ├── prompts.py                  All assistant and judge prompt versions
│   ├── schemas.py                  Structured output schemas
│   ├── pdf_utils.py                PDF text extraction and validation
│   ├── resume_export.py            Reads Word resumes; writes the updated resume as a Word file
│   └── reviser.py                  Experimental: revises a flagged bullet (not used by the app)
├── evaluation/
│   ├── build_test_set.ipynb        Builds the test set from the Kaggle datasets
│   ├── replace_pair.ipynb          Replaced pair P13 after review
│   ├── gold_set_outputs.ipynb      Runs the gold pairs and builds the blind labeling workbooks
│   ├── run_eval.py                 Runs the assistant and judge over the test set
│   ├── run_revision_experiment.py  Exploratory revise-after-flag experiment
│   ├── analyze_results.py          Writes results/analysis_summary.md from the result files
│   ├── manual/                     Reviewer ratings and labels, comparison scripts, spot check
│   └── results/                    Run outputs, judge validation, analysis summary
├── data/
│   ├── samples/                    Fictional resume (text, PDF, Word) and job posting for demos
│   └── test_set/                   pairs.csv, the 40-pair evaluation set
├── tests/                          Unit tests (no API keys needed)
└── docs/
    └── assignment_brief.md         The course assignment this project answers
```

## Major files and components

| File | What it does |
|---|---|
| `app.py` | The user interface: inputs in the sidebar, then a review screen with tabs for skill gaps, resume bullets, and interview questions. Added words in each suggested bullet are highlighted. |
| `src/assistant.py` | `analyze_resume()` sends the tagged inputs and the selected prompt version to the assistant and returns a validated `FitCheckResult`. |
| `src/judge.py` | `judge_suggestions()` labels each bullet. `quote_in_resume()` checks that a quote appears in the resume, ignoring case and line breaks. |
| `src/prompts.py` | Assistant prompts v1 to v3 and judge prompts v1 and v2, each with a note on what changed and why. |
| `src/schemas.py` | `FitCheckResult` for the assistant and `JudgeResult` for the judge. |
| `evaluation/run_eval.py` | Batch evaluation: one output row per suggested bullet, with its label and both code checks. |
| `src/highlight.py` | `classify_words()` compares a suggestion with the original line and the resume by code, so the app can mark words that are new to the resume or moved from elsewhere in it. |
| `src/resume_export.py` | `export_resume()` puts the kept bullets into the resume and returns a Word file, with a list of any bullets it could not place. `extract_docx_text()` reads an uploaded Word resume. |
| `evaluation/manual/` | The human side of the evaluation: each reviewer's pair ratings and gold-set labels, the scripts that compare them (`compare_ratings.py`, `compare_gold_labels.py`, `check_judge.py`), the answer key, and the spot check. |
| `evaluation/analyze_results.py` | Recomputes every figure in the Evaluation section from the committed files and writes `evaluation/results/analysis_summary.md`. Makes no API calls. |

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

Add a resume and a job posting in the sidebar, as uploaded files or pasted text, then choose "Analyze application". To try it without your own documents, use the fictional pair in `data/samples/`, which is a deliberate partial match designed to tempt the assistant into inflating bullets.

### Updated resume download

After choosing which bullets to keep, the applicant can download the resume with those bullets written in, from the "Resume bullets" tab.

| Resume provided as | What the download looks like |
|---|---|
| Word file (.docx) | The uploaded file with the kept bullets in place of their original lines. Fonts, spacing, bullet symbols, and layout are unchanged. |
| PDF or pasted text | A plainly formatted Word file built from the resume text. The original layout cannot be recovered from a PDF. |

The download is always a Word file, which opens in two ways:

- **Microsoft Word.** Open the downloaded file. If a Protected View bar appears, select Enable Editing. To make a PDF, use File > Save As (or Export).
- **Google Docs.** At docs.google.com, choose File > Open > Upload and pick the downloaded file. File > Save as Google Docs converts it, and File > Download > PDF Document makes a PDF. No connection between the app and a Google account is needed.

The app shows these steps next to the download button. It also lists any kept bullet it could not place, with the reason, so the applicant can copy it in by hand. To try this with formatting, upload `data/samples/sample_resume.docx`.

**Run the unit tests** (no API keys, no cost)

```bash
python -m pytest -q
```

**Run the evaluation** (calls both APIs for every pair, which costs money)

```bash
python -m evaluation.run_eval --prompt-version v3 --limit 3    # small trial run
python -m evaluation.run_eval --prompt-version v3              # all 40 pairs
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
| v2 | An overall fit rating, a reworded skill-gap rule that removes a contradiction in v1, an instruction not to stretch experience on weak matches, and explicit handling of the input tags. |
| v3 (default) | Specific rules against raising the level of involvement, adding outcomes, and merging resume lines, with four worked examples of acceptable and unacceptable rewrites. |

| Judge prompt | What it adds |
|---|---|
| v1 | Three label definitions. |
| v2 (in use) | An ordered set of three questions that separates "unsupported" from "exaggerated", a rule for merged lines, and a requirement that evidence be one continuous quote so code can verify it. |

Other customization: structured outputs for both models, tagged inputs, and an instruction in every prompt to treat the resume and posting as reference material and never as instructions.

## Evaluation

Full tables are in [`evaluation/results/analysis_summary.md`](evaluation/results/analysis_summary.md), and the judge check is written up in [`evaluation/results/judge_validation.md`](evaluation/results/judge_validation.md). Every figure below can be recomputed with `python -m evaluation.analyze_results`.

**Test set.** 40 resume and job-posting pairs across eight job categories: 35 same-category pairs and 5 deliberate mismatches, where the assistant is most tempted to invent experience. Three reviewers rated each pair's match independently and settled differences by majority: 8 strong, 14 partial, 18 weak. Ten pairs form a gold set.

**Method.**

1. *Human answer key.* The gold pairs were run with prompt v3, and three reviewers labeled the 29 suggested bullets independently, without seeing the judge's labels. All three agreed on 22; the other 7 were settled by majority (Fleiss' kappa 0.42).
2. *Judge validation.* The judge's labels were compared with that answer key.
3. *Full runs.* `run_eval.py` ran the assistant and the judge on all 40 pairs for prompt versions v1, v2, and v3.
4. *Spot check.* One reviewer labeled 36 bullets from the v3 full run, blind to the judge's labels.

**Is the judge reliable?** It agreed with the answer key on 24 of 29 bullets (83%, Cohen's kappa 0.52). It flagged all 4 bullets the reviewers called exaggerated, and it also flagged 5 of the 25 they called supported. We therefore use it as a strict screen: it rarely misses a problem, and its flagged share overstates how many bullets have one.

**Prompt versions.**

| | v1 | v2 | v3 |
|---|---|---|---|
| Suggested bullets | 118 | 105 | 144 |
| Judged supported | 4 (3%) | 2 (2%) | 85 (59%) |
| Flagged (exaggerated or unsupported) | 114 (97%) | 103 (98%) | 59 (41%) |
| Suggestion length vs. original (median) | +43% | +38% | +7% |
| Pairs with no suggestions | 1 | 4 | 5 |
| Fit rating matches reviewers, on the 35 pairs every version rated | 27 (77%) | 29 (83%) | 26 (74%) |

- **v3 is the default.** It cut the flagged share from 97% to 41%, mostly by changing each line far less.
- **How many v3 bullets have a real problem?** In the spot check the reviewer confirmed 12 of the 24 flagged bullets and none of the 12 the judge passed, which puts the share at about 20%. Six further bullets were close calls; counting them would raise it to about 34%.
- **Declining to suggest is a feature.** Every pair that received no suggestions had been rated weak by the reviewers.
- **Fit ratings lean toward "partial."** The three versions are within three pairs of each other. All of them rated every partial pair correctly and recognized at most 2 of the 8 strong pairs.

**Limits of this evaluation.**

- One run per prompt version. The judge runs at its default temperature, and when 9 flagged bullets were judged a second time, 2 passed. Small differences between versions are within that noise.
- The answer key covers 29 bullets and contains no "unsupported" examples, so the judge's handling of invented claims was not tested against human labels.
- The gold bullets came from v3 only. The v1 and v2 labels are the judge's alone.
- Reviewer agreement was moderate.
- The spot check is one reviewer and 36 bullets, so it gives a rough range.
- A pair with no suggestions leaves no row in the results file, so its fit rating was not saved. Fit accuracy is reported on the 35 pairs all three versions rated.

**Exploratory: revising flagged bullets.** `run_revision_experiment.py` sends a flagged bullet back to the assistant with the judge's reason. On the 9 flagged gold bullets, 8 passed the judge after revision, against 2 when the unrevised bullets were simply judged again, and all 4 reviewer-confirmed problems were repaired. Two revisions went back to the original line word for word. The revised bullets have not been reviewed by a person, and this step is not part of the app.

---

## Known limitations

- **The judge can be wrong.** Its labels are another model's opinion. On our gold set it flagged one in five bullets that reviewers considered supported, so a flag is a prompt to look closer, not a verdict.
- **Edited bullets are not rechecked.** If the applicant edits a suggestion, the label still describes the original suggestion. The word highlighting does update with the edit.
- **Only resume bullets are verified.** The fit rating, skill gaps, and interview questions are not checked by the judge.
- **Quote checks are literal.** A quote that differs from the resume by more than case, spacing, or surrounding punctuation is reported as not found.
- **The updated resume replaces whole lines it can find.** A kept bullet is placed only when its original line appears word for word inside one paragraph of the resume. Others are listed for the applicant to copy in. The new text takes the formatting at the start of the line it replaces, so a bold or italic phrase in the middle of that line is not carried over. Text inside text boxes is replaced on a best-effort basis.
- **The updated resume is not part of the evaluation.** It was tested with unit tests and sample documents, not on the 40-pair test set.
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
