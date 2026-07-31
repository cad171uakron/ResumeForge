import type {
  EvidenceRecord,
  JobAnalysis,
  JobAnalysisResult,
  MatchResult,
  ParseResumeResult,
  ParsedResume,
  RequirementMatch,
  RewriteProposal,
  RewriteResult,
  ValidationIssue,
  ValidationResult,
} from "./types";

function normalizeApiBase(value: unknown) {
  if (typeof value !== "string") return "";
  const trimmed = value.trim();
  if (!trimmed || trimmed === "/") return "";
  return trimmed.replace(/\/+$/, "");
}

const apiBase = normalizeApiBase(import.meta.env.VITE_API_BASE_URL);

export type ApiOperation = "upload" | "processing" | "export";

const PUBLIC_ERROR_MESSAGES = {
  unavailable:
    "ResumeForge is temporarily unavailable. Please try again shortly.",
  uploadUnavailable:
    "ResumeForge is temporarily unavailable, so your résumé could not be uploaded. Please try again shortly.",
  uploadTooLarge:
    "This résumé is too large to upload. Choose a smaller DOCX file and try again.",
  invalidDocx:
    "We couldn’t read that file as a valid DOCX. Choose an editable .docx résumé and try again.",
  uploadFailure:
    "We couldn’t process that résumé. Confirm it is an editable DOCX and try again.",
  processingFailure:
    "ResumeForge couldn’t complete this step. Please try again.",
  exportUnavailable:
    "ResumeForge is temporarily unavailable, so your DOCX could not be exported. Please try again shortly.",
  exportFailure:
    "We couldn’t generate your DOCX. Review the approved changes and try again.",
} as const;

export class ApiError extends Error {
  status: number;
  details: unknown;
  retryAfterSeconds?: number;

  constructor(
    message: string,
    status: number,
    details?: unknown,
    retryAfterSeconds?: number,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.details = details;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

function endpoint(path: string) {
  const normalizedPath = `/${path.replace(/^\/+/, "")}`;
  if (!apiBase) return normalizedPath;
  // Accept either an origin (https://api.example.com) or an API-root value
  // (https://api.example.com/api) without producing a duplicate /api segment.
  if (
    apiBase.toLocaleLowerCase().endsWith("/api") &&
    normalizedPath.toLocaleLowerCase().startsWith("/api/")
  ) {
    return `${apiBase}${normalizedPath.slice(4)}`;
  }
  return `${apiBase}${normalizedPath}`;
}

function retryAfterSeconds(response: Response) {
  const value = response.headers.get("retry-after")?.trim();
  if (!value) return undefined;
  if (/^\d+$/.test(value)) {
    const seconds = Number(value);
    return Number.isFinite(seconds) ? Math.max(1, seconds) : undefined;
  }
  const retryAt = Date.parse(value);
  if (!Number.isFinite(retryAt)) return undefined;
  return Math.max(1, Math.ceil((retryAt - Date.now()) / 1000));
}

function failureMessage(operation: ApiOperation) {
  if (operation === "upload") return PUBLIC_ERROR_MESSAGES.uploadFailure;
  if (operation === "export") return PUBLIC_ERROR_MESSAGES.exportFailure;
  return PUBLIC_ERROR_MESSAGES.processingFailure;
}

function unavailableMessage(operation: ApiOperation) {
  if (operation === "upload") return PUBLIC_ERROR_MESSAGES.uploadUnavailable;
  if (operation === "export") return PUBLIC_ERROR_MESSAGES.exportUnavailable;
  return PUBLIC_ERROR_MESSAGES.unavailable;
}

function rateLimitMessage(seconds?: number) {
  if (!seconds) {
    return "Too many requests were submitted. Please wait a moment and try again.";
  }
  return `Too many requests were submitted. Please try again in ${seconds} ${
    seconds === 1 ? "second" : "seconds"
  }.`;
}

async function readErrorDetails(response: Response) {
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    return {
      body: await response.json().catch(() => null),
      requestId: response.headers.get("x-request-id"),
    };
  }
  // Drain non-JSON error bodies, but do not surface their server-controlled
  // contents to users.
  await response.text().catch(() => "");
  return {
    body: null,
    requestId: response.headers.get("x-request-id"),
  };
}

async function responseError(
  response: Response,
  operation: ApiOperation,
) {
  const details = await readErrorDetails(response);
  const retryAfter = retryAfterSeconds(response);
  if (response.status === 429) {
    return new ApiError(
      rateLimitMessage(retryAfter),
      response.status,
      details,
      retryAfter,
    );
  }
  if (operation === "upload" && response.status === 413) {
    return new ApiError(
      PUBLIC_ERROR_MESSAGES.uploadTooLarge,
      response.status,
      details,
    );
  }
  if (
    operation === "upload" &&
    [400, 415, 422].includes(response.status)
  ) {
    return new ApiError(
      PUBLIC_ERROR_MESSAGES.invalidDocx,
      response.status,
      details,
    );
  }
  return new ApiError(failureMessage(operation), response.status, details);
}

function networkError(operation: ApiOperation) {
  return new ApiError(unavailableMessage(operation), 0);
}

async function responseJson(response: Response, operation: ApiOperation) {
  try {
    return await response.json();
  } catch {
    throw new ApiError(failureMessage(operation), response.status);
  }
}

export function userFacingError(
  error: unknown,
  operation: ApiOperation = "processing",
) {
  return error instanceof ApiError ? error.message : failureMessage(operation);
}

async function jsonRequest(
  path: string,
  body: unknown,
  operation: ApiOperation = "processing",
) {
  let response: Response;
  try {
    response = await fetch(endpoint(path), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw networkError(operation);
  }
  if (!response.ok) {
    throw await responseError(response, operation);
  }
  return responseJson(response, operation);
}

function arrayOf<T>(...values: unknown[]): T[] {
  const value = values.find(Array.isArray);
  return (value as T[] | undefined) ?? [];
}

function normalizeEvidence(value: unknown): EvidenceRecord[] {
  return arrayOf<Record<string, unknown>>(
    value,
    (value as any)?.records,
    (value as any)?.evidence_records,
    (value as any)?.experience_bank?.records,
    (value as any)?.experience_bank?.evidence_records,
  ).map((item, index) => ({
    ...item,
    id: String(item.id ?? item.evidence_id ?? `evidence-${index + 1}`),
  })) as EvidenceRecord[];
}

function normalizeMatchLevel(value: unknown): "strong" | "partial" | "missing" {
  const level = String(value ?? "").toLowerCase().replace(/[\s_-]+match$/, "");
  if (level === "strong" || level === "partial") return level;
  return "missing";
}

function normalizeMatches(value: unknown): RequirementMatch[] {
  return arrayOf<Record<string, any>>(value, (value as any)?.matches, (value as any)?.requirement_matches).map(
    (item, index) => ({
      ...item,
      id: String(item.id ?? item.match_id ?? item.requirement_id ?? `match-${index + 1}`),
      requirement: item.requirement ?? item.requirement_text ?? item.name ?? `Requirement ${index + 1}`,
      match_level: normalizeMatchLevel(item.match_level ?? item.level ?? item.status),
      supporting_evidence_ids: arrayOf<string>(
        item.supporting_evidence_ids,
        item.evidence_ids,
        item.evidence_record_ids,
      ).map(String),
    }),
  ) as RequirementMatch[];
}

function stringifyChangeValue(value: unknown) {
  if (typeof value === "string") return value;
  if (Array.isArray(value)) {
    return value
      .map((item) =>
        typeof item === "string" ? item : String((item as any)?.name ?? (item as any)?.text ?? ""),
      )
      .filter(Boolean)
      .join(" · ");
  }
  if (value && typeof value === "object") {
    return String((value as any).text ?? (value as any).name ?? "");
  }
  return "";
}

function normalizeIds(...values: unknown[]) {
  const result: string[] = [];
  for (const value of values) {
    const candidates = Array.isArray(value) ? value : value == null ? [] : [value];
    for (const candidate of candidates) {
      if (candidate == null || candidate === "") continue;
      const id = String(
        typeof candidate === "object"
          ? (candidate as Record<string, unknown>).id ??
              (candidate as Record<string, unknown>).requirement_id ??
              ""
          : candidate,
      );
      if (id && !result.includes(id)) result.push(id);
    }
  }
  return result;
}

function normalizeRequirementTexts(...values: unknown[]) {
  const result: string[] = [];
  for (const value of values) {
    const candidates = Array.isArray(value) ? value : value == null ? [] : [value];
    for (const candidate of candidates) {
      const text =
        typeof candidate === "string"
          ? candidate
          : candidate && typeof candidate === "object"
            ? String(
                (candidate as Record<string, unknown>).text ??
                  (candidate as Record<string, unknown>).canonical_name ??
                  (candidate as Record<string, unknown>).name ??
                  "",
              )
            : "";
      if (text && !result.includes(text)) result.push(text);
    }
  }
  return result;
}

function normalizeRewrites(value: unknown): RewriteProposal[] {
  return arrayOf<Record<string, any>>(
    value,
    (value as any)?.rewrites,
    (value as any)?.proposals,
    (value as any)?.valid_rewrites,
  ).map((item, index) => ({
    ...item,
    id: String(item.id ?? item.rewrite_id ?? item.change_id ?? `rewrite-${index + 1}`),
    section: String(item.section ?? item.section_type ?? item.target_section ?? "Résumé"),
    before: stringifyChangeValue(item.before ?? item.original_text ?? item.current_text ?? item.original_value),
    after: stringifyChangeValue(item.after ?? item.proposed_text ?? item.rewritten_text ?? item.proposed_value),
    evidence_ids: arrayOf<string>(
      item.evidence_ids,
      item.evidence_record_ids,
      item.supporting_evidence_ids,
      item.references,
    ).map(String),
    requirement_ids: normalizeIds(
      item.requirement_ids,
      item.matched_requirement_ids,
      item.requirement_id,
      item.matched_requirement_id,
    ),
    matched_requirements: normalizeRequirementTexts(
      item.matched_requirements,
      item.matched_requirement,
      item.matched_requirement_text,
    ),
    supporting_evidence: normalizeEvidence(
      item.supporting_evidence ?? item.evidence_records ?? [],
    ),
    status: "pending",
  })) as RewriteProposal[];
}

function matchForApi(match: RequirementMatch) {
  return {
    requirement_id: String(match.requirement_id ?? match.id),
    requirement:
      typeof match.requirement === "string"
        ? match.requirement
        : match.requirement.text ?? match.requirement.name ?? "Requirement",
    category:
      (match as any).category ??
      (typeof match.requirement === "string" ? "responsibility" : match.requirement.category) ??
      "responsibility",
    match_level: match.match_level,
    supporting_evidence_ids: match.supporting_evidence_ids,
    explanation: match.explanation ?? "",
    confidence_score: Number(match.confidence_score ?? match.confidence ?? 0),
    priority: match.priority ?? "medium",
  };
}

function rewriteForApi(rewrite: RewriteProposal) {
  const validation = rewrite.validation
    ? {
        rewrite_id: rewrite.validation.rewrite_id ?? rewrite.id,
        valid: rewrite.validation.valid,
        unsupported_fragments: rewrite.validation.unsupported_fragments ?? [],
        errors: rewrite.validation.errors ?? [],
      }
    : null;
  const requirementIds = normalizeIds(
    rewrite.requirement_ids,
    rewrite.matched_requirement_ids,
    rewrite.requirement_id,
    rewrite.matched_requirement_id,
  );
  const matchedRequirements = normalizeRequirementTexts(
    rewrite.matched_requirements,
    rewrite.matched_requirement,
    rewrite.matched_requirement_text,
  );
  return {
    id: rewrite.id,
    change_type: rewrite.change_type ?? "experience_bullet",
    section: rewrite.section,
    target_id: String(rewrite.target_id ?? ""),
    before: rewrite.before,
    after: rewrite.after,
    evidence_ids: rewrite.evidence_ids,
    ...(requirementIds.length ? { requirement_ids: requirementIds } : {}),
    ...(matchedRequirements.length
      ? { matched_requirements: matchedRequirements }
      : {}),
    ...(rewrite.unmatched_reason != null
      ? { unmatched_reason: rewrite.unmatched_reason }
      : {}),
    status: rewrite.status,
    rationale: rewrite.rationale ?? "",
    structured_value: rewrite.structured_value ?? {},
    validation,
  };
}

function normalizeValidationIssues(value: unknown): ValidationIssue[] {
  const explicit = arrayOf<Record<string, any>>(
    (value as any)?.issues,
    (value as any)?.errors,
    (value as any)?.validation_errors,
    (value as any)?.rejected_rewrites,
  );
  const results = arrayOf<Record<string, any>>((value as any)?.results).filter((item) => item.valid === false);
  return [...explicit, ...results].map((item) => ({
    rewrite_id: item.rewrite_id == null ? undefined : String(item.rewrite_id),
    message:
      String(
          item.message ??
          item.validation_error ??
          item.error ??
          (Array.isArray(item.validation?.errors) ? item.validation.errors.join("; ") : undefined) ??
          (Array.isArray(item.errors) ? item.errors.join("; ") : undefined),
      ) || "This rewrite contains an unsupported claim.",
    unsupported_portion:
      item.unsupported_portion ??
      item.claim ??
      (Array.isArray(item.validation?.unsupported_fragments)
        ? item.validation.unsupported_fragments.join(", ")
        : undefined) ??
      (Array.isArray(item.unsupported_fragments) ? item.unsupported_fragments.join(", ") : undefined),
  }));
}

export async function parseResume(file: File): Promise<ParseResumeResult> {
  const form = new FormData();
  form.append("file", file);
  let response: Response;
  try {
    response = await fetch(endpoint("/api/resumes/parse"), { method: "POST", body: form });
  } catch {
    throw networkError("upload");
  }
  if (!response.ok) {
    throw await responseError(response, "upload");
  }
  const body = await responseJson(response, "upload");
  const resume = (body.resume ?? body.parsed_resume ?? body.data?.resume ?? body.data ?? body) as ParsedResume;
  return {
    resume,
    evidence_records: normalizeEvidence(
      body.evidence_records ?? body.experience_bank ?? body.data?.evidence_records,
    ),
    resume_id: body.resume_id ?? resume.resume_id ?? resume.id,
    experience_bank_id: body.experience_bank_id ?? body.experience_bank?.id,
  };
}

export async function analyzeJob(input: {
  job_description: string;
  job_title?: string;
  company?: string;
}): Promise<JobAnalysisResult> {
  const body = await jsonRequest("/api/jobs/analyze", {
    description: input.job_description,
    title: input.job_title,
    company: input.company,
  });
  const analysis = (body.analysis ?? body.job_analysis ?? body.data ?? body) as JobAnalysis;
  return { analysis, job_analysis_id: body.job_analysis_id ?? analysis.job_analysis_id ?? analysis.id };
}

export async function generateMatches(input: {
  resume_id?: string | number;
  experience_bank_id?: string | number;
  resume: ParsedResume;
  evidence_records: EvidenceRecord[];
  job_analysis: JobAnalysis;
}): Promise<MatchResult> {
  const body = await jsonRequest("/api/matches/generate", input);
  return {
    matches: normalizeMatches(body),
    coverage_score: body.coverage_score ?? body.evidence_coverage_score ?? body.score,
  };
}

export async function generateRewrites(input: {
  resume_id?: string | number;
  experience_bank_id?: string | number;
  resume: ParsedResume;
  evidence_records: EvidenceRecord[];
  job_analysis: JobAnalysis;
  matches: RequirementMatch[];
}): Promise<RewriteResult> {
  const body = await jsonRequest("/api/rewrites/generate", {
    ...input,
    matches: input.matches.map(matchForApi),
  });
  const rejected = normalizeRewrites(body.rejected_rewrites ?? []);
  return {
    rewrites: normalizeRewrites(body),
    issues: normalizeValidationIssues({ rejected_rewrites: rejected }),
  };
}

export async function validateRewrites(input: {
  resume_id?: string | number;
  experience_bank_id?: string | number;
  rewrites: RewriteProposal[];
  evidence_records: EvidenceRecord[];
}): Promise<ValidationResult> {
  const body = await jsonRequest("/api/rewrites/validate", {
    ...input,
    rewrites: input.rewrites.map(rewriteForApi),
  });
  const validated = normalizeRewrites(body);
  const source = validated.length ? validated : input.rewrites;
  const validity = new Map<string, Record<string, any>>();
  arrayOf<Record<string, any>>(
    body.results,
    body.validations,
    body.rewrites,
    body.valid_rewrites,
    body.rejected_rewrites,
  ).forEach((item) => validity.set(String(item.id ?? item.rewrite_id ?? item.change_id), item));

  const rewrites = source.map((rewrite) => {
    const validation = validity.get(rewrite.id);
    const error = validation?.validation_error ?? validation?.error;
    const errors = validation?.validation_errors ?? validation?.errors;
    return {
      ...rewrite,
      valid: validation
        ? Boolean(validation.valid ?? validation.is_valid ?? (!error && !errors?.length))
        : Boolean(rewrite.valid ?? rewrite.is_valid ?? body.valid ?? body.is_valid ?? true),
      validation_error:
        typeof error === "string"
          ? error
          : Array.isArray(errors)
            ? errors.map((item: any) => item?.message ?? String(item)).join("; ")
            : rewrite.validation_error,
      status: "pending" as const,
    };
  });

  return { rewrites, issues: normalizeValidationIssues(body) };
}

export async function exportResume(input: {
  resume_id?: string | number;
  resume: ParsedResume;
  approved_rewrite_ids: string[];
  rewrites: RewriteProposal[];
  job_analysis?: JobAnalysis;
}): Promise<{ blob: Blob; filename?: string }> {
  let response: Response;
  try {
    response = await fetch(endpoint("/api/resumes/export"), {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" },
      body: JSON.stringify({ ...input, rewrites: input.rewrites.map(rewriteForApi) }),
    });
  } catch {
    throw networkError("export");
  }
  if (!response.ok) {
    throw await responseError(response, "export");
  }
  const disposition = response.headers.get("content-disposition") ?? "";
  const encoded = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
  const quoted = disposition.match(/filename="?([^";]+)"?/i)?.[1];
  return {
    blob: await response.blob(),
    filename: encoded ? decodeURIComponent(encoded) : quoted,
  };
}
