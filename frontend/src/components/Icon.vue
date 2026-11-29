<template>
	<svg
		xmlns="http://www.w3.org/2000/svg"
		:class="cn('shrink-0', sizeClass)"
		viewBox="0 0 24 24"
		fill="none"
		stroke="currentColor"
		stroke-width="1.75"
		stroke-linecap="round"
		stroke-linejoin="round"
		aria-hidden="true"
	>
		<path
			v-if="name === 'home'"
			d="M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-5v-6H10v6H5a1 1 0 0 1-1-1z"
		/>
		<path v-else-if="name === 'plus'" d="M12 5v14M5 12h14" />
		<path v-else-if="name === 'chat'" d="M4 4h16v12H9l-5 4V4zM8 8h8M8 12h5" />
		<path
			v-else-if="name === 'check'"
			d="M9 11.5 11 14l4-5M7 4h10a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z"
		/>
		<path v-else-if="name === 'wallet'" d="M4 7h16v12H4zM4 7a3 3 0 0 1 3-3h10M16 13h2" />
		<path v-else-if="name === 'chart'" d="M4 19V5M4 19h16M8 16v-5M12 16V8M16 16v-3" />
		<path
			v-else-if="name === 'bell'"
			d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"
		/>
		<path
			v-else-if="name === 'help'"
			d="M12 18h.01M9.1 9a3 3 0 1 1 4.2 2.7c-.8.4-1.3 1-1.3 1.8V14"
		/>
		<circle v-if="name === 'help'" cx="12" cy="12" r="9" />
		<path v-else-if="name === 'desk'" d="M5 19V9h14v10M9 19v-4h6v4M5 9l7-5 7 5" />
		<path v-else-if="name === 'clock'" d="M12 7v5l3 2M12 21a9 9 0 1 1 0-18 9 9 0 0 1 0 18z" />
		<path
			v-else-if="name === 'sun'"
			d="M12 4v2M12 18v2M5 12H3M21 12h-2M6 6l1.5 1.5M16.5 16.5 18 18M18 6l-1.5 1.5M7.5 16.5 6 18M12 8a4 4 0 1 1 0 8 4 4 0 0 1 0-8z"
		/>
		<path
			v-else-if="name === 'leave'"
			d="M8 7V5a1 1 0 0 1 1-1h10v16H9a1 1 0 0 1-1-1v-2M8 12H3m0 0 3-3M3 12l3 3"
		/>
		<path
			v-else-if="name === 'fix'"
			d="M12 8V4M12 20v-4M8 12H4M20 12h-4M7 7l-2-2M19 19l-2-2M17 7l2-2M5 19l2-2"
		/>
		<path v-else-if="name === 'vendor'" d="M4 10h16l-1 9H5l-1-9zM8 10V7a4 4 0 0 1 8 0v3" />
		<path v-else-if="name === 'advance'" d="M12 4v16M8 8h6a3 3 0 0 1 0 6H9a3 3 0 0 0 0 6h7" />
		<path
			v-else-if="name === 'claim'"
			d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5"
		/>
		<path
			v-else-if="name === 'invoice'"
			d="M7 3h10a2 2 0 0 1 2 2v16l-3-2-4 2-4-2-3 2V5a2 2 0 0 1 2-2zM8 8h8M8 12h8M8 16h5"
		/>
		<path
			v-else-if="name === 'invoice-claim'"
			d="M6 3h9l4 4v14H6zM15 3v5h4M9 12h6M9 16h3M15 15l1.5 1.5L20 13"
		/>
		<path v-else-if="name === 'book'" d="M5 5h11a2 2 0 0 1 2 2v12H7a2 2 0 0 0-2 2z" />
		<path
			v-else-if="name === 'folder'"
			d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"
		/>
		<path
			v-else-if="name === 'folder-check'"
			d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM8 14l2.2 2.2L16 11"
		/>
		<path
			v-else-if="name === 'document-plus'"
			d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5M12 11v6M9 14h6"
		/>
		<path
			v-else-if="name === 'document-history'"
			d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5M12 11v3l2 1"
		/>
		<path
			v-else-if="name === 'clipboard-check'"
			d="M9 5h6M9 3h6v4H9zM8 5H6a2 2 0 0 0-2 2v13h16V7a2 2 0 0 0-2-2h-2M8 14l2.2 2.2L16 10"
		/>
		<path
			v-else-if="name === 'people'"
			d="M16 19v-1a3 3 0 0 0-3-3H7a3 3 0 0 0-3 3v1M10 12a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM20 19v-1a3 3 0 0 0-2-2.8M16 6.2a3 3 0 0 1 0 5.6"
		/>
		<path v-else-if="name === 'user'" d="M19 20v-1a6 6 0 0 0-6-6h-2a6 6 0 0 0-6 6v1M12 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8z" />
		<path
			v-else-if="name === 'user-plus'"
			d="M15 20v-1a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v1M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM19 8v6M16 11h6"
		/>
		<path
			v-else-if="name === 'user-shield'"
			d="M14 20v-1a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v1M8.5 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM18 9l3 1.2v2.6c0 2-1.2 3.7-3 4.2-1.8-.5-3-2.2-3-4.2v-2.6z"
		/>
		<path
			v-else-if="name === 'calendar-away'"
			d="M5 5h14a2 2 0 0 1 2 2v12H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zM7 3v4M17 3v4M3 10h18M13 15H7m0 0 2-2m-2 2 2 2"
		/>
		<path
			v-else-if="name === 'calendar-check'"
			d="M5 5h14a2 2 0 0 1 2 2v12H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zM7 3v4M17 3v4M3 10h18M8 15l2 2 5-5"
		/>
		<path
			v-else-if="name === 'coins'"
			d="M12 6c0 1.7-2.2 3-5 3S2 7.7 2 6s2.2-3 5-3 5 1.3 5 3zM2 6v4c0 1.7 2.2 3 5 3 1.4 0 2.7-.3 3.6-.9M2 10v4c0 1.7 2.2 3 5 3h1M22 14c0 1.7-2.2 3-5 3s-5-1.3-5-3 2.2-3 5-3 5 1.3 5 3zM12 14v4c0 1.7 2.2 3 5 3s5-1.3 5-3v-4"
		/>
		<path
			v-else-if="name === 'receipt'"
			d="M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6M9 16h3"
		/>
		<path
			v-else-if="name === 'bank'"
			d="M3 9h18M5 9v9M9 9v9M15 9v9M19 9v9M3 18h18M12 3l9 5H3z"
		/>
		<path
			v-else-if="name === 'map-pin'"
			d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0zM12 13a3 3 0 1 0 0-6 3 3 0 0 0 0 6z"
		/>
		<path
			v-else-if="name === 'guide'"
			d="M4 5.5A3.5 3.5 0 0 1 7.5 2H11v17H7.5A3.5 3.5 0 0 0 4 22zM20 5.5A3.5 3.5 0 0 0 16.5 2H13v17h3.5A3.5 3.5 0 0 1 20 22z"
		/>
		<path
			v-else-if="name === 'money-out'"
			d="M4 7h12v11H4zM4 10h12M7 15h3M18 9h3m0 0-2-2m2 2-2 2"
		/>
		<path
			v-else-if="name === 'money-return'"
			d="M8 7h12v11H8zM8 10h12M14 15h3M6 9H3m0 0 2-2M3 9l2 2"
		/>
		<path
			v-else-if="name === 'link'"
			d="M10 13a5 5 0 0 0 7.5.5l2-2a5 5 0 0 0-7-7l-1.1 1.1M14 11a5 5 0 0 0-7.5-.5l-2 2a5 5 0 0 0 7 7l1.1-1.1"
		/>
		<path
			v-else-if="name === 'spark'"
			d="M12 3v4M12 17v4M5 12H3M21 12h-2M7 7 5.5 5.5M18.5 18.5 17 17M17 7l1.5-1.5M7 17l-1.5 1.5"
		/>
		<path v-else-if="name === 'menu'" d="M5 7h14M5 12h14M5 17h14" />
		<path v-else-if="name === 'close'" d="M7 7l10 10M17 7 7 17" />
		<path v-else-if="name === 'search'" d="M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM17 17l4 4" />
		<path v-else-if="name === 'arrow-right'" d="M4 12h16m0 0-6-6m6 6-6 6" />
		<path v-else-if="name === 'chevron-down'" d="m6 9 6 6 6-6" />
		<path
			v-else-if="name === 'moon'"
			fill="currentColor"
			stroke="none"
			d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"
		/>
		<path
			v-else-if="name === 'refresh'"
			d="M4 12a8 8 0 0 1 13.7-5.7L20 8M20 12a8 8 0 0 1-13.7 5.7L4 16M20 4v4h-4M4 20v-4h4"
		/>
		<path v-else-if="name === 'logout'" d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h10" />
		<path v-else-if="name === 'arrow-left'" d="M19 12H5M11 6l-6 6 6 6" />
		<path v-else-if="name === 'grid'" d="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z" />
		<path v-else-if="name === 'more'" d="M5 12h.01M12 12h.01M19 12h.01" />
		<path v-else-if="name === 'phone'" d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2" />
		<path v-else-if="name === 'whatsapp'" d="M3 21l1.65-3.8a9 9 0 1 1 3.4 2.9L3 21M9 10a.5.5 0 0 0 1 0V9a.5.5 0 0 0-1 0v1a5 5 0 0 0 5 5h1a.5.5 0 0 0 0-1h-1a.5.5 0 0 0 0 1" />
		<path v-else-if="name === 'columns'" d="M4 5h16v14H4zM9.5 5v14M14.5 5v14" />
		<path v-else-if="name === 'eye-off'" d="M3 3l18 18M10.6 10.6a2 2 0 0 0 2.8 2.8M9.4 5.2A9 9 0 0 1 12 5c4.5 0 8 4 9 7a12 12 0 0 1-2.2 3.4M6.6 6.6C4.7 7.9 3.5 9.9 3 12c1 3 4.5 7 9 7a9 9 0 0 0 5.4-1.6" />
		<path v-else-if="name === 'grip'" d="M9 5h.01M9 12h.01M9 19h.01M15 5h.01M15 12h.01M15 19h.01" />
		<path v-else-if="name === 'pin'" d="M15 4.5 19.5 9 16 12.5l-1 4-8-8 4-1zM9 15l-4.5 4.5M14.5 4 20 9.5" />
		<path v-else-if="name === 'truck'" d="M3 6h11v10H3zM14 9h4l3 3v4h-7M7.5 18.5a1.5 1.5 0 1 0 0-.01M17.5 18.5a1.5 1.5 0 1 0 0-.01" />
		<path v-else-if="name === 'filter'" d="M4 5h16l-6 7.5V19l-4-2v-4.5z" />
		<path v-else-if="name === 'sort'" d="M4 6h9M4 12h7M4 18h5M17 5v14M14 16l3 3 3-3" />
		<path v-else-if="name === 'pencil'" d="M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4" />
		<path v-else-if="name === 'copy'" d="M8 8h12v12H8zM16 8V4H4v12h4" />
		<path v-else-if="name === 'external'" d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" />
		<path v-else-if="name === 'user-check'" d="M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M3 21v-1a6 6 0 0 1 9.5-4.9M15 19l2 2 4-4" />
		<path v-else-if="name === 'user-share'" d="M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M3 21v-1a6 6 0 0 1 9-5.2M16 16h6M19 13l3 3-3 3" />
		<path v-else-if="name === 'chevron-left'" d="M15 6l-6 6 6 6" />
		<path v-else-if="name === 'chevron-right'" d="M9 6l6 6-6 6" />
		<path v-else-if="name === 'trash'" d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" />
		<path v-else-if="name === 'download'" d="M12 4v11M7 10l5 5 5-5M5 20h14" />
		<path v-else-if="name === 'circle-check'" d="M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18M8.5 12l2.5 2.5 4.5-5" />
		<path v-else-if="name === 'message'" d="M5 5h14v10H10l-5 4z" />
		<path v-else-if="name === 'package'" d="M12 3l8 4.5v9L12 21l-8-4.5v-9zM12 12l8-4.5M12 12v9M12 12 4 7.5" />
		<path v-else-if="name === 'undo'" d="M9 14 4 9l5-5M4 9h10.5a5.5 5.5 0 0 1 0 11H11" />
		<circle v-else-if="!FIRST_CHAIN.has(name)" cx="12" cy="12" r="3" />
	</svg>
</template>

<script setup>
import { computed } from "vue";
import { cn } from "../lib/cn";

// Icons drawn before the help circle start a second v-if chain; without
// this guard that chain's fallback dot was drawn over all of them.
const FIRST_CHAIN = new Set(["home", "plus", "chat", "check", "wallet", "chart", "bell", "help"]);
const props = defineProps({
	name: { type: String, required: true },
	size: { type: String, default: "md" },
});

const sizeClass = computed(() => {
	if (props.size === "sm") return "w-4 h-4";
	if (props.size === "lg") return "w-6 h-6";
	return "w-5 h-5";
});
</script>
