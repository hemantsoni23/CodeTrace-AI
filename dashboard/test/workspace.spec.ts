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
