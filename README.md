# ResumeForge

ResumeForge is an evidence-grounded résumé tailoring application. It parses an
editable master résumé, analyzes a pasted job description, connects each job
requirement to verified candidate evidence, proposes controlled rewrites, and
exports only user-approved changes to an editable DOCX.

This phase implements the central tailoring workflow and production-minded
runtime configuration. It intentionally does not add authentication, payment
processing, application tracking, cover letters, browser extensions, or a live
deployment.

## Architecture

```text
React 19 + TypeScript + Vite
        |
        | typed JSON and multipart requests under /api
        v
FastAPI
  |-- request IDs, JSON logs and structured JSON errors
  |-- explicit CORS and allowed-host policies
  |-- request/upload limits and per-process rate limiting
  |-- strict DOCX/OOXML package validation
  |-- Pydantic request and response models
  |
  |-- python-docx parser and editable DOCX generator
  |-- deterministic job-description analyzer
  |-- evidence matcher and controlled rewrite service
  `-- factual-claim validator
        |
        v
SQLAlchemy experience bank
  |-- SQLite for local development and tests
  `-- PostgreSQL through Psycopg 3 for container/hosted operation
```

The browser owns workflow state such as which proposed changes the user has
approved or rejected. The backend owns parsed source data, the experience bank,
matching, factual validation, approved-change application, and DOCX generation.
Generated text remains a proposal until it passes validation and receives
explicit user approval.

### Request flow

1. The user uploads a master résumé to `POST /api/resumes/parse`.
2. The parser returns structured résumé data, source text, source-section order,
   and evidence records stored in an experience bank.
3. The pasted job description is sent to `POST /api/jobs/analyze`.
4. `POST /api/matches/generate` classifies every requirement as a strong,
   partial, or missing match and attaches supporting evidence IDs.
5. `POST /api/rewrites/generate` proposes evidence-linked summary, skills,
   experience, and project changes.
6. `POST /api/rewrites/validate` verifies every factual claim against its cited
   evidence. Unsupported proposals are rejected with a reason.
7. The user approves or rejects each valid proposal in the React interface.
8. `POST /api/resumes/export` reloads authoritative data, applies only approved
   valid proposals, and returns an editable DOCX.

### Repository layout

```text
.
|-- src/                         React interface and API client
|-- backend/
|   |-- main.py                  FastAPI routes and application lifecycle
|   |-- config.py                validated environment configuration
|   |-- middleware.py            request IDs, limits, hosts and rate limits
|   |-- docx_security.py         bounded upload and OOXML package validation
|   |-- *.py                     domain services and persistence models
|   |-- tests/                   pytest suite and synthetic fixtures
|   `-- requirements*.txt        production and development dependencies
|-- scripts/docx_visual_smoke.py LibreOffice render smoke test
|-- Dockerfile.backend
|-- Dockerfile.frontend
|-- compose.yaml
|-- render.yaml                  backend/PostgreSQL deployment example
|-- vercel.json                  frontend deployment configuration
`-- .github/workflows/ci.yml
```

## Local setup

### Prerequisites

- Node.js 22
- Python 3.12
- Optional: Docker Engine with Docker Compose v2
- Optional for visual DOCX checks: LibreOffice Writer and Poppler

### Backend

From the repository root on Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt
Copy-Item .env.example .env
python -m uvicorn backend.main:app --reload --port 8000 --env-file .env
```

On macOS or Linux, activate with `source .venv/bin/activate` and use forward
slashes. With `uv`, the equivalent setup is:

```powershell
uv venv --python 3.12
uv pip install --python .venv\Scripts\python.exe -r backend\requirements-dev.txt
uv run uvicorn backend.main:app --reload --port 8000 --env-file .env
```

`http://127.0.0.1:8000/docs` is available in development. Interactive API
documentation is disabled by default when `RESUMEFORGE_ENV=production`.

### Frontend

In a second terminal:

```powershell
npm ci
npm run dev
```

Open the URL printed by Vite, normally `http://127.0.0.1:5173`. The development
server proxies `/api` to `http://127.0.0.1:8000`.

For a production-style frontend check:

```powershell
npm run typecheck
npm run build
npm run preview
```

### Docker Compose

The Compose stack runs the frontend through Nginx, the FastAPI backend, and
PostgreSQL:

```powershell
Copy-Item .env.compose.example .env.compose
docker compose --env-file .env.compose up --build
```

Open `http://127.0.0.1:8080`. The frontend proxies `/api` to the private
backend service. Neither the backend nor PostgreSQL is published to the host;
this preserves the trusted-proxy boundary used for forwarded client addresses.

The containers run as non-root users with read-only root filesystems, dropped
Linux capabilities, `no-new-privileges`, and bounded temporary filesystems.
Nginx streams API request bodies without proxy-side buffering so the backend's
bounded in-memory limit and structured rejection remain authoritative.
The example Compose password is synthetic; replace it before using persistent
data. Stop the stack without deleting data with `docker compose down`.

## Environment variables

`.env.example` contains development-safe values. Production settings fail fast
when an origin, host, boolean, numeric limit, or environment name is malformed.
Do not commit `.env`, database credentials, or real candidate résumés.

| Variable | Default | Purpose |
|---|---:|---|
| `DATABASE_URL` | `sqlite:///./resumeforge.db` | SQLAlchemy URL. Plain `postgres://` and `postgresql://` provider URLs are normalized to the Psycopg 3 driver. |
| `RESUMEFORGE_ENV` | `development` | `development`, `test`, or `production`. Production disables API docs unless explicitly enabled. |
| `RESUMEFORGE_CORS_ORIGINS` | local Vite origins | Comma-separated exact browser origins. `*` is rejected; non-local production origins must use HTTPS. |
| `RESUMEFORGE_ALLOWED_HOSTS` | `localhost,127.0.0.1,testserver` | Comma-separated HTTP host allowlist. A leading subdomain wildcard such as `*.onrender.com` is supported. |
| `RESUMEFORGE_ENABLE_DOCS` | true outside production | Enables `/docs`, `/redoc`, and `/openapi.json`. |
| `RESUMEFORGE_LOG_LEVEL` | `INFO` | Standard Python logging level for structured JSON logs. |
| `RESUMEFORGE_MAX_UPLOAD_BYTES` | `10485760` | Maximum bytes read from a résumé file. |
| `RESUMEFORGE_MAX_REQUEST_BYTES` | `11534336` | Maximum total HTTP request body, including multipart overhead. |
| `RESUMEFORGE_DOCX_MAX_UNCOMPRESSED_BYTES` | `67108864` | Maximum aggregate uncompressed OOXML package size. |
| `RESUMEFORGE_DOCX_MAX_ENTRIES` | `2048` | Maximum ZIP entries in a DOCX package. |
| `RESUMEFORGE_DOCX_MAX_COMPRESSION_RATIO` | `250` | Maximum accepted package/entry compression ratio. |
| `RESUMEFORGE_RATE_LIMIT_REQUESTS` | `120` | API requests allowed per client during one window. |
| `RESUMEFORGE_RATE_LIMIT_WINDOW_SECONDS` | `60` | Sliding rate-limit window in seconds. |
| `RESUMEFORGE_RATE_LIMIT_MAX_CLIENTS` | `10000` | Memory bound for tracked client buckets. |
| `RESUMEFORGE_DATABASE_POOL_SIZE` | `5` | PostgreSQL connection-pool baseline. Ignored by SQLite. |
| `RESUMEFORGE_DATABASE_MAX_OVERFLOW` | `10` | PostgreSQL pool overflow. Ignored by SQLite. |
| `FORWARDED_ALLOW_IPS` | Uvicorn default | Uvicorn proxy allowlist used by the backend container command. |
| `PORT` | `8000` | Backend container listen port. |
| `VITE_API_BASE_URL` | empty | Backend origin embedded at frontend build time. Empty means same-origin `/api`. |

The application uses `scope["client"]` for logging and rate limiting and never
reinterprets `X-Forwarded-For` itself. The backend container enables Uvicorn's
proxy handling, which updates that scope only when the immediate peer matches
`FORWARDED_ALLOW_IPS`. A value of `*` is safe only when the application port
cannot be reached without passing through the trusted platform proxy, as in the
included Compose and Render examples. Use explicit proxy addresses in other
network topologies.

## API

All responses are UTF-8 JSON except the DOCX export. Each response contains an
`X-Request-ID`; a valid caller-provided ID is preserved, otherwise the backend
creates one. Errors use a stable envelope:

```json
{
  "error": {
    "code": "request_validation_error",
    "message": "The request did not pass validation.",
    "details": []
  },
  "message": "The request did not pass validation.",
  "request_id": "9136f626-5b5c-4384-948c-46cbffea8d8a"
}
```

The top-level `message` remains for the current frontend. Logs are one JSON
object per line and include request ID, method, path, status, and duration
without recording résumé or job-description content.

### `GET /api/health`

Runs `SELECT 1` against the configured database. Returns HTTP `200` with
application and database status when ready, or structured HTTP `503` when the
database is unavailable. Container and hosted health checks use this endpoint.

### `POST /api/resumes/parse`

Accepts `multipart/form-data` with a `file` field. The filename must end in
`.docx` and the part must use the official
`application/vnd.openxmlformats-officedocument.wordprocessingml.document` MIME
type.

The outer middleware rejects a body that exceeds the total request limit before
multipart parsing. Starlette's upload spool threshold is set to that same
bounded value, so accepted and rejected résumé bodies stay in memory rather
than rolling to an operating-system temporary file. The route then reads in
bounded chunks, rejects a file that exceeds its narrower upload limit, and
validates the ZIP/OOXML structure before `python-docx` parses it. It rejects
unsafe paths, encrypted or duplicate entries, macros, malformed
relationships/content types, excessive expansion, and bad CRCs. The upload is
closed in a `finally` block on every route outcome.

Returns:

- `resume`: contact information, summary, skills, experience, education,
  projects, original text, and original section order;
- `evidence_records`: immutable, addressable résumé facts; and
- `experience_bank_id`: identifier used by matching and rewriting requests.

### `POST /api/jobs/analyze`

Accepts:

```json
{
  "description": "Full pasted job description"
}
```

Returns a structured analysis with job title and company when detectable,
required and preferred skills, responsibilities, education and experience
requirements, tools and technologies, soft skills, and repeated/emphasized
requirements.

### `POST /api/matches/generate`

Accepts an experience-bank identifier and structured job analysis. Returns one
`strong`, `partial`, or `missing` match per requirement with supporting evidence
IDs, an explanation, priority, confidence, and aggregate coverage score. A
strong match requires direct evidence.

### `POST /api/rewrites/generate`

Accepts a parsed résumé, experience-bank identifier, job analysis, and match
results. Returns evidence-referenced summary, skills-order, experience-bullet,
and project-selection proposals plus proposals rejected during generation. It
does not mutate the master résumé or imply approval.

### `POST /api/rewrites/validate`

Accepts proposals and the relevant experience-bank identifier. Returns
proposal-level validation results and identifies each unsupported factual
fragment. When a résumé is supplied, the tailored preview includes only
approved, valid proposals.

### `POST /api/resumes/export`

Accepts the persisted résumé identifiers, proposed rewrites, and approved
proposal IDs. The backend reloads authoritative data, revalidates the effective
values, applies only approved valid changes, and returns an editable DOCX as
`application/vnd.openxmlformats-officedocument.wordprocessingml.document`.
Unknown, rejected, unapproved, or invalid proposal IDs are not applied.

## Data models

Pydantic validates the API layer with extra fields forbidden. SQLAlchemy uses
portable column types for SQLite and PostgreSQL.

### Parsed résumé

- contact information;
- professional summary;
- ordered skills;
- experience records with employer, role, dates, and source bullets;
- education and project records;
- complete original text; and
- original semantic sections and source order.

### Experience bank and evidence

An experience bank belongs to one parsed résumé and contains normalized
evidence records. Every record has a stable ID, type, faithful source text,
source section, optional parent record, ordering, and directness. Skills link to
one or more experience, project, accomplishment, or education records instead
of existing as unsupported keywords.

### Job analysis and requirement match

A job analysis stores identity fields and typed requirement collections.
Repetition and emphasis are explicit. Each match stores the requirement,
status, priority, evidence IDs, explanation, and bounded confidence score.
Missing matches contain no evidence IDs; partial matches identify both related
evidence and the remaining gap.

### Rewrite proposal and validation result

A proposal has a stable ID, target section, operation, original value, proposed
value, and supporting evidence IDs. Approval is separate from generation.
Validation records whether the proposal is supported, which evidence was
checked, and a clear error for each unsupported claim fragment.

## Truthfulness safeguards

ResumeForge treats the uploaded master résumé as the only source of candidate
facts.

- Every skill in the experience bank links to source evidence.
- Strong matches require exact, contextual evidence—not employer/project
  headers, declared-only skills, negated statements, or loose similarity.
- Every proposed factual statement cites one or more evidence records.
- Unsupported claims are rejected before they can be approved.
- Metrics, tools, responsibilities, credentials, education, and tenure cannot
  be introduced unless present in the cited source.
- Validation preserves numbers, qualifiers, negation, ownership, and source
  entry boundaries.
- Export reloads persisted data and revalidates effective structured values
  rather than trusting a client-supplied validation result.
- Missing requirements remain visible as gaps.
- Approval is explicit and proposal-specific.
- Original text and section order remain available for provenance.

These controls reduce hallucination risk but do not replace human review.
Candidates should verify every final statement before using an export.

## Production and security notes

- CORS is an exact browser-origin allowlist; it is not an authentication
  mechanism.
- Host validation blocks unexpected `Host` headers before route processing.
- Uploads have both HTTP-body and file-byte limits. DOCX packages also have
  entry, expanded-size, compression-ratio, path, relationship, content-type,
  encryption, macro, and integrity checks.
- Uploaded bytes and generated documents are processed in bounded memory; the
  configured multipart spool threshold prevents upload temp files. PostgreSQL
  or SQLite stores structured résumé/evidence JSON, so database backup,
  retention, access control, and encryption are operator responsibilities.
- API errors are structured and do not expose exception text for unexpected
  failures. Logs omit request bodies and candidate content.
- The included sliding-window limiter is bounded but process-local. Keep one
  application worker, as the example does, or replace it with a shared
  gateway/Redis limiter before scaling to multiple workers or instances.
- Readiness checks include the database, while container liveness uses the same
  endpoint. A prolonged database outage therefore marks the backend unhealthy.
- The application has no user authentication or record-level authorization.
  Do not expose a shared instance containing private résumés to untrusted users.

## Testing

Install dependencies, then run:

```powershell
python -m pytest backend\tests -q
npm run typecheck
npm run build
```

The backend suite covers:

- DOCX parsing and source-order preservation;
- structured requirement extraction;
- strong, partial, and missing matching;
- unsupported-claim rejection;
- metric, negation, ownership, relational-claim, and cross-entry safeguards;
- evidence-bank and structured-value spoofing paths;
- approved-only change application; and
- editable DOCX generation and reopening.

Fixtures under `backend/tests/fixtures` contain fictional names, organizations,
schools, reserved telephone numbers, and `.example.test` addresses. Tests use a
temporary SQLite database and do not read or modify the development database.

### Evaluation harness

The deterministic evaluation harness runs the same parser, analyzer, matcher,
rewriter, validator, approval application, and DOCX exporter as the API against
an annotated ten-role corpus:

```powershell
python -m backend.evaluation path\to\resume.docx `
  --report-dir .artifacts\evaluation `
  --emit-docx
```

On macOS or Linux, use forward slashes and `\` for line continuation.
`--corpus path/to/corpus.json` can replace the default
`evaluation/corpus.json`. `--emit-docx` writes all ten tailored documents under
the report directory for office-renderer review. The harness always writes
machine-readable JSON and a Markdown review report.

The default corpus covers Help Desk Analyst, Software Engineer, Data Analyst,
BI Analyst, Junior Data Engineer, IT Systems Analyst, Operations Analyst,
Full-Stack Developer, Cybersecurity Analyst, and Technical Support Engineer.
Its metrics are:

- requirement extraction accuracy: annotated key requirements found in the
  structured analysis;
- evidence attribution accuracy: annotated requirements linked to
  candidate-owned evidence from an expected source;
- unsupported-claim rejection rate: deliberately adversarial claims rejected;
- false strong-match rate: generated strong matches that lack annotated direct
  evidence;
- DOCX generation success: outputs that reopen as readable, editable OOXML;
- average per-role processing time for the core tailoring workflow;
- displayed generated claims with valid supporting evidence, whose target is
  always 100%; and
- annotated match-level accuracy for strong, partial, and missing labels.

The corpus also records role-by-role qualitative checks for project selection,
experience emphasis, irrelevant-content removal, truthfulness, structural page
estimate, and terminology coverage. Structural page counts are estimates until
LibreOffice or another office renderer paginates the emitted files.

The current committed baseline uses only the fictional
`backend/tests/fixtures/resumes/alex_morgan_resume.json` source. Review its
latest results in
[`evaluation/reports/alex_morgan_resume-evaluation.md`](evaluation/reports/alex_morgan_resume-evaluation.md)
or the corresponding
[`evaluation/reports/alex_morgan_resume-evaluation.json`](evaluation/reports/alex_morgan_resume-evaluation.json);
those committed reports, rather than README percentages, are authoritative.
The actual user's résumé was not available for this evaluation and no report
should describe the synthetic Alex Morgan fixture as a real user's résumé.
Annotations are candidate-specific, so evaluating another résumé requires a
matching annotated corpus before attribution and relevance scores are treated
as ground truth.

For a true render smoke test, install LibreOffice Writer and Poppler, then run:

```powershell
python scripts\docx_visual_smoke.py --output-dir .artifacts\docx-smoke
```

The script builds the synthetic Alex Morgan master DOCX, runs the real
evaluation/tailoring/export path for all ten annotated roles, and reopens every
output to verify editability. It batch-renders the ten DOCX files with one
LibreOffice process, requires each result to remain within one or two pages,
checks identity and core section text with Poppler, and emits a first-page PNG
plus a JSON summary for every role.

GitHub Actions performs backend tests, Python compilation, frontend typecheck
and build, the ten-role LibreOffice render smoke test, Vercel and Render
provider-schema validation, Docker Compose model validation, and both container
builds. It uploads the synthetic master, ten DOCX/PDF/PNG result sets, per-role
summaries, and aggregate smoke report for 14 days.

## Deployment examples

No deployment is performed by this repository.

### Vercel frontend

`vercel.json` configures the Vite build, SPA fallback, immutable asset caching,
and baseline security headers. In the Vercel project:

1. Set `VITE_API_BASE_URL` to the HTTPS backend origin, without a trailing
   slash.
2. Build a frontend deployment.
3. Set the backend `RESUMEFORGE_CORS_ORIGINS` to the exact production frontend
   origin. Add preview origins explicitly only when they are needed.

Because Vite variables are embedded during build, changing
`VITE_API_BASE_URL` requires a new frontend deployment.

### Render backend and PostgreSQL

`render.yaml` is a Blueprint example for the backend container and a private
PostgreSQL 17 database. It uses a database-backed readiness check and
check-gated automatic deploys. `RESUMEFORGE_CORS_ORIGINS` is deliberately
unspecified (`sync: false`) so Render requires the operator to provide the exact
Vercel origin.

The example selects paid `starter` web and `basic-256mb` database plans. Review
current Render pricing and region/data-retention requirements before creating a
Blueprint. If a custom backend domain is added, append its hostname to
`RESUMEFORGE_ALLOWED_HOSTS`.

Before any hosted use:

- require successful CI checks;
- confirm `/api/health` against the hosted PostgreSQL database;
- test CORS from the exact frontend origin;
- upload only a synthetic DOCX and complete parse-to-export smoke testing;
- inspect logs to confirm request IDs without résumé content; and
- define database backup, retention, deletion, access, and incident policies.

## Current limitations

- Only `.docx` master résumés using the official MIME type are accepted; PDF,
  images, and legacy `.doc` are out of scope.
- Unusual tables, text boxes, columns, headers, or custom layouts may not map
  cleanly to semantic sections.
- Requirement extraction is deterministic and may need user correction for
  ambiguous job descriptions.
- Matching is evidence/text based; it cannot prove real-world proficiency or
  infer unstated transferable skills.
- Rewriting is intentionally conservative when source bullets lack detail.
- Export prioritizes editable, professional structure over pixel-perfect source
  design reproduction.
- Database tables are created at application startup. Alembic migrations are
  not yet included, so schema upgrades require an explicit migration process
  before storing durable production data.
- The in-process rate limiter is not distributed across workers or instances.
- There is no authentication, multi-user isolation, authorization, encryption
  key management, antivirus/content-disarm service, or automated data-retention
  workflow.
- Vercel and Render configuration is provided, but no service has been deployed
  or operationally monitored.
- Users and operators remain responsible for privacy, factual verification,
  accessibility, hiring-platform compatibility, and applicable law.
