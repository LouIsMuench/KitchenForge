<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLInputAttributes } from 'svelte/elements';
	import Icon from './Icon.svelte';

	// Phase 11a primitive: label above, 48 px input, hint or error below. The
	// error is announced through aria-describedby and never shown by colour alone.
	type Props = Omit<HTMLInputAttributes, 'value'> & {
		label: string;
		value?: string;
		hint?: string;
		error?: string | null;
		trailing?: Snippet;
	};
	let { label, value = $bindable(''), hint, error = null, trailing, class: className = '', ...rest }: Props = $props();
	const id = $props.id();
</script>

<div class="flex flex-col gap-1.5 {className}">
	<label for={id} class="type-label-m text-text-2">{label}</label>
	<div class="relative flex items-center">
		<input
			{id}
			bind:value
			aria-invalid={error ? true : undefined}
			aria-describedby={error || hint ? `${id}-note` : undefined}
			class="min-h-12 w-full min-w-0 rounded-xl border border-outline bg-surface px-4 type-body-l text-text
				placeholder:text-text-3 aria-invalid:border-2 aria-invalid:border-danger {trailing ? 'pr-12' : ''}"
			{...rest}
		/>
		{#if trailing}<div class="absolute right-0">{@render trailing()}</div>{/if}
	</div>
	{#if error}
		<p id="{id}-note" class="flex items-center gap-1 type-caption text-danger">
			<Icon name="error" size={16} />{error}
		</p>
	{:else if hint}
		<p id="{id}-note" class="type-caption text-text-3">{hint}</p>
	{/if}
</div>
