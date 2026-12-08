<script lang="ts">
	import type { HTMLSelectAttributes } from 'svelte/elements';
	import Icon from './Icon.svelte';

	// Phase 11a primitive: the native <select> (best picker on Android), styled.
	type Props = HTMLSelectAttributes & {
		label: string;
		value?: unknown;
		options: { value: string | number; label: string }[];
		hint?: string;
	};
	let { label, value = $bindable(), options, hint, class: className = '', ...rest }: Props = $props();
	const id = $props.id();
</script>

<div class="flex flex-col gap-1.5 {className}">
	<label for={id} class="type-label-m text-text-2">{label}</label>
	<div class="relative flex items-center">
		<select
			{id}
			bind:value
			aria-describedby={hint ? `${id}-note` : undefined}
			class="min-h-12 w-full min-w-0 appearance-none rounded-xl border border-outline bg-surface pr-12 pl-4 type-body-l text-text"
			{...rest}
		>
			{#each options as option (option.value)}
				<option value={option.value}>{option.label}</option>
			{/each}
		</select>
		<Icon name="expand_more" class="pointer-events-none absolute right-3 text-text-2" />
	</div>
	{#if hint}<p id="{id}-note" class="type-caption text-text-3">{hint}</p>{/if}
</div>
