<script lang="ts">
	import type { IconName } from '$lib/icons';
	import Icon from './Icon.svelte';

	// Phase 11a primitive (replaces the 🟢🟡🔴⚪ emoji, G7): status is always
	// icon + text, never colour alone.
	type Status = 'ok' | 'warn' | 'bad' | 'info' | 'neutral';
	let { status, label }: { status: Status; label: string } = $props();
	const look: Record<Status, [IconName, string]> = {
		ok: ['check_circle', 'text-success'],
		warn: ['warning', 'text-warning'],
		bad: ['error', 'text-danger'],
		info: ['info', 'text-text-2'],
		neutral: ['block', 'text-text-2']
	};
</script>

<span class="inline-flex items-center gap-1 rounded-lg border border-border bg-surface px-2 py-0.5 type-label-m {look[status][1]}">
	<Icon name={look[status][0]} size={16} filled />{label}
</span>
