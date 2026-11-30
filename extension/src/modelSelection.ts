import type { LocalModelOptions, ProviderReadiness, RuntimeProbe } from './apiTypes';

type InstalledModel = NonNullable<ProviderReadiness['models']>[number];
export interface ModelPrompts {
  runtime(): PromiseLike<string | undefined>;
  confirm(): PromiseLike<boolean>;
  choose(models: InstalledModel[]): PromiseLike<string | undefined>;
  empty(): PromiseLike<void>;
}

export async function selectLocalModel(
  inspect: (probe: RuntimeProbe) => PromiseLike<ProviderReadiness>, prompts: ModelPrompts,
): Promise<LocalModelOptions | undefined> {
  const runtime_url = await prompts.runtime();
  if (!runtime_url || !await prompts.confirm()) return;
  const listed = await inspect({ runtime_url, model: null, local_only: true });
  if (!listed.models?.length) { await prompts.empty(); return; }
  const model = await prompts.choose(listed.models);
  if (!model) return;
  if (!listed.models.some(item => item.name === model)) throw new Error('Choose an exact installed model from the list.');
  const ready = await inspect({ runtime_url, model, local_only: true });
  if (ready.state !== 'ready' || ready.selected_model !== model) throw new Error('Selected model is not ready. No fallback was used.');
  return { runtime_url, model, local_only: true, timeout_seconds: 90, max_context_bytes: 8192 };
}
