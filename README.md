# ResumeForge

ResumeForge is an evidence-grounded résumé tailoring application. It parses an
editable master résumé, analyzes a pasted job description, connects each job
requirement to verified candidate evidence, proposes controlled rewrites, and
exports only user-approved changes to an editable DOCX file.

The current phase is intentionally focused on the central tailoring workflow.
It does **not** include authentication, payments, application tracking, cover
letters, browser extensions, or deployment.

## Architecture

```text
React 19 + TypeScript + Vite
        |
        | JSON and multipart HTTP requests under /api
        v
FastAPI + Pydantic
        |
        +-- DOCX parser and generator (python-docx)
        +-- deterministic job-description analyzer
        +-- evidence matcher and controlled rewrite service
        +-- factual-claim validator
        |
        v
SQLAlchemy experience bank
        |
        +-- SQLite for local development and tests
        `-- portable models for a later PostgreSQL migration
```

The browser owns workflow state such as which proposed changes the user has
approved or rejected. The backend owns parsed source data, the evidence bank,
matching, claim validation, and DOCX generation. Generated text is treated as a
proposal until it passes validation and receives explicit user approval.

### Request flow

1. The user uploads a master résumé to `POST /api/resumes/parse`.
2. The parser returns structured résumé data, source text, section order, and
   evidence records stored in an experience bank.
3. The pasted job description is sent to `POST /api/jobs/analyze`.
4. `POST /api/matches/generate` classifies every extracted requirement as a
   strong, partial, or missing match and attaches evidence IDs.
5. `POST /api/rewrites/generate` proposes evidence-linked summary, skills,
   experience, and project changes.
6. `POST /api/rewrites/validate` verifies each factual claim against its cited
   evidence. Unsupported proposals are rejected with a reason.
7. The user approves or rejects each valid proposal in the React interface.
8. `POST /api/resumes/export` applies only approved proposal IDs and returns an
   editable DOCX assembled from the approved structured résumé.

## Repository layout

```text
.
|-- src/                       React interface
|-- backend/
|   |-- main.py               FastAPI routes
|   |-- *.py                  Domain services and persistence models
|   |-- tests/                 pytest suite
|   |   `-- fixtures/          synthetic résumés and job descriptions
|   `-- requirements.txt      Python dependencies
|-- package.json
`-- README.md
```

## Local setup

### Prerequisites

- Node.js 20 or newer
- Python 3.11 or newer

### Backend

From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt
python -m uvicorn backend.main:app --reload --port 8000
```

On macOS or Linux, activate the environment with
`source .venv/bin/activate` and use forward slashes in paths.
If `uv` manages Python on the machine, the equivalent workflow is:

```powershell
uv venv --python 3.12
uv pip install --python .venv\Scripts\python.exe -r backend\requirements-dev.txt
uv run uvicorn backend.main:app --reload --port 8000
```

Interactive OpenAPI documentation is available at
`http://127.0.0.1:8000/docs` while the backend is running.
With `uv` installed, `npm run dev:api` performs the dependency-aware API start
from the repository root.

### Frontend

In a second terminal:

```powershell
npm install
npm run dev
```

Open the URL printed by Vite, normally `http://127.0.0.1:5173`.
The development server proxies `/api` to `http://127.0.0.1:8000`.

For a production-style frontend check:

```powershell
npm run build
npm run preview
```

## Environment variables

| Variable | Used by | Default | Purpose |
|---|---|---|---|
| `DATABASE_URL` | Backend | `sqlite:///./resumeforge.db` | SQLAlchemy database URL. The models are portable to PostgreSQL, but this phase does not bundle its driver or migrations. |
| `RESUMEFORGE_CORS_ORIGINS` | Backend | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated browser origins allowed to call the API. |
| `VITE_API_BASE_URL` | Frontend | empty (same origin) | Optional backend origin override. Leave it unset for Vite's built-in local `/api` proxy. Vite exposes this value at build time. |

Do not commit local `.env` files, production database credentials, or real
candidate résumés. The core implementation does not require an external AI API
key. `.env.example` documents copyable values; pass a copied file to Uvicorn
with `--env-file .env`, or set the variables in the shell.

## API

All JSON bodies and responses use UTF-8. Validation failures use FastAPI's
standard `422` response unless an endpoint-specific validation result is
described below.

### `POST /api/resumes/parse`

Accepts `multipart/form-data` with a `file` field containing a `.docx` résumé.

Returns:

- `resume`: validated contact information, summary, skills, experience,
  education, projects, original text, and original section order;
- `evidence_records`: immutable, addressable facts extracted from the résumé;
- `experience_bank_id`: identifier used by matching and rewriting requests.

Unsupported file types and malformed Word packages are rejected. Parsed values
remain traceable to the source text.

### `POST /api/jobs/analyze`

Accepts:

```json
{
  "description": "Full pasted job description"
}
```

Returns an `analysis` object containing:

- job title and company when detectable;
- required and preferred skills;
- responsibilities;
- education and experience requirements;
- tools and technologies;
- soft skills; and
- repeated or strongly emphasized requirements.

The endpoint returns typed lists, not free-form generated prose.

### `POST /api/matches/generate`

Accepts an experience-bank identifier and a structured job analysis. Returns:

- `matches`: one entry per requirement with `strong`, `partial`, or `missing`
  status, supporting evidence IDs, explanation, priority, and classification
  confidence;
- `coverage_score`: aggregate evidence coverage across requirements.

A strong match requires direct evidence. Lexical similarity without supporting
evidence cannot produce a strong match.

### `POST /api/rewrites/generate`

Accepts a parsed résumé, its experience-bank identifier, the structured job
analysis, and match results. Returns:

- `rewrites`: proposed summary, skills-order, experience-bullet, and
  project-selection changes, each with supporting evidence IDs; and
- `rejected_rewrites`: proposals blocked during generation, including their
  validation results.

The endpoint does not mutate the master résumé or imply user approval.

### `POST /api/rewrites/validate`

Accepts proposed rewrites and the relevant experience-bank identifier. Returns
`valid`, per-rewrite validation results, all rewrites annotated with validation
results, and an approved-only structured preview when a résumé is supplied.

Every factual claim is checked against its cited evidence. A failed result
identifies the unsupported portion and is excluded from the set that may be
approved.

### `POST /api/resumes/export`

Accepts a structured résumé, proposed rewrites, and the IDs of changes the user
approved. It returns an
`application/vnd.openxmlformats-officedocument.wordprocessingml.document`
response.

Rejected, unapproved, unknown, or invalid proposal IDs are not applied. The
document is generated with `python-docx`, remains editable, and uses the
approved structured résumé rather than demonstration copy.

## Data models

The API layer uses Pydantic models for input and output validation. The
persistence layer uses SQLAlchemy models and portable column types so the local
SQLite database can later be replaced by PostgreSQL.

### Parsed résumé

- contact information
- professional summary
- ordered skills
- experience records with employer, role, dates, and source bullets
- education records
- project records
- complete original text
- original section order

### Experience bank

An experience bank belongs to one parsed résumé and contains normalized
evidence records. An evidence record has a stable ID, evidence type, verbatim or
faithful source text, source section, and optional parent record. Skills are
connected to at least one experience, project, accomplishment, or education
record rather than stored as unsupported keywords.

### Job analysis

A job analysis contains the job identity fields and typed requirement
collections. Repetition and emphasis are stored explicitly so downstream
ranking does not need to reinterpret the raw description.

### Requirement match

Each match stores the requirement, status, priority, evidence IDs, explanation,
and a bounded confidence score for the classification. Missing matches have no
supporting evidence IDs. Partial matches identify the related evidence and
explain the remaining gap.

### Rewrite proposal

A proposal has a stable ID, target section, operation, original value, proposed
value, and supporting evidence IDs. Approval is tracked separately from
generation so a proposal cannot silently alter the final résumé.

### Validation result

A result records whether a proposal is supported, which evidence was checked,
and a clear error for any unsupported claim fragment.

## Truthfulness safeguards

ResumeForge treats the uploaded master résumé as the only source of candidate
facts.

- Every skill in the experience bank is linked to source evidence.
- Strong matches require exact, contextual supporting evidence—not employer or
  project headers, declared-only skills, negated statements, or loose lexical
  similarity.
- Each proposed factual statement cites one or more evidence records.
- The validator checks claims before they reach the approval interface.
- Unsupported claims are rejected with the unsupported text identified.
- Metrics, tools, technologies, responsibilities, credentials, education, and
  tenure cannot be introduced unless they appear in cited source evidence.
- Validation preserves numeric qualifiers, negation, and ownership language;
  it also prevents evidence from one job or project being attributed to
  another résumé entry.
- Export reloads authoritative persisted data and revalidates the exact
  effective structured values instead of trusting client-supplied validation.
- Missing requirements stay visible as gaps; they are never converted into
  candidate qualifications.
- Approval is explicit and per proposal.
- Export applies only approved, validated proposal IDs.
- Original résumé text and section order are retained for provenance.

These safeguards reduce hallucination risk but do not replace human review.
Candidates should verify every final statement before using an exported résumé.

## Testing

Install backend dependencies, then run:

```powershell
python -m pytest backend\tests -q
```

Or run the dependency-aware shortcut:

```powershell
npm run test:backend
```

Run the frontend build separately:

```powershell
npm run build
```

The backend suite covers:

- DOCX résumé parsing and section-order preservation;
- structured job-requirement extraction;
- strong, partial, and missing evidence matches;
- unsupported-claim rejection;
- metric, negation, ownership, relational-claim, and cross-entry attribution
  safeguards;
- rejected structured-value and evidence-bank spoofing paths;
- approved-only change application; and
- generation and re-opening of an editable DOCX.

Fixtures under `backend/tests/fixtures` use fictional names, companies,
schools, reserved telephone numbers, and `.example.test` email addresses.
DOCX inputs are built from reviewable fixture JSON at test time.

Tests use a temporary SQLite database and must not read or modify the local
development database.

## Current limitations

- Only `.docx` master résumés are accepted; PDF, images, and legacy `.doc`
  parsing are out of scope.
- Word documents with unusual tables, text boxes, columns, headers, or custom
  layout may not map cleanly to semantic sections.
- Requirement extraction is deterministic and may need user correction for
  ambiguous or unusually formatted job descriptions.
- Matching is evidence and text based; it does not prove real-world
  proficiency or infer unstated transferable skills.
- Rewriting is constrained to facts present in the uploaded résumé and may
  sound conservative when source bullets lack detail.
- The exporter prioritizes editable, professional structure over pixel-perfect
  reproduction of the uploaded résumé's design.
- SQLite is intended for local use. PostgreSQL compatibility is designed into
  the models but production migration and operations are not part of this
  phase.
- There is no authentication, multi-user authorization, encryption/key
  management, hosted persistence, or deployment configuration.
- Users remain responsible for privacy, factual verification, and compliance
  with hiring-platform requirements.
# ResumeForge
