export type MatchLevel = "strong" | "partial" | "missing";
export type ReviewStatus = "pending" | "approved" | "rejected";

export interface ContactInformation {
  name?: string;
  full_name?: string;
  email?: string;
  phone?: string;
  location?: string;
  linkedin?: string;
  website?: string;
  [key: string]: unknown;
}

export interface ResumeTextRecord {
  id?: string | number;
  text?: string;
  name?: string;
  title?: string;
  evidence_ids?: string[];
  [key: string]: unknown;
}

export interface ResumeExperience {
  id?: string | number;
  company?: string;
  employer?: string;
  title?: string;
  role?: string;
  location?: string;
  start_date?: string;
  end_date?: string;
  dates?: string;
  bullets?: Array<string | ResumeTextRecord>;
  accomplishments?: Array<string | ResumeTextRecord>;
  [key: string]: unknown;
}

export interface ResumeProject {
  id?: string | number;
  name?: string;
  title?: string;
  description?: string;
  bullets?: Array<string | ResumeTextRecord>;
  technologies?: Array<string | ResumeTextRecord>;
  [key: string]: unknown;
}

export interface ResumeEducation {
  id?: string | number;
  institution?: string;
  school?: string;
  degree?: string;
  field?: string;
  graduation_date?: string;
  dates?: string;
  details?: Array<string | ResumeTextRecord>;
  [key: string]: unknown;
}

export interface ParsedResume {
  id?: string | number;
  resume_id?: string | number;
  contact_information?: ContactInformation;
  contact?: ContactInformation;
  contact_info?: ContactInformation;
  summary?: string | ResumeTextRecord;
  professional_summary?: string;
  skills?: Array<string | ResumeTextRecord>;
  experience?: ResumeExperience[];
  experiences?: ResumeExperience[];
  education?: ResumeEducation[];
  projects?: ResumeProject[];
  original_text?: string;
  section_order?: Array<string | ResumeTextRecord>;
  [key: string]: unknown;
}

export interface EvidenceRecord {
  id: string;
  evidence_id?: string;
  source?: string;
  source_type?: string;
  record_type?: string;
  source_id?: string | number;
  fact?: string;
  text?: string;
  content?: string;
  source_section?: string;
  skills?: Array<string | ResumeTextRecord>;
  metadata?: Record<string, unknown>;
  directness?: "contextual" | "declared" | string;
  order?: number;
  verified?: boolean;
  [key: string]: unknown;
}

export interface JobRequirement {
  id?: string | number;
  name?: string;
  text?: string;
  canonical_name?: string;
  category?: string;
  priority?: string;
  required?: boolean;
  emphasis_count?: number;
  occurrences?: number;
  contexts?: string[];
  [key: string]: unknown;
}

export interface JobAnalysis {
  id?: string | number;
  job_analysis_id?: string | number;
  job_title?: string;
  title?: string;
  company?: string;
  required_skills?: Array<string | JobRequirement>;
  preferred_skills?: Array<string | JobRequirement>;
  responsibilities?: Array<string | JobRequirement>;
  education_requirements?: Array<string | JobRequirement>;
  experience_requirements?: Array<string | JobRequirement>;
  tools_and_technologies?: Array<string | JobRequirement>;
  soft_skills?: Array<string | JobRequirement>;
  emphasized_requirements?: Array<string | JobRequirement>;
  repeated_requirements?: Array<string | JobRequirement>;
  requirements?: Array<string | JobRequirement>;
  original_text?: string;
  [key: string]: unknown;
}

export interface RequirementMatch {
  id: string;
  requirement_id?: string | number;
  requirement: string | JobRequirement;
  name?: string;
  match_level: MatchLevel;
  level?: MatchLevel;
  status?: MatchLevel;
  supporting_evidence_ids: string[];
  evidence_ids?: string[];
  supporting_evidence?: EvidenceRecord[];
  explanation?: string;
  confidence_score?: number;
  confidence?: number;
  priority?: string;
  [key: string]: unknown;
}

export interface RewriteProposal {
  id: string;
  rewrite_id?: string;
  section: string;
  target_id?: string | number;
  change_type?: string;
  operation?: string;
  before: string;
  after: string;
  original_text?: string;
  proposed_text?: string;
  evidence_ids: string[];
  evidence_record_ids?: string[];
  supporting_evidence_ids?: string[];
  ordered_ids?: Array<string | number>;
  selected_ids?: Array<string | number>;
  proposed_skills?: Array<string | ResumeTextRecord>;
  structured_value?: Record<string, unknown>;
  rationale?: string;
  requirement_id?: string | number;
  requirement_ids?: Array<string | number>;
  matched_requirement_id?: string | number;
  matched_requirement_ids?: Array<string | number>;
  matched_requirement?: string | JobRequirement;
  matched_requirements?: Array<string | JobRequirement>;
  matched_requirement_text?: string;
  match_explanation?: string;
  unmatched_reason?: string | null;
  supporting_evidence?: EvidenceRecord[];
  validation?: {
    rewrite_id?: string;
    valid: boolean;
    unsupported_fragments?: string[];
    errors?: string[];
  } | null;
  valid?: boolean;
  is_valid?: boolean;
  validation_error?: string;
  validation_errors?: string[];
  status: ReviewStatus;
  [key: string]: unknown;
}

export interface ValidationIssue {
  rewrite_id?: string;
  message: string;
  unsupported_portion?: string;
}

export interface ParseResumeResult {
  resume: ParsedResume;
  evidence_records: EvidenceRecord[];
  resume_id?: string | number;
  experience_bank_id?: string | number;
}

export interface JobAnalysisResult {
  analysis: JobAnalysis;
  job_analysis_id?: string | number;
}

export interface MatchResult {
  matches: RequirementMatch[];
  coverage_score?: number;
}

export interface RewriteResult {
  rewrites: RewriteProposal[];
  issues: ValidationIssue[];
}

export interface ValidationResult {
  rewrites: RewriteProposal[];
  issues: ValidationIssue[];
}
