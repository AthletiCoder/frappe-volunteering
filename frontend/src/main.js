import "./index.css";
import { createApp } from "vue";
import { createRouter, createWebHistory } from "vue-router";
import { initTheme } from "./lib/theme";
import { movedSetupRoute } from "./lib/hrSetup.js";
import { movedPeopleRoute } from "./lib/people.js";
import { movedTimeRoute } from "./lib/timeRoutes.js";
import { startPortalApp } from "./lib/portalApp.js";
import App from "./App.vue";
import Home from "./views/Home.vue";
const Todos = () => import("./views/Todos.vue");
const Records = () => import("./views/Records.vue");
const BudgetHealth = () => import("./views/BudgetHealth.vue");
const Advances = () => import("./views/Advances.vue");
const AdvanceWorkflow = () => import("./views/AdvanceWorkflow.vue");
const InvoiceGenerator = () => import("./views/InvoiceGenerator.vue");
const ExpenseClaim = () => import("./views/ExpenseClaim.vue");
const ExpenseClaims = () => import("./views/ExpenseClaims.vue");
const ExpenseClaimWorkflow = () => import("./views/ExpenseClaimWorkflow.vue");
const Projects = () => import("./views/Projects.vue");
const ProjectProposalReviews = () => import("./views/ProjectProposalReviews.vue");
const BankAccounts = () => import("./views/BankAccounts.vue");
const PaymentSetup = () => import("./views/PaymentSetup.vue");
const OfficeAddresses = () => import("./views/OfficeAddresses.vue");
const Profile = () => import("./views/Profile.vue");
const ProjectAccountMapping = () => import("./views/ProjectAccountMapping.vue");
const People = () => import("./views/People.vue");
const Payroll = () => import("./views/Payroll.vue");
const SalaryPayments = () => import("./views/SalaryPayments.vue");
const TeamTime = () => import("./views/TeamTime.vue");
const SystemManagement = () => import("./views/SystemManagement.vue");
const ChartOfAccounts = () => import("./views/ChartOfAccounts.vue");
const Donations = () => import("./views/Donations.vue");
const OpeningBalances = () => import("./views/OpeningBalances.vue");
const LegacyTransactions = () => import("./views/LegacyTransactions.vue");
const FiscalYears = () => import("./views/FiscalYears.vue");
const WorkLogs = () => import("./views/WorkLogs.vue");
const MyTime = () => import("./views/MyTime.vue");
const HrSetup = () => import("./views/HrSetup.vue");
const VendorPurchases = () => import("./views/VendorPurchases.vue");
const ApprovalHistory = () => import("./views/ApprovalHistory.vue");
const Collaboration = () => import("./views/Collaboration.vue");
const CampaignDashboard = () => import("./views/CampaignDashboard.vue");

initTheme();

const router = createRouter({
	history: createWebHistory("/volunteering"),
	routes: [
		{ path: "/", redirect: "/home" },
		{ path: "/home", component: Home, name: "Home" },
		{ path: "/collaboration", component: Collaboration, name: "Collaboration" },
		{ path: "/campaign-dashboard", component: CampaignDashboard, name: "CampaignDashboard" },
		{ path: "/vendor-purchases", component: VendorPurchases, name: "VendorPurchases", props: { workspaceView: "requests" }, beforeEnter: to => to.query.view === "payments" ? { path: "/purchase-accounts", query: to.query } : undefined },
		{ path: "/purchase-approvals", component: VendorPurchases, name: "PurchaseApprovals", props: { workspaceView: "approvals" } },
		{ path: "/purchase-accounts", component: VendorPurchases, name: "PurchaseAccounts", props: { workspaceView: "accounts" } },
		{ path: "/approved-requests/:kind(expenses|advances|purchases)", component: ApprovalHistory, name: "ApprovalHistory" },
		{ path: "/donations", component: Donations, name: "Donations" },
		{ path: "/salary-payments", component: SalaryPayments, name: "SalaryPayments" },
		{ path: "/opening-balances", component: OpeningBalances, name: "OpeningBalances" },
		{ path: "/legacy-transactions", component: LegacyTransactions, name: "LegacyTransactions" },
		{ path: "/fiscal-years", component: FiscalYears, name: "FiscalYears" },
		{ path: "/work-logs", component: WorkLogs, name: "WorkLogs" },
		{ path: "/my-time", component: MyTime, name: "MyTime" },
		{ path: "/time-leave", redirect: to => movedTimeRoute(to) || movedSetupRoute(to) },
		{ path: "/team-time", component: TeamTime, name: "TeamTime" },
		{ path: "/hr-setup", component: HrSetup, name: "HrSetup" },
		{ path: "/hr-management/payroll", component: Payroll, name: "Payroll" },
		{ path: "/hr-management/missing-work-logs", redirect: { path: "/team-time", query: { view: "month", missing: "1" } } },
		{ path: "/profile", component: Profile, name: "Profile" },
		{ path: "/todos", component: Todos, name: "Todos" },
		{ path: "/records", component: Records, name: "Records" },
		{ path: "/budget-health", component: BudgetHealth, name: "BudgetHealth" },
		{ path: "/advances", component: Advances, name: "Advances" },
		{ path: "/advances/:name", component: Advances, name: "AdvanceDetail" },
		{ path: "/advance-workflow", component: AdvanceWorkflow, name: "AdvanceWorkflow" },
		{ path: "/people/:employee?", component: People, name: "People" },
		// Older addresses open the matching part of People.
		{ path: "/team", redirect: movedPeopleRoute },
		{ path: "/hr-management", redirect: movedPeopleRoute },
		{ path: "/hr-management/leave-taken", redirect: movedPeopleRoute },
		{ path: "/hr-management/attendance", redirect: to => ({ path: "/team-time", query: { ...to.query, view: "month" } }) },
		// Likewise for HR setup.
		{ path: "/hr-management/employee-settings", redirect: movedSetupRoute },
		{ path: "/expense-approval-limits", redirect: movedSetupRoute },
		{
			path: "/system-management",
			component: SystemManagement,
			name: "SystemManagement",
		},
		{
			path: "/chart-of-accounts",
			component: ChartOfAccounts,
			name: "ChartOfAccounts",
		},
		{ path: "/invoice-generator", component: InvoiceGenerator, name: "InvoiceGenerator" },
		{
			path: "/invoice-expense-claim",
			component: ExpenseClaim,
			name: "InvoiceExpenseClaim",
		},
		{ path: "/expense-claim", component: ExpenseClaim, name: "ExpenseClaim" },
		{ path: "/expense-claim/multiple", redirect: to => ({ name: "ExpenseClaim", query: to.query }) },
		{ path: "/expense-claims", component: ExpenseClaims, name: "ExpenseClaims" },
		{
			path: "/expense-claim-workflow",
			component: ExpenseClaimWorkflow,
			name: "ExpenseClaimWorkflow",
		},
		{ path: "/bank-account", component: BankAccounts, name: "BankAccounts" },
		{ path: "/payment-setup", component: PaymentSetup, name: "PaymentSetup" },
		{ path: "/office-addresses", component: OfficeAddresses, name: "OfficeAddresses" },
		{ path: "/projects", component: Projects, name: "Projects" },
		{
			path: "/project-proposals/review",
			component: ProjectProposalReviews,
			name: "ProjectProposalReviews",
		},
		{
			path: "/project-account-mapping",
			component: ProjectAccountMapping,
			name: "ProjectAccountMapping",
		},
	],
});

router.beforeEach((to) => movedTimeRoute(to) || movedPeopleRoute(to));

startPortalApp(router);

const root = document.querySelector("#app");

// Stop the browser from stepping a focused number input during wheel scrolling.
root.addEventListener("wheel", (event) => {
	if (!event.ctrlKey && event.target instanceof HTMLInputElement
		&& event.target.type === "number" && event.target.matches(":focus")) {
		event.preventDefault();
	}
}, { capture: true, passive: false });

const app = createApp(App);
app.use(router);
app.mount(root);
