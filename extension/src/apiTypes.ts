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
