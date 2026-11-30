import { readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { expect, test, type Page } from '@playwright/test';

async function signIn(page: Page) {
  await page.goto('/');
  await page.getByLabel('Local access token').fill('e'.repeat(43));
  await page.getByRole('button', { name: 'Connect', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Repositories', exact: true })).toBeVisible();
}

async function register(page: Page, root: string, name: string) {
  await page.getByRole('button', { name: 'Register repository', exact: true }).click();
  await page.getByLabel('Repository root', { exact: true }).fill(root);
  await page.getByLabel('Display name').fill(name);
  await page.getByRole('checkbox').check();
  await page.getByRole('button', { name: 'Register repository', exact: true }).last().click();
  await expect(page.getByRole('heading', { name, exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: /sample.py/ })).toBeVisible();
}

test.beforeEach(async ({ request }) => {
  const fixture = JSON.parse(await readFile('test-results/workspace.json', 'utf8'));
  for (const root of [fixture.first, fixture.second]) await writeFile(path.join(root, 'sample.py'), 'value = \"<img src=x onerror=alert(1)>\"\n');
  const headers = { Authorization: `Bearer ${'e'.repeat(43)}` };
  const page = await request.get('/api/v1/repositories', { headers });
  expect(page.ok()).toBe(true);
  for (const repository of (await page.json()).items) {
    expect((await request.delete(`/api/v1/repositories/${repository.id}`, { headers })).ok()).toBe(true);
  }
});

test('session, trusted registration, scopes, safe source, stale refresh, switching and removal', async ({ page }) => {
  const fixture = JSON.parse(await readFile('test-results/workspace.json', 'utf8'));
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  await signIn(page);
  await register(page, fixture.first, 'First demo');
  await page.getByRole('button', { name: /sample.py/ }).click();
  await expect(page.getByLabel('After range 1')).toContainText('<img src=x onerror=alert(1)>');
  await expect(page.locator('img')).toHaveCount(0);
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0]);
  await page.getByRole('button', { name: 'Staged', exact: true }).click();
  await page.getByRole('button', { name: /sample.py/ }).click();
  await expect(page.getByLabel('After range 1')).toContainText('value = 1');
  await page.getByRole('button', { name: /readme.txt/ }).click();
  await expect(page.getByLabel('Diff for readme.txt')).toContainText('Only Python source files are supported.');
  await page.getByRole('button', { name: 'Untracked', exact: true }).click();
  await page.getByRole('button', { name: 'new helper.py', exact: true }).click();
  await expect(page.getByLabel('After range 1')).toContainText('helper = 3');
  await page.getByRole('button', { name: 'Unstaged', exact: true }).click();
  await expect(page.getByRole('button', { name: /sample.py/ })).toBeVisible();
  await writeFile(path.join(fixture.first, 'sample.py'), 'value = 42\n');
  await page.getByRole('button', { name: /sample.py/ }).click();
  await expect(page.getByText('Saved scope changed. Refresh changes before opening another diff.')).toBeVisible();
  await page.getByRole('button', { name: 'Refresh changes', exact: true }).click();
  await page.getByRole('button', { name: /sample.py/ }).click();
  await expect(page.getByLabel('After range 1')).toContainText('value = 42');
  await page.reload();
  await expect(page.getByRole('heading', { name: 'First demo', exact: true })).toBeVisible();
  await register(page, fixture.second, 'Second demo');
  await page.getByRole('navigation', { name: 'Registered repositories' }).getByRole('button', { name: /First demo/ }).click();
  await expect(page.getByRole('heading', { name: 'First demo', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Remove registration', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Cancel', exact: true }).click();
  await expect(page.getByRole('dialog')).not.toBeVisible();
  await page.getByRole('button', { name: 'Remove registration', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Remove registration', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'A clear view of your changes.' })).toBeVisible();
  expect(await readFile(path.join(fixture.first, 'sample.py'), 'utf8')).toBe('value = 42\n');
  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await expect(page.getByLabel('Local access token')).toBeVisible();
  await page.reload();
  await expect(page.getByLabel('Local access token')).toBeVisible();
  expect(errors).toEqual([]);
});

test('expired browser session returns to connection without retaining source', async ({ page, context }) => {
  const fixture = JSON.parse(await readFile('test-results/workspace.json', 'utf8'));
  await signIn(page);
  await register(page, fixture.second, 'Expiry demo');
  await page.getByRole('button', { name: /sample.py/ }).click();
  await expect(page.getByLabel('After range 1')).toBeVisible();
  await context.clearCookies();
  await page.getByRole('button', { name: 'Refresh changes', exact: true }).click();
  await expect(page.getByLabel('Local access token')).toBeVisible();
  await expect(page.getByLabel('After range 1')).toHaveCount(0);
  await expect(page.getByRole('alert')).toContainText('Your session ended');
});

test('mobile layout stays within viewport and keyboard can reach the connection form', async ({ page }) => {
  const fixture = JSON.parse(await readFile('test-results/workspace.json', 'utf8'));
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await expect(page.getByLabel('Local access token')).toBeVisible();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Skip to main content' })).toBeFocused();
  await signIn(page);
  await register(page, fixture.second, 'Mobile demo');
  await page.getByRole('button', { name: /sample.py/ }).click();
  await expect(page.getByLabel('After range 1')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/mobile.png', fullPage: true });
});


test('persisted reviews, deep links, matching evidence, stale refusal, separate scopes and explicit untracked selection', async ({ page }) => {
  const fixture = JSON.parse(await readFile('test-results/workspace.json', 'utf8'));
  await writeFile(path.join(fixture.first, 'sample.py'), 'try:\n    work()\nexcept:\n    pass\n');
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message));
  await signIn(page); await register(page, fixture.first, 'Review demo');
  await page.getByRole('button', { name: 'Review unstaged snapshot', exact: true }).click();
  await page.getByRole('button', { name: 'Start deterministic review', exact: true }).click();
  await expect(page.getByRole('button', { name: /Open evidence/ })).toBeVisible();
  const url = page.url(); expect(url).toMatch(/#review=[a-f0-9-]{36}$/);
  const findingId = await page.locator('[data-finding-id]').getAttribute('data-finding-id');
  await page.getByRole('button', { name: /Open evidence/ }).click();
  await expect(page.getByLabel('Validated finding evidence')).toBeVisible();
  await expect(page.locator('.evidence-line')).toHaveCount(2);
  await page.getByLabel('Validated finding evidence').getByRole('link', { name: /Old/ }).click();
  expect(page.url()).toBe(url);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: 'test-results/review-desktop.png', fullPage: true });
  await page.reload();
  await expect(page.locator(`[data-finding-id="${findingId}"]`)).toBeVisible();
  expect(page.url()).toBe(url);
  await writeFile(path.join(fixture.first, 'sample.py'), 'value = 3\n');
  await page.getByRole('button', { name: /Open evidence/ }).click();
  await expect(page.getByText(/Evidence is stale/)).toBeVisible();
  await expect(page.getByLabel('Validated finding evidence')).toHaveCount(0);
  await expect(page.locator(`[data-finding-id="${findingId}"]`)).toBeVisible();
  await page.getByLabel('Review scope').selectOption('staged');
  await page.getByRole('button', { name: 'Start deterministic review', exact: true }).click();
  await expect(page.getByRole('region', { name: 'Review detail' }).getByText('0 warnings', { exact: false })).toBeVisible();
  await page.getByLabel('Review scope').selectOption('untracked');
  await expect(page.getByRole('button', { name: 'Start deterministic review' })).toBeDisabled();
  await page.getByRole('checkbox', { name: 'new helper.py' }).check();
  await page.getByRole('button', { name: 'Start deterministic review', exact: true }).click();
  await expect(page.getByRole('region', { name: 'Review detail' }).getByText('1 / 1 files checked')).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: 'test-results/review-mobile.png', fullPage: true });
  expect(errors).toEqual([]);
});

test('history pagination, explicit feedback, deletion confirmation and global retention', async ({ page, request }) => {
  test.setTimeout(60000);
  const fixture = JSON.parse(await readFile('test-results/workspace.json', 'utf8'));
  await writeFile(path.join(fixture.first, 'sample.py'), 'try:\n    work()\nexcept:\n    pass\n');
  await signIn(page); await register(page, fixture.first, 'History demo');
  await page.getByRole('button', { name: 'Review unstaged snapshot', exact: true }).click();
  await page.getByRole('button', { name: 'Start deterministic review', exact: true }).click();
  const rating = page.getByLabel('Feedback for sample.py:3');
  await expect(rating).toBeEnabled(); await rating.selectOption('useful');
  await expect(page.getByText(/Feedback is a usefulness signal/)).toBeVisible();
  const jobId = page.url().split('#review=')[1];
  await page.reload(); await expect(rating).toHaveValue('useful');
  const headers = { Authorization: `Bearer ${'e'.repeat(43)}` };
  const job = await (await request.get(`/api/v1/jobs/${jobId}`, { headers })).json();
  for (let index = 0; index < 20; index++) {
    const submitted = await request.post('/api/v1/reviews', { headers, data: { repository_id: job.repository_id, scope: 'staged' } });
    expect(submitted.status()).toBe(202);
  }
  await page.getByRole('button', { name: 'Refresh reviews', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Next reviews' })).toBeEnabled();
  await page.getByRole('button', { name: 'Next reviews' }).click();
  await expect(page.getByRole('navigation', { name: 'Review jobs' }).getByRole('button')).toHaveCount(1);
  await page.getByRole('button', { name: 'Previous reviews' }).click();
  await expect(page.getByRole('navigation', { name: 'Review jobs' }).getByRole('button')).toHaveCount(20);
  await page.getByLabel('History scope').selectOption('unstaged');
  await page.getByRole('button', { name: 'Apply history filters' }).click();
  await expect(page.getByRole('navigation', { name: 'Review jobs' }).getByRole('button')).toHaveCount(1);
  await page.getByText('History storage and retention', { exact: true }).click();
  await page.getByRole('button', { name: 'Delete selected review', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Cancel', exact: true }).click();
  await expect(rating).toHaveValue('useful');
  await page.getByRole('button', { name: 'Delete selected review', exact: true }).click();
  await page.getByRole('button', { name: 'Confirm history action' }).click();
  await expect(page.getByText(/Deleted 1 finished review/)).toBeVisible();
  expect((await request.get(`/api/v1/jobs/${jobId}/feedback`, { headers })).status()).toBe(404);
  await expect(page.locator('[data-finding-id]')).toHaveCount(0);
  await page.getByLabel('Maximum finished jobs').fill('1');
  await page.getByRole('button', { name: 'Save retention settings' }).click();
  await expect(page.getByRole('dialog')).toContainText('across all repositories');
  await page.getByRole('button', { name: 'Confirm history action' }).click();
  await expect(page.getByText(/Global retention saved/)).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: 'test-results/history-desktop.png', fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: 'test-results/history-mobile.png', fullPage: true });
  await expect.poll(async () => (await (await request.get('/api/v1/jobs?status=queued', { headers })).json()).total).toBe(0);
  await expect.poll(async () => (await (await request.get('/api/v1/jobs?status=running', { headers })).json()).total).toBe(0);
  await page.getByRole('button', { name: 'Prune using saved policy' }).click();
  await page.getByRole('button', { name: 'Confirm history action' }).click();
  expect((await (await request.get('/api/v1/jobs', { headers })).json()).total).toBe(1);
  expect(await readFile(path.join(fixture.first, 'sample.py'), 'utf8')).toContain('except:');
  await request.put('/api/v1/history/retention', { headers, data: { max_age_days: null, max_terminal_jobs: null } });
});

test('explicit local model selection, readiness and review use the shared provider API', async ({ page }) => {
  const fixture = JSON.parse(await readFile('test-results/workspace.json', 'utf8'));
  await writeFile(path.join(fixture.first, 'sample.py'), 'try:\n    work()\nexcept:\n    pass\n');
  await signIn(page); await register(page, fixture.first, 'Model demo');
  await page.getByRole('button', { name: 'Review unstaged snapshot', exact: true }).click();
  await page.getByLabel('Review provider').selectOption('local_model');
  await expect(page.getByRole('button', { name: 'Start local-model review' })).toBeDisabled();
  await page.getByLabel('Local runtime origin').fill(fixture.model_runtime);
  await page.getByRole('checkbox', { name: /cloud features disabled/ }).check();
  await page.getByRole('button', { name: 'List installed local models' }).click();
  await expect(page.getByRole('combobox', { name: 'Installed model', exact: true })).toHaveValue('');
  await page.getByRole('combobox', { name: 'Installed model', exact: true }).selectOption(fixture.model_tag);
  await expect(page.getByRole('button', { name: 'Start local-model review' })).toBeDisabled();
  await page.getByRole('button', { name: 'Check selected model' }).click();
  await expect(page.getByRole('button', { name: 'Start local-model review' })).toBeEnabled();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/model-mobile.png', fullPage: true });
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.screenshot({ path: 'test-results/model-desktop.png', fullPage: true });
  await page.getByRole('button', { name: 'Start local-model review' }).click();
  await expect(page.getByText(/Model: fixture-code:1/)).toBeVisible();
  await expect(page.getByRole('button', { name: /Open evidence/ })).toBeVisible();
  await page.getByRole('button', { name: /Open evidence/ }).click();
  await expect(page.getByLabel('Validated finding evidence')).toBeVisible();
  await expect(page.getByText(/LLM001/)).toBeVisible();
  await page.reload(); await expect(page.getByText(/Model: fixture-code:1/)).toBeVisible();
  await page.getByLabel('Review provider').selectOption('local_model');
  await page.getByLabel('Local runtime origin').fill('http://127.0.0.1:1');
  await page.getByRole('checkbox', { name: /cloud features disabled/ }).check();
  await page.getByRole('button', { name: 'List installed local models' }).click();
  await expect(page.getByRole('alert').filter({ hasText: /Invalid request|Port|origin/ })).toBeVisible();
  await page.getByLabel('Review provider').selectOption('deterministic');
  await expect(page.getByRole('button', { name: 'Start deterministic review' })).toBeEnabled();
});

test('incremental index, file structure, parse limitations, refresh and confirmed clearing', async ({ page }) => {
  const fixture = JSON.parse(await readFile('test-results/workspace.json', 'utf8'));
  const source = 'import math\n\nclass Calculator:\n    def root(self, value):\n        return math.sqrt(value)\n';
  await writeFile(path.join(fixture.first, 'sample.py'), source);
  await signIn(page); await register(page, fixture.first, 'Index demo');
  await page.getByRole('button', { name: 'Index', exact: true }).click();
  await expect(page.getByText('No completed index yet. Start a refresh to extract Python structure.')).toBeVisible();
  await page.getByRole('button', { name: 'Refresh Python index', exact: true }).click();
  await expect(page.getByText('1 stored files · 1 parsed · 0 reused · 2 symbols')).toBeVisible();
  await page.getByRole('navigation', { name: 'Indexed file metadata' }).getByRole('button', { name: /sample.py/ }).click();
  await expect(page.getByRole('region', { name: 'Python file metadata' })).toContainText('Calculator.root');
  await expect(page.getByRole('region', { name: 'Python file metadata' })).toContainText('math.sqrt');
  await expect(page.getByText(/Current file freshness has not been checked/)).toBeVisible();
  await page.getByRole('button', { name: 'Refresh Python index', exact: true }).click();
  await expect(page.getByText('1 stored files · 0 parsed · 1 reused · 2 symbols')).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/index-mobile.png', fullPage: true });
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.screenshot({ path: 'test-results/index-desktop.png', fullPage: true });
  await writeFile(path.join(fixture.first, 'sample.py'), 'def broken(:\n');
  await page.getByRole('button', { name: 'Refresh Python index', exact: true }).click();
  await expect(page.getByText('Partial generation: inspect file skips and limitations.')).toBeVisible();
  await page.getByRole('navigation', { name: 'Indexed file metadata' }).getByRole('button', { name: /sample.py/ }).click();
  await expect(page.getByText(/Python syntax could not be parsed/)).toBeVisible();
  await expect(page.getByRole('region', { name: 'Python file metadata' })).not.toContainText('Calculator.root');
  await page.getByRole('button', { name: 'Clear index data', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Cancel', exact: true }).click();
  await expect(page.getByRole('navigation', { name: 'Indexed file metadata' }).getByRole('button')).toHaveCount(1);
  await page.getByRole('button', { name: 'Clear index data', exact: true }).click();
  await page.getByRole('button', { name: 'Confirm clear index data', exact: true }).click();
  await expect(page.getByText('No completed index yet. Start a refresh to extract Python structure.')).toBeVisible();
  expect(await readFile(path.join(fixture.first, 'sample.py'), 'utf8')).toBe('def broken(:\n');
});
