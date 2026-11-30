import assert from 'node:assert/strict';
import test from 'node:test';
import type { ProviderReadiness, RuntimeProbe } from '../src/apiTypes';
import { selectLocalModel, ModelPrompts } from '../src/modelSelection';

const listed: ProviderReadiness = { provider: 'local_model', state: 'model_not_selected', runtime_url: 'http://127.0.0.1:11434', runtime_version: 'fixture', selected_model: null, models: [{ name: 'fixture-code:1', digest: 'a'.repeat(64), size_bytes: 1024 }] };
function prompts(overrides: Partial<ModelPrompts> = {}): ModelPrompts {
  return { runtime: async () => listed.runtime_url!, confirm: async () => true, choose: async models => models[0].name, empty: async () => {}, ...overrides };
}

test('native model selection requires confirmation and exact installed tag readiness before returning submission options', async () => {
  const requests: RuntimeProbe[] = [];
  const options = await selectLocalModel(async probe => {
    requests.push(probe);
    return probe.model ? { ...listed, state: 'ready', selected_model: probe.model } : listed;
  }, prompts());
  assert.deepEqual(requests, [
    { runtime_url: listed.runtime_url, model: null, local_only: true },
    { runtime_url: listed.runtime_url, model: 'fixture-code:1', local_only: true },
  ]);
  assert.deepEqual(options, { runtime_url: listed.runtime_url, model: 'fixture-code:1', local_only: true, timeout_seconds: 90, max_context_bytes: 8192 });
});

test('cancelled origin or local-only confirmation sends no readiness request', async () => {
  const inspect = async (): Promise<ProviderReadiness> => { assert.fail('No runtime call before consent'); };
  assert.equal(await selectLocalModel(inspect, prompts({ runtime: async () => undefined })), undefined);
  assert.equal(await selectLocalModel(inspect, prompts({ confirm: async () => false })), undefined);
});

test('empty or cancelled installed-model choice never selects a fallback', async () => {
  let empty = 0, calls = 0;
  const inspect = async () => { calls++; return { ...listed, models: [] }; };
  assert.equal(await selectLocalModel(inspect, prompts({ empty: async () => { empty++; } })), undefined);
  assert.equal(calls, 1); assert.equal(empty, 1);
  assert.equal(await selectLocalModel(async () => listed, prompts({ choose: async () => undefined })), undefined);
});

test('unlisted choices, missing selected models and runtime errors refuse submission', async () => {
  await assert.rejects(selectLocalModel(async () => listed, prompts({ choose: async () => 'unlisted:1' })), /exact installed/);
  await assert.rejects(selectLocalModel(async probe => probe.model ? { ...listed, state: 'model_missing' } : listed, prompts()), /not ready/);
  await assert.rejects(selectLocalModel(async () => { throw new Error('Runtime absent'); }, prompts()), /Runtime absent/);
});
