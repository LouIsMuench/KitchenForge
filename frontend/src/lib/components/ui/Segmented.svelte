<script lang="ts" generics="T extends string | number">
	import type { IconName } from '$lib/icons';
	import Icon from './Icon.svelte';

	// Phase 11a primitive (fixes M3): a choice between 2–4 options. Native
	// radios, so arrow keys and the radiogroup semantics come for free; it
	// looks like a single connected control, unlike Tabs.
	type Props = { label: string; value: T; options: { value: T; label: string; icon?: IconName }[] };
	let { label, value = $bindable(), options }: Props = $props();
	const name = $props.id();
</script>

<fieldset class="min-w-0">
	<legend class="sr-only">{label}</legend>
	<div class="flex rounded-full border border-outline p-0.5">
		{#each options as option (option.value)}
			<label
				class="@container flex min-h-11 min-w-0 flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-full px-3
					type-label-m text-text-2 transition-colors duration-120 ease-standard has-checked:bg-primary-soft
					has-checked:text-on-primary-soft has-focus-visible:outline-2 has-focus-visible:outline-primary"
			>
				<input type="radio" class="sr-only" {name} value={option.value} bind:group={value} />
				<!-- A narrow pill (three options at 360 px / 130 %) gives the text the icon's room. -->
				<span class="contents @max-[5rem]:hidden">
					{#if value === option.value}<Icon name="check" size={18} />{:else if option.icon}<Icon
							name={option.icon}
							size={18}
						/>{/if}
				</span>
				<!-- Wraps rather than truncates; put &shy; (or a zero-width space) into long words. -->
				<span class="text-center [overflow-wrap:normal]">{option.label}</span>
			</label>
		{/each}
	</div>
</fieldset>
