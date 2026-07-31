import React, { useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  CircleAlert,
  Download,
  FileCheck2,
  FileText,
  Info,
  Plus,
  ShieldCheck,
  Sparkles,
  Target,
  Upload,
  X,
  XCircle,
} from "lucide-react";
import {
  analyzeJob,
  exportResume as requestResumeExport,
  generateMatches,
  generateRewrites,
  parseResume,
  userFacingError,
  validateRewrites,
} from "./api";
import type {
  ContactInformation,
  EvidenceRecord,
  JobAnalysis,
  JobRequirement,
  ParsedResume,
  RequirementMatch,
  ResumeEducation,
  ResumeExperience,
  ResumeProject,
  ResumeTextRecord,
  RewriteProposal,
  ValidationIssue,
} from "./types";
import "./styles.css";

type BusyState = "parsing" | "analyzing" | "rewriting" | "exporting" | null;

function textOf(value: unknown): string {
  if (typeof value === "string") return value;
  if (!value || typeof value !== "object") return "";
  const item = value as Record<string, unknown>;
  return String(item.text ?? item.name ?? item.title ?? item.fact ?? "");
}

function idOf(value: unknown): string {
  if (value == null) return "";
  return String(value);
}

function contactOf(resume: ParsedResume | null): ContactInformation {
  return resume?.contact_info ?? resume?.contact_information ?? resume?.contact ?? {};
}

function candidateName(resume: ParsedResume | null) {
  const contact = contactOf(resume);
  return String(contact.full_name ?? contact.name ?? "Candidate");
}

function summaryOf(resume: ParsedResume | null) {
  return resume?.professional_summary ?? textOf(resume?.summary);
}

function experiencesOf(resume: ParsedResume | null): ResumeExperience[] {
  return resume?.experience ?? resume?.experiences ?? [];
}

function bulletsOf(item: ResumeExperience | ResumeProject): Array<string | ResumeTextRecord> {
  if (Array.isArray(item.bullets)) return item.bullets;
  if ("accomplishments" in item && Array.isArray(item.accomplishments)) return item.accomplishments;
  return [];
}

function skillNames(resume: ParsedResume | null) {
  return (resume?.skills ?? []).map(textOf).filter(Boolean);
}

function requirementName(match: RequirementMatch | null) {
  if (!match) return "";
  if (typeof match.requirement === "string") return match.requirement;
  return match.requirement.canonical_name ?? match.requirement.name ?? match.requirement.text ?? match.name ?? "Requirement";
}

function requirementPriority(match: RequirementMatch, index: number) {
  if (match.priority) return match.priority;
  if (typeof match.requirement !== "string" && match.requirement.priority) return match.requirement.priority;
  return index < 4 ? "high" : "medium";
}

function evidenceTitle(record: EvidenceRecord) {
  const metadata = record.metadata ?? {};
  const project = String(metadata.name ?? "").trim();
  const employer = String(metadata.employer ?? "").trim();
  const role = String(metadata.role ?? "").trim();
  const institution = String(metadata.institution ?? "").trim();
  const degree = String(metadata.degree ?? "").trim();
  if (project) return `Project · ${project}`;
  if (employer || role) return [employer, role].filter(Boolean).join(" · ");
  if (institution || degree) return [institution, degree].filter(Boolean).join(" · ");
  if (record.record_type === "resume_skill" && evidenceFact(record)) {
    return `Skills · ${evidenceFact(record)}`;
  }
  return (
    record.source ??
    record.source_section ??
    ([record.record_type ?? record.source_type, record.source_id].filter(Boolean).join(" · ") ||
      "Verified résumé evidence")
  );
}

function evidenceFact(record: EvidenceRecord) {
  return record.content ?? record.fact ?? record.text ?? "Verified fact from the uploaded résumé.";
}

function confidencePercent(match: RequirementMatch) {
  const raw = Number(match.confidence_score ?? match.confidence);
  if (!Number.isFinite(raw)) return null;
  return Math.round(raw <= 1 ? raw * 100 : raw);
}

function formatSection(section: string) {
  return section
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

const REMOVAL_PROPOSAL_COPY = "Remove from tailored résumé";

function proposedRewriteCopy(value: string) {
  return value.trim() ? value : REMOVAL_PROPOSAL_COPY;
}

function normalizedText(value: string) {
  return value
    .toLocaleLowerCase()
    .replace(/[^a-z0-9+#.%$]+/g, " ")
    .trim();
}

function requirementSource(match: RequirementMatch, analysis: JobAnalysis | null): JobRequirement | null {
  const requirementId = idOf(match.requirement_id ?? match.id);
  return (
    analysis?.requirements?.find(
      (item): item is JobRequirement =>
        typeof item !== "string" && idOf(item.id) === requirementId,
    ) ?? null
  );
}

function requirementQuote(match: RequirementMatch, analysis: JobAnalysis | null) {
  const source = requirementSource(match, analysis);
  return source?.contexts?.find(Boolean) ?? source?.text ?? requirementName(match);
}

function uniqueIds(...values: unknown[]) {
  const ids: string[] = [];
  for (const value of values) {
    const entries = Array.isArray(value) ? value : value == null ? [] : [value];
    for (const entry of entries) {
      const id =
        typeof entry === "object" && entry
          ? idOf(
              (entry as Record<string, unknown>).id ??
                (entry as Record<string, unknown>).requirement_id,
            )
          : idOf(entry);
      if (id && !ids.includes(id)) ids.push(id);
    }
  }
  return ids;
}

interface RequirementTrace {
  id: string;
  quote: string;
  label: string;
  explanation: string;
  matchLevel?: RequirementMatch["match_level"];
}

function requirementTracesForRewrite(
  rewrite: RewriteProposal,
  matches: RequirementMatch[],
  analysis: JobAnalysis | null,
): RequirementTrace[] {
  const explicitIds = new Set(
    uniqueIds(
      rewrite.requirement_ids,
      rewrite.matched_requirement_ids,
      rewrite.requirement_id,
      rewrite.matched_requirement_id,
    ),
  );
  const rewriteEvidence = new Set(rewrite.evidence_ids.map(idOf));
  const after = normalizedText(rewrite.after);
  const candidates = matches
    .map((match) => {
      const matchIds = uniqueIds(match.id, match.requirement_id);
      const explicit = matchIds.some((id) => explicitIds.has(id));
      const evidenceOverlap = match.supporting_evidence_ids.some((id) => rewriteEvidence.has(idOf(id)));
      const requirement = normalizedText(requirementName(match));
      const wordingOverlap =
        match.match_level !== "missing" &&
        requirement.length > 2 &&
        (after.includes(requirement) || requirement.includes(after));
      const rank = explicit ? 0 : evidenceOverlap ? 1 : wordingOverlap ? 2 : 99;
      return { match, rank };
    })
    .filter(({ rank }) => rank < 99)
    .sort(
      (a, b) =>
        a.rank - b.rank ||
        (a.match.match_level === "strong" ? -1 : 1) -
          (b.match.match_level === "strong" ? -1 : 1),
    );

  const traces: RequirementTrace[] = candidates.map(({ match }, index) => ({
    id: idOf(match.requirement_id ?? match.id),
    quote: requirementQuote(match, analysis),
    label: requirementName(match),
    explanation:
      (index === 0 ? rewrite.match_explanation : undefined) ??
      match.explanation ??
      rewrite.rationale ??
      "The referenced résumé evidence supports this job requirement.",
    matchLevel: match.match_level,
  }));

  const directRequirements = [
    ...(rewrite.matched_requirements ?? []),
    ...(rewrite.matched_requirement == null ? [] : [rewrite.matched_requirement]),
    ...(rewrite.matched_requirement_text ? [rewrite.matched_requirement_text] : []),
  ];
  for (const direct of directRequirements) {
    const requirement = typeof direct === "string" ? null : direct;
    const quote =
      typeof direct === "string"
        ? direct
        : requirement?.contexts?.find(Boolean) ??
          requirement?.text ??
          requirement?.name ??
          requirement?.canonical_name ??
          "";
    if (!quote || traces.some((trace) => normalizedText(trace.quote) === normalizedText(quote))) continue;
    traces.push({
      id: idOf(requirement?.id) || `requirement-${traces.length + 1}`,
      quote,
      label: requirement?.canonical_name ?? requirement?.name ?? quote,
      explanation:
        rewrite.match_explanation ??
        rewrite.rationale ??
        "This requirement was linked to the proposed change by the tailoring engine.",
    });
  }

  return traces.slice(0, 4);
}

function evidenceForRewrite(rewrite: RewriteProposal, records: EvidenceRecord[]) {
  const embedded = rewrite.supporting_evidence ?? [];
  const lookup = new Map(
    [...records, ...embedded].map((record) => [idOf(record.evidence_id ?? record.id), record]),
  );
  return rewrite.evidence_ids.map((id) => {
    const record = lookup.get(idOf(id));
    return (
      record ?? {
        id: idOf(id),
        source_section: "Referenced résumé evidence",
        content: "Source details were not included in the current API response.",
        verified: true,
      }
    );
  });
}

type WordDiffKind = "same" | "added" | "removed";

interface WordDiffPart {
  kind: WordDiffKind;
  value: string;
}

function diffTokens(value: string) {
  return value.match(/[A-Za-z0-9+#.%$@/'’()-]+|[^\s]/g) ?? [];
}

function wordDiff(before: string, after: string): WordDiffPart[] {
  const left = diffTokens(before);
  const right = diffTokens(after);
  const table = Array.from({ length: left.length + 1 }, () =>
    Array<number>(right.length + 1).fill(0),
  );
  for (let leftIndex = left.length - 1; leftIndex >= 0; leftIndex -= 1) {
    for (let rightIndex = right.length - 1; rightIndex >= 0; rightIndex -= 1) {
      table[leftIndex][rightIndex] =
        left[leftIndex] === right[rightIndex]
          ? table[leftIndex + 1][rightIndex + 1] + 1
          : Math.max(table[leftIndex + 1][rightIndex], table[leftIndex][rightIndex + 1]);
    }
  }

  const parts: WordDiffPart[] = [];
  let leftIndex = 0;
  let rightIndex = 0;
  while (leftIndex < left.length || rightIndex < right.length) {
    if (
      leftIndex < left.length &&
      rightIndex < right.length &&
      left[leftIndex] === right[rightIndex]
    ) {
      parts.push({ kind: "same", value: left[leftIndex] });
      leftIndex += 1;
      rightIndex += 1;
    } else if (
      rightIndex < right.length &&
      (leftIndex === left.length ||
        table[leftIndex][rightIndex + 1] >= table[leftIndex + 1][rightIndex])
    ) {
      parts.push({ kind: "added", value: right[rightIndex] });
      rightIndex += 1;
    } else {
      parts.push({ kind: "removed", value: left[leftIndex] });
      leftIndex += 1;
    }
  }
  return parts;
}

function joinDiffTokens(tokens: string[]) {
  return tokens
    .join(" ")
    .replace(/\s+([,.;:!?%)\]])/g, "$1")
    .replace(/([([$])\s+/g, "$1")
    .trim();
}

function diffFragments(before: string, after: string, kind: "added" | "removed") {
  const fragments: string[] = [];
  let current: string[] = [];
  const flush = () => {
    const fragment = joinDiffTokens(current);
    if (fragment) fragments.push(fragment);
    current = [];
  };
  for (const part of wordDiff(before, after)) {
    if (part.kind === kind) current.push(part.value);
    else flush();
  }
  flush();
  return fragments;
}

function DiffSentence({
  before,
  after,
  side,
}: {
  before: string;
  after: string;
  side: "master" | "tailored";
}) {
  if (side === "tailored" && !after.trim()) {
    return <span className="removal-proposal">{REMOVAL_PROPOSAL_COPY}</span>;
  }
  const visibleKinds: WordDiffKind[] =
    side === "master" ? ["same", "removed"] : ["same", "added"];
  const visibleParts = wordDiff(before, after).filter((part) => visibleKinds.includes(part.kind));
  return (
    <>
      {visibleParts.map((part, index) => {
          const previous = visibleParts[index - 1]?.value ?? "";
          const needsSpace =
            index > 0 &&
            !/^[,.;:!?%)\]]+$/.test(part.value) &&
            !/^[(\[$]+$/.test(previous);
          const copy = `${needsSpace ? " " : ""}${part.value}`;
          if (part.kind === "removed") return <del key={`${part.kind}-${index}`}>{copy}</del>;
          if (part.kind === "added") return <ins key={`${part.kind}-${index}`}>{copy}</ins>;
          return <React.Fragment key={`${part.kind}-${index}`}>{copy}</React.Fragment>;
        })}
    </>
  );
}

function replaceTextRecord(
  value: string | ResumeTextRecord,
  proposal: RewriteProposal,
): string | ResumeTextRecord {
  const valueId = typeof value === "string" ? "" : idOf(value.id);
  const current = textOf(value);
  const targetMatches = proposal.target_id != null && valueId === idOf(proposal.target_id);
  const textMatches = Boolean(proposal.before) && current.trim() === proposal.before.trim();
  if (!targetMatches && !textMatches) return value;
  if (typeof value === "string") return proposal.after;
  return { ...value, text: proposal.after };
}

function reorderByIds<T extends { id?: string | number }>(items: T[], ids: Array<string | number>) {
  const order = new Map(ids.map((id, index) => [idOf(id), index]));
  return [...items].sort((a, b) => {
    const aOrder = order.get(idOf(a.id));
    const bOrder = order.get(idOf(b.id));
    if (aOrder == null && bOrder == null) return 0;
    if (aOrder == null) return 1;
    if (bOrder == null) return -1;
    return aOrder - bOrder;
  });
}

function applyApprovedRewrites(base: ParsedResume | null, rewrites: RewriteProposal[]): ParsedResume | null {
  if (!base) return null;
  const resume = structuredClone(base);

  for (const rewrite of rewrites.filter((item) => item.status === "approved")) {
    const section = rewrite.section.toLowerCase().replace(/[\s-]+/g, "_");
    const structuredOrder = (
      rewrite.structured_value?.ordered_ids ??
      rewrite.structured_value?.ordered_entry_ids ??
      rewrite.structured_value?.experience_ids ??
      rewrite.structured_value?.project_ids ??
      rewrite.structured_value?.selected_project_ids
    ) as Array<string | number> | undefined;
    const structuredSkills = (
      rewrite.structured_value?.skills ??
      rewrite.structured_value?.ordered_skills
    ) as Array<string | ResumeTextRecord> | undefined;
    const structuredSelection = (
      rewrite.structured_value?.selected_ids ??
      rewrite.structured_value?.selected_project_ids ??
      rewrite.structured_value?.selected_entry_ids
    ) as Array<string | number> | undefined;

    if (section.includes("section") && section.includes("order")) {
      const sectionOrder = (
        rewrite.structured_value?.section_order ??
        rewrite.structured_value?.ordered_sections ??
        rewrite.ordered_ids
      ) as Array<string | ResumeTextRecord> | undefined;
      if (sectionOrder?.length) resume.section_order = sectionOrder;
      continue;
    }

    if (section.includes("summary")) {
      if ("professional_summary" in resume) resume.professional_summary = rewrite.after;
      else {
        resume.summary =
          resume.summary && typeof resume.summary === "object"
            ? { ...resume.summary, text: rewrite.after }
            : rewrite.after;
      }
      continue;
    }

    if (section.includes("skill")) {
      const proposed = structuredSkills?.length
        ? structuredSkills
        : rewrite.proposed_skills?.length
          ? rewrite.proposed_skills
        : rewrite.after.split(/[·,\n]/).map((item) => item.trim()).filter(Boolean);
      if (proposed.length) {
        const current = resume.skills ?? [];
        const currentByName = new Map(current.map((item) => [textOf(item).toLowerCase(), item]));
        resume.skills = proposed.map((item) => currentByName.get(textOf(item).toLowerCase()) ?? item);
      }
      continue;
    }

    if (section.includes("experience")) {
      let experience = experiencesOf(resume);
      if (structuredOrder?.length) experience = reorderByIds(experience, structuredOrder);
      else if (rewrite.ordered_ids?.length) experience = reorderByIds(experience, rewrite.ordered_ids);
      const selectedExperienceIds = structuredSelection?.length ? structuredSelection : rewrite.selected_ids;
      if (selectedExperienceIds?.length) {
        const selected = new Set(selectedExperienceIds.map(idOf));
        experience = experience.filter((item) => !item.id || selected.has(idOf(item.id)));
      }
      experience = experience.map((item) => {
        const bullets = bulletsOf(item).map((bullet) => replaceTextRecord(bullet, rewrite));
        return "accomplishments" in item && item.accomplishments
          ? { ...item, accomplishments: bullets }
          : { ...item, bullets };
      });
      if (resume.experience) resume.experience = experience;
      else resume.experiences = experience;
      continue;
    }

    if (section.includes("project")) {
      let projects = resume.projects ?? [];
      if (structuredOrder?.length) projects = reorderByIds(projects, structuredOrder);
      else if (rewrite.ordered_ids?.length) projects = reorderByIds(projects, rewrite.ordered_ids);
      const selectedProjectIds = structuredSelection?.length ? structuredSelection : rewrite.selected_ids;
      if (selectedProjectIds?.length) {
        const selected = new Set(selectedProjectIds.map(idOf));
        projects = projects.filter((item) => !item.id || selected.has(idOf(item.id)));
      }
      resume.projects = projects.map((item) => ({
        ...item,
        bullets: bulletsOf(item).map((bullet) => replaceTextRecord(bullet, rewrite)),
      }));
      continue;
    }

    // A backend may use a more specific section label. A target or exact original
    // text still lets the client safely apply a validated bullet without guessing.
    const replaceExperience = experiencesOf(resume).map((item) => ({
      ...item,
      bullets: bulletsOf(item).map((bullet) => replaceTextRecord(bullet, rewrite)),
    }));
    if (resume.experience) resume.experience = replaceExperience;
    else resume.experiences = replaceExperience;
    resume.projects = (resume.projects ?? []).map((item) => ({
      ...item,
      bullets: bulletsOf(item).map((bullet) => replaceTextRecord(bullet, rewrite)),
    }));
  }

  return resume;
}

function resumeAsText(resume: ParsedResume) {
  if (resume.original_text) return resume.original_text;
  const contact = contactOf(resume);
  const lines = [
    String(contact.full_name ?? contact.name ?? ""),
    [contact.email, contact.phone, contact.location].filter(Boolean).join(" · "),
    summaryOf(resume),
  ];
  for (const experience of experiencesOf(resume)) {
    lines.push(
      [experience.company ?? experience.employer, experience.title ?? experience.role].filter(Boolean).join(" — "),
      ...bulletsOf(experience).map((bullet) => `• ${textOf(bullet)}`),
    );
  }
  for (const project of resume.projects ?? []) {
    lines.push(project.name ?? project.title ?? "", ...bulletsOf(project).map((bullet) => `• ${textOf(bullet)}`));
  }
  if (resume.skills?.length) lines.push(`Skills: ${skillNames(resume).join(", ")}`);
  return lines.filter(Boolean).join("\n");
}

function requirementCount(analysis: JobAnalysis | null, matches: RequirementMatch[]) {
  if (matches.length) return matches.length;
  if (!analysis) return 0;
  const groups = [
    analysis.requirements,
    analysis.required_skills,
    analysis.preferred_skills,
    analysis.responsibilities,
    analysis.education_requirements,
    analysis.experience_requirements,
    analysis.tools_and_technologies,
    analysis.soft_skills,
  ];
  return groups.reduce((count, group) => count + (group?.length ?? 0), 0);
}

function displayError(
  error: unknown,
  operation: "upload" | "processing" | "export" = "processing",
) {
  return userFacingError(error, operation);
}

function fileNameFor(candidate: string, title: string) {
  const safe = `${candidate}_${title || "Tailored_Resume"}`
    .replace(/[^\w\s-]/g, "")
    .trim()
    .replace(/\s+/g, "_");
  return `${safe || "Tailored_Resume"}.docx`;
}

function DownloadBlob({ blob, filename }: { blob: Blob; filename: string }) {
  const href = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = href;
  anchor.download = filename;
  anchor.click();
  window.setTimeout(() => URL.revokeObjectURL(href), 1000);
  return null;
}

interface ResumeHighlights {
  texts: Set<string>;
  sections: Set<string>;
  tone: "removed" | "added";
}

function PreviewCopy({
  value,
  section,
  highlights,
}: {
  value: string;
  section: string;
  highlights?: ResumeHighlights;
}) {
  const highlighted =
    highlights?.texts.has(normalizedText(value)) ||
    highlights?.sections.has(normalizedText(section));
  return highlighted && highlights ? (
    <mark className={`resume-highlight ${highlights.tone}`}>{value}</mark>
  ) : (
    <>{value}</>
  );
}

function ResumeContent({
  resume,
  highlights,
}: {
  resume: ParsedResume | null;
  highlights?: ResumeHighlights;
}) {
  if (!resume) return <p className="preview-empty">Upload and parse a résumé to see its structured preview.</p>;
  const contact = contactOf(resume);
  const contactLine = [contact.email, contact.phone, contact.location].filter(Boolean).join(" · ");
  return (
    <>
      <h2>{candidateName(resume).toUpperCase()}</h2>
      {contactLine && <p className="contact">{contactLine}</p>}
      {summaryOf(resume) && (
        <>
          <h3>PROFESSIONAL SUMMARY</h3>
          <p><PreviewCopy value={summaryOf(resume)} section="summary" highlights={highlights} /></p>
        </>
      )}
      {experiencesOf(resume).length > 0 && (
        <>
          <h3>EXPERIENCE</h3>
          {experiencesOf(resume).map((experience, index) => (
            <React.Fragment key={idOf(experience.id) || `${experience.company}-${index}`}>
              <b>
                <PreviewCopy
                  value={String(experience.company ?? experience.employer ?? "").toUpperCase()}
                  section="experience"
                  highlights={highlights}
                />
                <span>{experience.title ?? experience.role}</span>
              </b>
              {bulletsOf(experience).map((bullet, bulletIndex) => (
                <p key={idOf(typeof bullet === "string" ? "" : bullet.id) || bulletIndex}>
                  • <PreviewCopy value={textOf(bullet)} section="experience" highlights={highlights} />
                </p>
              ))}
            </React.Fragment>
          ))}
        </>
      )}
      {(resume.projects?.length ?? 0) > 0 && (
        <>
          <h3>PROJECTS</h3>
          {resume.projects?.map((project, index) => (
            <React.Fragment key={idOf(project.id) || `${project.name}-${index}`}>
              <b>
                <PreviewCopy
                  value={project.name ?? project.title ?? ""}
                  section="projects"
                  highlights={highlights}
                />
              </b>
              {project.description && (
                <p><PreviewCopy value={project.description} section="projects" highlights={highlights} /></p>
              )}
              {bulletsOf(project).map((bullet, bulletIndex) => (
                <p key={idOf(typeof bullet === "string" ? "" : bullet.id) || bulletIndex}>
                  • <PreviewCopy value={textOf(bullet)} section="projects" highlights={highlights} />
                </p>
              ))}
            </React.Fragment>
          ))}
        </>
      )}
      {skillNames(resume).length > 0 && (
        <>
          <h3>TECHNICAL SKILLS</h3>
          <p>
            <PreviewCopy
              value={skillNames(resume).join(" · ")}
              section="skills"
              highlights={highlights}
            />
          </p>
        </>
      )}
      {(resume.education?.length ?? 0) > 0 && (
        <>
          <h3>EDUCATION</h3>
          {resume.education?.map((education: ResumeEducation, index) => (
            <p key={idOf(education.id) || index}>
              <b>{education.institution ?? education.school}</b>
              {education.degree && ` · ${education.degree}`}
              {(education.field ?? (education as ResumeEducation & { field_of_study?: string }).field_of_study) && `, ${education.field ?? (education as ResumeEducation & { field_of_study?: string }).field_of_study}`}
            </p>
          ))}
        </>
      )}
    </>
  );
}

function ErrorBanner({ message, onClose }: { message: string; onClose: () => void }) {
  return (
    <div className="error-banner" role="alert">
      <CircleAlert size={17} />
      <span>{message}</span>
      <button onClick={onClose} aria-label="Dismiss error"><X size={15} /></button>
    </div>
  );
}

function RewriteCard({
  change,
  index,
  evidence,
  matches,
  jobAnalysis,
  onStatus,
}: {
  change: RewriteProposal;
  index: number;
  evidence: EvidenceRecord[];
  matches: RequirementMatch[];
  jobAnalysis: JobAnalysis | null;
  onStatus: (id: string, status: RewriteProposal["status"]) => void;
}) {
  const supportingEvidence = evidenceForRewrite(change, evidence);
  const requirementTraces = requirementTracesForRewrite(change, matches, jobAnalysis);
  return (
    <article className={`change-card ${change.status}`}>
      <div className="change-head">
        <span>{String(index + 1).padStart(2, "0")}</span>
        <div>
          <b>{formatSection(change.section)}</b>
          <small>{formatSection(change.change_type ?? change.operation ?? "Proposed rewrite")}</small>
        </div>
        <span className={`status ${change.status}`}>{change.status}</span>
      </div>

      <div className="rewrite-copy original">
        <small>ORIGINAL</small>
        <div><span>−</span><p>{change.before || "Not included in the master résumé."}</p></div>
      </div>
      <div className={`rewrite-copy proposed ${change.after.trim() ? "" : "removal"}`}>
        <small>PROPOSED</small>
        <div><span>{change.after.trim() ? "+" : "−"}</span><p>{proposedRewriteCopy(change.after)}</p></div>
      </div>

      <div className="rewrite-trace">
        <div className="trace-heading"><ShieldCheck size={15} /><b>SUPPORTED BY VERIFIED EVIDENCE</b></div>
        <div className="rewrite-evidence-list">
          {supportingEvidence.map((record) => (
            <div className="rewrite-evidence" key={record.id}>
              <span className="trace-dot" />
              <div>
                <b>{evidenceTitle(record)}</b>
                <p>{evidenceFact(record)}</p>
                {(record.skills?.length ?? 0) > 0 && (
                  <small>{record.skills?.map(textOf).filter(Boolean).join(" · ")}</small>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="requirement-link">
        <Target size={16} />
        <div>
          <b>MATCHED REQUIREMENT</b>
          {requirementTraces.length > 0 ? (
            requirementTraces.map((trace) => (
              <div className="requirement-quote" key={`${change.id}-${trace.id}`}>
                <blockquote>“{trace.quote}”</blockquote>
                <p>
                  {trace.matchLevel && <span className={`mini-match ${trace.matchLevel}`}>{trace.matchLevel}</span>}
                  {trace.explanation}
                </p>
              </div>
            ))
          ) : (
            <div className="requirement-quote unlinked">
              <blockquote>No requirement link was returned for this change.</blockquote>
              <p>{change.unmatched_reason ?? change.rationale ?? "The proposal remains evidence-validated, but its job-requirement link is unavailable."}</p>
            </div>
          )}
        </div>
      </div>

      <div className="card-actions">
        <button
          className={change.status === "rejected" ? "reject active" : "reject"}
          onClick={() => onStatus(change.id, "rejected")}
        >
          <X size={15} /> Reject
        </button>
        <button
          className={change.status === "approved" ? "approve active" : "approve"}
          onClick={() => onStatus(change.id, "approved")}
        >
          <Check size={15} /> Approve
        </button>
      </div>
    </article>
  );
}

interface OrderDelta {
  label: string;
  before: string;
  after: string;
  kind: "reordered" | "selection";
}

function sameSequence(left: string[], right: string[]) {
  return left.length === right.length && left.every((value, index) => value === right[index]);
}

function sameMembers(left: string[], right: string[]) {
  return (
    left.length === right.length &&
    [...left].sort((a, b) => a.localeCompare(b)).every((value, index) => value === [...right].sort((a, b) => a.localeCompare(b))[index])
  );
}

function comparisonOrderDeltas(master: ParsedResume, tailored: ParsedResume, changes: RewriteProposal[]) {
  const deltas: OrderDelta[] = [];
  const add = (label: string, before: string[], after: string[]) => {
    if (sameSequence(before, after)) return;
    deltas.push({
      label,
      before: before.join(" → ") || "None",
      after: after.join(" → ") || "None",
      kind: sameMembers(before, after) ? "reordered" : "selection",
    });
  };

  add("Sections", (master.section_order ?? []).map(textOf), (tailored.section_order ?? []).map(textOf));
  add(
    "Projects",
    (master.projects ?? []).map((project) => project.name ?? project.title ?? idOf(project.id)),
    (tailored.projects ?? []).map((project) => project.name ?? project.title ?? idOf(project.id)),
  );
  add(
    "Experience",
    experiencesOf(master).map((item) =>
      [item.company ?? item.employer, item.title ?? item.role].filter(Boolean).join(" · "),
    ),
    experiencesOf(tailored).map((item) =>
      [item.company ?? item.employer, item.title ?? item.role].filter(Boolean).join(" · "),
    ),
  );
  add("Skills", skillNames(master), skillNames(tailored));

  for (const change of changes.filter((item) =>
    /order|select/i.test(item.change_type ?? item.operation ?? ""),
  )) {
    const label = formatSection(change.section);
    if (
      change.before !== change.after &&
      !deltas.some((delta) => normalizedText(delta.label) === normalizedText(label))
    ) {
      deltas.push({
        label,
        before: change.before || "None",
        after: proposedRewriteCopy(change.after),
        kind: /select/i.test(change.change_type ?? change.operation ?? "") ? "selection" : "reordered",
      });
    }
  }
  return deltas;
}

function VersionComparison({
  master,
  tailored,
  approvedChanges,
  evidence,
  matches,
  jobAnalysis,
}: {
  master: ParsedResume;
  tailored: ParsedResume;
  approvedChanges: RewriteProposal[];
  evidence: EvidenceRecord[];
  matches: RequirementMatch[];
  jobAnalysis: JobAnalysis | null;
}) {
  const wordingChanges = approvedChanges.filter(
    (change) =>
      change.before !== change.after &&
      !/order|select/i.test(change.change_type ?? change.operation ?? ""),
  );
  const addedWording = Array.from(
    new Set(wordingChanges.flatMap((change) => diffFragments(change.before, change.after, "added"))),
  );
  const removedWording = Array.from(
    new Set(wordingChanges.flatMap((change) => diffFragments(change.before, change.after, "removed"))),
  );
  const ordering = comparisonOrderDeltas(master, tailored, approvedChanges);
  const evidenceUsed = evidenceForRewrite(
    {
      id: "comparison-evidence",
      section: "Comparison",
      before: "",
      after: "",
      evidence_ids: Array.from(new Set(approvedChanges.flatMap((change) => change.evidence_ids))),
      status: "approved",
    },
    evidence,
  );
  const uncovered = matches.filter((match) => match.match_level === "missing");
  const changedSections = new Set(
    approvedChanges
      .filter((change) => /order|select/i.test(change.change_type ?? change.operation ?? ""))
      .map((change) => normalizedText(change.section)),
  );
  const masterHighlights: ResumeHighlights = {
    texts: new Set(wordingChanges.map((change) => normalizedText(change.before)).filter(Boolean)),
    sections: changedSections,
    tone: "removed",
  };
  const tailoredHighlights: ResumeHighlights = {
    texts: new Set(wordingChanges.map((change) => normalizedText(change.after)).filter(Boolean)),
    sections: changedSections,
    tone: "added",
  };

  return (
    <section className="version-comparison panel">
      <div className="comparison-head">
        <div>
          <small>APPROVED-CHANGE COMPARISON</small>
          <h2>Master résumé vs. tailored résumé</h2>
          <p>Only approved changes appear on the tailored side. Highlighted text and sections changed.</p>
        </div>
        <span>{approvedChanges.length} approved</span>
      </div>

      <div className="comparison-documents">
        <section>
          <div className="document-label"><b>Master résumé</b><span>Verified source</span></div>
          <div className="paper comparison-paper master-paper">
            <ResumeContent resume={master} highlights={masterHighlights} />
          </div>
        </section>
        <section>
          <div className="document-label"><b>Tailored résumé</b><span>Approved changes only</span></div>
          <div className="paper comparison-paper tailored-paper">
            <ResumeContent resume={tailored} highlights={tailoredHighlights} />
          </div>
        </section>
      </div>

      <div className="comparison-summary">
        <section>
          <h3><span className="summary-symbol added">+</span> Added wording</h3>
          {addedWording.length > 0 ? (
            <ul>{addedWording.map((value) => <li key={value}>{value}</li>)}</ul>
          ) : (
            <p>No approved wording has been added.</p>
          )}
        </section>
        <section>
          <h3><span className="summary-symbol removed">−</span> Removed wording</h3>
          {removedWording.length > 0 ? (
            <ul>{removedWording.map((value) => <li key={value}>{value}</li>)}</ul>
          ) : (
            <p>No approved wording has been removed.</p>
          )}
        </section>
        <section>
          <h3><ArrowRight size={14} /> Reordered sections and content</h3>
          {ordering.length > 0 ? (
            <div className="order-deltas">
              {ordering.map((delta) => (
                <div key={`${delta.label}-${delta.after}`}>
                  <b>{delta.label} {delta.kind === "reordered" ? "reordered" : "selection changed"}</b>
                  <p><span>Master</span>{delta.before}</p>
                  <p><span>Tailored</span>{delta.after}</p>
                </div>
              ))}
            </div>
          ) : (
            <p>No approved section, project, experience, or skill reordering.</p>
          )}
        </section>
        <section>
          <h3><ShieldCheck size={14} /> Evidence used</h3>
          {evidenceUsed.length > 0 ? (
            <ul className="comparison-evidence">
              {evidenceUsed.map((record) => (
                <li key={record.id}><b>{evidenceTitle(record)}</b><span>{evidenceFact(record)}</span></li>
              ))}
            </ul>
          ) : (
            <p>No evidence is used until a change is approved.</p>
          )}
        </section>
        <section className="uncovered-summary">
          <h3><CircleAlert size={14} /> Requirements still uncovered</h3>
          {uncovered.length > 0 ? (
            <ul>
              {uncovered.map((match) => (
                <li key={match.id}>
                  <b>“{requirementQuote(match, jobAnalysis)}”</b>
                  <span>{match.explanation ?? "No verified résumé evidence supports this requirement."}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p>Every extracted requirement has at least partial evidence coverage.</p>
          )}
        </section>
      </div>

      <div className="wording-comparison">
        <div className="wording-head">
          <b>Highlighted wording diff</b>
          <span><del>Removed</del><ins>Added</ins></span>
        </div>
        {wordingChanges.length > 0 ? (
          wordingChanges.map((change) => (
            <article key={`comparison-${change.id}`}>
              <small>{formatSection(change.section)}</small>
              <div><b>Master</b><p><DiffSentence before={change.before} after={change.after} side="master" /></p></div>
              <div><b>Tailored</b><p><DiffSentence before={change.before} after={change.after} side="tailored" /></p></div>
            </article>
          ))
        ) : (
          <p className="comparison-empty">Approve a wording change to see its exact additions and removals.</p>
        )}
      </div>
    </section>
  );
}

function App() {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [step, setStep] = useState(1);
  const [busy, setBusy] = useState<BusyState>(null);
  const [error, setError] = useState("");
  const [resumeFile, setResumeFile] = useState<File | null>(null);
  const [resume, setResume] = useState<ParsedResume | null>(null);
  const [resumeId, setResumeId] = useState<string | number>();
  const [experienceBankId, setExperienceBankId] = useState<string | number>();
  const [evidence, setEvidence] = useState<EvidenceRecord[]>([]);
  const [job, setJob] = useState("");
  const [company, setCompany] = useState("");
  const [title, setTitle] = useState("");
  const [jobAnalysis, setJobAnalysis] = useState<JobAnalysis | null>(null);
  const [matches, setMatches] = useState<RequirementMatch[]>([]);
  const [coverageScore, setCoverageScore] = useState<number | null>(null);
  const [selectedMatchId, setSelectedMatchId] = useState("");
  const [changes, setChanges] = useState<RewriteProposal[]>([]);
  const [validationIssues, setValidationIssues] = useState<ValidationIssue[]>([]);

  const approvedChanges = changes.filter((change) => change.status === "approved");
  const approvedResume = useMemo(() => applyApprovedRewrites(resume, changes), [resume, changes]);
  const selected = matches.find((match) => match.id === selectedMatchId) ?? matches[0] ?? null;
  const selectedEvidence = selected
    ? [
        ...(selected.supporting_evidence ?? []),
        ...selected.supporting_evidence_ids
          .map((id) => evidence.find((record) => record.id === id || record.evidence_id === id))
          .filter((record): record is EvidenceRecord => Boolean(record)),
      ].filter((record, index, records) => records.findIndex((candidate) => candidate.id === record.id) === index)
    : [];
  const counts = {
    strong: matches.filter((match) => match.match_level === "strong").length,
    partial: matches.filter((match) => match.match_level === "partial").length,
    missing: matches.filter((match) => match.match_level === "missing").length,
  };
  const score =
    coverageScore == null
      ? Math.round(((counts.strong + counts.partial * 0.5) / Math.max(matches.length, 1)) * 100)
      : Math.round(coverageScore <= 1 ? coverageScore * 100 : coverageScore);
  const totalRequirements = requirementCount(jobAnalysis, matches);

  function resetAfterResume() {
    setJobAnalysis(null);
    setMatches([]);
    setCoverageScore(null);
    setSelectedMatchId("");
    setChanges([]);
    setValidationIssues([]);
  }

  async function handleFile(file: File | undefined) {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".docx")) {
      setError("Please upload an editable .docx résumé.");
      return;
    }
    setBusy("parsing");
    setError("");
    try {
      const parsed = await parseResume(file);
      setResumeFile(file);
      setResume(parsed.resume);
      setResumeId(parsed.resume_id);
      setExperienceBankId(parsed.experience_bank_id);
      setEvidence(parsed.evidence_records);
      resetAfterResume();
      setStep(1);
    } catch (uploadError) {
      setError(displayError(uploadError, "upload"));
    } finally {
      setBusy(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function analyze() {
    if (!resume) {
      setError("Upload and parse a DOCX résumé before analyzing a role.");
      return;
    }
    if (!job.trim()) {
      setError("Paste the complete job description before analyzing the match.");
      return;
    }
    setBusy("analyzing");
    setError("");
    setChanges([]);
    setValidationIssues([]);
    try {
      const analyzed = await analyzeJob({
        job_description: job,
        job_title: title.trim() || undefined,
        company: company.trim() || undefined,
      });
      const analysis = analyzed.analysis;
      const matched = await generateMatches({
        resume_id: resumeId,
        experience_bank_id: experienceBankId,
        resume,
        evidence_records: evidence,
        job_analysis: analysis,
      });
      setJobAnalysis(analysis);
      setTitle(analysis.job_title ?? analysis.title ?? title);
      setCompany(analysis.company ?? company);
      setMatches(matched.matches);
      setCoverageScore(matched.coverage_score ?? null);
      setSelectedMatchId(matched.matches[0]?.id ?? "");
      setStep(2);
    } catch (analysisError) {
      setError(displayError(analysisError));
    } finally {
      setBusy(null);
    }
  }

  async function createValidatedRewrites() {
    if (!resume || !jobAnalysis || matches.length === 0) {
      setError("Complete evidence matching before generating rewrites.");
      return;
    }
    setBusy("rewriting");
    setError("");
    try {
      const generated = await generateRewrites({
        resume_id: resumeId,
        experience_bank_id: experienceBankId,
        resume,
        evidence_records: evidence,
        job_analysis: jobAnalysis,
        matches,
      });
      const validation = await validateRewrites({
        resume_id: resumeId,
        experience_bank_id: experienceBankId,
        rewrites: generated.rewrites,
        evidence_records: evidence,
      });
      const invalid = validation.rewrites.filter((rewrite) => rewrite.valid === false);
      const valid = validation.rewrites.filter((rewrite) => rewrite.valid !== false);
      const issues = [
        ...generated.issues,
        ...validation.issues,
        ...invalid.map((rewrite) => ({
          rewrite_id: rewrite.id,
          message: rewrite.validation_error ?? "This proposed change contained an unsupported claim.",
        })),
      ];
      setChanges(valid.map((rewrite) => ({ ...rewrite, status: "pending" })));
      setValidationIssues(issues);
      if (valid.length === 0) {
        setError(
          issues[0]?.message ??
            "The validation layer rejected every proposed change because it could not verify the claims.",
        );
        return;
      }
      setStep(3);
    } catch (rewriteError) {
      setError(displayError(rewriteError));
    } finally {
      setBusy(null);
    }
  }

  function setStatus(id: string, status: RewriteProposal["status"]) {
    setChanges((current) => current.map((change) => (change.id === id ? { ...change, status } : change)));
  }

  async function downloadResume() {
    if (!resume || !approvedResume) return;
    setBusy("exporting");
    setError("");
    try {
      const exported = await requestResumeExport({
        resume_id: resumeId,
        resume,
        approved_rewrite_ids: approvedChanges.map((change) => change.id),
        rewrites: approvedChanges,
        job_analysis: jobAnalysis ?? undefined,
      });
      DownloadBlob({
        blob: exported.blob,
        filename: exported.filename ?? fileNameFor(candidateName(resume), title),
      });
    } catch (exportError) {
      setError(displayError(exportError, "export"));
    } finally {
      setBusy(null);
    }
  }

  function navigate(nextStep: number) {
    if (nextStep === 1) setStep(1);
    else if (nextStep === 2 && matches.length) setStep(2);
    else if (nextStep === 3 && changes.length) setStep(3);
    else if (nextStep === 4 && resume && changes.length) setStep(4);
  }

  return (
    <div className="app">
      <header>
        <button className="brand" onClick={() => setStep(1)}>
          <span className="mark"><FileCheck2 size={19} /></span>
          <span>Resume<span>Forge</span></span>
        </button>
        <nav>
          <button className="nav-active" onClick={() => setStep(1)}>Tailor résumé</button>
          <button onClick={() => navigate(2)}>Experience bank</button>
        </nav>
        <div className="header-right">
          <span className="saved"><Check size={14} /> {resume ? `${evidence.length} verified evidence records` : "No résumé loaded"}</span>
          <button className="avatar">{candidateName(resume).split(/\s+/).map((part) => part[0]).join("").slice(0, 2).toUpperCase()}</button>
        </div>
      </header>

      <main>
        <div className="steps">
          {["Source", "Match", "Review", "Export"].map((label, index) => (
            <React.Fragment key={label}>
              <button
                className={`step ${step === index + 1 ? "current" : ""} ${step > index + 1 ? "done" : ""}`}
                onClick={() => navigate(index + 1)}
                disabled={(index === 1 && !matches.length) || (index === 2 && !changes.length) || (index === 3 && !changes.length)}
              >
                <span>{step > index + 1 ? <Check size={14} /> : index + 1}</span>{label}
              </button>
              {index < 3 && <i />}
            </React.Fragment>
          ))}
        </div>

        {step === 1 && (
          <section className="page source-page">
            <div className="eyebrow"><Sparkles size={15} /> NEW TAILOR</div>
            <h1>Start with the facts.</h1>
            <p className="lede">Add your source résumé and the role you’re targeting. ResumeForge only uses experience you can prove.</p>
            {error && <ErrorBanner message={error} onClose={() => setError("")} />}
            <div className="source-grid">
              <div className="panel">
                <div className="panel-head">
                  <div><span className="number">01</span><b>Master résumé</b><small>Your verified source of truth</small></div>
                  <button className="text-button" onClick={() => fileInputRef.current?.click()} disabled={busy === "parsing"}>
                    {resumeFile ? "Replace file" : "Choose file"}
                  </button>
                </div>
                <input
                  ref={fileInputRef}
                  className="file-input"
                  type="file"
                  accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                  onChange={(event) => handleFile(event.target.files?.[0])}
                />
                <button className={`file-pill file-picker ${resume ? "" : "empty"}`} onClick={() => fileInputRef.current?.click()} disabled={busy === "parsing"}>
                  {busy === "parsing" ? <span className="spinner dark" /> : resume ? <FileText size={22} /> : <Upload size={22} />}
                  <div>
                    <b>{busy === "parsing" ? "Parsing résumé…" : resumeFile?.name ?? "Upload a DOCX résumé"}</b>
                    <small>{resume ? `${resume.section_order?.length ?? 0} sections · Parsed successfully` : "Editable Word documents only"}</small>
                  </div>
                  {resume && <CheckCircle2 size={18} />}
                </button>
                <div className="privacy-notice">
                  <Info size={15} />
                  <p>
                    <b>Privacy & review</b>
                    Your résumé is processed for tailoring and is not intended
                    for permanent storage. Review every change before export.
                    ResumeForge does not guarantee employer decisions or ATS
                    outcomes.
                  </p>
                </div>
                <textarea
                  value={resume ? resumeAsText(resume) : ""}
                  readOnly
                  placeholder="Parsed résumé text will appear here."
                  aria-label="Parsed master resume"
                />
              </div>
              <div className="panel">
                <div className="panel-head">
                  <div><span className="number">02</span><b>Target role</b><small>Paste the complete job description</small></div>
                </div>
                <div className="field-row">
                  <label>COMPANY<input value={company} onChange={(event) => setCompany(event.target.value)} placeholder="Optional" /></label>
                  <label>JOB TITLE<input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Optional" /></label>
                </div>
                <label className="full-label">
                  JOB DESCRIPTION
                  <textarea value={job} onChange={(event) => setJob(event.target.value)} placeholder="Paste the complete job description…" />
                </label>
              </div>
            </div>
            <div className="trust"><ShieldCheck size={18} /><div><b>Built on verified evidence</b><span>Every generated claim must trace back to your résumé or experience bank.</span></div></div>
            <button className="primary big" onClick={analyze} disabled={busy !== null}>
              {busy === "analyzing" ? <><span className="spinner" /> Analyzing evidence…</> : <>Analyze match <ArrowRight size={18} /></>}
            </button>
          </section>
        )}

        {step === 2 && (
          <section className="page match-page">
            <div className="page-title-row">
              <div>
                <div className="eyebrow"><Target size={15} /> EVIDENCE COVERAGE</div>
                <h1>Your fit, without the fiction.</h1>
                <p>We found {totalRequirements} key requirements in the {title || "target"} role.</p>
              </div>
              <button className="secondary" onClick={() => setStep(1)}><ArrowLeft size={16} /> Edit sources</button>
            </div>
            {error && <ErrorBanner message={error} onClose={() => setError("")} />}
            <div className="score-grid">
              <div className="score-card">
                <div className="ring" style={{ "--score": `${score * 3.6}deg` } as React.CSSProperties}><div><strong>{score}</strong><span>%</span></div></div>
                <div>
                  <small>EVIDENCE COVERAGE SCORE</small>
                  <h2>{counts.strong > matches.length / 2 ? "Strong alignment" : "Evidence gaps remain"}</h2>
                  <p>{counts.strong + counts.partial} of {matches.length} requirements have supporting evidence. This is ResumeForge’s coverage score—not an employer ATS score.</p>
                </div>
              </div>
              <div className="stat strong"><CheckCircle2 /><strong>{counts.strong}</strong><span>Strong matches</span></div>
              <div className="stat partial"><CircleAlert /><strong>{counts.partial}</strong><span>Partial matches</span></div>
              <div className="stat missing"><XCircle /><strong>{counts.missing}</strong><span>Missing</span></div>
            </div>
            <div className="match-layout">
              <div className="requirements panel">
                <div className="list-head"><b>Requirements</b><span>Sorted by priority</span></div>
                {matches.map((match, index) => (
                  <button key={match.id} onClick={() => setSelectedMatchId(match.id)} className={selected?.id === match.id ? "selected" : ""}>
                    <span className={`dot ${match.match_level}`} />
                    <span>
                      <b>{requirementName(match)}</b>
                      <small>Priority {requirementPriority(match, index)} · {match.match_level} match</small>
                    </span>
                    <ArrowRight size={15} />
                  </button>
                ))}
              </div>
              <div className="evidence-detail panel">
                {selected && (
                  <>
                    <div className="detail-top">
                      <div><small>REQUIREMENT</small><h2>{requirementName(selected)}</h2></div>
                      <span className={`badge ${selected.match_level}`}>{selected.match_level}</span>
                    </div>
                    {selected.match_level !== "missing" && selectedEvidence.length > 0 ? (
                      <>
                        <p className="muted">Verified evidence found in your experience bank:</p>
                        <div className="evidence-stack">
                          {selectedEvidence.map((record) => (
                            <div className="evidence-card" key={record.id}>
                              <ShieldCheck size={18} />
                              <div>
                                <b>{evidenceTitle(record)}</b>
                                <p>{evidenceFact(record)}</p>
                                <span>{record.id} · {record.verified === false ? "Unverified" : "Verified"}</span>
                              </div>
                            </div>
                          ))}
                        </div>
                        <div className="why"><Info size={17} /><p><b>Why this matches</b><br />{selected.explanation ?? "The cited résumé evidence supports this requirement."}{confidencePercent(selected) != null && ` Confidence: ${confidencePercent(selected)}%.`}</p></div>
                      </>
                    ) : (
                      <div className="missing-box">
                        <XCircle />
                        <h3>No direct evidence found</h3>
                        <p>ResumeForge will not add {requirementName(selected)} to your tailored résumé. Add verified experience before making this claim.</p>
                      </div>
                    )}
                  </>
                )}
              </div>
            </div>
            <div className="bottom-actions">
              <span><ShieldCheck size={15} /> No unsupported claims will be generated</span>
              <button className="primary" onClick={createValidatedRewrites} disabled={busy !== null}>
                {busy === "rewriting" ? <><span className="spinner" /> Validating rewrites…</> : <>Generate tailored résumé <ArrowRight size={17} /></>}
              </button>
            </div>
          </section>
        )}

        {step === 3 && (
          <section className="page review-page">
            <div className="page-title-row">
              <div>
                <div className="eyebrow"><Sparkles size={15} /> VALIDATED CHANGES</div>
                <h1>You stay in control.</h1>
                <p>Review every rewrite. Each claim links to verified evidence.</p>
              </div>
              <div className="progress-copy">
                <b>{approvedChanges.length} of {changes.length} approved</b>
                <span><i style={{ width: `${changes.length ? (approvedChanges.length / changes.length) * 100 : 0}%` }} /></span>
              </div>
            </div>
            {error && <ErrorBanner message={error} onClose={() => setError("")} />}
            {validationIssues.length > 0 && (
              <div className="validation-warning" role="status">
                <ShieldCheck size={17} />
                <p><b>{validationIssues.length} unsupported {validationIssues.length === 1 ? "proposal was" : "proposals were"} blocked.</b><br />{validationIssues.map((issue) => issue.unsupported_portion ? `${issue.message} (${issue.unsupported_portion})` : issue.message).join(" ")}</p>
              </div>
            )}
            <div className="review-layout">
              <div className="change-list">
                {changes.map((change, index) => (
                  <RewriteCard
                    key={change.id}
                    change={change}
                    index={index}
                    evidence={evidence}
                    matches={matches}
                    jobAnalysis={jobAnalysis}
                    onStatus={setStatus}
                  />
                ))}
              </div>
              <aside className="preview panel">
                <div className="preview-head"><b>Live preview</b><span>Approved changes only</span></div>
                <div className="paper"><ResumeContent resume={approvedResume} /></div>
              </aside>
            </div>
            {resume && approvedResume && (
              <VersionComparison
                master={resume}
                tailored={approvedResume}
                approvedChanges={approvedChanges}
                evidence={evidence}
                matches={matches}
                jobAnalysis={jobAnalysis}
              />
            )}
            <div className="bottom-actions">
              <span>{changes.filter((change) => change.status === "pending").length} changes still need your review</span>
              <button className="primary" onClick={() => setStep(4)}>Continue to export <ArrowRight size={17} /></button>
            </div>
          </section>
        )}

        {step === 4 && (
          <section className="page export-page">
            <div className="export-hero">
              <div className="success-icon"><Check size={30} /></div>
              <div className="eyebrow">READY TO SEND</div>
              <h1>Your résumé is forged.</h1>
              <p>Tailored for <b>{title || "your target role"}</b>{company && <> at <b>{company}</b></>}, with every approved claim backed by verified evidence.</p>
            </div>
            {error && <ErrorBanner message={error} onClose={() => setError("")} />}
            <div className="export-grid">
              <div className="final-preview panel"><div className="mini-paper"><ResumeContent resume={approvedResume} /></div></div>
              <div className="export-options">
                <div className="score-summary">
                  <div><Target /><span><b>{score}%</b> evidence coverage</span></div>
                  <div><ShieldCheck /><span><b>0</b> unsupported claims</span></div>
                  <div><FileText /><span><b>{approvedChanges.length}</b> approved changes</span></div>
                </div>
                <h2>Download your résumé</h2>
                <p>Word format stays editable and ATS-friendly.</p>
                <button className="download" onClick={downloadResume} disabled={busy !== null}>
                  <span>
                    {busy === "exporting" ? <span className="spinner" /> : <FileText />}
                    <span><b>{busy === "exporting" ? "Generating document…" : "Microsoft Word"}</b><small>.DOCX · Editable</small></span>
                  </span>
                  <Download />
                </button>
                <button className="secondary full" onClick={() => window.print()}><Download size={17} /> Save as PDF</button>
                <div className="export-note"><ShieldCheck /><p><b>Truth validation passed</b><br />Only changes you approved are included. Every tailored statement is connected to verified evidence.</p></div>
              </div>
            </div>
            <button className="text-button restart" onClick={() => setStep(1)}><Plus size={15} /> Tailor for another role</button>
          </section>
        )}
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
