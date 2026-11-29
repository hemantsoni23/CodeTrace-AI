import { readFile } from 'node:fs/promises';
import { chromium } from '@playwright/test';

const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  await page.goto(process.env.CODETRACE_TEST_SERVICE_URL);
  await page.getByLabel('Local access token').fill((await readFile(process.env.CODETRACE_TEST_TOKEN_FILE, 'utf8')).trim());
  await page.getByRole('button', { name: 'Connect', exact: true }).click();
  await page.getByRole('button', { name: 'Review unstaged snapshot', exact: true }).click();
  const submitted = page.waitForResponse(response => response.url().endsWith('/api/v1/reviews') && response.request().method() === 'POST');
  await page.getByRole('button', { name: 'Start deterministic review', exact: true }).click();
  const job = await (await submitted).json();
  await page.getByRole('button', { name: /Open evidence/ }).waitFor();
  const findingId = await page.locator('[data-finding-id]').getAttribute('data-finding-id');
  await page.getByRole('button', { name: /Open evidence/ }).click();
  await page.getByLabel('Validated finding evidence').waitFor();
  await page.getByLabel('Feedback for sample.py:3').selectOption('not_useful');
  await page.getByText(/Feedback is a usefulness signal/).waitFor();
  await page.reload();
  await page.locator(`[data-finding-id="${findingId}"]`).waitFor();
  process.stdout.write(JSON.stringify({ jobId: job.id, findingId }));
} finally { await browser.close(); }
