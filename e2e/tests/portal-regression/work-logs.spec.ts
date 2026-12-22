import { expect, test, type Page } from "@playwright/test";
import { loginViaAPI } from "../../helpers/auth";
import { PERSONAS } from "../../helpers/personas";

test.beforeEach(({ baseURL }) => {
  if (!baseURL || !["localhost", "127.0.0.1"].includes(new URL(baseURL).hostname)) {
    throw new Error("Work log regression tests must run against an isolated local site.");
  }
});

async function workspace(page: Page) {
  return page.evaluate(async () => {
    const response = await fetch("/api/method/volunteering.volunteering.work_log_portal.get_work_log_calendar", {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-Frappe-CSRF-Token": (window as any).csrf_token || "" },
      body: "{}",
    });
    if (!response.ok) throw new Error("Could not load work log workspace.");
    return (await response.json()).message;
  });
}

test("Track work opens the monthly calendar for logging work and viewing past entries", async ({ page }) => {
  await loginViaAPI(page.request, PERSONAS.employee.email, PERSONAS.employee.password);
  await page.goto("/volunteering/home");
  const trackWork = page.locator('[data-action-id="log_work"]');
  await expect(trackWork.getByRole("link")).toHaveCount(1);
  await trackWork.getByRole("link", { name: /^Track work/ }).click();
  await expect(page).toHaveURL(/\/volunteering\/my-time$/);
  await expect(page.getByRole("heading", { name: "My time", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Log work", exact: true })).toHaveCount(0);
  await expect(page.getByRole("region", { name: "My calendar" })).toBeVisible();
  const calendar = await workspace(page);
  for (const day of calendar.days) {
    const cell = page.locator(`[data-date="${day.date}"]`);
    // Coming days open too, to ask for leave or work from home.
    if (day.status !== "Outside employment") await expect(cell).toBeEnabled();
  }
  await expect(page.getByRole("button", { name: "Next month", exact: true })).toBeEnabled();
  await page.getByRole("button", { name: "Previous month", exact: true }).click();
  await expect(page.getByLabel("Month", { exact: true })).not.toHaveValue(calendar.month);
  await page.getByRole("button", { name: "This month", exact: true }).click();
  await expect(page.getByLabel("Month", { exact: true })).toHaveValue(calendar.month);
  await expect(page.getByRole("button", { name: "Team review", exact: true })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: calendar.calendar_employee.employee_name, exact: true })).toHaveCount(0);
  const emptyDay = calendar.days.find((day: any) => day.can_open && !day.name);
  expect(emptyDay).toBeTruthy();
  await page.locator(`[data-date="${emptyDay.date}"]`).click();
  await expect(page).toHaveURL(url => url.searchParams.get("date") === emptyDay.date);
  await page.getByRole("button", { name: "Log work", exact: true }).click();
  await expect(page.getByLabel("Activity *", { exact: true })).toBeVisible();
  await page.locator(".btn-back").click();
  await expect(page.locator(`[data-date="${emptyDay.date}"]`)).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("region", { name: "My calendar" })).toBeVisible();
});

test("HR opens attendance and work logs for the same employee and date", async ({ page }) => {
  await loginViaAPI(page.request, PERSONAS.employee.email, PERSONAS.employee.password);
  await page.goto("/volunteering/work-logs");
  const logs = await workspace(page);
  await page.context().clearCookies();
  await loginViaAPI(page.request, PERSONAS.hr.email, PERSONAS.hr.password);
  await page.goto("/volunteering/hr-management");
  await page.getByRole("link", { name: "Team time", exact: true }).click();
  await page.getByRole("tab", { name: "Month", exact: true }).click();
  await expect(page.locator(".team-grid")).toBeVisible();
  await page.getByLabel("Employee", { exact: true }).selectOption(logs.calendar_employee.name);
  const calendar = page.locator(".person-grid");
  await expect(calendar).toBeVisible();
  const entry = logs.days.find((day: any) => day.name && day.status === "Draft") ||
    logs.days.find((day: any) => day.can_open && !day.name && !day.logging_off);
  expect(entry).toBeTruthy();
  await calendar.locator(`[data-date="${entry.date}"]`).click();
  await expect(page.getByLabel("Correct attendance to")).toBeVisible();
  await expect(page.getByLabel("Reason for correction")).toBeVisible();
  await page.getByRole("link", { name: entry.name ? "Open work log" : "Add work log", exact: true }).click();
  await expect(page.getByLabel("Work date")).toHaveValue(entry.date);
  await expect(page.getByLabel("HR exception reason")).toBeVisible();
  await page.locator(".btn-back").click();
  await expect(calendar.locator(`[data-date="${entry.date}"]`)).toHaveAttribute("aria-pressed", "true");
  await page.setViewportSize({ width: 390, height: 844 });
  await calendar.locator(`[data-date="${entry.date}"]`).click();
  await expect(page.locator('section[aria-labelledby="team-day"]')).toBeFocused();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("employee draft and submission, manager review, and private notes", async ({ page }) => {
  test.skip(process.env.E2E_WORK_LOG_WRITES !== "1", "Opt-in isolated local work log writes.");
  await loginViaAPI(page.request, PERSONAS.employee.email, PERSONAS.employee.password);
  await page.goto("/volunteering/work-logs");
  const before = await workspace(page);
  const used = new Set(before.days.filter((row: any) => row.name).map((row: any) => row.date));
  const today = new Date(before.today + "T12:00:00");
  let date = "";
  for (let i = 0; i <= 14; i++) {
    const candidate = new Date(today);
    candidate.setDate(candidate.getDate() - i);
    const value = [candidate.getFullYear(), String(candidate.getMonth() + 1).padStart(2, "0"), String(candidate.getDate()).padStart(2, "0")].join("-");
    if (value >= before.earliest_date && !used.has(value)) { date = value; break; }
  }
  expect(date).not.toBe("");
  await page.goto("/volunteering/work-logs?new=1&date=" + date);
  const title = "Portal work log regression " + Date.now();
  await page.getByLabel("Activity *", { exact: true }).fill(title);
  await expect(page.getByLabel("Output link (optional)", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Add output link/ })).toHaveCount(0);
  await page.getByLabel("Details *", { exact: true }).fill("Prepared lesson materials and reviewed the session attendance. https://example.org/lesson-plan");
  await page.getByLabel("Hours", { exact: true }).selectOption("4");
  const activityHeading = await page.getByRole("heading", { name: "Activity 1", exact: true }).boundingBox();
  const timePicker = await page.locator(".worklog-time-picker").first().boundingBox();
  expect(activityHeading).not.toBeNull(); expect(timePicker).not.toBeNull();
  expect(activityHeading!.x + activityHeading!.width).toBeLessThanOrEqual(timePicker!.x + 2);
  expect(Math.abs(activityHeading!.y - timePicker!.y)).toBeLessThan(20);
  await expect(page.getByRole("heading", { name: before.calendar_employee.employee_name, exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "+ Add activity", exact: true }).click();
  await page.getByLabel("Activity *", { exact: true }).nth(1).fill("Coordinate volunteers");
  await page.getByLabel("Details *", { exact: true }).nth(1).fill("Confirmed the volunteer assignments for the next project visit.");
  await page.getByLabel("Hours", { exact: true }).nth(1).selectOption("2");
  await page.getByLabel("Minutes", { exact: true }).nth(1).selectOption("30");
  await page.getByRole("button", { name: "Save draft", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Draft saved");
  await page.reload();
  await expect(page.getByLabel("Activity *", { exact: true }).first()).toHaveValue(title);
  await expect(page.getByLabel("Details *", { exact: true }).first()).toHaveValue("Prepared lesson materials and reviewed the session attendance. https://example.org/lesson-plan");
  await expect(page.getByLabel("Hours", { exact: true }).nth(1)).toHaveValue("2");
  await expect(page.getByLabel("Minutes", { exact: true }).nth(1)).toHaveValue("30");
  page.once("dialog", async dialog => { await dialog.accept(); });
  await page.getByRole("button", { name: "Submit log", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Work log submitted");
  await expect(page.locator(".status").filter({ hasText: "Submitted" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Save draft", exact: true })).toHaveCount(0);
  await expect(page.getByText("2 activities · 6 h 30 min", { exact: true })).toBeVisible();

  await page.context().clearCookies();
  await loginViaAPI(page.request, PERSONAS.manager.email, PERSONAS.manager.password);
  await page.goto(`/volunteering/team-time?view=month&month=${date.slice(0, 7)}`);
  await page.locator(".team-grid").getByRole("button", { name: before.calendar_employee.employee_name, exact: true }).click();
  await page.locator(`.person-day[data-date="${date}"]`).click();
  await page.getByRole("link", { name: "Review work log", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Manager review", exact: true })).toBeVisible();
  await page.getByLabel("Private review notes", { exact: true }).fill("Private manager-only regression note.");
  await page.getByRole("button", { name: "Mark as reviewed", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Work log reviewed");
  await expect(page.locator(".status").filter({ hasText: "Reviewed" })).toBeVisible();

  await page.context().clearCookies();
  await loginViaAPI(page.request, PERSONAS.employee.email, PERSONAS.employee.password);
  await page.goto("/volunteering/work-logs");
  await page.locator(`[data-date="${date}"]`).click();
  await page.getByRole("link", { name: "Open work log", exact: true }).click();
  await expect(page.locator(".status").filter({ hasText: "Reviewed" })).toBeVisible();
  await expect(page.getByText("Private manager-only regression note.")).toHaveCount(0);
});


test("a manager's own logs and their team's time are separate screens", async ({ page }) => {
  await loginViaAPI(page.request, PERSONAS.manager.email, PERSONAS.manager.password);
  await page.goto("/volunteering/work-logs");
  await expect(page.getByRole("heading", { name: "My time", exact: true })).toBeVisible();
  await expect(page.getByRole("region", { name: "My calendar" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Team review", exact: true })).toHaveCount(0);

  // Older links to the team list open Team time.
  await page.goto("/volunteering/work-logs?view=team");
  await expect(page).toHaveURL(/\/team-time\?view=month/);
  await expect(page.getByRole("heading", { name: "Team time", exact: true })).toBeVisible();
  await expect(page.getByLabel("Show", { exact: true })).toHaveCount(0);
  await page.locator(".team-grid .name-cell button").first().click();
  await expect(page.locator(".person-day").first()).toBeVisible();
  const selected = new URL(page.url()).searchParams.get("employee");
  expect(selected).toBeTruthy();
  await page.getByRole("button", { name: "Previous month", exact: true }).click();
  await expect(page).toHaveURL(/month=\d{4}-\d{2}/);
  await expect(page.locator(".person-day").first()).toBeVisible();
  expect(new URL(page.url()).searchParams.get("employee")).toBe(selected);
  await page.getByRole("button", { name: "Show all people", exact: true }).click();
  await expect(page.locator(".team-grid")).toBeVisible();
  expect(new URL(page.url()).searchParams.has("employee")).toBe(false);
});
