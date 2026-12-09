<template>
	<div class="purchase-page mx-auto max-w-6xl space-y-6 pb-8">
		<PageHeader :title="order?.name || (editing ? 'New purchase order' : pageInfo.title)" :eyebrow="reviewProject ? 'Project spending register' : order || editing ? pageInfo.title : 'Purchasing'" :subtitle="order ? `${order.supplier_name} · ${order.project_name}` : pageInfo.subtitle">
			<template #actions>
				<RouterLink v-if="approvalHistory" to="/approved-requests/purchases" class="btn-secondary">Back to my approvals</RouterLink>
				<RouterLink v-else-if="reviewProject" :to="{ path: '/projects', query: { project: reviewProject, spending: 'orders' } }" class="btn-secondary">Back to project spending</RouterLink>
				<button v-else-if="order || editing" class="btn-secondary" @click="goList">{{ pageInfo.title }}</button>
				<button v-else-if="workspaceView === 'requests' && workspace?.capabilities.create" class="btn-primary" @click="newOrder">Create purchase order</button>
			</template>
		</PageHeader>
		<p v-if="error" class="notice error" role="alert">{{ error }}</p>
		<p v-if="message" class="notice success" role="status">{{ message }}</p>
		<ul v-if="budgetWarnings.length" class="notice border-warn bg-warn-soft text-ink space-y-1" aria-label="Budget warnings">
			<li v-for="warning in budgetWarnings" :key="warning">{{ warning }}</li>
		</ul>
		<p v-if="loading" class="text-muted" role="status">Loading purchases…</p>
		<template v-if="workspace && !loading">
			<section v-if="workspace.project_name && !order && !editing" class="panel space-y-3" aria-label="Project filter">
				<div class="flex flex-wrap items-center justify-between gap-2">
					<h2 class="font-semibold text-ink">{{ workspace.project_name }}</h2>
					<RouterLink :to="pageInfo.path" class="text-sm font-medium text-accent underline">Clear project filter</RouterLink>
				</div>
				<nav v-if="projectViews.length > 1" aria-label="Purchasing views for this project" class="flex flex-wrap gap-2">
					<RouterLink v-for="view in projectViews" :key="view.to.path" :to="view.to"
						:class="view.to.path === pageInfo.path ? 'btn-primary' : 'btn-secondary'">
						{{ view.label }}
					</RouterLink>
				</nav>
			</section>
			<section v-if="!reviewProject && workspaceView === 'accounts' && !workspace.advance_setup?.ready && workspace.capabilities.accounts" class="notice setup">
				<div><strong>Supplier advance accounting</strong><p class="mt-1">Enable the Vendor Advances asset ledger to track payments made before a supplier’s bill arrives.</p></div>
				<button v-if="workspace.advance_setup?.can_configure" class="btn-secondary mt-3" :disabled="saving" @click="enableAdvances">Enable supplier advances</button>
				<p v-else class="mt-2">An Accounts Manager can enable this here.</p>
			</section>

			<template v-if="!order && !editing">
				<SupplierRequestQueue v-if="workspaceView !== 'requests'" :rows="workspace.followups || []"
					:accounts="workspaceView === 'accounts'" :project="projectFilter" :saving="saving" @decide="reviewSupplierRequest" />
				<section class="grid gap-3 sm:grid-cols-3">
					<div v-for="card in summaryCards" :key="card.label" class="summary"><span>{{ card.label }}</span><strong>{{ card.value }}</strong></div>
				</section>
				<section class="panel space-y-5">
					<div class="grid gap-4 sm:grid-cols-[1fr_15rem]">
						<label class="field-label">Find a purchase<input v-model="search" class="field-input" placeholder="Order, supplier or project" type="search" /></label>
						<label class="field-label">Show<select v-model="filter" class="field-input"><option v-for="option in filterOptions" :key="option.value" :value="option.value">{{ option.label }}</option></select></label>
					</div>
					<p v-if="!visibleOrders.length" class="empty">{{ pageInfo.empty }}</p>
					<div v-else class="-mx-4 overflow-hidden border-y border-line sm:-mx-6">
						<button v-for="row in visibleOrders" :key="row.name" class="purchase-row group" @click="openOrder(row.name)">
							<span class="purchase-row__icon"><Icon name="vendor" size="sm" /></span>
							<div class="min-w-0 flex-1"><span class="text-xs tabular-nums text-muted">{{ row.name }} · {{ dateLabel(row.transaction_date) }}</span><h2 class="mt-0.5 truncate font-semibold text-ink">{{ row.supplier_name }}</h2><p class="mt-0.5 truncate text-sm text-muted">{{ row.project }} · <span class="font-medium text-ink-2">{{ row.workflow_state }}</span></p><span v-if="row.bill_ready" class="mt-1 inline-block text-xs font-semibold text-accent">Supplier bill ready for review</span></div>
							<div class="purchase-row__progress" aria-hidden="true">
								<span class="flex justify-between text-[11px] text-muted"><span>Received</span><span>{{ Math.round(row.per_received || 0) }}%</span></span><span class="meter"><span :style="{ width: Math.min(100, row.per_received || 0) + '%' }"></span></span>
								<span class="mt-1.5 flex justify-between text-[11px] text-muted"><span>Billed</span><span>{{ Math.round(row.per_billed || 0) }}%</span></span><span class="meter meter--alt"><span :style="{ width: Math.min(100, row.per_billed || 0) + '%' }"></span></span>
							</div>
							<div class="shrink-0 text-right"><strong class="tabular-nums text-ink">{{ money(row.grand_total) }}</strong><p class="mt-1 text-xs text-muted sm:hidden">{{ Math.round(row.per_received || 0) }}% received · {{ Math.round(row.per_billed || 0) }}% billed</p><span class="mt-1 block text-sm font-medium text-navy-600 group-hover:text-navy-900">Open purchase →</span></div>
						</button>
					</div>
				</section>
			</template>

			<form v-if="editing" class="form-layout" @submit.prevent="saveOrder(true)">
				<div class="min-w-0 space-y-5">
				<section class="panel">
				<h2 class="step-title !mb-0"><span class="step-num" :class="{ 'step-num--done': supplierLabel && form.project }" aria-hidden="true">1</span>Supplier and project</h2>
				<div class="mt-5">
					<div class="mb-4 flex flex-wrap items-center gap-2" role="group" aria-label="Choose how to enter the supplier">
						<button type="button" :class="supplierMode === 'existing' ? 'btn-primary' : 'btn-secondary'" :aria-pressed="supplierMode === 'existing'" @click="supplierMode = 'existing'">Existing supplier</button>
						<button type="button" :class="supplierMode === 'new' ? 'btn-primary' : 'btn-secondary'" :aria-pressed="supplierMode === 'new'" @click="supplierMode = 'new'">Add new supplier</button>
					</div>
					<SearchSelect v-if="supplierMode === 'existing'" v-model="form.supplier" label="Supplier *" :options="supplierOptions" placeholder="Search by supplier name" empty-text="No supplier found. Choose Add new supplier." selection-error="Choose a registered supplier." :required="true" />
					<div v-else class="item-card">
						<PurchaseSupplierFields :details="form.supplier_details">
							<div v-if="supplierMatches.length" class="notice setup sm:col-span-2" role="status">
								<p class="font-medium">A supplier with this PAN is already registered.</p>
								<button v-for="match in supplierMatches" :key="match.name" type="button" class="btn-secondary mt-2 mr-2" @click="useSupplier(match)">Use {{ match.supplier_name }}</button>
							</div>
						</PurchaseSupplierFields>
						<p class="field-help">The new supplier will be saved for future orders once this purchase is approved.</p>
					</div>
				</div>
				<div class="fields mt-5">
					<SearchSelect v-model="form.project" class="sm:col-span-2" label="Project *" :options="workspace.projects" placeholder="Choose an active project" empty-text="No eligible active project is available." selection-error="Choose a project from the list." :required="true" />
					<label class="field-label">Order date *<input v-model="form.transaction_date" class="field-input" type="date" :max="workspace.today" required /></label>
					<label class="field-label">Expected delivery *<input v-model="form.schedule_date" class="field-input" type="date" required /></label>
					<label class="field-label sm:col-span-2">Purpose and order instructions<textarea v-model="form.terms" class="field-input" rows="3" placeholder="What is being purchased, where it should be delivered, and any agreed terms." /></label>
				</div></section>
				<section class="panel space-y-5"><div class="flex items-center justify-between gap-3"><h2 class="step-title !mb-0"><span class="step-num" :class="{ 'step-num--done': itemsTotal > 0 }" aria-hidden="true">2</span>Items to purchase</h2><button type="button" class="btn-secondary" :disabled="form.items.length >= 50" @click="form.items.push(blankItem())">+ Add item</button></div>
					<article v-for="(item, index) in form.items" :key="item.key" class="item-card space-y-4">
						<div class="flex items-center justify-between"><strong class="flex items-center gap-2.5"><span class="item-badge" aria-hidden="true">{{ index + 1 }}</span>Item {{ index + 1 }}</strong><button v-if="form.items.length > 1" type="button" class="text-sm text-bad" @click="form.items.splice(index, 1)">Remove item</button></div>
						<div class="fields">
							<p v-if="item.item_code" class="sm:col-span-2 font-medium">{{ item.item_name }} <span class="text-sm text-muted">· {{ item.uom }}</span></p>
							<label class="field-label sm:col-span-2">{{ item.item_code ? 'Item description' : 'Item description *' }}<textarea v-model.trim="item.description" class="field-input" rows="2" :required="!item.item_code" maxlength="500" placeholder="e.g. Woollen blankets, single size" /></label>
							<label class="field-label">Item code (optional)<input v-model.trim="item.item_reference" class="field-input" maxlength="100" placeholder="e.g. WB-450" /></label>
							<label class="field-label">Quantity *<input v-model.number="item.qty" class="field-input" type="number" min="0.001" step="any" required /></label>
							<label v-if="!item.item_code" class="field-label">Unit *<select v-model="item.uom" class="field-input" required><option value="">Choose a unit</option><option v-for="unit in workspace.uoms" :key="unit" :value="unit">{{ unit }}</option></select></label>
							<label v-if="legacyTaxes" class="field-label">Unit rate (INR) *<input v-model.number="item.rate" class="field-input" type="number" min="0.01" step="0.01" required /></label>
							<SearchSelect v-if="item.is_stock_item" v-model="item.warehouse" label="Receiving warehouse *" :options="warehouseOptions" placeholder="Choose a warehouse" empty-text="No eligible receiving warehouse is configured." selection-error="Choose a receiving warehouse." :required="true" />
						</div>
						<div v-if="!legacyTaxes" class="grid gap-4 border-t border-line pt-4 sm:grid-cols-3">
							<div v-if="index === 0" id="purchase-price-help" class="space-y-1.5 rounded-lg bg-soft px-3 py-2.5 text-sm text-muted sm:col-span-3">
								<p><strong class="text-ink">If the quote includes tax</strong>, enter the quoted price for one unit under <strong>Unit price including taxes</strong>. Leave the base price and tax fields blank.</p>
								<p><strong class="text-ink">If the quote lists tax separately</strong>, enter the price for one unit before tax and the tax percentage. The form fills the tax-inclusive price automatically. For example, ₹100 plus 18% gives ₹118 per unit.</p>
								<p>The line total multiplies the tax-inclusive unit price by the quantity.</p>
							</div>
							<label class="field-label">Unit base price (INR)<input v-model.number="item.unit_price_before_tax" class="field-input" type="number" inputmode="decimal" min="0.01" step="0.01" aria-describedby="purchase-price-help" :required="item.tax_percent !== ''" @input="updateUnitPrice(item, 'unit_price_before_tax', $event)" /></label>
							<label class="field-label">Tax (%)<input v-model.number="item.tax_percent" class="field-input" type="number" inputmode="decimal" min="0" max="100" step="0.01" aria-describedby="purchase-price-help" :required="item.unit_price_before_tax !== ''" @input="updateUnitPrice(item, 'tax_percent', $event)" /></label>
							<label class="field-label">Unit price including taxes (INR) *<input v-model.number="item.rate" class="field-input" type="number" inputmode="decimal" min="0.01" step="0.01" aria-describedby="purchase-price-help" required /></label>
						</div>
						<p class="text-right text-sm text-muted">Line total <strong class="ml-1 text-base text-ink">{{ money(Number(item.qty || 0) * Number(item.rate || 0)) }}</strong></p>
					</article>
					<div class="total"><span>{{ legacyTaxes ? 'Items total before existing taxes' : 'Total including taxes' }}</span><strong>{{ money(itemsTotal) }}</strong></div>
					<p v-if="legacyTaxes" class="field-help">This draft uses its existing tax configuration.</p>
					<label class="field-label">Quotation or supporting document (optional)<input class="upload" type="file" accept=".pdf,.png,.jpg,.jpeg" @change="pickFile($event, 'order')" /><span v-if="proofs.order" class="field-help">{{ proofs.order.file_name }}</span></label>
				</section>
				</div>
				<aside class="form-rail space-y-4">
					<section class="summary-card" aria-label="Purchase summary">
						<p class="eyebrow">{{ legacyTaxes ? 'Items total' : 'Order total' }}</p>
						<p class="summary-total">{{ money(itemsTotal) }}</p>
						<dl class="summary-list">
							<div><dt>Supplier</dt><dd>{{ supplierLabel || 'Not chosen' }}</dd></div>
							<div><dt>Project</dt><dd>{{ (workspace.projects || []).find(row => row.value === form.project)?.label || 'Not chosen' }}</dd></div>
							<div><dt>Items</dt><dd>{{ form.items.length }}</dd></div>
							<div><dt>Delivery</dt><dd>{{ form.schedule_date ? dateLabel(form.schedule_date) : '—' }}</dd></div>
						</dl>
						<div class="mt-4 flex flex-col-reverse gap-2"><button type="button" class="btn-secondary min-h-11 w-full" :disabled="saving || supplierMatches.length > 0" @click="saveOrder(false)">Save draft</button><button type="submit" class="btn-primary min-h-11 w-full" :disabled="saving || supplierMatches.length > 0">{{ saving ? 'Saving…' : 'Submit purchase for approval' }}</button></div>
					</section>
					<section class="summary-card">
						<p class="text-sm font-semibold text-ink">What happens next</p>
						<ol class="next-steps mt-3">
							<li><span class="next-steps__dot">1</span><span>An approver within your authority reviews the order</span></li>
							<li><span class="next-steps__dot">2</span><span>After approval, record deliveries, upload a bill or request an advance as each becomes needed</span></li>
							<li><span class="next-steps__dot">3</span><span>Your manager reviews bills and advances before Accounts processes them</span></li>
						</ol>
					</section>
				</aside>
			</form>

			<template v-else-if="order">
				<section v-if="!approvalHistory" class="kit-panel p-5 sm:p-6" aria-label="Order progress">
					<ProgressTracker :steps="purchaseSteps(order)" label="Order progress" />
					<div v-if="reviewProject" class="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4 text-sm">
						<span class="status-pill">{{ order.stage }}</span>
						<span v-if="order.pending_with" class="text-muted">With {{ order.pending_with }}</span>
					</div>
				</section>
				<section v-if="!approvalHistory" class="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
					<div class="summary"><span>Order total</span><strong>{{ money(order.grand_total) }}</strong><small>{{ order.workflow_state }}</small></div>
					<div class="summary"><span>Total paid</span><strong>{{ money(totalPaid) }}</strong><small>{{ order.payments.length }} recorded payments</small></div>
					<div class="summary"><span>Advance applied to bills</span><strong>{{ money(totalApplied) }}</strong><small>Included in total paid</small></div>
					<div class="summary"><span>Outstanding billed amount</span><strong>{{ money(totalOutstanding) }}</strong><small>{{ order.invoices.length }} supplier bills</small></div>
				</section>
				<section class="panel space-y-5">
					<div class="flex flex-wrap justify-between gap-3"><h2 class="section-title">Order and delivery</h2><span class="status-pill">{{ order.status }}</span></div>
					<div class="fields text-sm"><p><span class="text-muted">Ordered:</span> {{ dateLabel(order.transaction_date) }}</p><p><span class="text-muted">Expected:</span> {{ dateLabel(order.schedule_date) }}</p><p><span class="text-muted">Requested by:</span> {{ order.owner }}</p><p><span class="text-muted">Assigned approver:</span> {{ order.pending_approver || '—' }}</p></div>
					<p v-if="order.approved_on" class="text-sm text-muted">Approved by you on {{ dateLabel(order.approved_on) }}</p>
					<div v-if="order.supplier_details" class="item-card space-y-2">
						<h3 class="font-semibold">New supplier details</h3>
						<p class="break-words">{{ order.supplier_details.name }}</p>
						<p class="whitespace-pre-wrap break-words text-sm">{{ order.supplier_details.address }}</p>
						<p class="text-sm"><span v-if="order.supplier_details.phone">Phone {{ order.supplier_details.phone }} · </span>PAN {{ order.supplier_details.pan }}</p>
						<p v-if="order.supplier_details.gstin" class="text-sm">GSTIN {{ order.supplier_details.gstin }}</p>
					</div>
					<div v-if="order.supplier_record_details" class="item-card">
						<h3 class="font-semibold">Registered supplier details</h3>
						<p class="mt-2 whitespace-pre-wrap break-words text-sm">{{ plain(order.supplier_record_details.replace(/<br\s*\/?\s*>/gi, '\n')) }}</p>
					</div>
					<div v-for="item in order.items" :key="item.name" class="item-card">
						<div class="flex flex-wrap justify-between gap-3"><div class="min-w-0 break-words"><strong>{{ lineLabel(item) }}</strong><p v-if="!item.custom_item" class="mt-1 text-sm text-muted" v-text="plain(item.description)" /></div><strong>{{ money(item.amount) }}</strong></div>
						<p class="mt-3 text-sm">{{ item.qty }} {{ item.uom }} × {{ money(item.rate) }} · {{ item.received_qty || 0 }} received</p>
						<p v-if="item.unit_price_before_tax != null" class="mt-1 text-sm text-muted">Unit base {{ money(item.unit_price_before_tax) }} · {{ item.tax_percent }}% tax</p>
					</div>
					<p v-if="order.terms" class="whitespace-pre-wrap text-sm text-muted">{{ plain(order.terms) }}</p>
					<div class="total"><span>{{ legacyTaxes ? `Existing taxes ${money(order.tax_amount)}` : 'Total including taxes' }}</span><strong>{{ money(order.grand_total) }}</strong></div>
					<div class="flex flex-wrap gap-3">
						<button v-if="workspaceView === 'requests' && order.actions.edit" class="btn-secondary" @click="editOrder">Edit order</button>
						<button v-if="workspaceView !== 'approvals' && order.actions.receive" class="btn-primary" @click="startReceive">Record goods received</button>
						<button v-if="workspaceView === 'requests' && order.actions.upload_supplier_bill" class="btn-secondary" @click="startSupplierRequest('Supplier Bill')">Upload supplier bill</button>
						<button v-if="workspaceView === 'requests' && order.actions.request_supplier_advance" class="btn-secondary" @click="startSupplierRequest('Supplier Advance')">Request supplier advance</button>
						<button v-if="workspaceView === 'accounts' && order.actions.invoice && legacyActionAllowed('Supplier Bill')" class="btn-primary" @click="startInvoice()">Authorise supplier bill</button>
						<button v-if="workspaceView === 'accounts' && order.actions.pay && canPayAdvance && legacyActionAllowed('Supplier Advance')" class="btn-secondary" @click="startPayment('')">Record supplier advance</button>
						<button v-if="workspaceView === 'accounts' && order.actions.pay && totalOutstanding > 0" class="btn-primary" @click="startPayment(order.invoices.find(row => Number(row.outstanding_amount) > 0).name)">Record bill payment</button>
					</div>
				</section>

				<section v-if="supplierRequests.length" class="panel space-y-3" aria-labelledby="order-supplier-requests">
					<h2 id="order-supplier-requests" class="section-title">Supplier bills and advances</h2>
					<article v-for="request in supplierRequests" :key="request.name" class="item-card space-y-2" :class="{ 'border-accent': route.query.followup === request.name }">
						<div class="flex flex-wrap justify-between gap-2">
							<strong>{{ request.kind }} · {{ money(request.amount) }}</strong>
							<span class="status-pill">{{ request.status }}</span>
						</div>
						<p v-if="request.reason" class="whitespace-pre-wrap text-sm">{{ request.reason }}</p>
						<p v-if="request.review_note" class="whitespace-pre-wrap text-sm text-muted">Reviewer note · {{ request.review_note }}</p>
						<p v-if="request.status === 'Pending Manager Approval'" class="text-sm text-muted">With {{ request.approver }}</p>
						<p v-if="request.result_name" class="text-sm text-muted">{{ request.result_name }}</p>
						<a v-if="request.file" :href="request.file.file_url" class="block break-all text-sm text-accent underline" target="_blank" rel="noopener">{{ request.file.file_name }}</a>
						<template v-if="workspaceView === 'accounts' && request.status === 'Pending Accounts'">
							<div v-if="request.kind === 'Supplier Bill'">
								<button v-if="order.actions.invoice && unbilledReceipts.length" type="button" class="btn-primary" @click="startInvoice(request)">Match deliveries and post bill</button>
								<p v-else class="text-sm font-medium text-muted">Awaiting a recorded delivery</p>
							</div>
							<button v-else-if="order.actions.pay && workspace.advance_setup?.ready" type="button" class="btn-primary" @click="startPayment('', request)">Record approved advance</button>
							<details class="mt-2 text-sm">
								<summary class="cursor-pointer text-muted">Return to requester</summary>
								<label class="field-label mt-2">Reason<textarea v-model.trim="returnNotes[request.name]" class="field-input" rows="2" maxlength="1000" /></label>
								<button type="button" class="btn-secondary mt-2" :disabled="saving || !returnNotes[request.name]" @click="returnSupplierRequest(request)">Return request</button>
							</details>
						</template>
					</article>
				</section>

				<form v-if="action === 'receive'" class="panel space-y-5" @submit.prevent="receiveGoods">
					<div class="flex items-center justify-between"><h2 class="section-title">Goods received</h2><button type="button" class="text-sm text-muted" @click="action = ''">Close</button></div>
					<div class="fields"><label class="field-label">Date received *<input v-model="delivery.posting_date" class="field-input" type="date" :max="workspace.today" required /></label><label class="field-label">Delivery note number<input v-model="delivery.delivery_note" class="field-input" /></label></div>
					<div v-for="row in delivery.items" :key="row.order_item" class="item-card fields items-center"><div><strong>{{ row.label }}</strong><p class="field-help">{{ row.maximum }} still to receive</p></div><label class="field-label">Quantity received now<input v-model.number="row.qty" class="field-input" type="number" min="0" :max="row.maximum" step="any" required /></label></div>
					<label class="field-label">Delivery proof (optional)<input type="file" class="upload" accept=".pdf,.png,.jpg,.jpeg" @change="pickFile($event, 'receive')" /></label>
					<div class="action-bar"><button class="btn-primary" :disabled="saving">{{ saving ? 'Recording…' : 'Confirm goods received' }}</button></div>
				</form>

				<form v-if="action === 'supplier-request'" class="panel space-y-5" @submit.prevent="sendSupplierRequest">
					<div class="flex items-center justify-between gap-3">
						<h2 class="section-title">{{ billUpload.kind === 'Supplier Bill' ? 'Upload supplier bill' : 'Request supplier advance' }}</h2>
						<button type="button" class="text-sm text-muted" @click="action = ''">Close</button>
					</div>
					<p class="field-help">Your reporting manager reviews this request first. Accounts processes it after approval.</p>
					<label class="field-label">{{ billUpload.kind === 'Supplier Bill' ? 'Invoice total (INR) *' : 'Advance amount (INR) *' }}
						<input v-model.number="billUpload.amount" class="field-input" type="number" min="0.01" step="0.01" :max="billUpload.kind === 'Supplier Bill' ? order.grand_total : order.advance_request_maximum" required />
					</label>
					<p v-if="billUpload.kind === 'Supplier Advance' && order.advance_request_maximum <= 0" class="field-help">There is no unbilled balance available for a new advance request.</p>
					<div v-if="billUpload.kind === 'Supplier Bill'" class="fields">
						<label class="field-label">Supplier invoice number (optional)<input v-model.trim="billUpload.bill_no" class="field-input" maxlength="140" /></label>
						<label class="field-label">Invoice date (optional)<input v-model="billUpload.bill_date" class="field-input" type="date" :max="workspace.today" /></label>
						<label class="field-label sm:col-span-2">Supplier bill *<input type="file" class="upload" accept=".pdf,.png,.jpg,.jpeg" required @change="pickFile($event, 'supplier')" /></label>
					</div>
					<label class="field-label">{{ billUpload.kind === 'Supplier Advance' ? 'Reason for the advance *' : 'Note for your manager (optional)' }}<textarea v-model.trim="billUpload.reason" class="field-input" rows="2" maxlength="1000" :required="billUpload.kind === 'Supplier Advance'" /></label>
					<div class="action-bar"><button class="btn-primary" :disabled="saving || (billUpload.kind === 'Supplier Bill' && !proofs.supplier)">{{ saving ? 'Submitting…' : 'Submit for manager approval' }}</button></div>
				</form>

				<form v-if="action === 'invoice'" class="panel space-y-5" @submit.prevent="recordBill">
					<div class="flex items-center justify-between"><h2 class="section-title">Authorise bill for payment</h2><button type="button" class="text-sm text-muted" @click="action = ''">Close</button></div>
					<p class="field-help">Choose an expense account for each line and post the bill using its invoice date. Any advance on this order will be applied. Record the remaining payment after the transfer.</p>
					<fieldset v-if="bill.request" class="space-y-2 rounded-xl border border-line p-4">
						<legend class="px-1 text-sm font-semibold">Deliveries covered by this bill</legend>
						<label v-for="receipt in unbilledReceipts" :key="receipt.name" class="flex items-center gap-3 text-sm">
							<input v-model="bill.receipts" type="checkbox" :value="receipt.name" @change="chooseReceipt" />
							<span>{{ receipt.name }} · {{ dateLabel(receipt.posting_date) }} · {{ money(receipt.grand_total) }}</span>
						</label>
					</fieldset>
					<label v-else class="field-label">Goods receipt *<select v-model="bill.receipt" class="field-input" required @change="chooseReceipt"><option value="">Choose a delivery</option><option v-for="receipt in unbilledReceipts" :key="receipt.name" :value="receipt.name">{{ receipt.name }} · {{ dateLabel(receipt.posting_date) }}{{ receipt.supplier_bill ? ' · Bill uploaded' : '' }}</option></select></label>
					<div v-if="bill.request?.file || selectedBill" class="item-card">
						<p class="text-sm font-semibold">{{ bill.request ? 'Manager-approved supplier bill' : 'Bill uploaded by requester' }}</p>
						<a :href="(bill.request?.file || selectedBill).file_url" class="mt-1 inline-block break-all text-sm font-medium text-accent underline" target="_blank" rel="noopener">{{ (bill.request?.file || selectedBill).file_name }}</a>
					</div>
					<div class="fields"><label class="field-label">Supplier invoice number *<input v-model="bill.bill_no" class="field-input" :readonly="!!bill.request?.bill_no" required maxlength="140" /></label><label class="field-label">Invoice date *<input v-model="bill.bill_date" class="field-input" type="date" :max="workspace.today" :readonly="!!bill.request?.bill_date" required /></label><label class="field-label">Payment due date *<input v-model="bill.due_date" class="field-input" type="date" required /></label></div>
					<div v-for="row in bill.items" :key="row.receipt_item" class="item-card"><div class="flex flex-wrap justify-between gap-3"><strong>{{ row.label }}</strong><strong>{{ money(row.amount) }}</strong></div><p class="mt-2 text-sm text-muted">{{ row.qty }} × {{ money(row.rate) }}</p><SearchSelect v-model="row.expense_account" class="mt-4" label="Expense ledger *" :options="expenseOptions" :required="true" /></div>
					<section v-if="!legacyTaxes && workspace.capabilities.accounts" class="item-card space-y-5">
						<label class="flex items-start gap-3 text-sm font-semibold"><input v-model="bill.record_tax_breakup" type="checkbox" class="mt-1" /><span>Record included tax breakup (optional)</span></label>
						<p class="field-help">Accounts reference only. Sevamrita is not GST registered: all included taxes remain part of the purchase cost. This does not claim GST credit or increase the bill total.</p>
						<template v-if="bill.record_tax_breakup">
							<fieldset v-for="row in bill.items" :key="row.receipt_item" class="min-w-0 space-y-4 rounded-xl border border-line bg-surface p-4">
								<legend class="px-1 text-sm font-semibold">{{ row.label }} — {{ money(row.amount) }} including taxes</legend>
								<div class="fields"><label v-for="field in purchaseTaxFields" :key="field.key" class="field-label">{{ field.label }}<input v-model="row.tax_breakup[field.key]" class="field-input" type="number" min="0" :max="row.amount" step="0.01" inputmode="decimal" /></label></div>
								<p class="field-help">Value before included taxes: <strong>{{ money(purchaseTaxSummary([row]).base_total) }}</strong> · Included taxes: {{ money(purchaseTaxSummary([row]).tax_total) }}</p>
							</fieldset>
							<p v-if="billTaxSummary.error" class="notice error" role="alert">{{ billTaxSummary.error }}</p>
							<div v-else class="total"><span>Value before taxes {{ money(billTaxSummary.base_total) }} + included taxes {{ money(billTaxSummary.tax_total) }}</span><strong>Total unchanged: {{ money(billTaxSummary.gross_total) }}</strong></div>
						</template>
					</section>
					<div v-if="bill.request" class="total"><span>Matched deliveries</span><strong>{{ money(matchedBillTotal) }} of {{ money(bill.request.amount) }} approved</strong></div>
					<div v-else class="total"><span>Full bill total for this delivery</span><strong>{{ money(order.receipts.find(row => row.name === bill.receipt)?.grand_total) }}</strong></div>
					<p class="field-help">Unused advance available from this order: {{ money(Math.max(0, Number(order.advance_paid || 0) - totalApplied)) }}</p>
					<label v-if="!bill.request" class="field-label">{{ selectedBill ? 'Replacement supplier bill (optional)' : 'Supplier bill *' }}<input :key="bill.receipt" type="file" class="upload" accept=".pdf,.png,.jpg,.jpeg" :required="!selectedBill" @change="pickFile($event, 'invoice')" /></label>
					<label v-if="order.can_override_bill_budget" class="field-label">Budget override reason (if needed)<textarea v-model.trim="bill.budget_override_reason" class="field-input" rows="2" maxlength="1000" /></label>
					<div class="action-bar"><button class="btn-primary" :disabled="saving || !bill.items.length || !billMatchesRequest || (bill.record_tax_breakup && !!billTaxSummary.error)">{{ saving ? 'Posting…' : 'Authorise and post bill' }}</button></div>
				</form>

				<form v-if="action === 'payment'" class="panel space-y-5" @submit.prevent="payVendor">
					<div class="flex items-center justify-between"><h2 class="section-title">{{ payment.invoice ? 'Record supplier bill payment' : 'Record supplier advance' }}</h2><button type="button" class="text-sm text-muted" @click="action = ''">Close</button></div>
					<div class="fields"><label v-if="payment.invoice" class="field-label">Supplier bill<select v-model="payment.invoice" class="field-input" @change="updatePaymentAmount"><option v-for="invoice in order.invoices.filter(row => Number(row.outstanding_amount) > 0)" :key="invoice.name" :value="invoice.name">{{ invoice.bill_no }} · {{ money(invoice.outstanding_amount) }} remaining</option></select></label><SearchSelect v-model="payment.paid_from" label="Pay from *" :options="paymentOptions" placeholder="Choose a bank or cash ledger" empty-text="No matching bank or cash ledger is available." selection-error="Choose a bank or cash ledger." :required="true" />
						<label class="field-label">Amount (INR) *<input v-model.number="payment.amount" class="field-input" type="number" min="0.01" :max="paymentMaximum" :readonly="!!payment.supplier_request" step="0.01" required /><small class="field-help">{{ payment.supplier_request ? 'Manager-approved amount' : 'Maximum ' + money(paymentMaximum) }}</small></label>
						<label class="field-label">Payment posting date *<input v-model="payment.posting_date" class="field-input" type="date" :max="workspace.today" required /></label>
						<label class="field-label">Mode of payment<select v-model="payment.mode_of_payment" class="field-input"><option value="">Not specified</option><option v-for="mode in availableModes" :key="mode.name" :value="mode.name">{{ mode.name }}</option></select></label>
						<template v-if="paymentBank"><label class="field-label">Bank transaction reference *<input v-model="payment.reference_no" class="field-input" required /></label><label class="field-label">Transaction reference date *<input v-model="payment.reference_date" class="field-input" type="date" :max="workspace.today" required /></label></template>
					</div>
					<p v-if="paymentAccount?.account_type === 'Cash'" class="field-help">Cash payments are limited to {{ money(workspace.cash_payment_limit) }} under the current accounts settings.</p>
					<label class="flex items-start gap-3 text-sm"><input v-model="paymentConfirmed" class="mt-1" type="checkbox" required /><span>I confirm this money has been paid to the supplier.</span></label>
					<div class="action-bar"><button class="btn-primary" :disabled="saving || !paymentConfirmed">{{ saving ? 'Recording…' : 'Record payment' }}</button></div>
				</form>

				<section v-if="order.receipts.length" class="panel space-y-4">
					<h2 class="section-title">Delivery history</h2>
					<article v-for="receipt in order.receipts" :key="receipt.name" class="item-card">
						<strong>{{ receipt.name }}</strong><p class="mt-1 text-sm text-muted">{{ dateLabel(receipt.posting_date) }}</p>
						<p v-for="item in receipt.items" :key="item.name" class="mt-2 text-sm">{{ lineLabel(item) }} · {{ item.qty }} {{ item.uom }} received</p>
						<div v-if="receipt.supplier_bill" class="mt-3 border-t border-line pt-3 text-sm">
							<span class="font-medium">{{ unbilledReceipts.includes(receipt) ? 'Bill sent to Accounts' : 'Bill supplied by requester' }}</span>
							<a :href="receipt.supplier_bill.file_url" class="ml-2 break-all text-accent underline" target="_blank" rel="noopener">{{ receipt.supplier_bill.file_name }}</a>
						</div>
					</article>
				</section>
				<section v-if="order.invoices.length" class="panel space-y-4"><h2 class="section-title">Supplier bills</h2><article v-for="invoice in order.invoices" :key="invoice.name" class="item-card"><div class="flex flex-wrap justify-between gap-3"><div><strong>{{ invoice.bill_no }}</strong><p class="mt-1 text-sm text-muted">{{ invoice.name }} · {{ dateLabel(invoice.bill_date) }}</p></div><strong>{{ money(invoice.grand_total) }}</strong></div><div class="mt-4 fields text-sm"><p>Advance applied: {{ money(invoice.total_advance) }}</p><p>Still payable: <strong>{{ money(invoice.outstanding_amount) }}</strong></p></div>
					<ul v-if="invoice.items?.length" class="mt-4 divide-y divide-line border-t border-line text-sm">
						<li v-for="(item, index) in invoice.items" :key="index" class="flex justify-between gap-3 py-2">
							<span><strong class="block">{{ item.item_name }}</strong><span class="text-muted">{{ item.expense_account }}</span></span>
							<strong>{{ money(item.amount) }}</strong>
						</li>
					</ul>
					<details v-if="workspace.capabilities.accounts && invoice.tax_breakup" class="mt-5 rounded-xl border border-line bg-surface p-4"><summary class="cursor-pointer text-sm font-semibold">Included tax breakup — Accounts record</summary><p class="field-help">{{ invoice.tax_breakup.treatment }}. No GST credit is claimed.</p><div v-for="(row, index) in invoice.tax_breakup.items" :key="index" class="mt-4 space-y-2 border-t border-line pt-4 text-sm"><strong>{{ row.item_name }}</strong><div class="fields"><p>Value before taxes: {{ money(row.base_amount) }}</p><p>Tax-inclusive cost: {{ money(row.gross_amount) }}</p><p v-for="field in purchaseTaxFields" :key="field.key">{{ field.label }}: {{ money(row[field.key]) }}</p></div></div><p class="field-help">Recorded by {{ invoice.tax_breakup.recorded_by }} · {{ dateLabel(invoice.tax_breakup.recorded_on) }}</p></details>
				</article></section>
				<section v-if="order.payments.length" class="panel space-y-4"><h2 class="section-title">Payment history</h2><article v-for="entry in order.payments" :key="entry.name" class="item-card"><div class="flex flex-wrap justify-between gap-3"><div><strong>{{ entry.name }}</strong><p class="mt-1 text-sm text-muted">{{ dateLabel(entry.posting_date) }} · {{ entry.reference_no || 'Cash' }}</p><p class="mt-1 text-xs text-muted">{{ entry.paid_from }}</p></div><strong>{{ money(entry.paid_amount) }}</strong></div></article></section>
				<section v-if="order.attachments.length" class="panel space-y-3"><h2 class="section-title">Supporting documents</h2><a v-for="file in order.attachments" :key="`${file.attached_to_name}-${file.file_url}`" :href="file.file_url" class="block break-words text-sm text-accent underline" target="_blank" rel="noopener">{{ file.file_name }} <span class="text-muted">· {{ file.attached_to_name }}</span></a></section>
				<section v-if="order.history?.length" class="panel">
					<h2 class="section-title">Order history</h2>
					<ul class="mt-3 divide-y divide-line">
						<li v-for="(event, index) in order.history" :key="index" class="py-3 text-sm">
							<p>{{ plain(event.content) }}</p>
							<p class="mt-1 text-muted">{{ event.comment_by }} · {{ dateLabel(event.creation) }}</p>
						</li>
					</ul>
				</section>

				<section v-if="workspaceView === 'approvals' && order.actions.review" class="panel space-y-5"><h2 class="section-title">Review purchase order</h2><p class="field-help">{{ order.actions.approval_flags.can_approve ? 'This order is within your current approval authority.' : 'A higher authority is required for approval.' }}</p><label class="field-label">Review notes<textarea v-model="reviewNote" class="field-input" rows="3" /></label><div class="action-bar"><button v-if="order.actions.transitions.includes('Reject')" class="btn-secondary" :disabled="saving" @click="review('Reject')">Reject order</button><button v-if="order.actions.approval_flags.can_escalate" class="btn-secondary" :disabled="saving" @click="review('Escalate')">Escalate</button><button v-if="order.actions.transitions.includes('Approve')" class="btn-primary" :disabled="saving" @click="review('Approve')">Approve purchase order</button></div></section>
			</template>

			<details v-if="!reviewProject && workspaceView === 'accounts' && workspace.capabilities.manage_suppliers && !order" class="panel">
				<summary class="cursor-pointer font-semibold">Register a supplier</summary>
				<form class="mt-5 max-w-2xl space-y-4" @submit.prevent="createSupplier">
					<PurchaseSupplierFields :details="supplier" />
					<button class="btn-secondary" :disabled="saving">Save supplier</button>
				</form>
			</details>
		</template>
	</div>
</template>

<script setup>
import { uid } from "../lib/uid";
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import PageHeader from '../components/PageHeader.vue';
import SupplierRequestQueue from '../components/SupplierRequestQueue.vue';
import ProgressTracker from "../components/ProgressTracker.vue";
import { purchaseSteps } from "../lib/requestProgress.js";
import Icon from '../components/Icon.vue';
import SearchSelect from '../components/SearchSelect.vue';
import PurchaseSupplierFields from '../components/PurchaseSupplierFields.vue';
import { call } from '../lib/frappe';
import { homePayload, loadHomePayload } from '../lib/home';
import { projectPurchaseLinks } from '../lib/workspaceNavigation';
import { purchaseTaxFields, purchaseTaxSummary } from '../lib/purchaseTaxBreakup';

const props = defineProps({ workspaceView: { type: String, default: 'requests' } });
const API = 'volunteering.volunteering.vendor_purchases.';
const FOLLOWUPS = 'volunteering.volunteering.purchase_followups.';
const route = useRoute(), router = useRouter();
const pageInfo = computed(() => ({
	requests: { title: 'My purchase requests', path: '/vendor-purchases', subtitle: 'Raise a purchase request and track the orders you submitted. Approval and Accounts work have separate pages.', empty: 'No purchase requests match. Create a purchase order to begin.' },
	approvals: { title: 'Purchase approvals', path: '/purchase-approvals', subtitle: 'Review only the pending purchase requests assigned to you. This is separate from your own requests and Accounts processing.', empty: 'No pending purchase requests are assigned to you that match this search.' },
	accounts: { title: 'Approved purchases — Accounts', path: '/purchase-accounts', subtitle: 'Process approved purchase orders: supplier advances, deliveries, supplier bills and final payments.', empty: 'No approved purchase orders match these filters.' },
}[props.workspaceView]));
const workspace = ref(null), order = ref(null), loading = ref(true), saving = ref(false);
const error = ref(''), message = ref(''), editing = ref(false), action = ref(''), filter = ref(''), search = ref(''), reviewNote = ref('');
const budgetWarnings = ref([]);
const projectFilter = computed(() => typeof route.query.project === 'string' ? route.query.project : '');
const reviewProject = computed(() => typeof route.query.review_project === 'string' ? route.query.review_project : '');
const approvalHistory = computed(() => route.query.approved === '1');
const projectViews = computed(() => projectPurchaseLinks(homePayload.value, projectFilter.value));
const key = () => uid();
const blankSupplier = () => ({ name: '', phone: '', address: '', pan: '', gstin: '' });
const blankItem = () => ({ key: key(), item_code: '', item_reference: '', description: '', uom: 'Nos', qty: 1, rate: '', unit_price_before_tax: '', tax_percent: '', warehouse: '' });
const blankOrder = () => ({ request_key: key(), supplier: '', supplier_details: blankSupplier(), project: '', transaction_date: workspace.value?.today || '', schedule_date: workspace.value?.today || '', terms: '', items: [blankItem()] });
const form = reactive(blankOrder()), delivery = reactive({}), billUpload = reactive({}), bill = reactive({}), payment = reactive({});
const proofs = reactive({ order: null, receive: null, supplier: null, invoice: null });
const returnNotes = reactive({});
const paymentConfirmed = ref(false);
const supplier = reactive(blankSupplier());
const supplierMode = ref('existing'), supplierMatches = ref([]);
const supplierOptions = computed(() => (workspace.value?.suppliers || []).map(row => ({ value: row.name, label: row.supplier_name })));
const supplierLabel = computed(() => supplierMode.value === 'new' ? form.supplier_details.name : supplierOptions.value.find(row => row.value === form.supplier)?.label);
const expenseOptions = computed(() => (workspace.value?.expense_accounts || []).map(row => ({ value: row.name, label: row.account_name })));
const warehouseOptions = computed(() => (workspace.value?.warehouses || []).map(row => ({ value: row.name, label: row.warehouse_name })));
const paymentOptions = computed(() => (workspace.value?.payment_accounts || []).map(row => ({ value: row.name, label: row.account_name, description: row.account_type })));
const itemsTotal = computed(() => form.items.reduce((sum, row) => sum + Number(row.qty || 0) * Number(row.rate || 0), 0));
const legacyTaxes = computed(() => !!order.value && order.value.prices_include_tax === false);
const billTaxSummary = computed(() => purchaseTaxSummary(bill.items));
const filterOptions = computed(() => props.workspaceView === 'requests'
	? [{ value: '', label: 'All my requests' }, ...['Draft', 'Pending Approval', 'Approved', 'Rejected'].map(value => ({ value, label: value }))]
	: props.workspaceView === 'approvals' ? [{ value: '', label: 'Awaiting my approval' }]
		: [{ value: '', label: 'All approved orders' }, ...['Awaiting delivery', 'Awaiting bill', 'Bills ready for review', 'Awaiting payment', 'Received and billed'].map(value => ({ value, label: value }))]);
const summaryCards = computed(() => {
	const orders = workspace.value?.orders || [];
	if (props.workspaceView === 'requests') return [{ label: 'My requests', value: orders.length }, { label: 'Awaiting approval', value: orders.filter(row => row.workflow_state === 'Pending Approval').length }, { label: 'Drafts and rejected requests', value: orders.filter(row => ['Draft', 'Rejected'].includes(row.workflow_state)).length }];
	if (props.workspaceView === 'approvals') return [{ label: 'Assigned to me', value: orders.length }, { label: 'Total requested', value: money(orders.reduce((sum, row) => sum + Number(row.grand_total || 0), 0)) }, { label: 'Projects', value: new Set(orders.map(row => row.project)).size }];
	return [{ label: 'Approved orders', value: orders.length }, { label: 'Awaiting delivery', value: orders.filter(row => Number(row.per_received || 0) < 100).length }, { label: 'Bills awaiting payment', value: orders.filter(row => Number(row.outstanding_amount) > 0).length }];
});
const matchesFilter = row => !filter.value || (filter.value === 'Awaiting payment' ? Number(row.outstanding_amount) > 0
	: filter.value === 'Awaiting delivery' ? Number(row.per_received || 0) < 100
		: filter.value === 'Awaiting bill' ? Number(row.per_received || 0) > Number(row.per_billed || 0)
			: filter.value === 'Bills ready for review' ? row.bill_ready
			: filter.value === 'Received and billed' ? Number(row.per_received) >= 100 && Number(row.per_billed) >= 100 : row.workflow_state === filter.value);
const visibleOrders = computed(() => (workspace.value?.orders || []).filter(row => matchesFilter(row) && `${row.name} ${row.supplier_name} ${row.project}`.toLowerCase().includes(search.value.toLowerCase())));
const totalPaid = computed(() => (order.value?.payments || []).reduce((sum, row) => sum + Number(row.paid_amount || 0), 0));
const totalApplied = computed(() => (order.value?.invoices || []).reduce((sum, row) => sum + Number(row.total_advance || 0), 0));
const totalOutstanding = computed(() => (order.value?.invoices || []).reduce((sum, row) => sum + Number(row.outstanding_amount || 0), 0));
const canPayAdvance = computed(() => workspace.value?.advance_setup?.ready && !order.value?.invoices.length && Number(order.value?.advance_paid || 0) < Number(order.value?.grand_total || 0));
const unbilledReceipts = computed(() => (order.value?.receipts || []).filter(row => row.items.some(item => Number(item.billed_amt || 0) + 0.005 < Number(item.amount))));
const selectedBill = computed(() => unbilledReceipts.value.find(row => row.name === bill.receipt)?.supplier_bill);
const supplierRequests = computed(() => order.value?.supplier_requests || []);
const matchedBillTotal = computed(() => (bill.items || []).reduce((sum, item) => sum + Number(item.amount), 0));
const billMatchesRequest = computed(() => !bill.request || legacyTaxes.value || (
	Math.round(matchedBillTotal.value * 100) === Math.round(Number(bill.request.amount) * 100)
));
const legacyActionAllowed = kind => !order.value.requires_supplier_review && !supplierRequests.value.some(request =>
	request.kind === kind && ['Pending Manager Approval', 'Pending Accounts'].includes(request.status)
);
const paymentAccount = computed(() => workspace.value?.payment_accounts.find(row => row.name === payment.paid_from));
const paymentBank = computed(() => paymentAccount.value?.account_type === 'Bank');
const availableModes = computed(() => (workspace.value?.modes || []).filter(row => row.type === paymentAccount.value?.account_type));
const paymentMaximum = computed(() => payment.invoice ? Number(order.value?.invoices.find(row => row.name === payment.invoice)?.outstanding_amount || 0) : Number(order.value?.grand_total || 0) - Number(order.value?.advance_paid || 0));
const money = amount => new Intl.NumberFormat('en-IN', { style: 'currency', currency: workspace.value?.currency || 'INR' }).format(Number(amount || 0));
const dateLabel = date => date ? String(date).slice(0, 10).split('-').reverse().join('/') : '—';
const plain = html => String(html || '').replace(/<[^>]*>/g, '').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>');

let loadRevision = 0;
function readWorkspace() {
	return call(`${API}get_purchase_workspace`, {
		view: props.workspaceView,
		project: route.query.new === '1' ? undefined : projectFilter.value || undefined,
	});
}
async function load() {
	const revision = ++loadRevision;
	loading.value = true; error.value = ''; action.value = ''; budgetWarnings.value = [];
	try {
		// Clear the previous perspective before awaiting a restricted page, so a
		// denied route never leaves another page's orders or actions on screen.
		workspace.value = null; order.value = null; editing.value = false;
		if (reviewProject.value || approvalHistory.value) {
			if (!route.query.order) throw new Error('Choose a purchase order to review.');
			const view = reviewProject.value ? 'project-review' : 'approval-history';
			const nextOrder = await call(`${API}get_purchase`, { name: route.query.order, view, project: reviewProject.value || undefined });
			if (revision !== loadRevision) return;
			order.value = nextOrder;
			workspace.value = { currency: nextOrder.currency, capabilities: { accounts: Boolean(reviewProject.value) } };
			return;
		}
		if (route.query.new === '1' && props.workspaceView !== 'requests') { await router.replace({ path: '/vendor-purchases', query: { new: '1', project: route.query.project } }); return; }
		const nextWorkspace = await readWorkspace();
		if (revision !== loadRevision) return;
		const nextOrder = route.query.order ? await readOrder(route.query.order) : null;
		if (revision !== loadRevision) return;
		workspace.value = nextWorkspace;
		filter.value = props.workspaceView === 'accounts' && route.query.view === 'payments' ? 'Awaiting payment' : '';
		order.value = nextOrder;
		editing.value = route.query.new === '1' && workspace.value.capabilities.create;
		if (route.query.new === '1' && !editing.value) throw new Error('Your account cannot raise purchase orders. You can still view your purchase history.');
		if (editing.value) {
			const project = workspace.value.projects.some(row => row.value === route.query.project) ? route.query.project : '';
			Object.assign(form, blankOrder(), { project });
			supplierMode.value = 'existing';
		}
	} catch (e) {
		if (revision === loadRevision) error.value = e.message;
	} finally {
		if (revision === loadRevision) loading.value = false;
	}
}
const readOrder = (name, project = projectFilter.value) => call(`${API}get_purchase`, { name, view: props.workspaceView, project: project || undefined });
function goList() { return router.push({ path: pageInfo.value.path, query: { project: projectFilter.value || undefined } }); }
function openOrder(name) { router.push({ path: pageInfo.value.path, query: { order: name, project: projectFilter.value || undefined } }); }
function newOrder() { router.push({ path: '/vendor-purchases', query: { new: '1', project: projectFilter.value || undefined } }); }
function editOrder() {
	const current = order.value;
	supplierMode.value = current.supplier_details ? 'new' : 'existing';
	Object.assign(form, {
		...blankOrder(), supplier: current.supplier || '', supplier_details: current.supplier_details || blankSupplier(),
		project: current.project, transaction_date: current.transaction_date, schedule_date: current.schedule_date, terms: plain(current.terms),
		items: current.items.map(row => ({
			...blankItem(), item_code: row.custom_item ? '' : row.item_code, item_name: row.item_name,
			description: plain(row.description), item_reference: row.item_reference || '', uom: row.uom, qty: row.qty, rate: row.rate,
			unit_price_before_tax: row.unit_price_before_tax ?? '', tax_percent: row.tax_percent ?? '',
			warehouse: row.warehouse || '',
			is_stock_item: row.is_stock_item ?? workspace.value.items?.find(item => item.name === row.item_code)?.is_stock_item,
		})),
	});
	editing.value = true;
}
function updateUnitPrice(item, field, event) {
	item[field] = event.target.value === '' ? '' : event.target.valueAsNumber;
	if (item.unit_price_before_tax === '' || item.tax_percent === '') return;
	const base = Math.round(item.unit_price_before_tax * 100);
	const percent = Math.round(item.tax_percent * 100);
	if (!Number.isSafeInteger(base) || base <= 0 || !Number.isInteger(percent) || percent < 0 || percent > 10000) return;
	item.rate = Number((BigInt(base) * BigInt(10000 + percent) + 5000n) / 10000n) / 100;
}
function useSupplier(match) {
	if (!supplierOptions.value.some(option => option.value === match.name)) workspace.value.suppliers.push(match);
	form.supplier = match.name;
	supplierMode.value = 'existing';
}
async function run(task, success) {
	if (saving.value) return;
	saving.value = true; error.value = ''; message.value = ''; budgetWarnings.value = [];
	try { await task(); message.value = success; await loadHomePayload().catch(() => {}); } catch (e) { error.value = e.message; } finally { saving.value = false; }
}
async function saveOrder(submit) {
	await run(async () => {
		const details = {
			...form, supplier: supplierMode.value === 'existing' ? form.supplier : '',
			supplier_details: supplierMode.value === 'new' ? form.supplier_details : null,
			items: form.items.map(({ item_code, item_reference, description, uom, qty, rate, warehouse, unit_price_before_tax, tax_percent }) => ({ item_code, item_reference, description, uom, qty, rate, warehouse, unit_price_before_tax, tax_percent })),
			proof: proofs.order,
		};
		const result = await call(`${API}save_purchase`, { details, name: order.value?.name || null, modified: order.value?.modified || null, submit: submit ? 1 : 0 });
		const project = projectFilter.value ? (result.project || details.project) : '';
		order.value = await readOrder(result.name, project); editing.value = false; proofs.order = null;
		await router.replace({ path: '/vendor-purchases', query: { order: result.name, project: project || undefined } });
	}, submit ? 'Purchase submitted for approval.' : 'Purchase draft saved.');
}
async function enableAdvances() { await run(async () => { workspace.value.advance_setup = await call(`${API}configure_vendor_advances`); }, 'Supplier advance accounting is ready.'); }
async function review(decision) {
	await run(async () => { await call(`${API}review_purchase`, { name: order.value.name, modified: order.value.modified, action: decision, reason: reviewNote.value }); await goList(); }, `Purchase decision recorded: ${decision}.`);
}
async function reviewSupplierRequest(details) {
	await run(async () => {
		await call(`${FOLLOWUPS}review_purchase_followup`, details);
		workspace.value = await readWorkspace();
	}, 'Supplier request decision saved.');
}
async function returnSupplierRequest(request) {
	await run(async () => {
		await call(`${FOLLOWUPS}return_supplier_request`, {
			name: request.name, modified: request.modified, note: returnNotes[request.name],
		});
		delete returnNotes[request.name];
		order.value = await readOrder(order.value.name);
		action.value = '';
	}, 'Supplier request returned.');
}
function startReceive() {
	action.value = 'receive'; proofs.receive = null;
	Object.assign(delivery, { request_key: key(), posting_date: workspace.value.today, delivery_note: '', items: order.value.items.filter(row => Number(row.qty) > Number(row.received_qty || 0)).map(row => ({ order_item: row.name, label: lineLabel(row), qty: Number(row.qty) - Number(row.received_qty || 0), maximum: Number(row.qty) - Number(row.received_qty || 0) })) });
}
async function receiveGoods() {
	await run(async () => { const name = order.value.name; await call(`${API}record_goods_received`, { name, details: { request_key: delivery.request_key, posting_date: delivery.posting_date, delivery_note: delivery.delivery_note, items: delivery.items.map(({ order_item, qty }) => ({ order_item, qty })), proof: proofs.receive } }); order.value = await readOrder(name); action.value = ''; }, 'Goods receipt recorded.');
}
function startSupplierRequest(kind) {
	action.value = 'supplier-request';
	proofs.supplier = null;
	Object.assign(billUpload, {
		request_key: key(), kind, amount: '', reason: '', bill_no: '', bill_date: '',
	});
}
async function sendSupplierRequest() {
	if (billUpload.kind === 'Supplier Bill' && !proofs.supplier) return;
	await run(async () => {
		const name = order.value.name;
		await call(`${FOLLOWUPS}submit_purchase_followup`, { name, details: { ...billUpload, proof: proofs.supplier } });
		order.value = await readOrder(name);
		action.value = '';
	}, 'Supplier request submitted for manager approval.');
}
function startInvoice(request = null) {
	action.value = 'invoice';
	const receipt = request ? null : (unbilledReceipts.value.find(row => row.supplier_bill) || unbilledReceipts.value[0]);
	proofs.invoice = null;
	Object.assign(bill, {
		request_key: key(), request, receipt: receipt?.name || '', receipts: [],
		record_tax_breakup: false, budget_override_reason: '', items: [],
		bill_no: request?.bill_no || '', bill_date: request?.bill_date || (request ? '' : workspace.value.today),
		due_date: workspace.value.today,
	});
	chooseReceipt();
}
function lineLabel(row) {
	const description = row.custom_item ? plain(row.description) : row.item_name;
	return row.item_reference ? `${description} · ${row.item_reference}` : description;
}
function chooseReceipt() {
	if (!bill.request) {
		proofs.invoice = null;
		bill.bill_no = selectedBill.value?.bill_no || '';
		bill.bill_date = selectedBill.value?.bill_date || workspace.value.today;
	}
	const selectedReceipts = bill.request ? bill.receipts : [bill.receipt];
	const oldItems = new Map(bill.items.map(row => [row.receipt_item, row]));
	bill.items = unbilledReceipts.value.filter(row => selectedReceipts.includes(row.name))
		.flatMap(row => row.items.filter(item => Number(item.billed_amt || 0) + 0.005 < Number(item.amount)))
		.map(row => oldItems.get(row.name) || {
			receipt_item: row.name, label: lineLabel(row), qty: row.qty, rate: row.rate,
			amount: Number(row.amount) - Number(row.billed_amt || 0),
			expense_account: '', tax_breakup: { cgst: '', sgst: '', igst: '', other_tax: '' },
		});
}
async function recordBill() {
	if (bill.record_tax_breakup && billTaxSummary.value.error) { error.value = billTaxSummary.value.error; return; }
	const details = { request_key: bill.request_key, receipt: bill.receipt, bill_no: bill.bill_no, bill_date: bill.bill_date, due_date: bill.due_date, items: bill.items.map(({ receipt_item, expense_account }) => ({ receipt_item, expense_account })), proof: proofs.invoice };
	if (bill.request) {
		details.supplier_request = bill.request.name;
		details.receipts = bill.receipts;
	} else if (!details.proof && selectedBill.value) details.submitted_bill = selectedBill.value.submission_key;
	if (bill.record_tax_breakup) details.tax_breakup = billTaxSummary.value.items.map(({ receipt_item, cgst, sgst, igst, other_tax }) => ({ receipt_item, cgst, sgst, igst, other_tax }));
	if (bill.budget_override_reason) details.budget_override_reason = bill.budget_override_reason;
	await run(async () => {
		const name = order.value.name;
		const result = await call(`${API}record_supplier_invoice`, { name, details });
		order.value = await readOrder(name);
		budgetWarnings.value = result?.budget_warnings || [];
		action.value = '';
	}, 'Supplier bill authorised and posted. Available advances were applied.');
}
function startPayment(invoice, request = null) {
	action.value = 'payment';
	paymentConfirmed.value = false;
	Object.assign(payment, {
		request_key: key(), invoice, supplier_request: request?.name || undefined, paid_from: '',
		amount: request?.amount || '', posting_date: workspace.value.today,
		reference_no: '', reference_date: workspace.value.today, mode_of_payment: '',
	});
	if (!request) updatePaymentAmount();
}
function updatePaymentAmount() { payment.amount = paymentMaximum.value; }
async function payVendor() { await run(async () => { const name = order.value.name; await call(`${API}record_vendor_payment`, { name, details: { ...payment } }); order.value = await readOrder(name); action.value = ''; }, 'Supplier payment recorded.'); }
async function createSupplier() {
	await run(async () => {
		await call(`${API}create_purchase_master`, { kind: 'supplier', details: supplier });
		Object.assign(supplier, blankSupplier());
		workspace.value = await readWorkspace();
	}, 'Supplier saved.');
}
async function pickFile(event, target) {
	proofs[target] = null;
	const file = event.target.files?.[0]; if (!file) return;
	if (!/\.(pdf|png|jpe?g)$/i.test(file.name) || file.size > 5 * 1024 * 1024) { error.value = 'Choose a PDF, PNG or JPEG file up to 5 MB.'; event.target.value = ''; return; }
	try { const content = await new Promise((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result).split(',')[1]); reader.onerror = reject; reader.readAsDataURL(file); }); proofs[target] = { file_name: file.name, content }; } catch { error.value = 'The document could not be read.'; }
}
watch(() => payment.paid_from, () => { payment.mode_of_payment = ''; });
watch(() => [supplierMode.value, form.supplier_details.pan, editing.value], async ([mode, pan, isEditing], _previous, onCleanup) => {
	supplierMatches.value = [];
	if (!isEditing || mode !== 'new' || !/^[A-Z]{5}\d{4}[A-Z]$/i.test(pan)) return;
	let current = true;
	onCleanup(() => { current = false; });
	const result = await call(`${API}find_purchase_supplier`, { pan }).catch(() => null);
	if (current) supplierMatches.value = result?.suppliers || [];
});
watch(() => route.fullPath, load);
onMounted(load);
</script>

<style scoped>
.item-badge { @apply inline-flex h-6 w-6 items-center justify-center rounded-full bg-navy-900 text-[11px] font-bold text-white; }
.panel { @apply rounded-2xl border border-line bg-surface p-4 shadow-soft sm:p-6; }
.section-title { @apply text-lg font-semibold text-ink; }
.fields { @apply grid gap-5 sm:grid-cols-2; }
.field-label { @apply block min-w-0 text-sm font-medium text-ink; }
.field-input { @apply mt-2 block min-h-11 w-full min-w-0 rounded-xl border border-line bg-surface px-3 py-2.5 text-base font-normal text-ink; }
.field-help { @apply mt-2 block text-sm font-normal leading-relaxed text-muted; }
.summary { @apply min-w-0 rounded-2xl border border-line bg-surface p-5; box-shadow: var(--shadow-soft); }
.summary span { @apply block text-sm text-muted; }.summary strong { @apply mt-1.5 block font-display text-2xl font-semibold tabular-nums text-ink; }.summary small { @apply mt-2 block text-xs text-muted; }
.purchase-row { @apply flex w-full items-center gap-4 px-4 py-3.5 text-left transition-colors sm:px-6; }
.purchase-row + .purchase-row { border-top: 1px solid var(--line); }
.purchase-row:hover { background: color-mix(in srgb, var(--navy-50) 70%, transparent); }
.purchase-row__icon { @apply hidden h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-navy-50 text-navy-900 sm:inline-flex; }
.purchase-row__progress { @apply hidden w-36 shrink-0 sm:block; }
.meter { @apply mt-0.5 block h-1.5 overflow-hidden rounded-full bg-soft; }
.meter > span { @apply block h-full rounded-full bg-ok; }
.meter--alt > span { @apply bg-navy-600; }
.text-ink-2 { color: var(--ink-2); }
.item-card { @apply min-w-0 rounded-xl border border-line bg-bg p-4; }
.total { @apply flex flex-wrap items-center justify-between gap-3 rounded-xl bg-accent-soft p-4 text-sm; }
.action-bar { @apply flex flex-wrap justify-end gap-3; }.action-bar button { @apply w-full sm:w-auto; }
.notice { @apply rounded-xl border p-4 text-sm leading-relaxed; }.error { @apply border-bad bg-bad-soft text-bad; }.success { @apply border-ok bg-ok-soft text-ink; }.setup { @apply border-line bg-accent-soft text-ink; }
.status-pill { @apply rounded-full bg-accent-soft px-3 py-1 text-xs font-semibold text-accent; }
.upload { @apply mt-2 block w-full min-w-0 rounded-xl border border-line bg-bg p-3 text-sm font-normal; }
.empty { @apply rounded-xl bg-bg p-6 text-center text-sm text-muted; }
</style>
