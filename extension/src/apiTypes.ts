import type { components } from '../../contracts/api';

type Schemas = components['schemas'];
export type Health = Schemas['Health'];
export type Status = Schemas['ServiceStatus'];
export type RepositoryRecord = Schemas['RepositoryRecord'];
export type RepositoryDetail = Schemas['RepositoryDetail'];
export type RepositoryPage = Schemas['RepositoryPage'];
export type Snapshot = Schemas['ChangesResponse'];
export type DiffSnapshot = Schemas['DiffResponse'];
export type Change = Schemas['ChangedFile'];
export type DiffFile = Schemas['DiffFile'];
export type Hunk = Schemas['Hunk'];
export type Scope = Snapshot['scope'];

export type ReviewJob = Schemas['ReviewJob'];
export type ReviewComparison = Schemas['ReviewComparison'];
export type ComparisonGroup = Schemas['ComparisonGroup'];
export type JobSummary = Schemas['JobSummary'];
export type JobPage = Schemas['JobPage'];
export type Finding = Schemas['Finding'];
export type ReviewCreate = Schemas['ReviewCreate'];

export type FindingFeedback = Schemas['FindingFeedback'];
export type JobFeedback = Schemas['JobFeedback'];
export type RetentionSettings = Schemas['RetentionSettings'];
export type HistoryDeletion = Schemas['HistoryDeletion'];
export interface HistoryFilters { status?: string; scope?: string; created_from?: string; created_before?: string; offset?: number }

export type RuntimeProbe = Schemas['RuntimeProbe'];
export type ProviderReadiness = Schemas['ProviderReadiness'];
export type LocalModelOptions = Schemas['LocalModelOptions'];
export type SearchPage = Schemas['SearchPage'];
export type SearchHit = Schemas['SearchHit'];
export type IndexedSource = Schemas['IndexedSource'];
export type ContextOptions = Schemas['ContextOptions'];
export interface IndexedSourceRequest { generation_id: string; path: string; content_hash: string; line_start?: number; line_end?: number }

export type ProvenanceReport = Schemas['ProvenanceReport'];
export type SourceLabel = Schemas['SourceLabel'];
export type LabelCreate = Schemas['LabelCreate'];
export type LabelPage = Schemas['LabelPage'];

export type AdapterCapabilities = Schemas['AdapterCapabilities'];
