import type { Scorecard } from './scoring/score'
export type { Scorecard }

export type Category =
  | 'spelling'
  | 'grammar'
  | 'style'
  | 'clarity'
  | 'vividness'
  | 'correctness'
  | 'terminology'

export type Severity = 'error' | 'warning' | 'suggestion'
export type Source = 'llm' | 'rule' | 'terminology'
export type Language = 'en' | 'de' | 'fr' | 'es' | 'it' | 'ja' | 'zh'

export interface LanguageInfo {
  code: Language
  name: string
  nlp_available: boolean
  model: string | null
}

export interface Span {
  start: number
  end: number
  text: string
}

/** The term a terminology finding is about, as it was at the check. */
export interface MatchedTerm {
  uid: string
  text: string
  usage_status: UsageStatus
  domain_id: number
}

export interface Finding {
  id: string
  category: Category
  severity: Severity
  source: Source
  rule_id: string | null
  message: string
  span: Span
  suggestions: string[]
  suggestions_base_form?: boolean
  advice: string[]
  /** Missing in findings saved before the field existed. */
  term?: MatchedTerm | null
}

/** A term to open in the terminology view; the names are for the case that it is gone. */
export interface TermTarget {
  uid: string
  text: string
  domainId: number
  domainName: string
}

export const CATEGORIES: Category[] = [
  'spelling',
  'grammar',
  'style',
  'clarity',
  'vividness',
  'correctness',
  'terminology',
]

export interface Domain {
  id: number
  name: string
  description: string
  is_global: boolean
}

export type UsageStatus = 'preferred' | 'admitted' | 'deprecated' | 'forbidden'
export type ProcessStatus = 'candidate' | 'active'
export type PartOfSpeech = 'noun' | 'verb' | 'adjective' | 'adverb' | 'proper_noun' | 'other'

export interface ConceptTerm {
  id: number
  uid: string
  text: string
  usage_status: UsageStatus
  process_status: ProcessStatus
  status_reason: string
  context: string
  source: string
  part_of_speech: PartOfSpeech | null
  case_sensitive: boolean
  match_inflections: boolean
  match_compounds: boolean
  match_spellings: boolean
  revision: number
  created_at: string | null
  created_by: number | null
  modified_at: string | null
  modified_by: number | null
}

export interface LanguageSection {
  id: number
  language: Language
  definition: string
  revision: number
  created_at: string | null
  created_by: number | null
  modified_at: string | null
  modified_by: number | null
  terms: ConceptTerm[]
}

export interface Concept {
  id: number
  uid: string
  domain_ids: number[]
  is_global: boolean
  sections: LanguageSection[]
  revision: number
  created_at: string | null
  created_by: number | null
  modified_at: string | null
  modified_by: number | null
}

export interface SectionBasis {
  id: number
  revision: number
}

export interface ConceptBasis {
  concept_id: number
  revision: number
  sections: SectionBasis[]
}

export interface TransferBasis {
  source: ConceptBasis
  target: ConceptBasis | null
}

export interface MovedTerm {
  id: number
  text: string
  language: Language
  usage_before: UsageStatus
  usage_after: UsageStatus
}

export interface DroppedTerm {
  text: string
  language: Language
  usage_status: UsageStatus
}

export interface DroppedDefinition {
  language: Language
  definition: string
}

export interface DomainRef {
  id: number
  name: string
}

export interface TransferOutcome {
  target: Concept
  source: Concept | null
  moved: MovedTerm[]
  dropped_terms: DroppedTerm[]
  dropped_definitions: DroppedDefinition[]
  removed_languages: Language[]
  dropped_domains: DomainRef[]
  added_domains: DomainRef[]
  basis: TransferBasis
}

export interface TermInput {
  id?: number | null
  text: string
  usage_status: UsageStatus
  process_status?: ProcessStatus
  status_reason?: string
  context?: string
  source?: string
  part_of_speech?: PartOfSpeech | null
  case_sensitive?: boolean
  match_inflections?: boolean
  match_compounds?: boolean
  match_spellings?: boolean
}

export interface TermCheckRequest {
  language: Language
  text: string
  part_of_speech?: PartOfSpeech | null
  context?: string
  usage_status: UsageStatus
  match_inflections: boolean
  match_compounds: boolean
  match_spellings: boolean
}

export interface TermCheckResult {
  recognised: { part_of_speech: PartOfSpeech; source: 'dictionary' | 'example' | 'phrase' }[]
  known: boolean | null
  base_form: string | null
  example: {
    found: boolean
    matched: string
    part_of_speech: PartOfSpeech | null
    base_form: string
    spelling: string
  } | null
  needs_example: boolean
  inflections: 'supported' | 'no_model' | 'unsupported'
  compounds: 'supported' | 'no_dictionary' | 'unsupported'
  spellings: 'supported' | 'no_model' | 'unsupported'
  replacement?: 'generated' | 'base_form' | null
}

export interface SectionInput {
  language: Language
  id?: number | null
  revision?: number | null
  definition?: string
  terms: TermInput[]
}

export type CheckType =
  | 'existence'
  | 'substitution'
  | 'occurrence'
  | 'repetition'
  | 'token_pattern'
  | 'dependency'

export interface RuleExamples {
  bad: string[]
  good: string[]
}

export interface RuleInfo {
  rule_id: string
  language: Language
  category: Category
  level: Severity
  extends: CheckType
  message: string
  requires_nlp: boolean
  file: string
  detail: Record<string, unknown>
  pack: string | null
  examples: RuleExamples
}

export interface RuleError {
  file: string
  error: string
}

export interface ProviderInfo {
  name: string
  available: boolean
  models: string[]
  default_model: string
  allowed: boolean
}

export interface LlmSelectionInfo {
  tier: Tier | null
  provider: string | null
  model: string | null
}

export interface EffectiveLlm {
  requested: LlmSelectionInfo
  effective: LlmSelectionInfo
  degraded: boolean
  skipped: string | null
}

export interface CheckStatus {
  check_id: string
  status: string
  findings: Finding[]
  scorecard: Scorecard | null
  effective_llm: EffectiveLlm | null
}

export interface Profile {
  id: number
  language: Language
  name: string
  is_standard: boolean
  categories_off: Category[]
  rule_exceptions: string[]
  packs_on: string[]
  domain_ids: number[]
  llm_provider: string | null
  llm_model: string | null
  llm_tier: Tier | null
  llm_instructions: string
  example_text: string
  is_global: boolean
}

export type Tier = 'quality' | 'balanced' | 'cheap' | 'local'

export const TIERS: Tier[] = ['quality', 'balanced', 'cheap', 'local']

export interface RoutingEntry {
  provider: string
  model: string
  available: boolean
  reason: string | null
  allowed: boolean
}

export interface RoutingTable {
  default_tier: Tier
  tiers: Tier[]
  languages: Partial<Record<Language, Partial<Record<Tier, RoutingEntry>>>>
}

export interface LlmPolicy {
  tiers: Tier[] | null
  providers: string[] | null
  models: Record<string, string[]> | null
}

export interface PolicyPayload {
  llm: LlmPolicy
  features: string[]
}

/** Mirrors backend WindowUsage (app/api/auth.py). */
export interface WindowUsage {
  window: string
  used_percent: number
}

/** Mirrors backend UsagePayload (app/api/auth.py): tier label + whole-
 * percent usage per configured window — never absolute numbers (B6). */
export interface UsagePayload {
  label: string
  windows: WindowUsage[]
}

/** Mirrors backend LimitsPayload (app/api/auth.py). */
export interface LimitsPayload {
  max_document_chars: number
  max_llm_document_chars: number
  concurrent_llm_runs: number
}
