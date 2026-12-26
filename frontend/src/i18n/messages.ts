import type { SourceGroup } from '../findings/source'
import type { Dimension } from '../scoring/score'
import type { Category, PartOfSpeech, Severity, Tier, UsageStatus } from '../types'

export const LOCALES = ['en', 'de', 'fr', 'es', 'it', 'ja', 'zh'] as const
export type Locale = (typeof LOCALES)[number]

/** Native display names for the locale switcher. */
export const LOCALE_NAMES: Record<Locale, string> = {
  en: 'English',
  de: 'Deutsch',
  fr: 'Français',
  es: 'Español',
  it: 'Italiano',
  ja: '日本語',
  zh: '中文',
}

/**
 * One UI message catalog. Parameterized messages are functions so each
 * language keeps full control over word order, pluralization, and number
 * formatting — there is no template micro-language to fight.
 */
export interface Messages {
  // Header
  viewEditor: string
  viewRules: string
  viewTerminology: string
  language: string
  domain: string
  llm: string
  model: string
  domainNone: string
  offlineSuffix: string
  autoTitle: string
  loadExample: string
  exampleTitle: string
  check: string
  checking: string
  basicChecksOnly: (languageName: string) => string
  uiLocaleTitle: string
  profile: string
  profileModifiedTitle: string
  saveToProfile: string
  resetToProfile: string
  domainsSelected: (n: number) => string
  viewProfiles: string
  viewAdmin: string
  adminUsersTitle: string
  adminCreate: string
  adminEmail: string
  adminDisplayName: string
  adminPassword: string
  adminTier: string
  adminIsAdmin: string
  adminIsActive: string
  adminResetPassword: string
  adminSelf: string
  adminLoadFailed: string
  adminGrantDisabledHint: string
  adminSelfResetHint: string
  adminChangeFailed: (error: string) => string
  tierName: (tier: Tier) => string
  tierPinnedOption: (model: string) => string
  resolvedModel: (model: string, provider: string) => string
  advanced: string
  pinnedNote: string
  clearPin: string
  llmSkipped: (reason: string) => string
  pinThisModel: string
  advancedTitle: string
  planSuffix: string
  llmDegraded: (effective: string, requested: string) => string
  llmNotIncluded: string
  llmSkippedServer: string
  serverBusy: string
  llmQuotaExhausted: string
  llmDocumentTooLarge: (limit: number) => string
  quotaIndicatorTitle: string
  windowName: (window: string) => string
  charCount: (n: number) => string
  charCountOverLlm: string
  charCountOverDoc: string

  // Findings sidebar
  findings: string
  fastChecking: string
  llmChecking: (elapsed: string, tokens: number | null) => string
  severityName: (severity: Severity) => string
  severityCount: (severity: Severity, n: number) => string
  showOnlySeverity: (severity: Severity) => string
  showAllFindings: string
  sourceGroupCount: (group: SourceGroup, n: number) => string
  showOnlySource: (group: SourceGroup) => string
  llmCheckFailed: (error: string) => string
  allClear: string
  noFilterMatch: string
  categoryName: (category: Category) => string
  sourceName: (source: 'llm' | 'rule' | 'terminology') => string
  askingLlm: string
  noReplacement: string
  suggestFix: string
  retrySuggestion: string
  baseFormSuggestionNote: string
  matchedTerm: (text: string, status: string) => string
  rewriting: string
  noRewrite: string
  rewriteSentence: string
  retryRewrite: string
  applyRewriteTitle: string
  sentenceChangedRewriteAgain: string
  noReliableSuggestion: (rejected: number) => string
  showHeldBack: (count: number) => string
  heldBackRules: (rules: string) => string
  heldBackSpelling: (words: string) => string
  scoreBadgeTitle: string
  scoreTooShort: string
  scoreMechanicsOnly: string
  scoreOutdated: string
  scoreMechanics: string
  scoreCraft: string
  dimensionName: (dimension: Dimension) => string

  // Ownership (shared: terminology + profiles)
  globalBadge: string
  globalBadgeTitle: string

  // Terminology view
  domains: string
  newDomainPlaceholder: string
  sharedDomain: string
  add: string
  deleteDomainTitle: string
  concepts: string
  searchConceptsPlaceholder: string
  transferInto: string
  transferChange: string
  noConceptMatches: string
  statusIncoming: string
  mergeTitle: (label: string) => string
  mergeIntro: (label: string) => string
  mergeConfirm: string
  mergeConfirmInto: (label: string) => string
  transferWorking: string
  transferDemoted: (text: string) => string
  transferNotTakenOver: string
  transferDroppedTerm: (text: string, language: string, status: string, target: string) => string
  transferDroppedDefinition: (language: string, quote: string, target: string) => string
  transferDroppedDomain: (name: string) => string
  mergeAddedDomain: (name: string) => string
  transferOutdated: (label: string) => string
  transferStale: (label: string) => string
  moveTitle: (text: string) => string
  moveToConcept: string
  moveToNew: string
  moveAlso: string
  moveConfirm: string
  moveLostLanguage: (label: string, language: string) => string
  moveLostLanguageDefinition: (label: string, language: string, quote: string) => string
  moveDefinitionDropped: (language: string, quote: string) => string
  moveDroppedDomain: (name: string) => string
  moveAddedDomain: (name: string) => string
  moveSourceDeleted: string
  moveNewConceptDomains: (label: string) => string
  moveDuplicate: (target: string, text: string, language: string) => string
  mergeInto: string
  termMove: string
  /** A passage, such as a definition, in the language's quotation marks. */
  quoted: (text: string) => string
  searchConceptsLabel: string
  conceptLanguageTitle: string
  newConcept: string
  labelHeader: string
  wordingsHeader: string
  languagesHeader: string
  alsoInHeader: string
  noConceptsMatch: string
  noTermIn: (language: string) => string
  statusName: (status: UsageStatus) => string
  statusCandidate: string
  statusLegend: string
  deleteDomainConfirm: (name: string, n: number) => string
  renameDomainTitle: string
  changeFailed: (error: string) => string
  couldNotLoadDomains: (error: string) => string
  couldNotLoadConcepts: (error: string) => string
  termNotInDomain: (text: string, domain: string) => string

  // Concept entry
  newConceptTitle: string
  alsoInDomains: string
  addConceptDomain: string
  removeDomainLink: (domain: string) => string
  removeFromDomain: string
  deleteConcept: string
  deleteConceptConfirm: string
  definitionLabel: string
  termLabel: string
  usageStatusLabel: string
  processStatusLabel: string
  statusActive: string
  reasonLabel: string
  termDetails: string
  termDetailsOf: (text: string) => string
  contextLabel: string
  sourceLabel: string
  partOfSpeechLabel: string
  partOfSpeechName: (pos: PartOfSpeech) => string
  partOfSpeechNone: string
  matchCaseLabel: string
  matchInflectionsLabel: string
  matchSpellingsLabel: string
  matchCompoundsLabel: string
  termCheckRecognised: (parts: string[]) => string
  termCheckSetPartOfSpeech: (part: string) => string
  termCheckNotKnownAs: (text: string, part: string) => string
  termCheckUnknown: (text: string) => string
  termCheckBaseForm: (text: string, base: string) => string
  termCheckNeedsExample: string
  termCheckExampleFound: (part: string, base: string) => string
  termCheckExampleFoundPlain: string
  termCheckExampleSpelling: (spelling: string) => string
  termCheckExampleOtherPart: (found: string, selected: string) => string
  termCheckExampleMissing: string
  termCheckNoModel: string
  termCheckNoDictionary: string
  termCheckNoSpellings: string
  termCheckNoEffect: string
  termCheckNoEffectAdmitted: string
  termCheckNeedsSpellings: (label: string) => string
  termCheckReportsSpellings: string
  termCheckReplacementBaseForm: string
  addTerm: string
  removeTerm: string
  removeTermNamed: (text: string) => string
  removeLanguage: string
  languageRemovedNote: string
  baseFormHint: string
  addLanguage: string
  saveLanguage: (language: string) => string
  discard: string
  unsavedChanges: (n: number) => string
  sectionSaved: string
  problemEmptyText: string
  problemDuplicateText: string
  problemSecondPreferred: string
  problemNoTerms: string
  problemTooLong: (field: string, limit: number) => string
  changeReason: string
  unsavedList: (parts: string) => string
  unsavedLinks: string
  discardAll: string
  saveAll: string
  conceptConflict: (language: string) => string
  conceptConflictLinks: string
  loadCurrentVersion: string
  reloadLanguageConfirm: (language: string) => string
  reloadLinksConfirm: string
  leaveUnsavedTitle: string
  leaveUnsavedConfirm: string
  leaveUnsaved: string
  domainGone: string

  // Profiles view
  profilesTitle: string
  newProfilePlaceholder: string
  createProfileTitle: string
  deleteProfileTitle: string
  resetStandardTitle: string
  llmInstructionsLabel: string
  llmInstructionsHint: string
  exampleTextLabel: string
  profileChangeFailed: (error: string) => string

  // Rules view
  rulesTitle: string
  /** May contain the placeholders {path} and {endpoint}. */
  rulesHint: string
  couldNotLoadRules: (error: string) => string
  filesWithErrors: string
  nlpBadgeTitle: string
  pattern: string
  detailFlags: (listed: string, omittedTotal: number | null) => string
  detailAdjacentRepeated: string
  detailTokenPattern: (size: number) => string
  detailDependencyPattern: (size: number) => string
  detailOccurrence: (
    kind: 'more' | 'fewer',
    bound: number,
    what: 'tokens' | 'matches',
    pattern: string | null,
    scope: string,
  ) => string
  editingRulesFor: (profileName: string, languageName: string) => string
  categoryToggleTitle: string
  ruleToggleTitle: string
  rulePacks: string
  packName: (slug: string) => string
  packToggleTitle: string
  expandAllTitle: string
  collapseAllTitle: string
  exampleFlagged: string
  exampleNotFlagged: string

  // Document lifecycle
  docNew: string
  docUntitled: string
  docRecovered: (name: string) => string
  docRename: string
  docDelete: string
  docDeleteConfirm: (name: string) => string
  docListError: string
  docRetry: string
  docSidebarShow: string
  docSidebarHide: string
  docMenu: string
  folderNew: string
  folderNamePlaceholder: string
  folderRename: string
  folderDelete: string
  folderDeleteConfirm: (name: string) => string
  folderNewDocument: string
  folderMoveTo: string
  folderNone: string
  folderMenu: string
  folderDefaults: string
  folderDefaultsNone: string
  folderDefaultsTakeCurrent: string
  folderDefaultsAuto: string
  folderDefaultsAutoOn: string
  folderDefaultsAutoOff: string
  folderDefaultsSave: string
  folderDefaultsCancel: string
  folderDefaultsError: string

  // Authentication
  loginTagline: string
  signInEmail: string
  signInPassword: string
  signInSubmit: string
  signInPending: string
  signInInvalid: string
  signInFailed: string
  sessionExpired: string
  accountMenu: string
  accountChangePassword: string
  accountLogOut: string
  accountAbout: string
  aboutVersion: string
  aboutDatabase: string
  aboutSource: string

  // Activity view (B40, #124)
  accountActivity: string
  activityTitleAll: string
  activityRuns: string
  activityTokens: string
  activityCredits: string
  activityCheck: string
  activitySuggestion: string
  activityName: string
  activityFailed: string
  activityInput: string
  activityOutput: string
  activityDays30: string
  activityDays90: string
  activityDays365: string
  activityTotalRuns: string
  activityTableUser: string
  activityTableCredits: string
  activityBack: string
  activityLoadError: string
  activityLoading: string
  activityShowTable: string
  activityHideTable: string
  adminAllActivity: string

  passwordCurrent: string
  passwordNew: string
  passwordConfirm: string
  passwordSubmit: string
  passwordCancel: string
  passwordMismatch: string
  passwordTooShort: (min: number) => string
  passwordCurrentWrong: string
  passwordChanged: string
  passwordFailed: string
  connectionFailed: string
  connectionRetry: string
  forgotPassword: string
  resetRequestSent: string
  resetHeading: string
  inviteHeading: string
  resetNewPassword: string
  resetRepeatPassword: string
  resetMismatch: string
  resetSubmit: string
  resetSuccess: string
  resetBackToSignIn: string
  resetLinkInvalid: string
  resetAccountInactive: string
  resetEmailLabel: string
  resetRequestSubmit: string
  backToSignIn: string
  adminPasswordOptionalHint: string
  adminResendInvite: string
  adminResendSent: string
  adminResendAlreadyActive: string
  adminUserInactive: string
  adminInviteSent: string
  adminInviteLinkedNoEmail: string
  pwWeakLength: string
  pwWeakCharacters: string
  pwWeakPwned: string
  pwWeakGeneric: string
  resetUpdateFailedRetry: string

  // Dialog
  dialogCancel: string
  dialogConfirm: string

  // Embed (B43 C1)
  embedWaiting: string
  embedDisconnected: string
  embedReplaceFailed: string
  // B43 C2 (owner UX round 2): accessible name for the selector-section
  // collapse/expand chevron in the embed's action row.
  embedToggleSelectors: string
}
