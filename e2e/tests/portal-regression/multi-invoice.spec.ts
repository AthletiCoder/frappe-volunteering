import { expect, test, type Page } from "@playwright/test";
import { loginViaAPI } from "../../helpers/auth";
import { PERSONAS } from "../../helpers/personas";
import { withdrawTestExpenseClaim } from "../../helpers/portal-regression";

const API = "volunteering.volunteering.expense_claim_portal.";

async function call(page: Page, method: string, args = {}) {
  return page.evaluate(async ({ method, args }) => {
    const response = await fetch(`/api/method/${method}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Frappe-CSRF-Token": (window as any).csrf_token || "" },
      credentials: "same-origin",
      body: JSON.stringify(args),
    });
    if (!response.ok) throw new Error(`API ${method} failed: ${response.status}`);
    return (await response.json()).message;
  }, { method, args });
}

test.beforeEach(async ({ page, baseURL }) => {
  if (!baseURL || !["127.0.0.1", "localhost", "sevamrita.local"].includes(new URL(baseURL).hostname)) {
    throw new Error("Multi-invoice regression must run against the local demo site only.");
  }
  await loginViaAPI(page.request, PERSONAS.employee.email, PERSONAS.employee.password);
});

test("old links open the unified form and invoice cards retain their values when collapsed", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/volunteering/expense-claim/multiple");
  await expect(page).toHaveURL(/\/volunteering\/expense-claim$/);
  await expect(page.getByRole("heading", { name: "Submit an expense" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Submit multiple invoices" })).toHaveCount(0);
  const first = page.getByRole("button", { name: "Invoice 1", exact: true });
  const second = page.getByRole("button", { name: "Invoice 2", exact: true });
  await expect(first).toHaveAttribute("aria-expanded", "true");
  await page.getByLabel("Supplier / payee").fill("Stationery supplier");
  await page.getByRole("button", { name: "+ Add another invoice" }).click();
  await expect(first).toHaveAttribute("aria-expanded", "false");
  await expect(second).toHaveAttribute("aria-expanded", "true");
  await first.click();
  await expect(second).toHaveAttribute("aria-expanded", "false");
  await expect(page.getByLabel("Supplier / payee").first()).toHaveValue("Stationery supplier");
  await first.click();
  await expect(first).toHaveAttribute("aria-expanded", "false");
  await second.click();
  await page.getByRole("button", { name: "Remove invoice", exact: true }).click();
  await expect(second).toHaveCount(0);
  await expect(first).toHaveAttribute("aria-expanded", "true");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
  await expect(page.getByRole("checkbox", { name: /emergency expenses/i })).toHaveCount(0);
});

test("a saved attempt from the former multi-invoice page retains its request key", async ({ page }) => {
  await page.goto("/volunteering/expense-claim");
  await expect(page.getByRole("button", { name: "Invoice 1", exact: true })).toBeVisible();
  const defaults = await call(page, API + "get_expense_claim_form");
  const project = defaults.projects[0].value;
  const [category] = await call(page, API + "get_project_accounts", { project });
  const method = API + "submit_multi_invoice_expense_claim";
  const key = crypto.randomUUID();
  const invoices = [1, 2].map(number => ({
    invoice_date: defaults.expense_date, invoice_number: `RECOVER-${number}`, supplier_name: "Recovery test supplier",
    receipt_filename: "saved.png", receipt_content: "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9ZlVAAAAAASUVORK5CYII=",
    items: [{ account: category.value, description: `Saved line ${number}`, amount: 50 }],
  }));
  const context = { project, reimbursement_source: "PERSONAL", employee_advance: "" };
  const payload = { ...context, invoices };
  const draft = { ...context, claimant: "", invoices: invoices.map((invoice, index) => ({
    ...invoice, key: index * 2 + 1, items: [{ ...invoice.items[0], key: index * 2 + 2 }],
  })) };
  await page.evaluate(async ({ slot, record }) => {
    const db = await new Promise<IDBDatabase>((resolve, reject) => {
      const open = indexedDB.open("sf-expense-submissions", 1);
      open.onsuccess = () => resolve(open.result);
      open.onerror = () => reject(open.error);
    });
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction("attempts", "readwrite");
      tx.objectStore("attempts").put(record, slot);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
    db.close();
  }, { slot: `${defaults.employee}:multiple`, record: { key, method, args: { payload }, draft } });
  await page.route(`**/api/method/${method}`, async route => {
    expect(route.request().postDataJSON()).toEqual({ payload, request_key: key });
    await route.fulfill({ json: { message: { total: 100, claims: [{ name: "RECOVERED-1", total: 50 }, { name: "RECOVERED-2", total: 50 }] } } });
  });
  await page.goto("/volunteering/expense-claim/multiple");
  await expect(page.getByRole("button", { name: "Invoice 2", exact: true })).toBeVisible();
  await expect(page.getByLabel("Description and business purpose *").first()).toHaveValue("Saved line 1");
  await page.getByRole("button", { name: "Retry saved submission" }).click();
  await expect(page.getByRole("heading", { name: "Sent for receipt review" })).toBeVisible();
});

test("two invoice dates create two separately dated claims with one submission ID", async ({ page }) => {
  test.skip(process.env.E2E_MULTI_INVOICE_WRITES !== "1", "Opt-in local accounting write.");
  await page.goto("/volunteering/expense-claim");
  await expect(page.getByRole("heading", { name: "Submit an expense" })).toBeVisible();
  const defaults = await call(page, API + "get_expense_claim_form");
  expect(defaults.projects.length).toBeGreaterThan(0);
  const project = defaults.projects[0].value;
  const accounts = await call(page, API + "get_project_accounts", { project });
  expect(accounts.length).toBeGreaterThan(0);
  await page.getByRole("combobox", { name: "Project *", exact: true }).selectOption(project);
  const today = defaults.expense_date;
  const prior = new Date(`${today}T12:00:00Z`);
  prior.setUTCDate(prior.getUTCDate() - 1);
  const yesterday = prior.toISOString().slice(0, 10);
  const file = {
    name: "local-test-bill.png",
    mimeType: "image/png",
    buffer: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9ZlVAAAAAASUVORK5CYII=", "base64"),
  };
  const amounts = [10000, 12000];
  await page.getByRole("button", { name: "+ Add another invoice" }).click();
  // Submitting with a required field in a closed invoice opens that invoice.
  await page.getByRole("button", { name: "Submit all invoices for review" }).click();
  await expect(page.getByRole("button", { name: "Invoice 1", exact: true })).toHaveAttribute("aria-expanded", "true");
  for (const [index, date] of [yesterday, today].entries()) {
    const invoice = page.getByRole("article", { name: `Invoice ${index + 1}`, exact: true });
    if (index) await invoice.getByRole("button", { name: `Invoice ${index + 1}`, exact: true }).click();
    await invoice.getByLabel("Date shown on invoice / bill *").fill(date);
    await invoice.getByLabel("Receipt / invoice number").fill(`LOCAL-MULTI-${Date.now()}-${index + 1}`);
    await invoice.getByLabel("Supplier / payee").fill("Local regression supplier");
    await invoice.getByLabel("Receipt evidence *").setInputFiles(file);
    const category = invoice.getByRole("combobox", { name: "Project expense category *" });
    await category.click();
    await invoice.getByRole("listbox", { name: "Project expense category *" }).getByRole("option").first().click();
    await invoice.getByLabel(/Amount \(/).fill(String(amounts[index]));
    await invoice.getByLabel("Description and business purpose *").fill("Fictional local regression expense");
  }
  await page.getByRole("button", { name: "Submit all invoices for review" }).click();
  await expect(page.getByRole("heading", { name: "Sent for receipt review" })).toBeVisible();
  const claimLinks = page.locator("main a[href*='expense-claims?claim=']");
  await expect(claimLinks).toHaveCount(2);
  const names = await claimLinks.evaluateAll((links) =>
    links.map((link) => new URL((link as HTMLAnchorElement).href).searchParams.get("claim")!),
  );
  try {
    const history = await call(page, API + "get_my_expense_claims");
    const submitted = history.claims.filter((claim: any) => names.includes(claim.name));
    expect(submitted).toHaveLength(2);
    expect(new Set(submitted.map((claim: any) => claim.expense_submission_id)).size).toBe(1);
    expect(submitted.map((claim: any) => claim.posting_date).sort()).toEqual([yesterday, today].sort());
    expect(submitted.map((claim: any) => claim.claimed_amount).sort((a: number, b: number) => a - b)).toEqual(amounts);
  } finally {
    for (const name of names) await withdrawTestExpenseClaim(page, name);
  }
});
