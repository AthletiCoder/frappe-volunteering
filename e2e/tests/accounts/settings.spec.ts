import { expect, test } from "@playwright/test";
import {
  cleanupEmployeeAdvances,
  e2eCall,
  getCast,
} from "../../helpers/e2e-api";
import { personaStorage } from "../../helpers/personas";
import { AccountingSettingsPage } from "../../pages/desk/accounting-settings.page";
import { ApprovalLimitsPage } from "../../pages/desk/approval-limits.page";
import { EmployeeAdvanceFormPage } from "../../pages/desk/employee-advance.page";

test.describe("Accounting settings @accounts @ui", () => {
  test.describe("as accounts", () => {
    test.use({ storageState: personaStorage("accounts") });

    test("AC-SET-001 @regression @critical: Accounts Manager edits Expense Claim limits from Home", async ({
      page,
    }) => {
      await page.goto("/volunteering/home");
      const accountsMenu = page.locator('nav[aria-label="Sections"] details').filter({
        hasText: "Expense Claim and advance approval limits",
      });
      await accountsMenu.locator("summary").click();
      await expect(
        accountsMenu.getByRole("link", { name: "Expense Claim and advance approval limits" }),
      ).toBeVisible();
      await accountsMenu.getByRole("link", { name: "Expense Claim and advance approval limits" }).click();
      await expect(
        page.getByRole("heading", { name: "Expense Claim and advance approval limits" }),
      ).toBeVisible();
      const managerLimit = page.getByLabel("Manager Expense Claim limit");
      await expect(managerLimit).toBeVisible();
      const existing = await managerLimit.inputValue();
      await managerLimit.fill(existing || "2000");
      await page
        .getByRole("button", { name: "Save approval limits" })
        .click();
      await expect(page.getByRole("status")).toContainText(
        "Approval limits saved",
      );
    });

    test("AC-SET-003 @regression: Legacy claim caps are hidden and the cash payment limit is editable", async ({
      page,
      request,
    }) => {
      const settings = new AccountingSettingsPage(page);
      await settings.open();
      for (const field of ["vendor_payment_threshold", "monthly_reimbursement_cap"]) {
        await expect(page.locator(`[data-fieldname="${field}"]`)).toBeHidden();
      }
      await settings.setField("cash_payment_limit", 2000);
      const limit = await e2eCall<number>(
        request,
        "get_doc_field",
        {
          doctype: "Volunteering Accounting Settings",
          name: "Volunteering Accounting Settings",
          field: "cash_payment_limit",
        },
        "accounts",
      );
      expect(Number(limit)).toBe(2000);
    });

    test("AC-SET-004 @regression: Cash payment within limit setting saved", async ({
      page,
      request,
    }) => {
      const settings = new AccountingSettingsPage(page);
      await settings.open();
      await settings.setField("cash_payment_limit", 2000);
      const limit = await e2eCall<number>(
        request,
        "get_doc_field",
        {
          doctype: "Volunteering Accounting Settings",
          name: "Volunteering Accounting Settings",
          field: "cash_payment_limit",
        },
        "accounts",
      );
      expect(Number(limit)).toBe(2000);
    });

    test("AC-SET-005 @regression: Advances record an intended project without booking project spend", async ({
      page,
      request,
    }) => {
      const cast = await getCast(request, "accounts");
      const accountsEmp = cast.accounts.employee!;
      await cleanupEmployeeAdvances(request, accountsEmp);

      const advance = new EmployeeAdvanceFormPage(page);
      await advance.openNew();
      await advance.fillAdvance(1000);
      const advanceName = await advance.saveDraft();

      const intendedProject = await e2eCall<string | null>(
        request,
        "get_doc_field",
        {
          doctype: "Employee Advance",
          name: advanceName,
          field: "intended_project",
        },
        "accounts",
      );
      expect(intendedProject).toBeTruthy();
      const accountingProject = await e2eCall<string | null>(
        request,
        "get_doc_field",
        { doctype: "Employee Advance", name: advanceName, field: "project" },
        "accounts",
      );
      expect(accountingProject).toBeFalsy();
      await expect(
        page
          .locator(
            '.form-layout:visible [data-fieldname="project"], .form-page:visible [data-fieldname="project"]',
          )
          .first(),
      ).toBeHidden();
    });
  });

  test.describe("as hr", () => {
    test.use({ storageState: personaStorage("hr") });

    test("AC-SET-002 @regression @critical: HR Manager view-only on limits", async ({
      page,
    }) => {
      const limits = new ApprovalLimitsPage(page);
      await limits.open();
      await expect(
        page.locator('[data-fieldname="designation_limits"]'),
      ).toBeVisible();
      await expect(
        page.getByText(
          "Advance requests and verified Expense Claims start with the immediate reporting manager",
        ),
      ).toBeVisible();
      await limits.expectReadOnly();
    });
  });
});
