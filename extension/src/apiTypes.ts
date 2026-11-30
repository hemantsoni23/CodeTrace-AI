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
