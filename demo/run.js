import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';
import { CONFIG, hasRealLlmKey } from './config.js';

const HEADLESS = process.argv.includes('--headless');

const CLICK_OVERLAY_SCRIPT = () => {
  if (window.__clarityClickOverlayInstalled) return;
  window.__clarityClickOverlayInstalled = true;

  const ensureElements = () => {
    if (!document.body) return null;
    let dot = document.getElementById('__demo-cursor-dot');
    if (!dot) {
      dot = document.createElement('div');
      dot.id = '__demo-cursor-dot';
      Object.assign(dot.style, {
        position: 'fixed',
        width: '12px',
        height: '12px',
        borderRadius: '9999px',
        background: 'rgba(0, 81, 94, 0.85)',
        border: '2px solid #ffffff',
        boxShadow: '0 0 0 1px rgba(0, 81, 94, 0.45)',
        transform: 'translate(-50%, -50%)',
        pointerEvents: 'none',
        zIndex: '2147483647',
        transition: 'left 45ms linear, top 45ms linear',
        left: '-100px',
        top: '-100px',
      });
      document.body.appendChild(dot);
    }
    return dot;
  };

  window.addEventListener(
    'mousemove',
    (e) => {
      const dot = ensureElements();
      if (!dot) return;
      dot.style.left = `${e.clientX}px`;
      dot.style.top = `${e.clientY}px`;
    },
    { passive: true, capture: true }
  );

  window.addEventListener(
    'mousedown',
    (e) => {
      const dot = ensureElements();
      if (dot) {
        dot.style.left = `${e.clientX}px`;
        dot.style.top = `${e.clientY}px`;
      }
      if (!document.body) return;
      const ripple = document.createElement('div');
      Object.assign(ripple.style, {
        position: 'fixed',
        left: `${e.clientX}px`,
        top: `${e.clientY}px`,
        width: '14px',
        height: '14px',
        borderRadius: '9999px',
        border: '2px solid #00515E',
        background: 'rgba(0, 81, 94, 0.18)',
        transform: 'translate(-50%, -50%) scale(1)',
        opacity: '1',
        pointerEvents: 'none',
        zIndex: '2147483646',
        transition: 'transform 360ms ease-out, opacity 360ms ease-out',
      });
      document.body.appendChild(ripple);
      requestAnimationFrame(() => {
        ripple.style.transform = 'translate(-50%, -50%) scale(2.8)';
        ripple.style.opacity = '0';
      });
      setTimeout(() => ripple.remove(), 400);
    },
    { passive: true, capture: true }
  );
};

async function readPause(page, ms = CONFIG.readPauseMs) {
  const clamped = Math.min(1450, Math.max(600, ms));
  await page.waitForTimeout(clamped);
}

async function smoothScrollTo(page, locator, pauseMs = 650) {
  await locator.evaluate((el) => el.scrollIntoView({ behavior: 'smooth', block: 'center' }));
  await readPause(page, pauseMs);
}

async function typeInto(locator, text) {
  await locator.click();
  await locator.fill('');
  await locator.pressSequentially(text, { delay: CONFIG.typeDelayMs });
}

async function loginAs(page, username, password) {
  await page.goto(`${CONFIG.frontendUrl}/login`, { waitUntil: 'domcontentloaded' });
  const userInput = page.locator('#login-username');
  const passInput = page.locator('#login-password');
  await userInput.waitFor({ state: 'visible', timeout: 10000 });

  await typeInto(userInput, username);
  await typeInto(passInput, password);
  await page.getByRole('button', { name: 'Sign in' }).click();
}

async function signOut(page) {
  const signOutBtn = page.getByRole('button', { name: 'Sign out' });
  await signOutBtn.waitFor({ state: 'visible', timeout: 10000 });
  await signOutBtn.click();
  await page.locator('#login-username').waitFor({ state: 'visible', timeout: 10000 });
}

async function uploadAndWaitForDone(page, filePath) {
  const filename = path.basename(filePath);
  const fileInput = page.locator('input[type="file"]');
  await fileInput.waitFor({ state: 'attached', timeout: 10000 });

  await fileInput.setInputFiles(filePath);

  // PatientPage reloads the documents table only after background extraction finishes,
  // so OCR/LLM uploads may take >15s before the new row appears in tbody tr.
  const row = page.locator('tbody tr', { hasText: filename }).first();
  await row.waitFor({ state: 'visible', timeout: 60000 });

  // Wait until document status transitions from processing -> done (fail fast on failed)
  await page.waitForFunction(
    (fname) => {
      const rows = Array.from(document.querySelectorAll('tbody tr'));
      const target = rows.find((r) => r.textContent && r.textContent.includes(fname));
      if (!target) return false;
      const text = target.textContent.toLowerCase();
      if (text.includes('failed')) {
        throw new Error(`Document processing failed for ${fname}: ${target.textContent}`);
      }
      return text.includes('done');
    },
    filename,
    { timeout: 60000, polling: 500 }
  );
  await readPause(page, 700);
}

async function checkServersUp() {
  try {
    const healthResp = await fetch(`${CONFIG.apiBaseUrl}/health`);
    if (!healthResp.ok) {
      throw new Error(`Backend health returned ${healthResp.status}`);
    }
  } catch (err) {
    throw new Error(`Backend not reachable at ${CONFIG.apiBaseUrl}: ${err.message}`);
  }

  try {
    const feResp = await fetch(CONFIG.frontendUrl);
    if (!feResp.ok) {
      throw new Error(`Frontend returned ${feResp.status}`);
    }
  } catch (err) {
    throw new Error(`Frontend not reachable at ${CONFIG.frontendUrl}: ${err.message}`);
  }
}

async function runStep(stepName, fn) {
  console.log(`\n▶ ${stepName}`);
  try {
    await fn();
    console.log(`✓ ${stepName}`);
  } catch (err) {
    const wrapped = new Error(`[${stepName}] ${err.message}`);
    wrapped.cause = err;
    throw wrapped;
  }
}

async function main() {
  const startTime = Date.now();
  fs.mkdirSync(CONFIG.outputDir, { recursive: true });

  await checkServersUp();
  const llmEnabled = hasRealLlmKey();
  console.log(`Mode: ${HEADLESS ? 'headless' : 'headed'} | LLM_API_KEY configured: ${llmEnabled}`);

  const browser = await chromium.launch({
    headless: HEADLESS,
    slowMo: CONFIG.slowMoMs,
    args: HEADLESS ? [] : ['--start-maximized'],
  });

  const context = await browser.newContext({
    viewport: HEADLESS ? { width: 1440, height: 900 } : null,
    recordVideo: {
      dir: CONFIG.outputDir,
      size: { width: 1440, height: 900 },
    },
  });

  await context.addInitScript(CLICK_OVERLAY_SCRIPT);
  const page = await context.newPage();
  const videoObj = page.video();

  const runSuffix = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
  const firstNames = ['Ananya', 'Meera', 'Priya', 'Kavita', 'Neha', 'Divya', 'Sneha', 'Pooja'];
  const lastNames = ['Sharma', 'Nair', 'Kulkarni', 'Verma', 'Patel', 'Iyer', 'Menon', 'Reddy'];
  const midLetters = 'ABCDEFGHJKLMNPRSTV';
  const tick = Math.floor(Date.now() / 1000);
  const firstName = firstNames[tick % firstNames.length];
  const lastName = lastNames[Math.floor(tick / firstNames.length) % lastNames.length];
  const midInitial = midLetters[Math.floor(tick / (firstNames.length * lastNames.length)) % midLetters.length];
  const demoPatientName = `${firstName} ${midInitial}. ${lastName}`;
  const patientPortalUsername = `${firstName.toLowerCase()}.${lastName.toLowerCase()}.${String(tick).slice(-4)}`;
  const patientPortalPassword = CONFIG.credentials.patient.password;
  let demoPatientId = '';
  let demoPatientUrl = '';
  let editedItemId = null;
  let editedNewValue = null;

  const skippedSteps = [];
  const executedSteps = [];

  try {
    // 1. Doctor login, create patient, and search patients
    await runStep('Step 1: Doctor login, create patient, and search patients', async () => {
      await loginAs(page, CONFIG.credentials.doctor.username, CONFIG.credentials.doctor.password);
      await page.getByRole('heading', { name: 'Patients' }).waitFor({ state: 'visible', timeout: 10000 });

      await page.getByRole('button', { name: /New patient/i }).click();
      const formSection = page.locator('[aria-label="New patient form"]');
      await formSection.waitFor({ state: 'visible', timeout: 5000 });

      await typeInto(formSection.getByPlaceholder('e.g. Arthur Pendelton'), demoPatientName);
      await formSection.locator('input[type="date"]').fill('1984-06-12');
      await formSection.locator('select').selectOption('female');
      await typeInto(formSection.getByPlaceholder('e.g. EXT-10492'), `MRN-${Date.now().toString().slice(-6)}`);

      await formSection.getByRole('button', { name: 'Register Patient' }).click();
      await page.getByRole('heading', { name: demoPatientName }).waitFor({ state: 'visible', timeout: 10000 });
      demoPatientUrl = page.url();
      demoPatientId = new URL(demoPatientUrl).pathname.split('/').filter(Boolean).pop();
      await readPause(page, 900);

      // Navigate back to Patients list to demonstrate searching for the patient by name
      await page.getByRole('link', { name: 'Patients', exact: true }).click();
      await page.getByRole('heading', { name: 'Patients' }).waitFor({ state: 'visible', timeout: 10000 });
      const searchInput = page.getByPlaceholder('Search patients by name...');
      await typeInto(searchInput, demoPatientName);
      await page.getByRole('button', { name: 'Search' }).click();
      const matchedRow = page.locator('tbody tr', { hasText: demoPatientName }).first();
      await matchedRow.waitFor({ state: 'visible', timeout: 10000 });
      await readPause(page, 1000);
      await matchedRow.getByRole('button', { name: /Open/i }).click();
      await page.getByRole('heading', { name: demoPatientName }).waitFor({ state: 'visible', timeout: 10000 });
    });
    executedSteps.push('Step 1');

    // 2. Open Documents tab: upload clean lab PDF + noisy lab PNG
    await runStep('Step 2: Upload clean lab PDF and noisy lab PNG', async () => {
      await page.getByRole('tab', { name: 'Documents' }).click();
      await page.getByRole('heading', { name: 'Upload medical document' }).waitFor({ state: 'visible', timeout: 5000 });

      await uploadAndWaitForDone(page, path.join(CONFIG.syntheticDir, 'lab_01.pdf'));
      await uploadAndWaitForDone(page, path.join(CONFIG.syntheticDir, 'lab_02_noisy.png'));

      const docRow = page.locator('tbody tr').last();
      if (await docRow.count()) {
        await smoothScrollTo(page, docRow, 900);
      }
    });
    executedSteps.push('Step 2');

    // 3. Timeline filter & Lab trends chart
    await runStep('Step 3: Filter timeline and inspect Lab trends chart', async () => {
      const timelineTab = page.getByRole('tab', { name: 'Timeline' });
      await smoothScrollTo(page, timelineTab, 600);
      await timelineTab.click();
      const timelineCards = page.locator('article[id^="item-"]');
      await timelineCards.first().waitFor({ state: 'visible', timeout: 10000 });

      await page.getByRole('button', { name: 'lab', exact: true }).click();
      await readPause(page, 1100);
      if ((await timelineCards.count()) > 2) {
        await smoothScrollTo(page, timelineCards.nth(2), 900);
        await smoothScrollTo(page, timelineTab, 650);
      }
      await page.getByRole('button', { name: 'all', exact: true }).click();
      await readPause(page, 1100);

      await page.getByRole('tab', { name: 'Lab trends' }).click();
      const testSelect = page.getByLabel(/Select Lab Test/i);
      await testSelect.waitFor({ state: 'visible', timeout: 10000 });

      // Pick Potassium (2823-3) which spans both dates and includes a red out-of-range reading
      const optionVal = await testSelect.evaluate((sel) => {
        const opts = Array.from(sel.options);
        const match = opts.find((o) => o.value === '2823-3') || opts.find((o) => o.value === '2093-3') || opts[0];
        return match ? match.value : '';
      });
      if (optionVal) {
        await testSelect.selectOption(optionVal);
      }
      const plotEl = page.locator('.js-plotly-plot');
      await plotEl.waitFor({ state: 'visible', timeout: 10000 });
      await smoothScrollTo(page, plotEl, 1400);
    });
    executedSteps.push('Step 3');

    // 4. Alerts: click an alert and show jump to timeline item
    await runStep('Step 4: Click out-of-range alert and jump to timeline item', async () => {
      const alertsSection = page.locator('section', { has: page.getByRole('heading', { name: 'Lab Alerts' }) });
      const firstAlertBtn = alertsSection.locator('button').first();
      await firstAlertBtn.waitFor({ state: 'visible', timeout: 10000 });
      await smoothScrollTo(page, firstAlertBtn, 700);
      await firstAlertBtn.click();

      const highlighted = page.locator('article[id^="item-"].ring-2').first();
      await highlighted.waitFor({ state: 'visible', timeout: 10000 });
      await smoothScrollTo(page, highlighted, 1400);
    });
    executedSteps.push('Step 4');

    // 5. AI Summary (skip cleanly if LLM_API_KEY is not configured)
    if (!llmEnabled) {
      console.log('\n↷ [Step 5 SKIPPED] Generate AI summary skipped because LLM_API_KEY is not configured.');
      skippedSteps.push('Step 5 (LLM_API_KEY not set)');
    } else {
      let llmCallSucceeded = false;
      await runStep('Step 5: Generate AI summary and click citation chip', async () => {
        const genBtn = page.getByRole('button', { name: /Generate summary/i });
        await smoothScrollTo(page, genBtn, 700);
        const summaryRespPromise = page.waitForResponse(
          (resp) => resp.url().includes('/summary') && resp.request().method() === 'POST',
          { timeout: 30000 }
        );
        await genBtn.click();
        const summaryResp = await summaryRespPromise;
        if (!summaryResp.ok()) {
          console.log(`↷ [Step 5 SKIPPED] Backend /summary returned HTTP ${summaryResp.status()} (check LLM_API_KEY / LLM_MODEL in .env and restart backend).`);
          skippedSteps.push(`Step 5 (backend HTTP ${summaryResp.status()})`);
          return;
        }
        const citeBtn = page.getByRole('button', { name: '[cite]' }).first();
        await citeBtn.waitFor({ state: 'visible', timeout: 15000 });
        await smoothScrollTo(page, citeBtn, 1200);
        await citeBtn.click();
        const highlighted = page.locator('article[id^="item-"].ring-2').first();
        await highlighted.waitFor({ state: 'visible', timeout: 10000 });
        await smoothScrollTo(page, highlighted, 1200);
        llmCallSucceeded = true;
      });
      if (llmCallSucceeded) {
        executedSteps.push('Step 5');
      }
    }

    // 6. Prescription and discharge summary upload (skip cleanly if LLM_API_KEY is not configured)
    if (!llmEnabled) {
      console.log('\n↷ [Step 6 SKIPPED] Prescription & discharge summary upload skipped because LLM_API_KEY is not configured.');
      skippedSteps.push('Step 6 (LLM_API_KEY not set)');
    } else {
      await runStep('Step 6: Upload prescription and discharge summary and view meds & diagnoses', async () => {
        const docsTab = page.getByRole('tab', { name: 'Documents' });
        await smoothScrollTo(page, docsTab, 600);
        await docsTab.click();
        await uploadAndWaitForDone(page, path.join(CONFIG.syntheticDir, 'prescription_01.pdf'));
        await uploadAndWaitForDone(page, path.join(CONFIG.syntheticDir, 'discharge_summary_01.pdf'));

        const timelineTab = page.getByRole('tab', { name: 'Timeline' });
        await smoothScrollTo(page, timelineTab, 600);
        await timelineTab.click();
        await page.getByRole('button', { name: 'medication', exact: true }).click();
        await readPause(page, 1200);
        await page.getByRole('button', { name: 'diagnosis', exact: true }).click();
        await readPause(page, 1200);
        await page.getByRole('button', { name: 'all', exact: true }).click();
        await readPause(page, 900);
      });
      executedSteps.push('Step 6');
    }

    // 7. Review queue: open item, show bbox, edit value, save, show Edit history entry
    await runStep('Step 7: Review queue bbox overlay, edit & save, and view Edit history', async () => {
      await page.getByRole('link', { name: /Review queue/i }).click();
      await page.getByRole('heading', { name: 'Review queue' }).waitFor({ state: 'visible', timeout: 10000 });

      const queueButtons = page.locator('[aria-label="Unreviewed queue items"] button');
      await queueButtons.first().waitFor({ state: 'visible', timeout: 10000 });

      // Prefer a lab item with a numeric Value input (and pick latest / last or first lab item)
      const labBtnIndex = await queueButtons.evaluateAll((btns) => {
        const idx = btns.findIndex((b) => (b.textContent || '').toLowerCase().includes('lab'));
        return idx >= 0 ? idx : 0;
      });
      await queueButtons.nth(labBtnIndex).click();

      const pageImg = page.locator('img[alt^="Document page"]');
      await pageImg.waitFor({ state: 'visible', timeout: 15000 });
      await page.waitForFunction(() => {
        const img = document.querySelector('img[alt^="Document page"]');
        return img && img.complete && img.naturalWidth > 0;
      }, null, { timeout: 15000 });

      const bboxDiv = page.locator('img[alt^="Document page"] + div');
      if (await bboxDiv.count()) {
        await bboxDiv.waitFor({ state: 'visible', timeout: 5000 });
        await smoothScrollTo(page, bboxDiv, 1300);
      } else {
        await smoothScrollTo(page, pageImg, 1300);
      }

      // Edit the value and save
      const valueInput = page.getByLabel('Value', { exact: true });
      await smoothScrollTo(page, valueInput, 700);
      const oldValStr = await valueInput.inputValue();
      const oldNum = parseFloat(oldValStr);
      const newNum = Number.isFinite(oldNum) ? +(oldNum + 0.1).toFixed(2) : 14.9;
      editedNewValue = String(newNum);

      // Intercept PATCH /items/{id}/review response to capture the exact edited item_id
      const patchPromise = page.waitForResponse(
        (resp) => resp.url().includes('/items/') && resp.url().endsWith('/review') && resp.request().method() === 'PATCH',
        { timeout: 10000 }
      );

      await typeInto(valueInput, editedNewValue);
      const editSaveBtn = page.getByRole('button', { name: 'Edit & Save' });
      await smoothScrollTo(page, editSaveBtn, 600);
      await editSaveBtn.click();

      const patchResp = await patchPromise;
      const patchBody = await patchResp.json();
      editedItemId = patchBody.item_id;
      await page.getByText('Item successfully marked as edited.').waitFor({ state: 'visible', timeout: 10000 });
      await readPause(page, 1200);

      // Navigate to the edited item's patient Timeline to show the Edit history entry
      const targetPatientUrl = patchBody.patient_id
        ? `${CONFIG.frontendUrl}/patients/${patchBody.patient_id}`
        : demoPatientUrl;
      await page.goto(targetPatientUrl, { waitUntil: 'domcontentloaded' });
      const itemCard = editedItemId
        ? page.locator(`#item-${editedItemId}`)
        : page.locator('article[id^="item-"]', { hasText: 'edited' }).first();
      await itemCard.waitFor({ state: 'visible', timeout: 10000 });
      await smoothScrollTo(page, itemCard, 750);
      await itemCard.getByRole('button', { name: 'Edit history' }).click();
      const firstHistoryEntry = itemCard.locator('ul li').first();
      await firstHistoryEntry.waitFor({ state: 'visible', timeout: 10000 });
      await smoothScrollTo(page, firstHistoryEntry, 1400);
    });
    executedSteps.push('Step 7');

    // 8. Admin: Audit log (readable diff) & Users page
    await runStep('Step 8: Sign out, log in as admin, inspect Audit log and Users page', async () => {
      await signOut(page);
      await loginAs(page, CONFIG.credentials.admin.username, CONFIG.credentials.admin.password);
      await page.getByRole('heading', { name: 'Patients' }).waitFor({ state: 'visible', timeout: 10000 });

      await page.getByRole('link', { name: 'Audit log' }).click();
      await page.getByRole('heading', { name: 'Audit Log' }).waitFor({ state: 'visible', timeout: 10000 });
      const auditRows = page.locator('tbody tr');
      await auditRows.first().waitFor({ state: 'visible', timeout: 10000 });
      await readPause(page, 1100);
      const rowCount = await auditRows.count();
      if (rowCount > 5) {
        await smoothScrollTo(page, auditRows.nth(Math.min(rowCount - 1, 8)), 1000);
        await smoothScrollTo(page, auditRows.first(), 1000);
      }

      await page.getByRole('link', { name: 'Users' }).click();
      await page.getByRole('heading', { name: 'User Management' }).waitFor({ state: 'visible', timeout: 10000 });

      const userInput = page.getByLabel(/Username/i);
      const passInput = page.getByLabel(/Password/i);
      const roleSelect = page.getByLabel(/^Role\b/i);

      await typeInto(userInput, patientPortalUsername);
      await typeInto(passInput, patientPortalPassword);
      await roleSelect.selectOption('patient');

      const assocPatientSelect = page.getByLabel(/^Associated Patient/i);
      await assocPatientSelect.waitFor({ state: 'visible', timeout: 10000 });
      await assocPatientSelect.locator(`option[value="${demoPatientId}"]`).waitFor({ state: 'attached', timeout: 10000 });
      await assocPatientSelect.selectOption(demoPatientId);

      const createUserBtn = page.getByRole('button', { name: 'Create User' });
      await smoothScrollTo(page, createUserBtn, 600);
      await createUserBtn.click();

      await page.getByText(`User "${patientPortalUsername}" (patient) created successfully.`).waitFor({ state: 'visible', timeout: 10000 });
      await readPause(page, 1200);
    });
    executedSteps.push('Step 8');

    // 9. Patient user: log into the newly created patient's account and confirm uploaded documents appear
    await runStep('Step 9: Sign out, log in as the patient account, verify uploaded documents & read-only portal', async () => {
      await signOut(page);
      await loginAs(page, patientPortalUsername, patientPortalPassword);
      await page.getByText('Read-only patient view').waitFor({ state: 'visible', timeout: 10000 });
      await page.getByRole('heading', { name: demoPatientName }).waitFor({ state: 'visible', timeout: 10000 });

      // Assert no upload controls and no review queue link
      const reviewLinkCount = await page.getByRole('link', { name: /Review queue/i }).count();
      if (reviewLinkCount !== 0) {
        throw new Error('Patient role should not see Review queue link.');
      }

      // Show extracted items on Timeline for this patient
      const timelineCard = page.locator('article[id^="item-"]').first();
      await timelineCard.waitFor({ state: 'visible', timeout: 10000 });
      await smoothScrollTo(page, timelineCard, 1200);

      // Switch to Documents tab and verify the uploaded documents appear
      const docsTab = page.getByRole('tab', { name: 'Documents' });
      await smoothScrollTo(page, docsTab, 600);
      await docsTab.click();
      const uploadHeadingCount = await page.getByRole('heading', { name: 'Upload medical document' }).count();
      if (uploadHeadingCount !== 0) {
        throw new Error('Patient role should not see Upload medical document control.');
      }

      await page.getByRole('heading', { name: 'Stored Documents' }).waitFor({ state: 'visible', timeout: 10000 });
      const labPdfRow = page.locator('tbody tr', { hasText: 'lab_01.pdf' }).first();
      const noisyImgRow = page.locator('tbody tr', { hasText: 'lab_02_noisy.png' }).first();
      await labPdfRow.waitFor({ state: 'visible', timeout: 10000 });
      await noisyImgRow.waitFor({ state: 'visible', timeout: 10000 });
      await smoothScrollTo(page, noisyImgRow, 1400);
    });
    executedSteps.push('Step 9');

    // 10. Multi-hospital & access requests (skip cleanly if not implemented)
    let hasAccessRequests = false;
    try {
      const probe = await fetch(`${CONFIG.apiBaseUrl}/access-requests/mine`);
      if (probe.status !== 404) {
        hasAccessRequests = true;
      }
    } catch {
      hasAccessRequests = false;
    }

    if (!hasAccessRequests) {
      console.log('\n↷ [Step 10 SKIPPED] Multi-hospital / access-requests endpoints are not present in this build.');
      skippedSteps.push('Step 10 (hospitals and access requests not implemented)');
    } else {
      console.log('\n↷ [Step 10 SKIPPED] Unexpected access-requests route detected without configured demo flow.');
      skippedSteps.push('Step 10');
    }

    const elapsedSec = ((Date.now() - startTime) / 1000).toFixed(1);
    console.log('\n==================================================');
    console.log(`DEMO COMPLETE in ${elapsedSec}s`);
    console.log(`Executed steps: ${executedSteps.join(', ')}`);
    console.log(`Skipped steps:  ${skippedSteps.length ? skippedSteps.join(' | ') : 'None'}`);
    console.log('==================================================');
  } finally {
    await context.close();
    await browser.close();

    if (videoObj) {
      const rawVideoPath = await videoObj.path();
      const namedVideoPath = path.join(CONFIG.outputDir, `demo_${HEADLESS ? 'headless' : 'headed'}_${runSuffix}.webm`);
      if (fs.existsSync(rawVideoPath)) {
        fs.renameSync(rawVideoPath, namedVideoPath);
        console.log(`Saved video recording: ${namedVideoPath}`);
      }
    }
  }
}

main().catch((err) => {
  console.error(`\n✖ DEMO FAILED: ${err.message}`);
  process.exit(1);
});
