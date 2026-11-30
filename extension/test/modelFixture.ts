import { createServer } from 'node:http';
import type { AddressInfo } from 'node:net';

export async function modelFixture() {
  const model = 'fixture-code:1';
  const output = { findings: [{ path: 'sample.py', line_start: 3, line_end: 4, category: 'correctness', severity: 'warning', title: 'Fixture model suggestion', description: 'Synthetic model contract output; no inference ran.', suggested_action: 'Inspect the supplied handler.' }] };
  const server = createServer((request, response) => {
    request.resume();
    response.setHeader('Content-Type', 'application/json');
    const payload = request.url === '/api/version' ? { version: 'fixture-ollama' }
      : request.url === '/api/tags' ? { models: [{ name: model, digest: 'b'.repeat(64), size: 1024, details: { format: 'gguf' } }] }
      : request.url === '/api/show' ? { details: { format: 'gguf' } }
      : { model, done: true, done_reason: 'stop', message: { role: 'assistant', content: JSON.stringify(output) }, prompt_eval_count: 100, eval_count: 20 };
    response.end(JSON.stringify(payload));
  });
  await new Promise<void>(resolve => server.listen(0, '127.0.0.1', resolve));
  return { model, origin: `http://127.0.0.1:${(server.address() as AddressInfo).port}`,
    close: () => new Promise<void>(resolve => { server.closeAllConnections(); server.close(() => resolve()); }) };
}
