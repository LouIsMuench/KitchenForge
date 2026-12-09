<script lang="ts">
	import { untrack } from 'svelte';
	import { formatDecimal, parseDecimal } from '$lib/number';
	import Icon from './Icon.svelte';

	// Phase 11a primitive (fixes F1): a text input with the decimal keypad, so
	// "4,5" works and a cleared field is `null` instead of snapping to 0.
	type Props = {
		label: string;
		value: number | null;
		unit?: string;
		hint?: string;
		error?: string | null;
		min?: number;
		max?: number;
		placeholder?: string;
		required?: boolean;
		disabled?: boolean;
		/** Grams take whole numbers (numeric keypad), the rest decimals (F1). */
		inputmode?: 'decimal' | 'numeric';
		/** Compact rows (11c editor): the label stays for screen readers only. */
		hideLabel?: boolean;
		/** Runs after each keystroke, once `value` is updated. */
		oninput?: () => void;
		class?: string;
	};
	let {
		label,
		value = $bindable(null),
		unit,
		hint,
		error = null,
		min,
		max,
		placeholder,
		required = false,
		disabled = false,
		inputmode = 'decimal',
		hideLabel = false,
		oninput,
		class: className = ''
	}: Props = $props();
	const id = $props.id();

	let text = $state(untrack(() => formatDecimal(value)));
	// Follow outside changes (e.g. a reset) without fighting the user's typing.
	$effect(() => {
		const v = value;
		untrack(() => {
			if (parseDecimal(text) !== v) text = formatDecimal(v);
		});
	});

	const unreadable = $derived(text.trim() !== '' && parseDecimal(text) === null);
	const outOfRange = $derived(
		value != null && ((min != null && value < min) || (max != null && value > max))
	);
	const message = $derived(
		error ??
			(unreadable
				? 'Bitte eine Zahl eingeben.'
				: outOfRange
					? `Erlaubt: ${min ?? '…'} bis ${max ?? '…'}`
					: null)
	);
</script>

<div class="flex flex-col gap-1.5 {className}">
	<label for={id} class={hideLabel ? 'sr-only' : 'type-label-m text-text-2'}>{label}</label>
	<div class="relative flex items-center">
		<input
			{id}
			type="text"
			{inputmode}
			autocomplete="off"
			{placeholder}
			{required}
			{disabled}
			value={text}
			oninput={(e) => {
				text = e.currentTarget.value;
				value = parseDecimal(text);
				oninput?.();
			}}
			aria-invalid={message ? true : undefined}
			aria-describedby={message || hint ? `${id}-note` : undefined}
			class="min-h-12 w-full min-w-0 rounded-xl border border-outline bg-surface px-4 font-num type-body-l text-text
				placeholder:font-sans placeholder:text-text-3 aria-invalid:border-2 aria-invalid:border-danger
				disabled:opacity-40 {unit ? (unit.length > 2 ? 'pr-14' : 'pr-10') : ''}"
		/>
		{#if unit}<span class="pointer-events-none absolute right-4 type-body-m text-text-3">{unit}</span>{/if}
	</div>
	{#if message}
		<p id="{id}-note" class="flex items-center gap-1 type-caption text-danger">
			<Icon name="error" size={16} />{message}
		</p>
	{:else if hint}
		<p id="{id}-note" class="type-caption text-text-3">{hint}</p>
	{/if}
</div>
