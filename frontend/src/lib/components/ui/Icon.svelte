<script lang="ts">
	import type { IconName } from '$lib/icons';

	// Phase 11a: a Material Symbols Rounded ligature in a fixed square box.
	// `overflow: hidden` (app.css `.icon`) keeps the ligature's raw text, e.g.
	// "delete", from ever showing while the font loads or if a name is missing.
	// Decorative only: the control around it carries the accessible name.
	let {
		name,
		size = 24,
		filled = false,
		class: className = ''
	}: { name: IconName; size?: number; filled?: boolean; class?: string } = $props();
</script>

<span class="icon {className}" class:icon-filled={filled} style:font-size="{size}px" aria-hidden="true"
	>{name}</span
>
