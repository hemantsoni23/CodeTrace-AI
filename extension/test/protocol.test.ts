import assert from 'node:assert/strict';
import test from 'node:test';
import { parseMessage } from '../src/protocol';

test('accepts versioned ready and correlated responses with optional fields', () => {
  assert.equal(parseMessage('{"type":"ready","protocol_version":1,"extra":true}').type, 'ready');
  assert.equal(parseMessage('{"type":"response","id":"request-1","result":{}}').id, 'request-1');
});

test('rejects malformed messages and incompatible versions', () => {
  for (const line of ['not JSON', 'null', '[]', '{}', '{"type":"ready","protocol_version":2}',
    '{"type":"response","result":{}}', '{"type":"event","event":42}']) {
    assert.throws(() => parseMessage(line));
  }
});
