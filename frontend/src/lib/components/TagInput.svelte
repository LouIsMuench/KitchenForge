<script lang="ts">
	import Chip from '$lib/components/ui/Chip.svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import { createTag, listTags } from '$lib/api';
	import { pushToast } from '$lib/stores/ui';
	import type { Tag } from '$lib/types';

	// SPEC.md section 9.3: chip input — Enter creates a tag, autocomplete
	// suggests existing ones, "x" removes. Phase 11c: input chips and tokens;
	// the suggestions flow in the page (no floating list under the keyboard).
	interface Props {
		value: string[];
		onchange: (tags: string[]) => void;
	}

	let { value, onchange }: Props = $props();

	let catalog = $state<Tag[]>([]);
	let draft = $state('');
	let focused = $state(false);

	$effect(() => {
		// Loaded once; a failed load just leaves the autocomplete empty.
		void listTags()
			.then((tags) => (catalog = tags))
			.catch(() => undefined);
	});

	const suggestions = $derived.by(() => {
		const needle = draft.trim().toLowerCase();
		return catalog
			.filter((tag) => !value.includes(tag.name))
			.filter((tag) => (needle ? tag.name.toLowerCase().includes(needle) : true))
			.slice(0, 6);
	});

	function add(name: string) {
		const cleaned = name.trim();
		if (!cleaned) return;
		// SPEC.md section 8: case-insensitive duplicate detection.
		if (value.some((tag) => tag.toLowerCase() === cleaned.toLowerCase())) {
			draft = '';
			return;
		}
		onchange([...value, cleaned]);
		draft = '';
		// Persist new tags so the chip gets an id and the autocomplete grows.
		void createTag(cleaned)
			.then((tag) => {
				if (!catalog.some((existing) => existing.id === tag.id)) {
					catalog = [...catalog, tag];
				}
			})
			.catch(() => pushToast('Tag konnte nicht gespeichert werden.', 'error'));
	}

	function remove(name: string) {
		onchange(value.filter((tag) => tag !== name));
	}

	function onKeydown(event: KeyboardEvent) {
		if (event.key === 'Enter') {
			event.preventDefault();
			add(draft);
		} else if (event.key === 'Backspace' && draft === '' && value.length > 0) {
			remove(value[value.length - 1]);
		}
	}
</script>

<div class="flex flex-col gap-2">
	{#if value.length > 0}
		<ul class="flex flex-wrap gap-2" aria-label="Gewählte Tags">
			{#each value as tag (tag)}
				<li><Chip kind="input" label={tag} onremove={() => remove(tag)} /></li>
			{/each}
		</ul>
	{/if}

	<div class="flex gap-2">
		<input
			type="text"
			bind:value={draft}
			onkeydown={onKeydown}
			onfocus={() => (focused = true)}
			onblur={() => setTimeout(() => (focused = false), 150)}
			placeholder="Tag eingeben"
			aria-label="Tag hinzufügen"
			enterkeyhint="done"
			class="min-h-12 min-w-0 flex-1 rounded-xl border border-outline bg-surface px-4 type-body-l text-text placeholder:text-text-3"
		/>
		<button
			type="button"
			class="inline-grid size-12 shrink-0 place-items-center rounded-full bg-surface-2 text-text active:scale-[0.94]"
			aria-label="Tag hinzufügen"
			onclick={() => add(draft)}
		>
			<Icon name="add" />
		</button>
	</div>

	{#if focused && suggestions.length > 0}
		<!-- mousedown keeps the focus in the field, so a tap does not close the list. -->
		<ul class="flex flex-wrap gap-2" aria-label="Vorschläge">
			{#each suggestions as tag (tag.id)}
				<li role="presentation" onmousedown={(event) => event.preventDefault()}>
					<Chip label={tag.name} icon="add" onclick={() => add(tag.name)} />
				</li>
			{/each}
		</ul>
	{/if}
</div>
