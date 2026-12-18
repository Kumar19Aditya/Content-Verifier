import path from 'node:path';
import { expect, test } from '@playwright/test';

const ROOT = path.resolve(import.meta.dirname, '..', '..');
const LETTER = path.join(ROOT, 'data', 'synthetic', 'letters', 'Letter_PMDA_Inquiry_2026-11.pdf');
const users = JSON.parse(process.env.E2E_USERS ?? '{}');

async function signIn(page, role) {
  await page.goto('/login');
  await page.getByLabel('Email').fill(users[role].email);
  await page.getByLabel('Password', { exact: true }).fill(users[role].password);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('navigation', { name: 'Main' })).toBeVisible();
}

async function signOut(page) {
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
}

test('letter upload to signed export', async ({ page }) => {
  // 1. Coordinator uploads a letter; the worker splits it; the coordinator assigns question 1.
  await signIn(page, 'coordinator');
  await page.getByRole('link', { name: 'Letters' }).click();
  const upload = page.getByRole('region', { name: 'Upload a letter' });
  await upload.getByLabel('Letter (PDF or DOCX)').setInputFiles(LETTER);
  await upload.getByLabel('Regulator').selectOption('PMDA');
  await upload.getByLabel('Title').fill('E2E PMDA Inquiry');
  await upload.getByRole('button', { name: 'Upload letter' }).click();
  const card = page.getByRole('link', { name: /E2E PMDA Inquiry/ });
  await expect(card.getByText('Ready for review')).toBeVisible({ timeout: 120_000 });
  await card.click();
  await expect(page.getByRole('list', { name: 'Questions' })).toBeVisible();
  await page.getByLabel('Assign question 1').selectOption({ label: users.expert.name });
  await expect(page.getByText(`Assigned to ${users.expert.name}`, { exact: true })).toBeVisible();
  await page.screenshot({ path: 'test-results/journey-1-letter.png', fullPage: true });
  await signOut(page);

  // 2. Expert drafts, sees the checks, and submits for approval.
  await signIn(page, 'expert');
  await page.getByRole('link', { name: 'Questions' }).click();
  await page.getByRole('link', { name: /PMDA #1/ }).click();
  const answer = page.getByRole('region', { name: 'Answer' });
  await answer.getByRole('button', { name: 'Generate draft' }).click();
  await expect(answer.getByText('Supported').first()).toBeVisible({ timeout: 120_000 });
  await answer.getByRole('button', { name: 'Ready for review' }).click();
  await answer.getByRole('button', { name: 'Submit for approval' }).click();
  await expect(page.getByText(/moved to pending approval/i)).toBeVisible();
  await page.screenshot({ path: 'test-results/journey-2-draft.png', fullPage: true });
  await signOut(page);

  // 3. Approver signs with their password, then exports the letter's answers.
  await signIn(page, 'approver');
  await page.getByRole('link', { name: 'Questions' }).click();
  await page.getByRole('link', { name: /PMDA #1/ }).click();
  const review = page.getByRole('region', { name: 'Review' });
  await expect(review.getByText('All approval checks pass.')).toBeVisible();
  await review.getByRole('button', { name: 'Approve and sign' }).click();
  const dialog = page.getByRole('dialog', { name: 'Sign approval' });
  await dialog.getByLabel('Password').fill(users.approver.password);
  await dialog.getByRole('button', { name: 'Approve and sign' }).click();
  await expect(review.getByText(/Signed by/)).toBeVisible();
  await expect(review.getByText(/SHA-256/)).toBeVisible();
  await page.screenshot({ path: 'test-results/journey-3-signed.png', fullPage: true });
  await page.getByRole('link', { name: 'Letter', exact: true }).click();
  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('link', { name: 'Export approved answers' }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/^Response_.*\.docx$/);
  const saved = path.join(ROOT, 'frontend', 'test-results', download.suggestedFilename());
  await download.saveAs(saved);
  await signOut(page);

  // 4. Admin verifies the audit chain covering all of the above.
  await signIn(page, 'admin');
  await page.getByRole('link', { name: 'Audit log' }).click();
  await page.getByRole('button', { name: 'Verify chain' }).click();
  await expect(page.getByText(/Chain intact/)).toBeVisible();
  await expect(page.getByRole('table').getByText('signature.create').first()).toBeVisible();
});
