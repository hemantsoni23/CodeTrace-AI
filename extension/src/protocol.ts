export type Scope = 'staged' | 'unstaged' | 'untracked';

export interface Hunk {
  old_start: number;
  old_count: number;
  new_start: number;
  new_count: number;
}

export interface Change {
  path: string;
  old_path: string | null;
  status: string;
  before: string;
  after: string;
  diff: string;
  added_lines: number[];
  removed_lines: number[];
  hunks: Hunk[];
  skip_reason: string | null;
  target_hash: string;
}

export interface Snapshot {
  scope: Scope;
  base_ref: string | null;
  changes: Change[];
  snapshot_hash: string;
  limitations: string[];
  untracked: string[];
}

export interface EngineEvent {
  event: string;
  params: { code?: string; message?: string };
}

export function parseMessage(line: string): Record<string, unknown> {
  const value: unknown = JSON.parse(line);
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    throw new Error('Engine message must be a JSON object.');
  }
  const message = value as Record<string, unknown>;
  if (!['ready', 'response', 'event'].includes(String(message.type))) {
    throw new Error('Unknown engine message type.');
  }
  if (message.type === 'ready' && message.protocol_version !== 1) {
    throw new Error('Unsupported engine protocol version.');
  }
  if (message.type === 'response' && typeof message.id !== 'string') {
    throw new Error('Engine response has no request ID.');
  }
  if (message.type === 'event' && (typeof message.event !== 'string' || !message.params || typeof message.params !== 'object')) {
    throw new Error('Malformed engine event.');
  }
  return message;
}
