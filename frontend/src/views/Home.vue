<template>
	<div class="home space-y-6">
		<!-- Welcome band: who you are, what's waiting, the one or two things to do next. -->
		<div v-if="payload" class="home-hero">
			<img :src="'/assets/volunteering/brand/lotus-mark.png'" alt="" class="home-hero__lotus" width="220" height="186" />
			<div class="relative min-w-0">
				<h1 v-if="!payload.flags?.show_member_projects" class="home-hero__eyebrow">Home</h1>
				<p v-else class="home-hero__eyebrow">{{ todayLabel }}</p>
				<p class="home-hero__greeting">{{ greeting }}</p>
				<p class="home-hero__summary">
					<template v-if="waitingCount"><strong>{{ waitingCount }} {{ waitingCount === 1 ? "item needs" : "items need" }} you.</strong> Start with the oldest.</template>
					<template v-else><strong>You’re clear.</strong> {{ clearHint }}</template>
				</p>
			</div>
			<div v-if="payload.allowed && (waitingCount || logWork || payload.flags?.can_file_expense_claim_for_others)" class="home-hero__actions">
				<RouterLink v-if="waitingCount" to="/todos" class="hero-btn hero-btn--accent">Review what’s waiting<Icon name="arrow-right" size="sm" /></RouterLink>
				<RouterLink v-if="payload.flags?.can_file_expense_claim_for_others" :to="{ path: '/expense-claim', query: { for: 'another-employee' } }" class="hero-btn hero-btn--ghost"><Icon name="receipt" size="sm" />File a claim for another employee</RouterLink>
				<a v-if="logWork" :href="logWork.route" class="hero-btn hero-btn--ghost"><Icon name="clock" size="sm" />Log today’s work</a>
			</div>
		</div>

		<div v-if="error" class="message-error" role="alert">{{ error }}</div>
		<div v-else-if="!payload" class="space-y-4" aria-busy="true" aria-label="Loading Home">
			<span class="sr-only">Loading…</span>
			<div class="skeleton h-16 w-2/3 rounded-xl"></div>
			<div class="grid gap-4 md:grid-cols-2">
				<div v-for="n in 2" :key="n" class="skeleton h-44 rounded-2xl"></div>
			</div>
			<div class="grid gap-4 md:grid-cols-2">
				<div v-for="n in 2" :key="n" class="skeleton h-56 rounded-2xl"></div>
			</div>
		</div>
		<div v-else-if="!payload.allowed" class="form-card"><p class="text-ink">No staff actions are assigned to your account. You can view your profile or contact an administrator if you need staff access.</p></div>
		<template v-else>
			<!-- Projects: the first section for members, as compact cards that scale to many projects. -->
			<section v-if="showProjects" aria-labelledby="member-projects-title" class="min-w-0 space-y-3">
				<div class="flex flex-wrap items-center justify-between gap-2 px-1">
					<div class="flex items-center gap-2"><h1 id="member-projects-title" class="section-title">Your active projects</h1><span v-if="projects.length" class="section-title__count" :aria-label="`${projects.length} active`">{{ projects.length }}</span></div>
					<RouterLink to="/projects?view=approved" class="link-arrow">Open all projects<Icon name="arrow-right" size="sm" /></RouterLink>
				</div>
				<div v-if="projects.length" class="project-grid">
					<article v-for="project in visibleProjects" :key="project.name" class="proj" :class="toneClass(project.name)">
						<div class="flex items-start gap-3">
							<span class="proj__mono" aria-hidden="true">{{ monogram(project.project_name) }}</span>
							<div class="min-w-0 flex-1">
								<h2 class="truncate font-display text-[15px] font-semibold leading-snug text-ink"><RouterLink :to="{ path: '/projects', query: { project: project.name } }" class="proj__title" :title="project.purpose || undefined">{{ project.project_name }}</RouterLink></h2>
								<p class="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-xs text-muted">
									<span class="tabular-nums">{{ project.name }}</span>
									<span aria-hidden="true">·</span>
									<span class="proj__status"><span class="h-1.5 w-1.5 rounded-full bg-current"></span>{{ project.status }}</span>
									<template v-if="project.starts_on && timeline(project).label"><span aria-hidden="true">·</span><span>{{ timeline(project).label }}</span></template>
								</p>
							</div>
						</div>
						<div v-if="project.starts_on" class="proj__track" role="img" :aria-label="`${projectDate(project.starts_on)} to ${project.ends_on ? projectDate(project.ends_on) : 'no end date'}`" :title="`${projectDate(project.starts_on)} – ${project.ends_on ? projectDate(project.ends_on) : 'no end date'}`"><span :style="{ width: `${timeline(project).percent}%` }"></span></div>
						<div class="proj__actions">
							<RouterLink v-if="project.can_submit_expense" :to="{ path: '/expense-claim', query: { project: project.name } }" class="proj-primary"><Icon name="receipt" size="sm" />Submit an expense</RouterLink>
							<span v-else class="proj-note">Expense claims open once the project has an approved expense category.</span>
							<div class="ml-auto flex items-center gap-1.5">
								<RouterLink v-if="project.can_request_advance" :to="{ path: '/advances', query: { new: '1', project: project.name } }" class="proj-icon" aria-label="Request an advance" data-tip="Request an advance"><Icon name="advance" size="sm" /></RouterLink>
								<RouterLink to="/invoice-generator" class="proj-icon" aria-label="Prepare an invoice" data-tip="Prepare an invoice"><Icon name="invoice" size="sm" /></RouterLink>
								<RouterLink v-if="project.can_place_purchase_order !== false" :to="{ path: '/vendor-purchases', query: { new: '1', project: project.name } }" class="proj-icon" aria-label="Place purchase order" data-tip="Place purchase order"><Icon name="vendor" size="sm" /></RouterLink>
								<button v-else type="button" class="proj-icon" disabled aria-label="Place purchase order" data-tip="Your approval grade cannot raise purchase orders"><Icon name="vendor" size="sm" /></button>
								<RouterLink v-if="purchaseLinks[project.name]" :to="purchaseLinks[project.name]" class="proj-icon" aria-label="View purchase orders" data-tip="View purchase orders"><Icon name="document-history" size="sm" /></RouterLink>
							</div>
						</div>
					</article>
				</div>
				<div v-else class="kit-panel flex items-start gap-3 p-4 text-sm text-muted">
					<span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-soft text-muted"><Icon name="folder" size="sm" /></span>
					<span>No active projects list you as a member right now. Open all projects to see your previous work, or ask a Projects Manager to add you to an active project.</span>
				</div>
				<button v-if="hiddenProjects" type="button" class="show-more" :aria-expanded="showAllProjects" @click="showAllProjects = !showAllProjects">
					{{ showAllProjects ? "Show fewer projects" : `Show ${hiddenProjects} more ${hiddenProjects === 1 ? "project" : "projects"}` }}<Icon name="chevron-down" size="sm" :class="{ 'rotate-180': showAllProjects }" class="transition-transform" />
				</button>
			</section>

			<div class="today-grid" :class="{ 'today-grid--single': !hasRequests }">
				<!-- Decisions other people need from you. -->
				<section class="kit-panel min-w-0 overflow-hidden" aria-labelledby="waiting-title">
					<header class="panel-head">
						<h2 id="waiting-title" class="flex items-center gap-2 font-display text-base font-semibold text-ink">Waiting on you <span v-if="waitingCount" class="chip bg-marigold text-on-todo">{{ waitingCount }}</span></h2>
					</header>
					<ul v-if="waitingPreview.length">
						<li v-for="item in waitingPreview" :key="item.id || item.route">
							<a :href="item.route" class="wait-row group">
								<Avatar :name="item.title" size="sm" :tone="item.bucket === 'pay' ? 'amber' : ''" />
								<span class="min-w-0 flex-1">
									<span class="flex min-w-0 items-center gap-2"><span class="truncate text-sm font-semibold text-ink">{{ item.title }}</span><span v-if="item.kind" class="kind-tag shrink-0">{{ item.kind }}</span></span>
									<span class="block truncate text-xs text-muted">{{ item.subtitle }}</span>
								</span>
								<span v-if="age(item)" class="shrink-0 text-xs tabular-nums text-muted">{{ age(item) }}</span>
								<Icon name="arrow-right" size="sm" class="wait-row__arrow" />
							</a>
						</li>
					</ul>
					<p v-else class="flex items-center gap-2.5 px-5 pb-5 text-sm text-muted"><span class="flex h-7 w-7 items-center justify-center rounded-full bg-ok-soft text-ok"><Icon name="check" size="sm" /></span>Nothing waiting. You can get on with your own work.</p>
					<RouterLink v-if="waitingCount > waitingPreview.length" to="/todos" class="panel-more">{{ waitingCount - waitingPreview.length }} more waiting<Icon name="arrow-right" size="sm" /></RouterLink>
				</section>

				<!-- Where the person's own requests stand, and what they left half-done. -->
				<section v-if="hasRequests" class="kit-panel min-w-0 overflow-hidden" aria-labelledby="requests-title">
					<header class="panel-head">
						<h2 id="requests-title" class="font-display text-base font-semibold text-ink">Your requests</h2>
						<RouterLink to="/records" class="link-arrow">All records <Icon name="arrow-right" size="sm" /></RouterLink>
					</header>
					<ul v-if="requestRows.length">
						<li v-for="row in requestRows" :key="row.id">
							<a :href="row.href" class="req-row group">
								<span class="req-row__icon" :class="{ 'req-row__icon--due': row.due }"><Icon :name="row.icon" size="sm" /></span>
								<span class="min-w-0 flex-1 truncate text-sm font-medium text-ink">{{ row.label }}</span>
								<span :class="row.due ? 'pill pill--warn' : 'pill pill--info'">{{ row.value }}</span>
							</a>
						</li>
					</ul>
					<p v-else-if="!resumeItems.length" class="px-5 pb-5 text-sm text-muted">Nothing in progress. Requests you raise will show here until they are settled.</p>
					<div v-if="resumeItems.length" class="border-t border-line px-3 pb-3 pt-3">
						<div class="flex items-center justify-between gap-2 px-2 pb-1.5">
							<h3 class="eyebrow">Resume drafts</h3>
							<RouterLink v-if="resumeItems.length > resumePreview.length" to="/todos?bucket=resume" class="text-xs font-semibold text-navy-600 hover:text-navy-900">All {{ resumeItems.length }}</RouterLink>
						</div>
						<a v-for="item in resumePreview" :key="item.id" :href="item.route" class="req-row group">
							<span class="req-row__icon req-row__icon--due"><Icon name="document-history" size="sm" /></span>
							<span class="min-w-0 flex-1"><span class="block truncate text-sm font-medium text-ink">{{ item.title }}</span><span class="block truncate text-xs text-muted">{{ item.kind }} · {{ item.subtitle }}</span></span>
							<Icon name="arrow-right" size="sm" class="wait-row__arrow" />
						</a>
					</div>
				</section>
			</div>

			<!-- Shortcuts: role responsibilities, or day-to-day actions for everyone else. -->
			<section v-if="hasShortcuts" aria-label="Your shortcuts" class="min-w-0 space-y-3">
				<div class="flex items-end justify-between gap-2 px-1"><h2 class="section-title">Your shortcuts</h2><p class="hidden text-xs text-muted sm:block">Everything else is in the menu.</p></div>
				<ActionGrid v-if="focus.roleActions.length" title="Your responsibilities" icon="clipboard-check" :actions="focus.roleActions" variant="tiles" />
				<ActionGrid v-if="focus.projectActions.length" title="Project proposals" icon="folder" :actions="focus.projectActions" variant="tiles" />
				<ActionGrid v-if="focus.personalActions.length" title="Your day-to-day" icon="clock" :actions="focus.personalActions" variant="tiles" />
			</section>
		</template>
	</div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from "vue";
import { RouterLink } from "vue-router";
import { homePayload, loadHomePayload } from "../lib/home";
import { buildRecordKinds, homeFocus, projectPurchaseLinks } from "../lib/workspaceNavigation";
import ActionGrid from "../components/ActionGrid.vue";
import Avatar from "../components/Avatar.vue";
import Icon from "../components/Icon.vue";

const HOME_WAITING_CAP = 5;
const HOME_RESUME_CAP = 3;
const HOME_PROJECT_CAP = 4;
const error = ref("");
const showAllProjects = ref(false);
const payload = computed(() => homePayload.value);
const focus = computed(() => homeFocus(payload.value));
const showProjects = computed(() => Boolean(payload.value?.flags?.show_member_projects));
const purchaseLinks = computed(() => Object.fromEntries((payload.value?.member_projects || []).map((project) =>
	[project.name, projectPurchaseLinks(payload.value, project.name)[0]?.to],
)));
const hasShortcuts = computed(() => Boolean(focus.value.roleActions.length || focus.value.projectActions.length || focus.value.personalActions.length));

const projects = computed(() => payload.value?.member_projects || []);
// Phones show two projects so the queue below stays within reach.
const phone = typeof window !== "undefined" && window.matchMedia ? window.matchMedia("(max-width: 639px)") : null;
const isPhone = ref(Boolean(phone?.matches));
const syncPhone = (event) => { isPhone.value = event.matches; };
const projectCap = computed(() => (isPhone.value ? 2 : HOME_PROJECT_CAP));
const visibleProjects = computed(() => (showAllProjects.value ? projects.value : projects.value.slice(0, projectCap.value)));
const hiddenProjects = computed(() => Math.max(0, projects.value.length - projectCap.value));
// A stable accent per project so cards are easy to tell apart at a glance.
const TONES = ["proj--navy", "proj--teal", "proj--plum", "proj--amber", "proj--rose"];
function toneClass(key) {
	let hash = 0;
	for (const char of String(key || "")) hash = (hash * 31 + char.codePointAt(0)) >>> 0;
	return TONES[hash % TONES.length];
}
function monogram(name) {
	const words = String(name || "").replace(/[^\p{L}\p{N}\s]/gu, " ").trim().split(/\s+/).filter(Boolean);
	return (words.slice(0, 2).map((word) => word[0]).join("") || "•").toUpperCase();
}
function timeline(project) {
	const start = new Date(`${String(project.starts_on).slice(0, 10)}T00:00:00`).getTime();
	const end = project.ends_on ? new Date(`${String(project.ends_on).slice(0, 10)}T23:59:59`).getTime() : NaN;
	const today = Date.now();
	if (Number.isNaN(start)) return { percent: 0, label: "" };
	if (today < start) return { percent: 0, label: `Starts in ${Math.ceil((start - today) / 86400000)} days` };
	if (Number.isNaN(end)) return { percent: 100, label: `Day ${Math.floor((today - start) / 86400000) + 1}` };
	if (today > end) return { percent: 100, label: "Past end date" };
	const left = Math.ceil((end - today) / 86400000);
	return { percent: Math.round(((today - start) / (end - start)) * 100), label: `${left} ${left === 1 ? "day" : "days"} left` };
}
function projectDate(value) {
	const date = new Date(`${String(value).slice(0, 10)}T00:00:00`);
	return Number.isNaN(date.getTime()) ? String(value) : new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric" }).format(date);
}

const now = new Date();
const todayLabel = new Intl.DateTimeFormat("en-IN", { weekday: "long", day: "numeric", month: "long" }).format(now);
const greeting = computed(() => {
	const hour = now.getHours();
	const part = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
	const first = String(payload.value?.full_name || "").trim().split(/\s+/)[0];
	return first ? `${part}, ${first}` : part;
});

const waitingItems = computed(() => payload.value?.waiting || payload.value?.todos || []);
const waitingCount = computed(() => payload.value?.waiting_count ?? waitingItems.value.length);
const waitingPreview = computed(() => waitingItems.value.slice(0, HOME_WAITING_CAP));
function age(item) {
	const raw = item.raised_at || item.modified;
	const when = raw ? new Date(String(raw).replace(" ", "T")) : null;
	if (!when || Number.isNaN(when.getTime())) return "";
	const days = Math.floor((Date.now() - when.getTime()) / 86400000);
	if (days < 1) return "Today";
	if (days < 7) return `${days}d`;
	if (days < 60) return `${Math.floor(days / 7)}w`;
	return `${Math.floor(days / 30)}mo`;
}

const resumeItems = computed(() => payload.value?.resume || []);
const resumePreview = computed(() => resumeItems.value.slice(0, HOME_RESUME_CAP));
const timeActions = computed(() => payload.value?.actions?.time || []);
const logWork = computed(() => (payload.value?.flags?.show_time ? timeActions.value.find((action) => action.id === "log_work") : null) || null);
const showTime = computed(() => Boolean(payload.value?.flags?.show_time && timeActions.value.length));
const clearHint = computed(() => showTime.value ? "Log today’s work when you’re ready." : "Nothing needs you right now.");
const logsDue = computed(() => Number(logWork.value?.pending || 0));
// One row per kind of request that is still moving, with work logs first when some are due.
const requestRows = computed(() => {
	const rows = [];
	if (logWork.value) rows.push({ id: "logs", label: "Work logs to fill", icon: "clock", href: "/volunteering/work-logs", value: logsDue.value ? `${logsDue.value} ${logsDue.value === 1 ? "day" : "days"}` : "None", due: logsDue.value > 0 });
	for (const kind of buildRecordKinds(payload.value)) {
		if (kind.id === "log_work" || !kind.open) continue;
		rows.push({ id: kind.id, label: kind.label, icon: kind.icon, href: kind.href, value: `${kind.open} in progress`, due: false });
	}
	return rows;
});
const hasRequests = computed(() => Boolean(requestRows.value.length || resumeItems.value.length || buildRecordKinds(payload.value).length));

onUnmounted(() => phone?.removeEventListener?.("change", syncPhone));
onMounted(async () => {
	phone?.addEventListener?.("change", syncPhone);
	try { await loadHomePayload(); }
	catch (err) { error.value = err.message || String(err); }
});
</script>

<style scoped>
.home-hero {
	position: relative;
	display: flex;
	flex-wrap: wrap;
	align-items: flex-end;
	justify-content: space-between;
	gap: 1.25rem 2rem;
	overflow: hidden;
	padding: 1.375rem 1.25rem 1.375rem;
	border-radius: 20px;
	color: #fff;
	background:
		radial-gradient(120% 140% at 100% 0%, rgb(242 181 68 / 0.16), transparent 46%),
		radial-gradient(90% 120% at 0% 100%, rgb(27 63 120 / 0.9), transparent 60%),
		linear-gradient(135deg, var(--navy-900), var(--navy-800));
	box-shadow: 0 18px 40px -22px rgb(5 34 77 / 0.55);
}
@media (min-width: 768px) {
	.home-hero { padding: 1.75rem 2rem; }
}
.home-hero__lotus {
	position: absolute;
	right: -1.5rem;
	bottom: -2.5rem;
	width: 13.75rem;
	height: auto;
	opacity: 0.07;
	filter: brightness(0) invert(1);
	pointer-events: none;
	user-select: none;
}
.home-hero__eyebrow {
	margin-bottom: 0.375rem;
	font-family: theme("fontFamily.sans");
	font-size: 0.6875rem;
	font-weight: 600;
	letter-spacing: 0.09em;
	text-transform: uppercase;
	color: rgb(255 255 255 / 0.66);
}
.home-hero__greeting {
	font-family: theme("fontFamily.display");
	font-size: clamp(1.5rem, 1.2rem + 1vw, 2rem);
	font-weight: 600;
	line-height: 1.15;
	letter-spacing: -0.015em;
	color: #fff;
}
.home-hero__summary {
	margin-top: 0.5rem;
	font-size: 0.9375rem;
	color: rgb(255 255 255 / 0.76);
}
.home-hero__summary strong {
	font-weight: 600;
	color: #fff;
}
.home-hero__actions {
	position: relative;
	display: flex;
	flex-wrap: wrap;
	gap: 0.625rem;
}
.hero-btn {
	display: inline-flex;
	min-height: 2.75rem;
	align-items: center;
	justify-content: center;
	gap: 0.5rem;
	padding: 0.5rem 1.125rem;
	border-radius: 12px;
	font-size: 0.875rem;
	font-weight: 600;
	transition: background-color var(--dur-fast) ease, transform 100ms ease, box-shadow var(--dur) var(--ease-out);
}
.hero-btn:active { transform: scale(0.98); }
.hero-btn--accent {
	background: var(--marigold);
	color: var(--on-todo);
	box-shadow: 0 8px 20px -10px rgb(242 181 68 / 0.9);
}
.hero-btn--accent:hover { background: #f5c264; }
.hero-btn--ghost {
	background: rgb(255 255 255 / 0.1);
	color: #fff;
	box-shadow: inset 0 0 0 1px rgb(255 255 255 / 0.22);
}
.hero-btn--ghost:hover { background: rgb(255 255 255 / 0.17); }
.hero-btn:focus-visible { outline-color: var(--marigold); }
@media (max-width: 639px) {
	.home-hero__actions { width: 100%; }
	.hero-btn { flex: 1 1 10rem; }
}

.section-title { display: inline-flex; align-items: center; gap: 0.5rem; font-family: theme("fontFamily.display"); font-size: 1rem; font-weight: 600; color: var(--ink); }
.section-title__count { border-radius: 999px; background: var(--soft); padding: 0.0625rem 0.5rem; font-family: theme("fontFamily.sans"); font-size: 0.75rem; font-weight: 600; color: var(--muted); }

.project-grid { display: grid; gap: 0.875rem; }
@media (min-width: 900px) {
	.project-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
	/* A lone or odd last project takes the full row instead of leaving half of it empty. */
	.project-grid > .proj:last-child:nth-child(odd) { grid-column: 1 / -1; }
}
.proj {
	--tone: var(--navy-900);
	--tone-soft: var(--navy-50);
	position: relative;
	min-width: 0;
	border-radius: 18px;
	border: 1px solid var(--line);
	background:
		radial-gradient(120% 90% at 100% 0%, var(--tone-soft), transparent 55%),
		var(--surface);
	padding: 1.125rem 1rem 1rem;
	box-shadow: inset 0 3px 0 var(--tone), var(--shadow-soft);
	transition: box-shadow var(--dur) ease, border-color var(--dur-fast) ease, transform var(--dur) var(--ease-out);
}
@media (min-width: 640px) { .proj { padding: 1.25rem 1.25rem 1.125rem; } }
.proj:hover { border-color: color-mix(in srgb, var(--tone) 30%, var(--line)); box-shadow: inset 0 3px 0 var(--tone), var(--shadow-lift); transform: translateY(-1px); }
@media (prefers-reduced-motion: reduce) { .proj:hover { transform: none; } }
.proj--teal { --tone: #0f766e; --tone-soft: #e3f3f0; }
.proj--plum { --tone: #7c3a8c; --tone-soft: #f4e9f6; }
.proj--amber { --tone: #b45f06; --tone-soft: #fdf1df; }
.proj--rose { --tone: #be3455; --tone-soft: #fbe9ed; }
.proj__mono { display: inline-flex; width: 2.75rem; height: 2.75rem; flex-shrink: 0; align-items: center; justify-content: center; border-radius: 12px; background: var(--tone); font-family: theme("fontFamily.display"); font-size: 0.9375rem; font-weight: 600; letter-spacing: 0.02em; color: #fff; box-shadow: 0 6px 14px -8px var(--tone); }
.proj__title { background-image: linear-gradient(var(--tone), var(--tone)); background-size: 0 2px; background-position: 0 100%; background-repeat: no-repeat; transition: background-size var(--dur) var(--ease-out); }
.proj__title:hover { background-size: 100% 2px; }
.proj__status { display: inline-flex; align-items: center; gap: 0.25rem; font-weight: 600; color: var(--ok); }
.proj__track { margin-top: 0.75rem; height: 4px; overflow: hidden; border-radius: 999px; background: color-mix(in srgb, var(--tone) 12%, var(--soft)); }
.proj__track > span { display: block; height: 100%; border-radius: inherit; background: var(--tone); transition: width 600ms var(--ease-out); }

/* One row of actions: the common one labelled, the other three as icon buttons. */
.proj__actions { margin-top: 0.875rem; display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; }
/* Quiet by default: a tinted button in the project's colour, solid only on hover. */
.proj-primary { display: inline-flex; min-height: 2.375rem; align-items: center; gap: 0.5rem; border-radius: 10px; border: 1px solid color-mix(in srgb, var(--tone) 22%, var(--line)); background: var(--tone-soft); padding: 0.375rem 0.875rem; font-size: 0.8125rem; font-weight: 600; color: var(--tone); transition: background-color var(--dur-fast) ease, color var(--dur-fast) ease, border-color var(--dur-fast) ease, transform 100ms ease; }
.proj-primary:hover, .proj-primary:focus-visible { border-color: var(--tone); background: var(--tone); color: #fff; }
.proj-primary:active { transform: scale(0.98); }
.proj-note { font-size: 0.75rem; color: var(--muted); }
.proj-icon { position: relative; display: inline-flex; width: 2.375rem; height: 2.375rem; align-items: center; justify-content: center; border-radius: 10px; border: 1px solid var(--line); background: var(--surface); color: var(--tone); transition: background-color var(--dur-fast) ease, border-color var(--dur-fast) ease, transform 100ms ease; }
.proj-icon:hover:not(:disabled), .proj-icon:focus-visible { border-color: color-mix(in srgb, var(--tone) 35%, var(--line)); background: var(--tone-soft); }
.proj-icon:active:not(:disabled) { transform: scale(0.95); }
.proj-icon:disabled { cursor: not-allowed; opacity: 0.45; }
/* Label on hover or keyboard focus. */
.proj-icon::after {
	content: attr(data-tip);
	position: absolute;
	bottom: calc(100% + 0.5rem);
	right: 0;
	z-index: 5;
	width: max-content;
	max-width: 14rem;
	border-radius: 8px;
	background: var(--ink);
	padding: 0.3125rem 0.5rem;
	font-size: 0.75rem;
	font-weight: 500;
	line-height: 1.3;
	color: #fff;
	opacity: 0;
	transform: translateY(2px);
	pointer-events: none;
	transition: opacity var(--dur-fast) ease, transform var(--dur-fast) ease;
}
.proj-icon:hover::after, .proj-icon:focus-visible::after { opacity: 1; transform: none; }

.show-more { display: flex; width: 100%; align-items: center; justify-content: center; gap: 0.375rem; border-radius: 14px; border: 1px dashed var(--line-strong); padding: 0.625rem; font-size: 0.8125rem; font-weight: 600; color: var(--navy-600); transition: background-color var(--dur-fast) ease; }
.show-more:hover { background: var(--navy-50); color: var(--navy-900); }

.today-grid { display: grid; gap: 1rem; align-items: start; }
@media (min-width: 900px) { .today-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1.25rem; } .today-grid--single { grid-template-columns: minmax(0, 1fr); } }
.panel-head { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; padding: 1rem 1.25rem 0.75rem; }
.panel-more { display: flex; align-items: center; justify-content: center; gap: 0.375rem; border-top: 1px solid var(--line); padding: 0.75rem; font-size: 0.8125rem; font-weight: 600; color: var(--navy-600); transition: background-color var(--dur-fast) ease; }
.panel-more:hover { background: var(--navy-50); color: var(--navy-900); }
.wait-row, .req-row { display: flex; align-items: center; gap: 0.75rem; margin: 0 0.5rem; border-radius: 12px; padding: 0.625rem 0.75rem; transition: background-color var(--dur-fast) ease; }
.wait-row:hover, .req-row:hover { background: var(--soft); }
ul > li:last-child > .wait-row, ul > li:last-child > .req-row { margin-bottom: 0.5rem; }
.wait-row__arrow { flex-shrink: 0; color: var(--muted); transition: transform var(--dur) var(--ease-out), color var(--dur-fast) ease; }
.group:hover .wait-row__arrow { transform: translateX(2px); color: var(--navy-900); }
.req-row__icon { display: inline-flex; width: 2rem; height: 2rem; flex-shrink: 0; align-items: center; justify-content: center; border-radius: 9px; background: var(--navy-50); color: var(--navy-900); }
.req-row__icon--due { background: var(--marigold-soft); color: #7a4a00; }
.text-ink-2 { color: var(--ink-2); }
</style>
