<template>
	<div class="space-y-6 project-workspace">
		<PageHeader :title="pageTitle" :subtitle="pageSubtitle" :eyebrow="pageEyebrow">
			<template #actions>
				<RouterLink to="/home" class="btn-back">Home</RouterLink>
				<button v-if="caps.can_create && !editing" class="btn-primary" @click="create">
					Propose a project
				</button>
				<button v-if="editing" class="btn-secondary" @click="back">
					{{ backLabel }}
				</button>
				<button
					v-if="saved && !requestMode && caps.can_propose_changes"
					class="btn-primary"
					@click="proposeChange"
				>
					Propose changes
				</button>
				<button
					v-if="editing && requestMode && detailEditable"
					class="btn-primary"
					:disabled="busy"
					@click="projectForm?.requestSubmit()"
				>
					{{ saving ? "Saving…" : "Save draft / edits" }}
				</button>
			</template>
		</PageHeader>

		<p v-if="loading" class="text-muted" role="status">Loading projects…</p>
		<div
			v-if="error"
			class="rounded-xl border border-bad bg-bad-soft p-4 text-sm text-bad"
			role="alert"
		>
			{{ error }}
		</div>
		<div
			v-if="notice"
			class="rounded-xl border border-ok bg-ok-soft p-4 text-sm text-ink"
			role="status"
		>
			{{ notice }}
		</div>

		<template v-if="!loading && !editing">
			<nav class="segmented" aria-label="Project workspace views">
				<RouterLink
					:to="{ path: '/projects', query: { view: 'approved' } }"
					:class="listView === 'approved' ? 'btn-primary' : 'btn-secondary'"
					>Approved projects</RouterLink
				>
				<RouterLink
					v-if="caps.can_create"
					:to="{ path: '/projects', query: { view: 'mine' } }"
					:class="listView === 'mine' ? 'btn-primary' : 'btn-secondary'"
					>Your proposals and change requests</RouterLink
				>
				<RouterLink
					v-if="caps.can_manage"
					to="/project-proposals/review"
					class="btn-secondary"
					>Review pending proposals</RouterLink
				>
			</nav>

			<section v-if="listView === 'mine'" class="form-card" aria-labelledby="requests-title">
				<h2 id="requests-title" class="form-title">Requests you submitted</h2>
				<p class="form-hint">
					Continue your drafts and track requests you submitted to a Projects Manager.
					Managers can also propose projects and send them to another manager.
				</p>
				<RequestFilter v-model="requestFilter" />
				<p v-if="!filteredMyRequests.length" class="text-sm text-muted mt-4">
					No matching requests.
				</p>
				<button
					v-for="item in filteredMyRequests"
					:key="item.name"
					class="project-tile block w-full text-left mt-3"
					@click="openRequest(item.name)"
				>
					<span class="project-badge">{{ item.proposal_status }}</span>
					<strong class="block mt-2">{{ item.title }}</strong>
					<span class="text-xs text-muted"
						>{{ item.request_kind }} · Assigned to {{ item.assigned_approver }}</span
					>
				</button>
			</section>

			<section
				v-else-if="listView === 'review' && caps.can_manage"
				class="form-card"
				aria-labelledby="review-requests-title"
			>
				<h2 id="review-requests-title" class="form-title">Approval queue and history</h2>
				<p class="form-hint">
					Every Projects Manager can view these requests. Only the manager selected by
					the proposer can edit, approve, return or reject a pending request.
				</p>
				<RequestFilter v-model="requestFilter" />
				<p v-if="!filteredReviewRequests.length" class="text-sm text-muted mt-4">
					No matching requests from other proposers.
				</p>
				<button
					v-for="item in filteredReviewRequests"
					:key="item.name"
					class="project-tile block w-full text-left mt-3"
					@click="openRequest(item.name)"
				>
					<div class="flex flex-wrap justify-between gap-2">
						<span class="project-badge">{{ item.proposal_status }}</span>
						<span
							v-if="item.assigned_approver === caps.current_user"
							class="project-badge"
							>Assigned to you</span
						>
					</div>
					<strong class="block mt-2">{{ item.title }}</strong>
					<span class="text-xs text-muted"
						>{{ item.request_kind }} · Proposed by {{ item.proposed_by }} · Assigned to
						{{ item.assigned_approver }}</span
					>
				</button>
			</section>

			<template v-else>
				<div class="proj-toolbar">
					<label class="field-label min-w-0 flex-1">Find a project<span class="relative mt-1.5 block"><Icon name="search" size="sm" class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" /><input v-model="search" class="field-input !mt-0 pl-9" placeholder="Search by name, project ID or status" /></span></label>
					<label class="field-label w-full sm:w-56">Project status<select v-model="projectStatusFilter" class="field-input">
							<option value="">All statuses ({{ projects.length }})</option>
							<option v-for="option in statusOptions" :key="option.value" :value="option.value">{{ option.label }} ({{ option.count }})</option>
						</select></label>
					<div class="hidden items-center gap-3 sm:flex sm:pb-0.5">
						<div class="view-toggle" role="group" aria-label="Layout">
							<button type="button" :aria-pressed="projectLayout === 'cards'" title="Cards" @click="setLayout('cards')"><Icon name="grid" size="sm" /><span class="sr-only">Cards</span></button>
							<button type="button" :aria-pressed="projectLayout === 'list'" title="List" @click="setLayout('list')"><Icon name="menu" size="sm" /><span class="sr-only">List</span></button>
						</div>
					</div>
				</div>
				<div class="flex flex-wrap items-center justify-between gap-2">
					<p class="text-sm text-muted"><span class="font-semibold text-ink">{{ filteredProjects.length }} projects</span> · These are approved projects. Open a card to view the effective details.</p>
					<label v-if="caps.can_manage" class="inline-flex items-center gap-2 text-sm"><input v-model="includeRemoved" type="checkbox" @change="load" /> Include removed projects</label>
				</div>
				<div v-if="!filteredProjects.length" class="kit-panel flex flex-col items-center px-6 py-12 text-center">
					<span class="flex h-12 w-12 items-center justify-center rounded-2xl bg-navy-50 text-navy-900"><Icon name="folder" /></span>
					<h2 class="mt-3 text-base font-semibold text-ink">No projects here yet</h2>
					<p class="mt-1 max-w-md text-sm text-muted">
						{{
							caps.can_create
								? "Create a project to define its purpose, people, expense labels and budgets."
								: "Only your own projects and projects you are a member of appear here, unless another role grants wider access."
						}}
					</p>
				</div>
				<div v-else :class="projectLayout === 'list' ? 'kit-panel divide-y divide-line overflow-hidden' : 'grid gap-4 sm:grid-cols-2 xl:grid-cols-3'">
					<button
						v-for="project in filteredProjects"
						:key="project.name"
						type="button"
						:class="projectLayout === 'list' ? 'proj-row group' : 'proj-card group'"
						:style="{ '--tone': statusTone(project).color }"
						@click="open(project.name)"
					>
						<template v-if="projectLayout === 'list'">
							<span class="proj-row__icon"><Icon name="folder" size="sm" /></span>
							<span class="min-w-0 flex-1">
								<span class="block truncate text-sm font-semibold text-ink">{{ project.project_name }}</span>
								<span class="block truncate text-xs text-muted">{{ project.name }} · {{ project.project_owner || "Legacy setup · owner not assigned" }}</span>
							</span>
							<span class="proj-status hidden sm:inline-flex"><span class="proj-status__dot"></span>{{ statusTone(project).label }}</span>
							<span class="hidden w-24 text-right text-xs text-muted md:block">{{ updatedLabel(project.modified) }}</span>
							<span class="text-sm font-semibold text-navy-600">Open project →</span>
						</template>
						<template v-else>
							<span class="flex items-start justify-between gap-3">
								<span class="proj-card__icon"><Icon name="folder" /></span>
								<span class="proj-status"><span class="proj-status__dot"></span>{{ statusTone(project).label }}</span>
							</span>
							<span class="mt-4 block text-xs font-medium tabular-nums text-muted">{{ project.name }}</span>
							<h2 class="mt-1 text-[1.0625rem] font-semibold leading-snug text-ink">{{ project.project_name }}</h2>
							<span class="mt-auto flex items-center gap-2.5 border-t border-line pt-3.5 text-xs text-muted">
								<Avatar :name="project.project_owner || '?'" size="sm" />
								<span class="min-w-0 flex-1 truncate">{{ project.project_owner || "Legacy setup · owner not assigned" }}</span>
								<span v-if="project.modified" class="shrink-0">{{ updatedLabel(project.modified) }}</span>
							</span>
							<span class="proj-card__open">Open project →</span>
						</template>
					</button>
				</div>
			</template>
		</template>

		<form
			v-if="!loading && editing"
			ref="projectForm"
			class="space-y-5"
			@submit.prevent="save"
		>
			<div v-if="requestMode" class="form-card">
				<h2 class="form-title">
					{{ request?.request_kind || (saved ? "Project Change" : "New Project") }} ·
					{{ request?.proposal_status || "Unsaved draft" }}
				</h2>
				<p class="form-hint">
					This is a proposal, not the effective project. Drafts may be saved with
					incomplete planning information; fields marked * become mandatory when you
					submit for approval. Submitted requests are locked for the proposer until
					returned for correction.
				</p>
				<p v-if="request?.stale" class="text-bad text-sm mb-3" role="alert">
					The approved project has changed. A manager must review the current baseline
					before approval.
				</p>
				<label class="field-label"
					>Reason for this proposal / change<textarea
						v-model.trim="reason"
						class="field-input"
						rows="2"
						:disabled="!detailEditable"
					/>
				</label>
			</div>
			<p v-else class="text-sm text-muted">
				Approved details are read-only. Use Propose changes to request an update.
			</p>
			<div
				v-if="saved?.legacy"
				class="rounded-xl border border-warn bg-warn-soft p-4 text-sm text-ink"
			>
				<strong>Existing project — complete the new setup</strong>
				<p class="mt-1">
					Its old records are preserved. Choose the actual owner and participants before
					saving to adopt the new project structure.
				</p>
			</div>
			<div v-if="saved" class="form-card grid sm:grid-cols-2 gap-4">
				<div>
					<span class="text-xs text-muted">Operational status</span>
					<p class="font-semibold mt-1">{{ saved.operational_status }}</p>
				</div>
				<div v-if="showFinance">
					<span class="text-xs text-muted">Financial closure</span>
					<p class="font-semibold mt-1">
						{{
							saved.financial_closed
								? "Closed"
								: "Open · may still have payments to settle"
						}}
					</p>
				</div>
			</div>
			<section
				v-if="saved && showFinance && saved.financial_status"
				class="form-card"
				aria-labelledby="financial-status-title"
			>
				<div class="section-eyebrow">Financial status</div>
				<h2 id="financial-status-title" class="form-title">
					How the budget is being used
				</h2>
				<p class="form-hint">
					Submitted claims reserve budget while they await review and approval. Approval
					moves the sanctioned amount into approved expenditure; it does not reserve it a
					second time.
				</p>
				<div class="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 mt-4">
					<div class="rounded-xl border border-line bg-bg p-4">
						<span class="text-xs text-muted">Approved project budget</span>
						<p class="text-lg font-semibold mt-1">
							{{ currency(saved.financial_status.approved_budget) }}
						</p>
					</div>
					<div class="rounded-xl border border-line bg-bg p-4">
						<span class="text-xs text-muted">Pending commitments</span>
						<p class="text-lg font-semibold mt-1">
							{{ currency(saved.financial_status.pending_commitments) }}
						</p>
						<p class="text-xs text-muted mt-1">
							Claims awaiting approval and active purchase orders
						</p>
					</div>
					<div class="rounded-xl border border-line bg-bg p-4">
						<span class="text-xs text-muted">Approved expenditure</span>
						<p class="text-lg font-semibold mt-1">
							{{ currency(saved.financial_status.approved_expenditure) }}
						</p>
						<p class="text-xs text-muted mt-1">Sanctioned claims and posted supplier bills</p>
					</div>
					<div class="rounded-xl border border-line bg-accent-soft p-4">
						<span class="text-xs text-muted">Available after commitments</span>
						<p
							class="text-lg font-semibold mt-1"
							:class="{
								'text-bad': saved.financial_status.available_after_commitments < 0,
							}"
						>
							{{
								saved.financial_status.has_project_budget
									? currency(saved.financial_status.available_after_commitments)
									: "No ceiling"
							}}
						</p>
					</div>
				</div>
				<div class="grid sm:grid-cols-3 gap-3 mt-3 text-sm">
					<div class="rounded-xl bg-soft px-3 py-2">
						<span class="text-muted">Pending claims</span>
						<strong class="block mt-1">{{
							currency(saved.financial_status.pending_claim_commitments)
						}}</strong>
					</div>
					<div class="rounded-xl bg-soft px-3 py-2">
						<span class="text-muted">Purchase-order commitments</span>
						<strong class="block mt-1">{{
							currency(saved.financial_status.purchase_order_commitments)
						}}</strong>
					</div>
					<div class="rounded-xl bg-soft px-3 py-2">
						<span class="text-muted">Total committed</span>
						<strong class="block mt-1">{{
							currency(saved.financial_status.total_committed)
						}}</strong>
					</div>
				</div>
				<p class="field-help mt-3">
					Draft, rejected and cancelled claims are excluded. Paying an approved claim
					settles the liability but does not record the project expense a second time.
				</p>
			</section>

			<ProjectSpending
				v-if="saved && !requestMode && caps.can_review_spending"
				:key="saved.name"
				:project="saved.name"
				:currency="companyCurrency"
				:start-at="String(route.query.spending || '')"
			/>

			<section class="form-card" aria-labelledby="identity-title">
				<div class="section-eyebrow">01 · Identity and lifecycle</div>
				<h2 id="identity-title" class="form-title">What are we doing?</h2>
				<fieldset :disabled="!detailEditable" class="form-grid">
					<label class="field-label"
						>Project name *<input
							v-model.trim="form.project_name"
							maxlength="140"
							class="field-input"
					/></label>
					<label class="field-label sm:col-span-2"
						>Purpose / scope *<textarea
							v-model.trim="form.project_purpose"
							rows="3"
							maxlength="4000"
							class="field-input"
							placeholder="Why this project exists and what spending belongs to it"
						></textarea>
					</label>
					<label class="field-label"
						>Operational status *<select
							v-model="form.operational_status"
							class="field-input"
						>
							<option v-for="state in states" :key="state">
								{{ state }}
							</option></select
						><span class="field-help"
							>Only Active projects accept new claims. Completion does not settle
							outstanding payments.</span
						></label
					>
					<label class="field-label"
						>Expected start date<input
							v-model="form.expected_start_date"
							type="date"
							class="field-input"
					/></label>
					<label class="field-label"
						>Expected end date<input
							v-model="form.expected_end_date"
							type="date"
							:min="form.expected_start_date || undefined"
							class="field-input"
					/></label>
				</fieldset>
			</section>

			<section class="form-card" aria-labelledby="people-title">
				<div class="section-eyebrow">02 · People and delivery</div>
				<h2 id="people-title" class="form-title">Who owns it? Who takes part?</h2>
				<p class="form-hint">
					Membership allows work and claims against this project. It does not grant
					expense approval or Accounts User rights.
				</p>
				<label class="field-label"
					>Project owner *<select
						v-model="form.project_owner"
						class="field-input"
						:disabled="!detailEditable"
					>
						<option value="">Choose one owner</option>
						<option v-for="user in peopleOptions" :key="user.name" :value="user.name">
							{{ user.full_name }} · {{ user.name }}
						</option>
					</select></label
				>
				<div class="mt-4">
					<div class="flex justify-between gap-3 text-sm mb-2">
						<span class="font-semibold">Selected participants *</span
						><span class="text-muted">{{ form.participants.length }} selected</span>
					</div>
					<input
						v-if="detailEditable"
						v-model="peopleSearch"
						aria-label="Find participants"
						class="field-input mb-2"
						placeholder="Find a colleague by name or email"
					/>
					<div
						class="rounded-xl border border-line divide-y divide-line max-h-60 overflow-y-auto"
					>
						<label
							v-for="user in filteredPeople"
							:key="user.name"
							class="flex items-center gap-3 px-3 py-2.5 cursor-pointer text-sm"
						>
							<input
								v-model="form.participants"
								type="checkbox"
								:value="user.name"
								:disabled="!detailEditable"
								:aria-label="`Add participant ${user.name}`"
							/>
							<span
								><strong class="block font-medium">{{ user.full_name }}</strong
								><span class="text-xs text-muted">{{ user.name }}</span></span
							>
						</label>
					</div>
				</div>
				<p class="field-help mt-3">
					Every listed member can view the project's basic details and submit bills. Only
					the project owner, Projects Managers, Accounts Managers and Administrator can
					see financial details.
				</p>
				<label class="field-label mt-4"
					>Expected outcomes / deliverables<textarea
						v-model.trim="form.project_outcomes"
						rows="3"
						maxlength="4000"
						class="field-input"
						:disabled="!detailEditable"
						placeholder="What should be delivered? How will we know it is complete?"
					></textarea>
				</label>
			</section>

			<section v-if="showFinance" class="form-card" aria-labelledby="budget-title">
				<div class="section-eyebrow">03 · Expense break up</div>
				<h2 id="budget-title" class="form-title">Where can spending go?</h2>
				<p class="form-hint">
					Enter the project's expense break up in plain language. Project and break-up
					budget controls are independent. After project approval, an Accounts Manager
					may suggest one or more ledger accounts for each label. Employees see labels,
					not ledger accounts or balances.
				</p>
				<p
					v-if="saved && !budgetEditable"
					class="rounded-xl bg-soft text-sm px-3 py-2 mb-4"
				>
					Financial changes require an approved project change request.
				</p>
				<div v-if="saved && !request" class="rounded-xl bg-soft text-sm px-3 py-2 mb-4">
					{{
						saved.mapping_ready
							? "All active expense labels have account suggestions."
							: "Some labels have no account suggestion; claims can still be raised and Accounts will classify them before posting."
					}}
					<RouterLink
						v-if="saved.can_map_accounts"
						:to="{ path: '/project-account-mapping', query: { project: saved.name } }"
						class="underline ml-2"
						>Manage account suggestions</RouterLink
					>
				</div>
				<fieldset :disabled="!budgetEditable" class="form-grid">
					<label class="field-label sm:col-span-2"
						>Default cost centre *<select
							v-model="form.cost_center"
							class="field-input"
						>
							<option value="">Choose a cost centre</option>
							<option
								v-for="centre in companyCentres"
								:key="centre.name"
								:value="centre.name"
							>
								{{ centre.name }}
							</option></select
						><span class="field-help"
							>Choose a leaf from the Chart of Cost Centres. Several projects can
							share one.</span
						></label
					>
					<label class="field-label"
						>Overall project budget control *<select
							v-model="form.project_budget_control"
							class="field-input"
						>
							<option v-for="mode in modes" :key="mode">{{ mode }}</option>
						</select></label
					>
					<label class="field-label"
						>Total approved budget ({{ companyCurrency }})<input
							v-model.number="form.total_approved_budget"
							type="number"
							min="0"
							step="0.01"
							class="field-input"
					/></label>
					<label class="field-label sm:col-span-2"
						>Expense break-up budget control *<select
							v-model="form.account_budget_control"
							class="field-input"
						>
							<option v-for="mode in modes" :key="mode">{{ mode }}</option>
						</select></label
					>
					<label class="field-label sm:col-span-2"
						>Budget period *<select
							:value="form.budget_period"
							class="field-input"
							@change="changePeriod($event.target.value)"
						>
							<option v-for="option in PERIOD_OPTIONS" :key="option" :value="option">
								{{ periodName(option) }}
							</option></select
						><span class="field-help">{{ periodHelp }}</span></label
					>
					<BudgetDates
						v-if="customDates"
						v-model="ranges"
						class="sm:col-span-2"
						:problem="rangeProblem(ranges)"
						:disabled="!budgetEditable"
						@remove="removeRange"
					/>
				</fieldset>
				<div class="grid sm:grid-cols-3 gap-2 my-4">
					<div
						v-for="mode in modeHints"
						:key="mode.title"
						class="rounded-xl bg-bg border border-line p-3 text-xs"
					>
						<strong>{{ mode.title }}</strong>
						<p class="text-muted mt-1 leading-relaxed">{{ mode.hint }}</p>
					</div>
				</div>
				<div class="flex justify-between gap-3 items-center mb-3">
					<h3 class="text-sm font-semibold">Expense break up *</h3>
					<button
						v-if="budgetEditable"
						type="button"
						class="btn-secondary text-sm"
						:disabled="
							form.account_budgets.length +
								(breakupRemainder > 0 || othersBudgetKey ? 1 : 0) >=
							100
						"
						@click="addAccount"
					>
						Add label
					</button>
				</div>
				<div class="space-y-3">
					<fieldset
						v-for="(row, index) in form.account_budgets"
						:key="row.key"
						:disabled="!budgetEditable"
						class="rounded-xl border border-line bg-bg p-3"
					>
						<div class="flex justify-between items-center mb-3">
							<strong class="text-xs text-muted">Label {{ index + 1 }}</strong
							><button
								v-if="budgetEditable"
								type="button"
								class="text-xs text-bad"
								@click="form.account_budgets.splice(index, 1)"
							>
								Remove
							</button>
						</div>
						<div class="form-grid">
							<label class="field-label"
								>Expense break-up label *<input
									v-model.trim="row.employee_label"
									maxlength="140"
									class="field-input"
									list="approved-expense-breakup-labels"
									placeholder="Plain-language name shown to employees" /><datalist
									id="approved-expense-breakup-labels"
								>
									<option
										v-for="label in options.expense_breakup_labels"
										:key="label"
										:value="label"
									/></datalist
							></label>
							<label
								v-if="!periodic && row.approved_amount !== undefined"
								class="field-label"
								>Budget allocation ({{ companyCurrency }})<input
									v-model.number="row.approved_amount"
									type="number"
									min="0"
									step="0.01"
									class="field-input"
								/><span class="field-help"
									>Optional when break-up control is No Control.</span
								></label
							>
							<label class="flex items-center gap-2 text-sm sm:pt-6"
								><input v-model="row.is_active" type="checkbox" /> Available for
								employee claims</label
							>
						</div>
						<div v-if="periodic" class="mt-3">
							<BudgetPeriodEditor
								v-model="row.periods"
								:period="form.budget_period"
								:years="customDates ? [] : budgetYearList"
								:ranges="ranges"
								:from="form.expected_start_date || ''"
								:to="form.expected_end_date || ''"
								:open-year="currentYear"
								:disabled="!budgetEditable"
								:currency="currency"
							/>
							<p class="text-sm mt-3">
								Total for this label:
								<strong>{{ currency(rowAmount(row)) }}</strong>
							</p>
							<p
								v-for="(amount, start) in row.carried || {}"
								:key="start"
								class="field-help mt-1"
							>
								Plus {{ currency(amount) }} unspent money carried over into
								{{ yearLabel(yearStart(start)) }}.
							</p>
						</div>
					</fieldset>
					<div
						v-if="periodic && !customDates && budgetEditable"
						class="flex flex-wrap items-center gap-3 text-sm"
					>
						<button type="button" class="btn-secondary text-sm" @click="addYear">
							Add {{ yearLabel(addMonths(budgetYearList.at(-1), 12)) }}
						</button>
					</div>
					<div
						v-if="periodic"
						class="rounded-xl border border-line bg-accent-soft p-3 text-sm space-y-1"
					>
						<template v-if="customDates">
							<div
								v-for="range in ranges"
								:key="range.id"
								class="flex justify-between gap-3"
							>
								<span>{{ rangeLabel(range.from, range.to) }}, all labels</span>
								<strong>{{ currency(rangeAllotted(range)) }}</strong>
							</div>
						</template>
						<template v-else>
							<div
								v-for="year in budgetYearList"
								:key="year"
								class="flex justify-between gap-3"
							>
								<span>{{ yearLabel(year) }}, all labels</span>
								<strong>{{ currency(yearAllotted(year)) }}</strong>
							</div>
						</template>
						<div class="flex justify-between gap-3">
							<span>Not yet allotted to a period</span>
							<strong>{{ currency(breakupRemainder) }}</strong>
						</div>
						<p v-if="breakupRemainder > 0" class="field-help">
							Employees cannot claim this money until you allot it to a label and
							period.
						</p>
					</div>
					<fieldset
						v-else-if="breakupRemainder > 0 || othersBudgetKey"
						disabled
						class="rounded-xl border border-line bg-accent-soft p-3"
					>
						<div class="flex justify-between items-center mb-3">
							<strong class="text-xs text-muted">Automatic remainder</strong>
							<span class="text-xs text-muted">Managed by the system</span>
						</div>
						<div class="form-grid">
							<label class="field-label"
								>Expense break-up label<input value="Others" class="field-input"
							/></label>
							<label class="field-label"
								>Budget allocation ({{ companyCurrency }})<input
									:value="breakupRemainder"
									class="field-input"
							/></label>
						</div>
					</fieldset>
				</div>
				<p v-if="breakupOverBy > 0" class="text-sm text-bad mt-3" role="alert">
					Expense break up exceeds the total project budget by
					{{ currency(breakupOverBy) }}.
				</p>
				<p v-else-if="!periodic" class="field-help mt-3">
					Expense break up total: {{ currency(allocatedTotal) }}. Any unallocated amount
					is automatically recorded as Others.
				</p>
				<label v-if="false" class="field-label mt-4"
					>Reason for financial setup changes<textarea
						v-model.trim="form.revision_reason"
						rows="2"
						maxlength="2000"
						class="field-input"
						placeholder="Explain any changes to limits, expense labels, cost centre or financial closure"
					></textarea>
				</label>
			</section>
			<section v-if="!showFinance" class="form-card">
				<h2 class="form-title">Expense break up for your bills</h2>
				<p class="form-hint">
					Only approved labels are shown, not budgets or ledger balances.
				</p>
				<p
					v-for="row in saved?.permitted_accounts || []"
					:key="row.budget_key"
					class="text-sm mt-2"
				>
					{{ row.employee_label
					}}<span v-if="!row.mapped" class="text-muted">
						· Account will be selected before posting</span
					>
				</p>
			</section>

			<section class="form-card">
				<h2 class="form-title">Supporting records</h2>
				<p class="form-hint">
					Project plans, approved budgets and other supporting documents. Expense
					receipts still belong on the individual claim.
				</p>
				<ul v-if="attachments.length" class="space-y-2 text-sm mb-4">
					<li v-for="file in attachments" :key="file.name">
						<a
							:href="file.file_url"
							target="_blank"
							rel="noopener"
							class="text-accent underline"
							>{{ file.file_name }}</a
						><span class="document-access-badge ml-2">
							{{
								file.project_visibility
									? `${file.project_visibility} access`
									: "Access not recorded"
							}}
						</span>
						<span class="text-xs text-muted ml-2">Private file</span>
					</li>
				</ul>
				<label v-if="requestMode && detailEditable" class="field-label"
					>Document visibility<select v-model="documentVisibility" class="field-input">
						<option>Basic</option>
						<option>Financial</option>
					</select></label
				>
				<label v-if="requestMode && detailEditable" class="field-label"
					>Add a supporting document<input
						type="file"
						class="field-input"
						:disabled="uploading"
						@change="upload"
					/><span class="field-help"
						>Private evidence on this request; published to the project only after
						approval, up to 10 MB. Selecting the first file automatically saves the
						draft.</span
					></label
				>
			</section>

			<section class="rounded-2xl border border-line bg-accent-soft p-5">
				<h2 class="form-title">Financial responsibilities stay company-wide</h2>
				<div class="grid sm:grid-cols-3 gap-4 text-sm">
					<div>
						<strong>Receipt reviewer</strong>
						<p class="text-muted mt-1">Verifies evidence or requests corrections.</p>
					</div>
					<div>
						<strong>Assigned expense approver</strong>
						<p class="text-muted mt-1">
							Uses the employee hierarchy and grade limits. Project ownership is not
							approval authority.
						</p>
					</div>
					<div>
						<strong>Accounts team</strong>
						<p class="text-muted mt-1">
							Settles approved, verified claims from a cash/bank ledger and clears
							the employee payable.
						</p>
					</div>
				</div>
			</section>

			<details class="form-card">
				<summary class="cursor-pointer font-semibold">
					Optional project organisation
				</summary>
				<fieldset :disabled="!detailEditable" class="form-grid mt-4">
					<label class="field-label"
						>Project type<select v-model="form.project_type" class="field-input">
							<option value="">No type</option>
							<option v-for="type in options.project_types" :key="type">
								{{ type }}
							</option>
						</select></label
					><label class="field-label"
						>Priority<select v-model="form.priority" class="field-input">
							<option>Low</option>
							<option>Medium</option>
							<option>High</option>
						</select></label
					>
				</fieldset>
				<p v-if="saved" class="field-help mt-4">
					Milestones, tasks and progress tracking remain available in
					<a
						:href="`/desk/project/${encodeURIComponent(saved.name)}`"
						class="text-accent underline"
						>the detailed Desk view</a
					>.
				</p>
			</details>

			<section v-if="saved && showFinance" class="form-card">
				<h2 class="form-title">Financial closure</h2>
				<label class="flex gap-3 items-start text-sm"
					><input
						v-model="form.financial_closed"
						type="checkbox"
						class="mt-1"
						:disabled="!budgetEditable"
					/><span
						>Financially close this project<span class="block text-muted mt-1"
							>Close only after pending claims, purchase orders and outstanding
							invoices are settled or closed. A recorded reason is required; this is
							separate from operational completion.</span
						></span
					></label
				>
			</section>

			<details v-if="saved?.revisions.length" class="form-card">
				<summary class="cursor-pointer font-semibold">
					Budget and mapping revision history · {{ saved.revisions.length }}
				</summary>
				<div class="space-y-4 mt-4">
					<article
						v-for="revision in saved.revisions"
						:key="revision.changed_on"
						class="border-t border-line pt-4 text-sm"
					>
						<p class="font-semibold">{{ revision.reason }}</p>
						<p class="text-xs text-muted mt-1">
							{{ revision.changed_by }} · {{ revision.changed_on }}
						</p>
						<div class="grid sm:grid-cols-2 gap-3 mt-3">
							<div class="rounded-xl bg-bg p-3">
								<span class="text-xs font-semibold text-muted">Before</span>
								<pre class="revision-values">{{
									revisionText(revision.before_values)
								}}</pre>
							</div>
							<div class="rounded-xl bg-bg p-3">
								<span class="text-xs font-semibold text-muted">After</span>
								<pre class="revision-values">{{
									revisionText(revision.after_values)
								}}</pre>
							</div>
						</div>
					</article>
				</div>
			</details>
			<details v-if="request?.events.length" class="form-card" open>
				<summary class="cursor-pointer font-semibold">Proposal review history</summary>
				<article
					v-for="(event, index) in request.events"
					:key="index"
					class="border-t border-line pt-3 mt-3 text-sm"
				>
					<strong>{{ event.action }}</strong>
					<p class="text-xs text-muted">{{ event.actor }} · {{ event.acted_on }}</p>
					<p class="mt-2 whitespace-pre-wrap">{{ event.comment }}</p>
					<details v-if="Object.keys(event.after).length">
						<summary class="cursor-pointer text-xs mt-2">Recorded details</summary>
						<div class="form-grid">
							<pre class="revision-values">{{
								JSON.stringify(event.before, null, 2)
							}}</pre>
							<pre class="revision-values">{{
								JSON.stringify(event.after, null, 2)
							}}</pre>
						</div>
					</details>
				</article>
			</details>
			<section v-if="saved && !requestMode && caps.can_manage" class="form-card">
				<h2 class="form-title">Remove an unused project</h2>
				<p class="form-hint">
					Only projects without financial records can be removed. The approval history is
					retained and removal is recoverable.
				</p>
				<label class="field-label"
					>Removal reason<input v-model.trim="comments" class="field-input" /></label
				><button
					type="button"
					class="btn-secondary text-bad mt-3"
					:disabled="busy"
					@click="removeProject"
				>
					Remove unused project
				</button>
			</section>

			<div v-if="detailEditable || budgetEditable" class="project-save-bar">
				<p class="text-xs text-muted">
					{{
						saved
							? "Pending changes leave the approved project unchanged."
							: "Saves a proposal—not an active project or payment."
					}}
				</p>
				<button class="btn-primary px-5 py-2.5 shrink-0" type="submit" :disabled="busy">
					{{ saving ? "Saving…" : "Save draft / edits" }}
				</button>
			</div>

			<section v-if="requestMode" class="form-card" aria-labelledby="proposal-action-title">
				<h2 id="proposal-action-title" class="form-title">{{ proposalActionTitle }}</h2>
				<p class="form-hint">
					Review the complete proposal above before choosing its reviewer, submitting it,
					or recording a decision.
				</p>
				<label class="field-label"
					>Assigned Projects Manager *<select
						v-model="assignedApprover"
						class="field-input"
						:disabled="Boolean(request) && !request.can_submit"
					>
						<option value="">Choose one manager</option>
						<option
							v-for="manager in managerOptions"
							:key="manager.name"
							:value="manager.name"
						>
							{{ manager.full_name }} · {{ manager.name }}
						</option>
					</select>
					<span class="field-help"
						>All Projects Managers can view the proposal. Only this manager can edit it
						while pending or approve, return or reject it.</span
					></label
				>

				<div v-if="request?.can_review" class="mt-5 space-y-4">
					<details>
						<summary class="cursor-pointer font-semibold">
							Compare approved details with requested changes
						</summary>
						<div class="form-grid mt-3">
							<pre class="revision-values">
Approved: {{ JSON.stringify(request.current, null, 2) }}</pre>
							<pre class="revision-values">
Requested patch: {{ JSON.stringify(request.data, null, 2) }}</pre>
						</div>
					</details>
					<label class="field-label"
						>Review comments<textarea
							v-model.trim="comments"
							class="field-input"
							rows="2"
							placeholder="Required for return, rejection or refreshing a stale baseline"
						/>
					</label>
					<div class="flex flex-wrap gap-2">
						<button
							type="button"
							class="btn-primary"
							:disabled="busy || request.stale"
							@click="decide('approve')"
						>
							{{ changed ? "Approve with my edits" : "Approve proposal" }}</button
						><button
							type="button"
							class="btn-secondary"
							:disabled="busy"
							@click="decide('return')"
						>
							Return for correction</button
						><button
							type="button"
							class="btn-secondary text-bad"
							:disabled="busy"
							@click="decide('reject')"
						>
							Reject proposal</button
						><button
							v-if="request.stale"
							type="button"
							class="btn-secondary"
							:disabled="busy"
							@click="decide('rebase')"
						>
							Refresh approved baseline
						</button>
					</div>
				</div>
				<div
					v-else-if="request?.can_submit || request?.can_withdraw"
					class="flex flex-wrap gap-2 mt-5"
				>
					<button
						v-if="request?.can_submit"
						type="button"
						class="btn-primary"
						:disabled="busy"
						@click="submitRequest"
					>
						Submit for project approval</button
					><button
						v-if="request?.can_withdraw"
						type="button"
						class="btn-secondary"
						:disabled="busy"
						@click="withdraw"
					>
						Withdraw draft
					</button>
				</div>
				<RouterLink
					v-if="request?.proposal_status === 'Approved'"
					:to="{ path: '/projects', query: { project: request.project } }"
					class="text-accent underline inline-block mt-4"
					>Open approved project</RouterLink
				>
			</section>
		</form>
	</div>
</template>

<script setup>
import { computed, defineComponent, h, onMounted, reactive, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import PageHeader from "../components/PageHeader.vue";
import ProjectSpending from "../components/ProjectSpending.vue";
import Avatar from "../components/Avatar.vue";
import Icon from "../components/Icon.vue";
import {
	activePeriods,
	addMonths,
	budgetYears,
	cleanPeriods,
	convertPeriods,
	CUSTOM,
	customFrom,
	customTo,
	isPeriodic,
	periodLabel,
	periodName,
	PERIOD_OPTIONS,
	periodsTotal,
	rangeAmounts,
	rangeLabel,
	rangeProblem,
	rangesOf,
	WHOLE_PROJECT,
	yearLabel,
	yearStart,
} from "../lib/budgetPeriods";
import BudgetDates from "../components/BudgetDates.vue";
import BudgetPeriodEditor from "../components/BudgetPeriodEditor.vue";
import { call } from "../lib/frappe";
import { loadHomePayload } from "../lib/home";

const method = "volunteering.volunteering.project_workspace.";
const proposalMethod = "volunteering.volunteering.project_proposals.";
const request = ref(null),
	requests = ref([]),
	requestFilter = ref(""),
	requestMode = ref(false),
	includeRemoved = ref(false);
const projectStatusFilter = ref("");
const STATUS_TONES = {
	Active: { label: "Running", color: "var(--ok)" },
	Planned: { label: "Planned", color: "var(--navy-600)" },
	"On Hold": { label: "On hold", color: "var(--warn)" },
	Completed: { label: "Completed", color: "#5b6779" },
	Cancelled: { label: "Cancelled", color: "var(--bad)" },
};
function statusTone(project) {
	const status = project.operational_status || project.status;
	return STATUS_TONES[status] || { label: status || "Unknown", color: "var(--muted)" };
}
function updatedLabel(value) {
	if (!value) return "";
	const time = new Date(String(value).replace(" ", "T")).getTime();
	if (Number.isNaN(time)) return "";
	const days = Math.floor((Date.now() - time) / 86400000);
	if (days <= 0) return "Updated today";
	if (days === 1) return "Updated yesterday";
	if (days < 30) return `Updated ${days} days ago`;
	const months = Math.round(days / 30);
	return months < 12 ? `Updated ${months} mo ago` : `Updated ${Math.round(months / 12)} yr ago`;
}
const LAYOUT_KEY = "volunteering.projects.layout";
const projectLayout = ref((() => { try { return localStorage.getItem(LAYOUT_KEY) === "list" ? "list" : "cards"; } catch { return "cards"; } })());
function setLayout(value) {
	projectLayout.value = value;
	try { localStorage.setItem(LAYOUT_KEY, value); } catch { /* storage unavailable */ }
}
const reason = ref(""),
	comments = ref(""),
	documentVisibility = ref("Basic");
const assignedApprover = ref("");
const othersBudgetKey = ref("");
const baseline = ref({});
const route = useRoute(),
	router = useRouter();
const loading = ref(true),
	editing = ref(false),
	saving = ref(false),
	uploading = ref(false);
const error = ref(""),
	notice = ref(""),
	search = ref(""),
	peopleSearch = ref("");
const projects = ref([]),
	saved = ref(null),
	caps = ref({});
const options = ref({
	users: [],
	companies: [],
	cost_centres: [],
	expense_accounts: [],
	project_managers: [],
	expense_breakup_labels: [],
	project_types: [],
});
const modes = ["No Control", "Warn Only", "Strict"],
	states = ["Planned", "Active", "On Hold", "Completed", "Cancelled"];
const modeHints = [
	{ title: "No Control", hint: "Track spending without enforcing amount limits." },
	{ title: "Warn Only", hint: "Show an overrun warning; allow approval to continue." },
	{
		title: "Strict",
		hint: "Block approval until revised or explicitly overridden by authorised financial authority.",
	},
];
const form = reactive({});
const projectForm = ref(null);
let rowKey = 0;
const RequestFilter = defineComponent({
	props: { modelValue: { type: String, default: "" } },
	emits: ["update:modelValue"],
	setup(props, { emit }) {
		const statuses = [
			"Pending Approval",
			"Draft",
			"Correction Required",
			"Approved",
			"Rejected",
			"Withdrawn",
		];
		return () =>
			h("label", { class: "field-label" }, [
				"Request status",
				h(
					"select",
					{
						class: "field-input",
						value: props.modelValue,
						onChange: (event) => emit("update:modelValue", event.target.value),
					},
					[
						h("option", { value: "" }, "All requests"),
						...statuses.map((status) => h("option", { value: status }, status)),
					],
				),
			]);
	},
});
const listView = computed(() => {
	const view = String(route.query.view || "approved");
	if (view === "mine" && caps.value.can_create) return "mine";
	if (view === "review" && caps.value.can_manage) return "review";
	return "approved";
});
const pageTitle = computed(() => {
	if (saved.value && !requestMode.value) return saved.value.project_name || saved.value.name;
	if (request.value) return request.value.title || "Project proposal";
	if (requestMode.value)
		return saved.value ? `Change ${saved.value.project_name}` : "Propose a project";
	if (listView.value === "mine") return "Your proposals and change requests";
	if (listView.value === "review") return "Review project proposals";
	return "Approved projects";
});
const pageSubtitle = computed(() => {
	if (saved.value && !requestMode.value)
		return `${saved.value.name} · ${saved.value.operational_status || "Project"}`;
	if (request.value)
		return `${request.value.name} · ${request.value.request_kind} · ${request.value.proposal_status}`;
	if (requestMode.value)
		return "Prepare the project details and send them to one Projects Manager for approval.";
	if (listView.value === "mine")
		return "Continue your drafts and track the proposals or changes you submitted.";
	if (listView.value === "review")
		return "View proposals from others and decide the requests assigned to you.";
	return "View approved projects and filter them by their current status.";
});
const pageEyebrow = computed(() => {
	if (saved.value && !requestMode.value) return "Project";
	if (requestMode.value) return "Project proposal";
	return "Projects";
});
const proposalActionTitle = computed(() => {
	if (request.value?.can_review) return "Project approval decision";
	if (!request.value || request.value.can_submit) return "Submit the proposal";
	return "Proposal routing and status";
});
const detailEditable = computed(
	() => requestMode.value && (!request.value || request.value.can_edit),
);
const showFinance = computed(() =>
	requestMode.value
		? !request.value
			? !saved.value || caps.value.can_view_financials
			: request.value.can_view_financials
		: caps.value.can_view_financials,
);
const budgetEditable = computed(() => detailEditable.value && showFinance.value);
const backLabel = computed(() =>
	route.query.returnTo === "pending-proposals"
		? "Back to pending proposals"
		: "Back to projects",
);
const busy = computed(() => saving.value || uploading.value);
const attachments = computed(() => [
	...(saved.value?.attachments || []),
	...(request.value?.attachments || []),
]);
const requestMatchesFilter = (item) =>
	!requestFilter.value || item.proposal_status === requestFilter.value;
const filteredMyRequests = computed(() =>
	requests.value.filter(
		(item) => item.proposed_by === caps.value.current_user && requestMatchesFilter(item),
	),
);
const filteredReviewRequests = computed(() =>
	requests.value.filter(
		(item) => item.proposed_by !== caps.value.current_user && requestMatchesFilter(item),
	),
);
function stableValue(value) {
	if (Array.isArray(value)) return value.map(stableValue);
	if (value && typeof value === "object")
		return Object.fromEntries(
			Object.keys(value)
				.sort()
				.map((key) => [key, stableValue(value[key])]),
		);
	return value;
}
const changed = computed(
	() =>
		request.value &&
		JSON.stringify(stableValue(patchData())) !==
			JSON.stringify(stableValue(request.value.data)),
);
const statusOptions = computed(() =>
	Object.entries(STATUS_TONES).map(([value, tone]) => ({
		value,
		label: tone.label,
		count: projects.value.filter((project) => (project.operational_status || project.status) === value).length,
	})),
);
const filteredProjects = computed(() =>
	projects.value.filter((project) => {
		const status = project.operational_status || project.status;
		return (
			(!projectStatusFilter.value || status === projectStatusFilter.value) &&
			`${project.project_name} ${project.name} ${status}`
				.toLowerCase()
				.includes(search.value.toLowerCase())
		);
	}),
);
const peopleOptions = computed(() =>
	options.value.users.length
		? options.value.users
		: [...new Set([form.project_owner, ...(form.participants || [])])]
				.filter(Boolean)
				.map((name) => ({ name, full_name: name })),
);
const managerOptions = computed(() => {
	const values = [...(options.value.project_managers || [])];
	if (
		assignedApprover.value &&
		!values.some((manager) => manager.name === assignedApprover.value)
	) {
		values.push({ name: assignedApprover.value, full_name: assignedApprover.value });
	}
	return values;
});
const filteredPeople = computed(() =>
	peopleOptions.value.filter((user) =>
		detailEditable.value
			? `${user.name} ${user.full_name}`
					.toLowerCase()
					.includes(peopleSearch.value.toLowerCase())
			: form.participants.includes(user.name),
	),
);
const companyCentres = computed(() =>
	options.value.cost_centres
		.filter((row) => row.company === form.company)
		.concat(
			form.cost_center &&
				!options.value.cost_centres.some((row) => row.name === form.cost_center)
				? [{ name: form.cost_center }]
				: [],
		),
);
const companyCurrency = computed(
	() =>
		options.value.companies.find((row) => row.name === form.company)?.default_currency ||
		"INR",
);
const periodic = computed(() => isPeriodic(form.budget_period));
const customDates = computed(() => form.budget_period === CUSTOM);
const ranges = ref([]);
const now = new Date();
const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
const currentYear = yearStart(today);
const extraYears = ref([]);
const budgetYearList = computed(() =>
	[
		...new Set([
			...budgetYears(
				customDates.value ? [] : form.account_budgets,
				form.expected_start_date,
				form.expected_end_date,
				today,
			),
			...extraYears.value,
		]),
	].sort(),
);
const periodHelp = computed(
	() =>
		({
			Monthly:
				"Each expense counts in the month of its date. Unspent money moves to the next month until 31 March.",
			Quarterly:
				"Each expense counts in the quarter of its date. Unspent money moves to the next quarter until 31 March.",
			Yearly: "Each expense counts in the April–March year of its date. A Projects Manager decides what moves to the next year.",
			Custom: "Each expense counts in the period its date falls in. Dates outside these periods have no budget. Unspent money moves to the next period that starts in the same April–March year.",
		})[form.budget_period] || "One budget for the whole project, whatever the date of the expense.",
);
const rowAmount = (row) =>
	periodic.value ? periodsTotal(row.periods) : Number(row.approved_amount || 0);
function yearAllotted(year) {
	return (form.account_budgets || []).reduce(
		(sum, row) =>
			sum +
			Object.entries(row.periods || {}).reduce(
				(total, [start, amount]) =>
					total + (yearStart(start) === year ? Number(amount || 0) : 0),
				0,
			),
		0,
	);
}
const rangeAllotted = (range) =>
	form.account_budgets.reduce(
		(sum, row) => sum + Number(row.periods?.[range.id] || 0),
		0,
	);
function removeRange(id) {
	ranges.value = ranges.value.filter((range) => range.id !== id);
	for (const row of form.account_budgets) delete row.periods[id];
}
function addYear() {
	extraYears.value.push(addMonths(budgetYearList.value.at(-1), 12));
}
function changePeriod(next) {
	const current = form.budget_period;
	const amounts = form.account_budgets.map(rowAmount);
	const custom =
		next === CUSTOM
			? customFrom(
					form.account_budgets,
					current,
					amounts,
					form.expected_start_date,
					form.expected_end_date,
				)
			: null;
	const starts = isPeriodic(next) && !custom
		? budgetYearList.value.flatMap((year) =>
				activePeriods(year, next, form.expected_start_date, form.expected_end_date),
			)
		: [];
	form.account_budgets.forEach((row, index) => {
		if (custom) row.periods = custom.periods[index];
		else if (current === CUSTOM && isPeriodic(next))
			row.periods = customTo(row.periods, ranges.value, next, starts);
		else row.periods = convertPeriods(row.periods, current, next, amounts[index], starts);
		row.approved_amount = amounts[index];
	});
	ranges.value = custom?.ranges || [];
	form.budget_period = next;
}
// Rounded, because adding many paise amounts leaves tiny fractions behind.
const manualAllocatedTotal = computed(
	() =>
		Math.round(
			(form.account_budgets || []).reduce((sum, row) => sum + rowAmount(row), 0) * 100,
		) / 100,
);
const breakupRemainder = computed(() =>
	Math.max(0, Number(form.total_approved_budget || 0) - manualAllocatedTotal.value),
);
const breakupOverBy = computed(() =>
	Math.max(0, manualAllocatedTotal.value - Number(form.total_approved_budget || 0)),
);
const allocatedTotal = computed(() => manualAllocatedTotal.value + breakupRemainder.value);
const currency = (value) =>
	new Intl.NumberFormat("en-IN", { style: "currency", currency: companyCurrency.value }).format(
		Number(value || 0),
	);

function populate(data = {}) {
	Object.keys(form).forEach((key) => delete form[key]);
	Object.assign(
		form,
		{
			project_name: "",
			company: options.value.default_company || "",
			project_purpose: "",
			project_owner: options.value.current_user || "",
			operational_status: "Planned",
			expected_start_date: "",
			expected_end_date: "",
			project_outcomes: "",
			cost_center: "",
			total_approved_budget: 0,
			project_budget_control: "No Control",
			account_budget_control: "No Control",
			budget_period: WHOLE_PROJECT,
			project_type: "",
			priority: "Medium",
			participants: options.value.current_user ? [options.value.current_user] : [],
			account_budgets: [],
			financial_closed: false,
			revision_reason: "",
		},
		data,
	);
	if (!form.company) form.company = options.value.default_company || "";
	if (!form.budget_period) form.budget_period = WHOLE_PROJECT;
	extraYears.value = [];
	ranges.value = customDates.value ? rangesOf(form.account_budgets) : [];
	form.participants = [...(form.participants || [])];
	if (form.participants.some((row) => typeof row === "object")) {
		form.participants = form.participants.map((row) => row.user);
	}
	const breakup = form.account_budgets || [];
	const others = breakup.find(
		(row) =>
			String(row.employee_label || "")
				.trim()
				.toLowerCase() === "others",
	);
	othersBudgetKey.value = others?.budget_key || "";
	form.account_budgets = breakup
		.filter(
			(row) =>
				String(row.employee_label || "")
					.trim()
					.toLowerCase() !== "others",
		)
		.map((row) => ({
			...row,
			periods: { ...(row.periods || {}) },
			is_active: Boolean(row.is_active),
			key: ++rowKey,
		}));
	if (!saved.value && !form.account_budgets.length) addAccount();
}

async function load() {
	loading.value = true;
	error.value = "";
	notice.value = "";
	peopleSearch.value = "";
	request.value = null;
	requestMode.value = false;
	reason.value = comments.value = "";
	assignedApprover.value = "";
	othersBudgetKey.value = "";
	try {
		if (route.query.proposal) {
			request.value = await call(proposalMethod + "get_proposal", {
				proposal: route.query.proposal,
			});
			requestMode.value = true;
			saved.value =
				request.value.request_kind === "Project Change"
					? await call(method + "get_project", { project: request.value.project })
					: null;
			caps.value =
				saved.value?.capabilities || (await call(method + "get_projects")).capabilities;
			options.value =
				request.value.can_edit || request.value.can_submit
					? await call(method + "get_setup_options", { project: saved.value?.name })
					: {
							users: [],
							project_managers: [],
							expense_breakup_labels: [],
							companies: [],
							cost_centres: [],
							expense_accounts: [],
							project_types: [],
						};
			baseline.value = saved.value ? valueData(saved.value) : {};
			populate({ ...baseline.value, ...request.value.data });
			reason.value = request.value.request_reason;
			assignedApprover.value = request.value.assigned_approver || "";
			editing.value = true;
		} else if (route.query.project) {
			saved.value = await call(method + "get_project", { project: route.query.project });
			caps.value = saved.value.capabilities;
			options.value = caps.value.can_propose_changes
				? await call(method + "get_setup_options", { project: saved.value.name })
				: {
						users: [],
						project_managers: [],
						expense_breakup_labels: [],
						companies: [{ name: saved.value.company }],
						cost_centres: [],
						expense_accounts: [],
						project_types: saved.value.project_type ? [saved.value.project_type] : [],
					};
			populate(saved.value);
			baseline.value = valueData(saved.value);
			editing.value = true;
		} else {
			const result = await call(method + "get_projects", {
				include_removed: Number(includeRemoved.value),
			});
			requests.value = await call(proposalMethod + "get_proposals");
			if (route.query.queue) requestFilter.value = "Pending Approval";
			projects.value = result.projects;
			caps.value = result.capabilities;
			saved.value = null;
			editing.value = Boolean(route.query.new);
			requestMode.value = editing.value;
			if (editing.value) {
				if (!caps.value.can_create) throw new Error("Your role cannot create projects.");
				options.value = await call(method + "get_setup_options");
				populate();
				baseline.value = {};
			}
		}
	} catch (e) {
		error.value = e.message || String(e);
		editing.value = false;
	} finally {
		loading.value = false;
	}
}

function addAccount() {
	form.account_budgets.push({
		key: ++rowKey,
		budget_key: "",
		employee_label: "",
		approved_amount: 0,
		periods: {},
		is_active: true,
	});
}
function create() {
	router.push({ path: "/projects", query: { new: "1" } });
}
function open(project) {
	router.push({ path: "/projects", query: { project } });
}
function openRequest(proposal) {
	router.push({ path: "/projects", query: { proposal } });
}
function proposeChange() {
	requestMode.value = true;
	request.value = null;
	baseline.value = valueData(saved.value);
	populate(saved.value);
}
function back() {
	if (route.query.returnTo === "pending-proposals") {
		router.push("/project-proposals/review");
		return;
	}
	router.push({ path: "/projects", query: { view: "approved" } });
}

// Amounts can only be stored against finished dates.
const datesProblem = () =>
	showFinance.value && customDates.value ? rangeProblem(ranges.value, true) : "";
async function save(options = {}) {
	if (uploading.value && !options.allowDuringUpload) {
		error.value = "Wait for the supporting document upload to finish.";
		return;
	}
	if (breakupOverBy.value > 0) {
		error.value = "Expense break up cannot exceed the total project budget.";
		return;
	}
	if (datesProblem()) {
		error.value = datesProblem();
		return;
	}
	error.value = "";
	notice.value = "";
	saving.value = true;
	try {
		const result = await call(proposalMethod + "save_proposal", {
			project: request.value ? undefined : saved.value?.name,
			proposal: request.value?.name,
			modified: request.value?.modified,
			data: patchData(),
			reason: reason.value,
			assigned_approver: assignedApprover.value,
		});
		request.value = result;
		if (!options.skipNavigation && route.query.proposal !== result.name)
			await router.replace({ path: "/projects", query: { proposal: result.name } });
		notice.value = `Request saved. The approved project has not changed.`;
		return result;
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		saving.value = false;
	}
}

const detailKeys = [
	"project_name",
	"project_purpose",
	"project_outcomes",
	"project_owner",
	"operational_status",
	"expected_start_date",
	"expected_end_date",
	"project_type",
	"priority",
];
const financeKeys = [
	"cost_center",
	"total_approved_budget",
	"project_budget_control",
	"account_budget_control",
	"budget_period",
	"financial_closed",
];
// Whole-project rows keep the shape they always had.
function budgetRow(row, period, dates = []) {
	return {
		budget_key: row.budget_key || "",
		employee_label: row.employee_label || "",
		approved_amount: isPeriodic(period)
			? periodsTotal(row.periods)
			: Number(row.approved_amount || 0),
		is_active: Number(row.is_active),
		...(isPeriodic(period)
			? {
					periods:
						period === CUSTOM
							? rangeAmounts(row.periods, dates)
							: cleanPeriods(row.periods),
				}
			: {}),
	};
}
function valueData(value) {
	const data = Object.fromEntries(
		[...detailKeys, ...financeKeys]
			.filter((key) => key in value)
			.map((key) => [key, value[key]]),
	);
	data.participants = (value.members || value.participants || []).map((row) => ({
		user: typeof row === "string" ? row : row.user,
		access_level: "Basic",
	}));
	if (value.account_budgets)
		data.account_budgets = value.account_budgets.map((row) =>
			String(row.employee_label || "").toLowerCase() === "others"
				? { ...budgetRow(row), approved_amount: Number(row.approved_amount || 0) }
				: budgetRow(row, value.budget_period, rangesOf(value.account_budgets)),
		);
	return data;
}
function patchData() {
	const data = Object.fromEntries(detailKeys.map((key) => [key, form[key] || ""]));
	data.participants = form.participants.map((user) => ({
		user,
		access_level: "Basic",
	}));
	if (showFinance.value) {
		financeKeys.forEach((key) => {
			data[key] = key === "financial_closed" ? Boolean(form[key]) : form[key];
		});
		data.account_budgets = form.account_budgets.map((row) =>
			budgetRow(row, form.budget_period, ranges.value),
		);
		if (breakupRemainder.value > 0 || othersBudgetKey.value) {
			data.account_budgets.push({
				budget_key: othersBudgetKey.value,
				employee_label: "Others",
				approved_amount: breakupRemainder.value,
				is_active: Number(breakupRemainder.value > 0 && !periodic.value),
			});
		}
	}
	if (request.value?.data.is_archived !== undefined)
		data.is_archived = request.value.data.is_archived;
	return saved.value
		? Object.fromEntries(
				Object.entries(data).filter(
					([key, value]) =>
						// Always say which period the amounts belong to.
						key === "budget_period" ||
						(key === "account_budgets" &&
							data.budget_period !== baseline.value.budget_period) ||
						JSON.stringify(value) !== JSON.stringify(baseline.value[key]),
				),
			)
		: data;
}
async function submitRequest() {
	const result = await save();
	if (!result) return;
	saving.value = true;
	try {
		request.value = await call(proposalMethod + "submit_proposal", {
			proposal: result.name,
			modified: result.modified,
		});
		notice.value = "Submitted for project approval. The effective project is unchanged.";
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		saving.value = false;
	}
}
async function decide(action) {
	error.value = "";
	if (action !== "approve" && !comments.value) {
		error.value = "Enter review comments first.";
		return;
	}
	if (datesProblem()) {
		error.value = datesProblem();
		return;
	}
	saving.value = true;
	try {
		request.value = await call(proposalMethod + "review_proposal", {
			proposal: request.value.name,
			modified: request.value.modified,
			action,
			comments: comments.value,
			data: patchData(),
		});
		await loadHomePayload();
		await load();
		notice.value =
			action === "approve"
				? "Approved. This one manager decision applies the project configuration."
				: "Review decision recorded.";
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		saving.value = false;
	}
}
async function withdraw() {
	saving.value = true;
	try {
		request.value = await call(proposalMethod + "withdraw_proposal", {
			proposal: request.value.name,
			modified: request.value.modified,
		});
		notice.value = "Draft withdrawn. Its history is retained.";
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		saving.value = false;
	}
}
async function removeProject() {
	if (!comments.value) {
		error.value = "Enter a removal reason.";
		return;
	}
	if (
		!window.confirm(
			"Remove this unused project from active listings? Its history will be retained.",
		)
	)
		return;
	saving.value = true;
	try {
		await call(proposalMethod + "remove_unused_project", {
			project: saved.value.name,
			modified: saved.value.modified,
			reason: comments.value,
		});
		await router.push("/projects");
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		saving.value = false;
	}
}

async function upload(event) {
	const file = event.target.files?.[0];
	if (!file) return;
	error.value = "";
	uploading.value = true;
	try {
		if (file.size > 10 * 1024 * 1024) throw new Error("Choose a document smaller than 10 MB.");
		let draft = request.value;
		if (!draft) {
			draft = await save({ allowDuringUpload: true, skipNavigation: true });
			if (!draft) throw new Error(error.value || "The draft could not be saved.");
		}
		const content = await new Promise((resolve, reject) => {
			const reader = new FileReader();
			reader.onerror = reject;
			reader.onload = () => resolve(String(reader.result).split(",")[1]);
			reader.readAsDataURL(file);
		});
		request.value = await call(proposalMethod + "upload_proposal_document", {
			proposal: draft.name,
			modified: draft.modified,
			visibility: documentVisibility.value,
			filename: file.name,
			content,
		});
		if (route.query.proposal !== request.value.name)
			await router.replace({ path: "/projects", query: { proposal: request.value.name } });
		notice.value = "Supporting document attached privately.";
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		uploading.value = false;
		event.target.value = "";
	}
}

function revisionText(value) {
	const data = JSON.parse(value || "{}");
	if (!Object.keys(data).length) return "No previous setup";
	return [
		`Project: ${data.project_budget_control} · ${currency(data.total_approved_budget)}`,
		`Expense break up: ${data.account_budget_control}`,
		`Budget period: ${periodName(data.budget_period)}`,
		`Cost centre: ${data.cost_center}`,
		...(data.account_budgets || []).flatMap((row) => [
			`${row.employee_label}: ${currency(row.approved_amount)}${row.is_active ? "" : " (inactive)"}`,
			...Object.entries(row.periods || {}).map(
				([start, amount]) =>
					`  ${periodLabel(start, data.budget_period)}: ${currency(amount)}`,
			),
			...Object.entries(row.carried || {}).map(
				([start, amount]) => `  Carried over into ${yearLabel(yearStart(start))}: ${currency(amount)}`,
			),
		]),
		`Financially ${data.financial_closed ? "closed" : "open"}`,
	].join("\n");
}
async function handleRoute() {
	if (route.query.view === "review") {
		await router.replace("/project-proposals/review");
		return;
	}
	await load();
}
watch(() => route.fullPath, handleRoute);
onMounted(handleRoute);
</script>

<style scoped>
.form-grid {
	@apply grid sm:grid-cols-2 gap-4;
	min-width: 0;
	border: 0;
	padding: 0;
	margin: 0;
	background: transparent;
}
.field-label {
	@apply block text-sm font-medium text-ink;
	min-width: 0;
}
.field-help {
	@apply block text-xs font-normal text-muted mt-1 leading-relaxed;
}
.section-eyebrow {
	@apply text-xs uppercase tracking-wider text-accent font-semibold mb-2;
}
.proj-toolbar { @apply flex flex-col gap-3 rounded-2xl border border-line bg-surface p-4 sm:flex-row sm:items-end; box-shadow: var(--shadow-soft); }
.view-toggle { @apply inline-flex rounded-xl border border-line-strong bg-surface p-0.5; }
.view-toggle button { @apply inline-flex h-[2.4375rem] w-10 items-center justify-center rounded-lg text-muted transition-colors; }
.view-toggle button:hover { @apply text-ink; }
.view-toggle button[aria-pressed="true"] { @apply bg-navy-900 text-white; }
.proj-card { position: relative; display: flex; min-height: 12.5rem; flex-direction: column; overflow: hidden; border: 1px solid var(--line); border-radius: var(--radius-card); background: var(--surface); padding: 1.125rem 1.25rem 1.25rem; text-align: left; box-shadow: var(--shadow-soft); transition: border-color var(--dur) ease, box-shadow var(--dur) var(--ease-out), transform var(--dur) var(--ease-out); }
.proj-card::before { content: ""; position: absolute; inset: 0 0 auto; height: 3px; background: var(--tone); opacity: 0.85; }
.proj-card:hover { border-color: var(--navy-200); box-shadow: var(--shadow-lift); transform: translateY(-2px); }
.proj-card h2 { margin-bottom: 1rem; overflow-wrap: anywhere; }
.proj-card__icon { display: inline-flex; width: 2.5rem; height: 2.5rem; align-items: center; justify-content: center; border-radius: 12px; background: var(--navy-50); color: var(--navy-900); }
.proj-card__open { margin-top: 0.875rem; font-size: 0.8125rem; font-weight: 600; color: var(--navy-600); transition: color var(--dur-fast) ease; }
.proj-card:hover .proj-card__open { color: var(--navy-900); }
.proj-status { display: inline-flex; flex-shrink: 0; align-items: center; gap: 0.375rem; border-radius: 999px; padding: 0.1875rem 0.625rem; background: color-mix(in srgb, var(--tone) 12%, transparent); color: var(--tone); font-size: 0.75rem; font-weight: 600; }
.proj-status__dot { width: 0.375rem; height: 0.375rem; border-radius: 999px; background: currentColor; }
.proj-row { display: flex; width: 100%; align-items: center; gap: 0.875rem; padding: 0.75rem 1rem; text-align: left; transition: background-color var(--dur-fast) ease; }
@media (min-width: 640px) { .proj-row { padding: 0.75rem 1.25rem; } }
.proj-row:hover { background: color-mix(in srgb, var(--navy-50) 70%, transparent); }
.proj-row__icon { display: inline-flex; width: 2.25rem; height: 2.25rem; flex-shrink: 0; align-items: center; justify-content: center; border-radius: 10px; background: color-mix(in srgb, var(--tone) 12%, transparent); color: var(--tone); }
.project-tile {
	@apply rounded-2xl border border-line bg-surface p-5 shadow-soft transition-all hover:shadow-lift hover:border-accent break-words;
}
.project-badge {
	@apply text-xs px-2.5 py-1 rounded-full bg-accent-soft text-accent font-medium shrink-0;
}
.project-save-bar {
	@apply flex items-center justify-between gap-3 rounded-2xl border border-line bg-surface p-4 shadow-lift;
}
.revision-values {
	@apply text-xs font-sans text-muted whitespace-pre-wrap break-words mt-2 leading-relaxed;
}
.document-access-badge {
	@apply inline-flex rounded-full bg-accent-soft px-2 py-0.5 text-xs font-medium text-accent;
}
fieldset:disabled {
	opacity: 0.75;
}
button:disabled {
	@apply opacity-60 cursor-not-allowed;
}
</style>
