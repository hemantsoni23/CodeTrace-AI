import { AdapterCapabilities, LabelCreate, ProvenanceReport, Scope, SourceLabel } from './apiTypes';
import { ClientError } from './credentials';

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const hash = /^[0-9a-f]{64}$/;
const object = (value: unknown): value is Record<string, any> => !!value && typeof value === 'object' && !Array.isArray(value);
const path = (value: unknown): value is string => typeof value === 'string' && value.length > 0 && value.length <= 4096 && !value.startsWith('/') && !value.includes('\0') && !value.split(/[\\/]/).some(part => part === '..' || part === '.git');
const strings = (value: unknown): value is string[] => Array.isArray(value) && value.every(item => typeof item === 'string');
const range = (value: any) => object(value) && Number.isSafeInteger(value.start) && Number.isSafeInteger(value.end) && value.start >= 1 && value.end >= value.start && value.end <= 1000000;
const kinds = ['unknown', 'user_labelled_human', 'user_labelled_ai'];
function invalid(): never { throw new ClientError('INVALID_API_RESPONSE', 'Source evidence is invalid or belongs to another snapshot.'); }

export function validateSourceLabel(value: unknown, repository: string): asserts value is SourceLabel {
  if (!object(value) || !uuid.test(value.id) || value.repository_id !== repository || !hash.test(value.snapshot_hash) || !hash.test(value.content_hash) || !path(value.path)
      || !['staged','unstaged','untracked'].includes(value.scope) || !strings(value.paths) || value.paths.length > 20 || value.paths.some(item => !path(item))
      || !['user_labelled_human','user_labelled_ai'].includes(value.label) || value.source !== 'user_action' || typeof value.created_at !== 'string' || !Number.isFinite(Date.parse(value.created_at)) || value.range !== null && !range(value.range)) invalid();
}

export function validateProvenance(value: unknown, repository: string, scope: Scope, paths: string[], expected?: string | null): asserts value is ProvenanceReport {
  if (!object(value) || value.repository_id !== repository || value.scope !== scope || !hash.test(value.snapshot_hash) || expected && value.snapshot_hash !== expected
      || value.adapter_state !== 'unavailable' || value.freshness !== 'matched_at_capture' || !strings(value.paths) || JSON.stringify([...(value.paths ?? [])].sort()) !== JSON.stringify([...paths].sort())
      || !Array.isArray(value.files) || value.files.length > 1000 || !strings(value.limitations)) invalid();
  for (const file of value.files) {
    if (!object(file) || !path(file.path) || file.content_hash !== null && !hash.test(file.content_hash) || !kinds.includes(file.source_attribution) || !['unknown','user_labelled','partial','conflicting','mixed_labels'].includes(file.status)
        || typeof file.labelable !== 'boolean' || !Array.isArray(file.ranges) || file.ranges.length > 200 || !Array.isArray(file.labels) || file.labels.length > 500 || !Array.isArray(file.events) || file.events.length > 500 || !strings(file.limitations)) invalid();
    for (const label of file.labels) {
      validateSourceLabel(label, repository);
      if (label.path !== file.path || label.snapshot_hash !== value.snapshot_hash || label.scope !== scope || label.content_hash !== file.content_hash) invalid();
    }
    for (const span of file.ranges) if (!range(span) || !kinds.includes(span.source_attribution) || !['unknown','user_labelled','conflicting'].includes(span.status) || !strings(span.label_ids) || span.label_ids.some((id: string) => !file.labels.some((label: SourceLabel) => label.id === id))) invalid();
    for (const evidence of file.events) {
      if (!object(evidence) || evidence.origin !== 'fixture' || evidence.snapshot_hash !== value.snapshot_hash || evidence.scope !== scope || !['exact_file','exact_hunk','unmapped','ambiguous'].includes(evidence.mapping_status) || !strings(evidence.notes)
          || !object(evidence.event) || evidence.event.workspace_id !== repository || evidence.event.relative_path !== file.path || !uuid.test(evidence.event.event_id)
          || [evidence.event.agent_name, evidence.event.model_name].some(identity => identity !== null && (typeof identity !== 'string' || identity.length > 128))) invalid();
    }
    if ((file.status !== 'user_labelled' || !file.labels.length) && file.source_attribution !== 'unknown') invalid();
  }
}

export function provenanceText(report: ProvenanceReport): string {
  return ['CodeTrace source evidence', `Repository: ${report.repository_id}`, `Scope: ${report.scope}`, `Snapshot: ${report.snapshot_hash}`, 'Matched at capture; subsequent edits need a new check.', 'User labels are self-reports about changed after-side lines, not independent authorship proof.', 'Agent adapter: unavailable. Reviewing model identity is independent of code source.', '',
    ...report.files.flatMap(file => [`${file.path}: ${file.source_attribution} (${file.status})`, `Content hash: ${file.content_hash ?? 'unavailable'}`,
      ...file.ranges.map(span => `Lines ${span.start}-${span.end}: ${span.source_attribution} (${span.status})`),
      ...file.labels.map(label => `User label ${label.id}: ${label.label}; ${label.range ? `${label.range.start}-${label.range.end}` : 'file change'}; ${label.created_at}`),
      ...file.events.map(item => `Fixture event ${item.event.event_id}: ${item.mapping_status}; agent=${item.event.agent_name ?? 'unknown'}; model=${item.event.model_name ?? 'unknown'}\n${item.notes.join('\n')}`), ...file.limitations, '']), ...report.limitations,
    '', 'Labels match an exact content fingerprint. Returning to identical content may reveal historical labels again; this does not establish an edit history.',
    'Use CodeTrace: Label Saved Change or Remove Source Label to manage labels. No authorship percentage is calculated.'].join('\n');
}

export function sameLabelTarget(value: SourceLabel, input: Omit<LabelCreate, 'repository_id'>) {
  return value.scope === (input.scope ?? 'unstaged') && value.path === input.path && value.snapshot_hash === input.snapshot_hash && value.label === input.label
    && JSON.stringify(value.range) === JSON.stringify(input.range ?? null) && JSON.stringify([...(value.paths ?? [])].sort()) === JSON.stringify([...(input.paths ?? [])].sort());
}


export function validateAdapterCapabilities(value: unknown): asserts value is AdapterCapabilities {
  if (!object(value) || !Array.isArray(value.items) || value.items.length !== 1) invalid();
  for (const item of value.items) {
    if (!object(item) || item.id !== 'codex_hooks' || item.agent_name !== 'Codex' || item.enabled !== false || item.supported !== false || item.state !== 'capture_not_validated' || item.runtime_detection !== 'not_performed'
        || typeof item.reviewed_cli_version !== 'string' || item.reviewed_cli_version.length > 128 || typeof item.reviewed_at !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(item.reviewed_at)
        || !strings(item.sources) || item.sources.length > 10 || !strings(item.limitations) || !Array.isArray(item.tool_paths) || item.tool_paths.length > 10) invalid();
    for (const path of item.tool_paths) if (!object(path) || typeof path.path !== 'string' || !['documented_hooks','not_validated','not_observed'].includes(path.status) || typeof path.limitation !== 'string') invalid();
  }
}

export function adapterCapabilitiesText(value: AdapterCapabilities): string {
  return ['CodeTrace provenance adapter assessment', 'Capture is not validated or enabled. Source attribution remains unknown.',
    ...value.items.flatMap(item => [`${item.agent_name}: ${item.state}`, `Supported: ${item.supported}; enabled: ${item.enabled}`, `Reviewed: ${item.reviewed_at}; CLI schema evidence: ${item.reviewed_cli_version}`, 'The backend did not detect your installed runtime.',
      ...item.tool_paths.map(path => `${path.path}: ${path.status} — ${path.limitation}`), ...item.limitations, ...item.sources, '']),
    'Use the dashboard or CLI to inspect a supplied hook example without persisting raw input or enabling hooks.'].join('\n');
}
