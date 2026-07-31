# ResumeForge

ResumeForge is an evidence-grounded résumé tailoring application. It parses an
editable master résumé, analyzes a pasted job description, connects each job
requirement to verified candidate evidence, proposes controlled rewrites, and
exports only approved changes to an editable DOCX.

This repository implements the central tailoring workflow. It intentionally
does not include authentication, payments, application tracking, cover
letters, browser extensions, or a live deployment.

> **Portfolio safety:** ResumeForge has no authentication, tenant isolation, or
> record-retention policy. Any public portfolio instance must use synthetic demo
> data only. Do not upload private résumés or expose the API to untrusted users.

## Architecture

```mermaid
flowchart LR
    U[Candidate] --> FE[React 19 + TypeScript]
    FE -->|structured JSON and DOCX upload| API[FastAPI]

    subgraph Evidence-grounded backend
        API --> PARSE[python-docx parser]
        API --> ANALYZE[Job analyzer]
        API --> MATCH[Evidence matcher]
        API --> REWRITE[Controlled rewriter]
        API --> VALIDATE[Claim validator]
        API --> EXPORT[Editable DOCX generator]
        PARSE --> BANK[Experience bank]
        BANK --> MATCH
        MATCH --> REWRITE
        REWRITE --> VALIDATE
        VALIDATE --> EXPORT
    end

    BANK --> ORM[SQLAlchemy]
    ORM --> SQLITE[(SQLite: local/test)]
    ORM --> PG[(PostgreSQL 17: containers/hosting)]
    EXPORT --> FE
```

The browser owns the approve/reject interaction. The backend owns source
parsing, evidence persistence, matching, factual validation, approved-change
application, and document generation. A proposed change is never treated as
approved merely because it was generated or validated.

### End-to-end request flow

1. `POST /api/resumes/parse` parses a DOCX, preserves source text and section
   order, and creates an evidence bank.
2. `POST /api/jobs/analyze` turns a pasted job description into typed fields.
3. `POST /api/matches/generate` classifies each requirement as `strong`,
   `partial`, or `missing` and cites evidence IDs.
4. `POST /api/rewrites/generate` proposes evidence-linked summary, skill,
   experience, and project changes.
5. `POST /api/rewrites/validate` rejects unsupported factual fragments.
6. The candidate approves or rejects each valid proposal.
7. `POST /api/resumes/export` reloads authoritative records, revalidates the
   approved proposals, and generates an editable DOCX.

### Repository layout

```text
.
|-- src/                              React interface and API client
|-- backend/                          FastAPI application and domain services
|   |-- tests/fixtures/               synthetic résumé/job fixtures
|   `-- requirements*.txt             runtime and development dependencies
|-- alembic/versions/                 database schema revisions
|-- alembic.ini                       Alembic configuration
|-- evaluation/                       annotated ten-role evaluation corpus
|-- scripts/check_repository_hygiene.py
|-- scripts/docx_visual_smoke.py
|-- scripts/validate_deployment_configs.py
|-- Dockerfile.backend                development and production API targets
|-- Dockerfile.frontend               Vite-development and Nginx targets
|-- docker-compose.yml                canonical local-development stack
|-- docker-compose.production.yml     explicit hardened local stack
|-- render.yaml                       Render API/PostgreSQL example
|-- vercel.json                       Vercel frontend example
`-- .github/workflows/ci.yml
```

## Configuration

The public environment contract consists of these exact unprefixed variables:

| Variable | Development example | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./resumeforge.db` | SQLAlchemy connection URL. Provider `postgres://` and `postgresql://` URLs are normalized to Psycopg 3. Production must provide PostgreSQL. |
| `FRONTEND_ORIGIN` | `http://localhost:5173` | One exact browser origin for CORS. `*` is rejected; production requires HTTPS. |
| `MAX_UPLOAD_SIZE_MB` | `10` | Maximum DOCX upload size, from 1 through 25 MiB. |
| `TEMP_FILE_TTL_MINUTES` | `30` | Maximum age for stale application temporary files before cleanup. |
| `RATE_LIMIT_REQUESTS` | `120` | Requests allowed per client in one limiter window. |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Sliding rate-limit window length. |
| `LOG_LEVEL` | `INFO` | Standard Python log level for structured application logs. |

Production mode fails fast when any public-contract value is missing. The
production examples also set a restrictive trusted-host list; production
operators must supply their real API host rather than use a wildcard.

Optional `RESUMEFORGE_*` values are compatibility or advanced tuning controls:

| Variable | Purpose |
|---|---|
| `RESUMEFORGE_ENV` | `development`, `test`, or `production`; compatibility name for the runtime environment selector. |
| `RESUMEFORGE_ALLOWED_HOSTS` | Comma-separated HTTP `Host` allowlist. A leading subdomain wildcard such as `*.onrender.com` is supported; unrestricted `*` is rejected. |
| `RESUMEFORGE_ENABLE_DOCS` | Enables `/docs`, `/redoc`, and `/openapi.json`; keep false in production. |
| `RESUMEFORGE_MAX_REQUEST_BYTES` | Total HTTP-body ceiling including multipart overhead. |
| `RESUMEFORGE_DOCX_MAX_UNCOMPRESSED_BYTES` | Aggregate expanded OOXML size ceiling. |
| `RESUMEFORGE_DOCX_MAX_ENTRIES` | Maximum ZIP entries in a DOCX package. |
| `RESUMEFORGE_DOCX_MAX_COMPRESSION_RATIO` | ZIP expansion-ratio ceiling. |
| `RESUMEFORGE_RATE_LIMIT_MAX_CLIENTS` | Memory bound for the in-process limiter. |
| `RESUMEFORGE_DATABASE_POOL_SIZE` | PostgreSQL connection-pool baseline. |
| `RESUMEFORGE_DATABASE_MAX_OVERFLOW` | PostgreSQL pool overflow. |
| `FORWARDED_ALLOW_IPS` | Immediate proxies Uvicorn may trust for forwarded client data. |
| `VITE_API_BASE_URL` | Backend origin embedded into a frontend build, or read by Vite during development. |

Reviewable templates keep environments separate:

- `.env.example`: local development with SQLite;
- `.env.test.example`: isolated synthetic test values;
- `.env.production.example`: placeholders only, never production credentials;
- `.env.compose.example`: credentials for the explicit production-style
  Compose stack.

Only `*.example` templates belong in Git. Real `.env` files, private keys,
SQLite files, generated résumés, and render output are ignored and rejected by
CI if tracked.

## Local development

### Prerequisites

- Python 3.12;
- Node.js 22;
- optionally Docker Engine with Docker Compose v2; and
- optionally LibreOffice Writer and Poppler for true DOCX render checks.

### Backend and frontend without Docker

From the repository root on Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt
Copy-Item .env.example .env
$env:DATABASE_URL = "sqlite:///./resumeforge.db"
alembic upgrade head
python -m uvicorn backend.main:app --reload --port 8000 --env-file .env
```

If `resumeforge.db` already contains tables from a pre-Alembic version, follow
the [existing pre-Alembic SQLite database guidance](#existing-pre-alembic-sqlite-databases)
before running the upgrade.

In another terminal:

```powershell
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` to
`http://127.0.0.1:8000`. Development API documentation is at
`http://127.0.0.1:8000/docs`.

On macOS or Linux, activate with `source .venv/bin/activate` and use forward
slashes. Do not load `.env.production.example` unchanged; its values are
deliberately non-deployable placeholders.

### Canonical Docker Compose development stack

The default Compose file is intentionally the development stack. It runs
PostgreSQL 17, the FastAPI reload server, and the Vite development server:

```powershell
docker compose -f docker-compose.yml up --build --wait
```

Open `http://localhost:5173`. The browser calls the published backend at
`http://localhost:8000`; PostgreSQL is available locally on port `5432` for
development tools. The backend waits for PostgreSQL, applies `alembic upgrade
head`, and then starts. Source mounts enable React and FastAPI reload behavior.
All credentials in this file are low-entropy synthetic local values.

```powershell
docker compose -f docker-compose.yml down
```

Add `--volumes` only when intentionally deleting the local PostgreSQL and
Node-module volumes.

### Explicit production-style Compose stack

This stack builds the non-root FastAPI image and non-root Nginx frontend, keeps
the API and database private, and applies migrations with a one-shot service:

```powershell
Copy-Item .env.compose.example .env.compose
# Replace the placeholder password in .env.compose before continuing.
docker compose --env-file .env.compose -f docker-compose.production.yml up --build --wait
```

Open `http://127.0.0.1:8080`. Browser API requests remain same-origin through
Nginx, so the stack uses a reserved HTTPS CORS origin rather than granting an
additional browser origin. If the frontend and API are separated, replace it
with the actual HTTPS frontend origin. This stack is useful for operational
testing, but it is not safe for private multi-user hosting until authentication,
isolation, and retention controls exist.

## Database schema and Alembic

Alembic is the schema authority for both SQLite and PostgreSQL. The standard
root layout is `alembic.ini`, `alembic/env.py`, and the initial revision at
`alembic/versions/20260731_0001_initial_schema.py`.

Apply and inspect migrations:

```powershell
$env:DATABASE_URL = "sqlite:///./resumeforge.db"
alembic upgrade head
alembic current
alembic heads
```

For PostgreSQL, set `DATABASE_URL` to a Psycopg SQLAlchemy URL such as
`postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE`, then run the same
commands. To propose a schema change:

```powershell
alembic revision --autogenerate -m "describe the schema change"
alembic upgrade head
```

Always review autogenerated operations and test the revision on both SQLite
and PostgreSQL before merging. Render uses `alembic upgrade head` as its
pre-deploy command; the production Compose stack runs the same command before
starting the API.

### Existing pre-Alembic SQLite databases

The initial revision creates the complete schema and intentionally does not
silently adopt tables created by older `Base.metadata.create_all()` versions.
Running `alembic upgrade head` directly against such a database will report
that tables already exist.

For disposable local data, keep the old file as a backup, change
`DATABASE_URL` to a new SQLite filename, and run `alembic upgrade head` against
the new database. If existing records must be retained, back up the database,
compare every table, column, index, uniqueness rule, and foreign key with the
initial revision, and only then use `alembic stamp head`. Stamping records a
migration state without changing the schema; never use it to bypass an
unreviewed mismatch.

### Migration rollback policy

Do not use `alembic downgrade -1` as a routine production rollback. The initial
revision's downgrade drops application tables and their data. Before rolling
back an application release, first check whether its migrations are backward
compatible. Prefer the provider's application-version rollback when the schema
is compatible; otherwise restore a verified database backup or ship a reviewed
forward migration. Back up and test restoration before every destructive
schema operation.

## API

All application responses are UTF-8 JSON except DOCX export. Responses include
an `X-Request-ID`; errors use a stable structured envelope without exposing
unexpected exception text.

### Health endpoints

- `GET /health/live` checks only that the API process can answer. Container
  liveness checks use this path, so a database outage does not restart a
  healthy process.
- `GET /health/ready` runs a database probe and returns `503` until the service
  can accept real traffic. Hosted readiness checks use this path.
- `GET /api/health` remains a compatibility endpoint for older clients.

### Tailoring endpoints

| Endpoint | Input and result |
|---|---|
| `POST /api/resumes/parse` | Multipart `.docx` upload; returns the validated structured résumé, original text/order, evidence records, and experience-bank ID. |
| `POST /api/jobs/analyze` | Pasted job description; returns title, company when available, required/preferred skills, responsibilities, education/experience requirements, tools, soft skills, and emphasis. |
| `POST /api/matches/generate` | Experience-bank ID and analysis; returns strong/partial/missing classifications, evidence IDs, explanations, and confidence. |
| `POST /api/rewrites/generate` | Structured résumé, evidence bank, analysis, and matches; returns evidence-cited proposals and rejected proposals without mutating the master résumé. |
| `POST /api/rewrites/validate` | Proposals and experience bank; returns claim-level validation errors and, when requested, an approved-only preview. |
| `POST /api/resumes/export` | Persisted résumé references, proposals, and approved IDs; reloads, revalidates, applies only approved valid changes, and returns editable DOCX. |

The parser accepts the official DOCX MIME type. Request limits are enforced
before and during multipart processing, and OOXML packages are checked for
unsafe paths, encryption, macros, duplicate entries, malformed relationships,
unsafe XML entity/doctype declarations, excessive expansion, compression
bombs, and CRC failures.

## Data models

Pydantic models validate API boundaries and reject unexpected fields.
SQLAlchemy models use portable types so PostgreSQL can replace SQLite without
changing domain objects.

- **Parsed résumé:** contact details, summary, ordered skills, experience,
  education, projects, complete source text, and original semantic order.
- **Experience bank:** stable evidence records with source text, section,
  parent record, order, and directness. Every stored skill links to one or more
  experience, project, accomplishment, or education records.
- **Job analysis:** typed requirement collections plus repetition and emphasis.
- **Requirement match:** requirement, `strong`/`partial`/`missing` status,
  priority, supporting evidence IDs, explanation, and bounded confidence.
- **Rewrite proposal:** stable proposal ID, target, operation, original and
  proposed values, and supporting evidence IDs. Approval is separate.
- **Validation result:** supported status, evidence checked, and an explicit
  error for each unsupported claim fragment.

## Truthfulness safeguards

The uploaded master résumé is the only source of candidate facts.

- Strong matches require direct contextual evidence.
- Every generated factual statement must cite one or more evidence records.
- Metrics, tools, duties, credentials, education, and tenure cannot be added
  unless they appear in the cited source.
- Validation preserves numbers, qualifiers, negation, ownership, and source
  entry boundaries.
- Unsupported claims are rejected before approval.
- Missing requirements remain visible rather than being papered over.
- Export reloads authoritative records and revalidates effective values instead
  of trusting a client-supplied validation result.
- Unknown, rejected, invalid, or unapproved proposal IDs are not applied.
- Original text and section order remain available for provenance.

These controls reduce hallucination risk; they do not replace the candidate's
final review.

## Privacy and security

- Cross-origin browser requests with an `Origin` outside `FRONTEND_ORIGIN` are
  rejected, while same-origin proxy traffic and non-browser clients without an
  `Origin` remain supported. CORS and trusted-host checks are not authentication
  or authorization.
- Application logs include request metadata and IDs, not résumé or
  job-description bodies. Unknown URLs are labeled `unmatched`; the included
  Nginx access log records a bounded route label rather than query strings,
  arbitrary URL text, or full request lines.
- Upload, request, archive-expansion, entry-count, and compression-ratio limits
  are independently enforced.
- Temporary-file cleanup is bounded by `TEMP_FILE_TTL_MINUTES`; abrupt process
  or host failure can still leave data requiring operator cleanup.
- Structured résumé and evidence data resides in the configured database.
  Encryption, backups, deletion, regional storage, and incident response are
  operator responsibilities.
- The included rate limiter is bounded but process-local. The production image
  deliberately runs one API worker. Use a shared gateway or Redis-backed
  limiter before adding workers or instances.
- Trust `FORWARDED_ALLOW_IPS=*` only when the API port is private behind the
  platform proxy, as in the production examples.
- There is no authentication, per-user authorization, tenant isolation, or
  record-retention policy. Public demos must use only the synthetic fixtures in
  this repository.

## Testing and evaluation

Run the local checks after installing development dependencies:

```powershell
python -m compileall -q backend alembic scripts
python -m pytest backend\tests -q
python -m pytest backend\tests\test_evaluation.py -q
npm ci
npm run typecheck
npm run build
python scripts\check_repository_hygiene.py
python scripts\validate_deployment_configs.py
```

The tests cover résumé parsing, source-order preservation, requirement
extraction, strong/partial/missing matching, unsupported-claim rejection,
relational and metric safeguards, approved-only application, migration/config
hardening, temporary-file behavior, and editable DOCX generation. Fixtures use
fictional candidates, reserved telephone numbers, synthetic organizations, and
non-routable example addresses.

The ten-role evaluation regression exercises Help Desk Analyst, Software
Engineer, Data Analyst, BI Analyst, Junior Data Engineer, IT Systems Analyst,
Operations Analyst, Full-Stack Developer, Cybersecurity Analyst, and Technical
Support Engineer. It measures requirement extraction, evidence attribution,
unsupported-claim rejection, false strong matches, annotated match accuracy,
traceability, timing, and DOCX generation. Committed reports under
[`evaluation/reports`](evaluation/reports) use only the synthetic Alex Morgan
fixture; they must never be described as an evaluation of a real user.

For true pagination and visual inspection, install LibreOffice Writer and
Poppler and run:

```powershell
python scripts\docx_visual_smoke.py --output-dir .artifacts\docx-smoke
```

The script runs all ten roles, reopens each DOCX for editability, renders with
LibreOffice, verifies text with Poppler, enforces a one-to-two-page target, and
writes per-role PNG/JSON evidence. A separate Microsoft Word audit is recorded
in
[`evaluation/reports/microsoft-word-office-audit.json`](evaluation/reports/microsoft-word-office-audit.json).

### Continuous integration

Pull requests and pushes to `main` run:

- a deterministic tracked-artifact gate that recognizes database and document
  signatures even after extension renaming, plus a Gitleaks secret scan;
- Python compilation, SQLite migration, and a real PostgreSQL 17
  `alembic upgrade head`;
- the full backend suite and explicit ten-role evaluation regression;
- frontend dependency installation, typecheck, and production build;
- Vercel, Render, and both Compose schema/config checks;
- non-root production backend and frontend image builds, including an
  `nginx -t` validation of the production proxy configuration;
- a live production-Compose smoke test of the non-root Nginx frontend, proxied
  API readiness, migrations, and PostgreSQL; and
- the ten-document LibreOffice/Poppler render smoke, with evidence retained as
  a short-lived CI artifact.

CI contains no deployment credentials and performs no deployment.

## Deployment examples

No deployment is performed by this repository.

### Vercel frontend

`vercel.json` defines the Vite build, SPA fallback, immutable hashed assets, and
baseline response headers.

1. Import the repository as a Vite project.
2. Set `VITE_API_BASE_URL` to the HTTPS API origin without a trailing slash.
3. Deploy the frontend.
4. Set the API's `FRONTEND_ORIGIN` to the exact deployed origin and include the
   API hostname plus `127.0.0.1` in `RESUMEFORGE_ALLOWED_HOSTS`; loopback is
   required by the image liveness probe.

Vite embeds `VITE_API_BASE_URL` at build time, so changing it requires a new
frontend build. Add preview origins only when explicitly needed; one production
API instance accepts one `FRONTEND_ORIGIN` under the primary contract.

### Render backend and PostgreSQL

`render.yaml` defines a non-root Docker web service and private PostgreSQL 17.
The Blueprint runs `alembic upgrade head` as a pre-deploy command and checks
`/health/ready` before routing traffic.

1. Create the Blueprint but do not deploy until CI passes.
2. Provide the exact Vercel HTTPS origin for the unsynchronized
   `FRONTEND_ORIGIN` value.
3. Review the generated database connection, plan, region, backup, and
   retention settings.
4. If using a custom API domain, add that hostname to
   `RESUMEFORGE_ALLOWED_HOSTS` while retaining `127.0.0.1` for liveness.
5. Smoke-test with a synthetic résumé, then inspect logs for request IDs and the
   absence of candidate content.

Render supplies `DATABASE_URL` from the managed database. The API image binds
to the platform `PORT` and intentionally remains a single worker.

### Railway backend

Railway can build the repository's final `production` stage from
`Dockerfile.backend` and attach a PostgreSQL service. Configure the same exact
public environment contract, set `RESUMEFORGE_ENV=production`, set
`RESUMEFORGE_ALLOWED_HOSTS` to `127.0.0.1` plus the assigned API hostname, keep API docs off, use
`alembic upgrade head` as the pre-deploy/release command, and configure
`/health/ready` as the service health path. Confirm the provider's generated
`DATABASE_URL` is available to both the pre-deploy command and application.
Keep the frontend on Vercel or another HTTPS static host and use its exact
origin for `FRONTEND_ORIGIN`.

Before any hosted use, verify backups/restoration, schema compatibility, CORS,
trusted hosts, synthetic parse-to-export behavior, log redaction, and an
explicit deletion/retention policy. Until authentication and isolation are
implemented, do not use a hosted instance for private résumés.

## Verification boundaries

Docker Engine/Compose, `psql`, LibreOffice, and Poppler were not available in
the Windows implementation workspace. Their checks are therefore not claimed
as local successes: CI is configured to run PostgreSQL migrations, production
image builds, the live Compose smoke, and LibreOffice/Poppler rendering. Local
Python tests, frontend checks, compilation, and provider-schema validation can
be run with the commands above; deployment provider credentials were neither
requested nor used. Google Docs import/rendering was not independently audited
in this workspace.

## Current limitations

- Only editable `.docx` master résumés using the official MIME type are
  accepted; PDF, image, and legacy `.doc` input is out of scope.
- Text boxes, columns, headers, and highly customized layouts may not map
  cleanly to semantic sections.
- Deterministic requirement extraction can require user correction for
  ambiguous job descriptions.
- Evidence matching cannot prove real-world proficiency or infer unstated
  transferable skills.
- Conservative rewriting can be sparse when the source résumé lacks detail.
- Export favors editable professional structure over pixel-perfect source
  design reproduction.
- The in-process rate limiter is not distributed, so horizontal scaling is not
  yet supported safely.
- There is no authentication, authorization, tenant isolation, record-retention
  automation, encryption-key management, antivirus/content-disarm service, or
  operational monitoring.
- Vercel, Render, Railway, and Compose configurations are examples; no hosted
  service has been deployed by this repository.
- Users and operators remain responsible for privacy, accessibility, factual
  verification, hiring-platform compatibility, and applicable law.
