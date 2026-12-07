<script lang="ts">
	import { Plus, X } from 'lucide-svelte';
	import { createTag, listTags } from '$lib/api';
	import { pushToast } from '$lib/stores/ui';
	import type { Tag } from '$lib/types';

	// SPEC.md section 9.3: chip input — Enter creates a tag, autocomplete
	// suggests existing ones, "x" removes.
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

<div class="rounded-xl border border-zinc-300 bg-white p-2 dark:border-zinc-700 dark:bg-zinc-900">
	<ul class="mb-2 flex flex-wrap gap-1.5">
		{#each value as tag (tag)}
			<li
				class="inline-flex items-center gap-1 rounded-full bg-amber-500/15 py-1 pr-1 pl-2.5 text-sm font-medium text-amber-800 dark:text-amber-300"
			>
				{tag}
				<button
					type="button"
					class="flex size-6 items-center justify-center rounded-full hover:bg-amber-500/25"
					aria-label="{tag} entfernen"
					onclick={() => remove(tag)}
				>
					<X size={14} aria-hidden="true" />
				</button>
			</li>
		{/each}
	</ul>

	<div class="relative">
		<div class="flex gap-2">
			<input
				type="text"
				bind:value={draft}
				onkeydown={onKeydown}
				onfocus={() => (focused = true)}
				onblur={() => setTimeout(() => (focused = false), 150)}
				placeholder="Tag eingeben und Enter drücken"
				aria-label="Tag hinzufügen"
				class="min-h-[44px] min-w-0 flex-1 rounded-lg border border-zinc-200 bg-transparent px-3 py-2 text-base dark:border-zinc-700"
			/>
			<button
				type="button"
				class="flex min-h-[44px] shrink-0 items-center gap-1 rounded-lg border border-zinc-300 px-3 py-2 text-sm font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
				onclick={() => add(draft)}
			>
				<Plus size={16} aria-hidden="true" />
				Hinzufügen
			</button>
		</div>

		{#if focused && suggestions.length > 0}
			<ul
				class="absolute inset-x-0 top-full z-30 mt-1 max-h-60 overflow-auto rounded-xl border border-zinc-200 bg-white shadow-lg dark:border-zinc-700 dark:bg-zinc-900"
			>
				{#each suggestions as tag (tag.id)}
					<li>
						<button
							type="button"
							class="min-h-[44px] w-full px-3 py-2 text-left text-sm hover:bg-amber-50 dark:hover:bg-amber-950/40"
							onmousedown={(event) => {
								event.preventDefault();
								add(tag.name);
							}}
						>
							{tag.name}
						</button>
					</li>
				{/each}
			</ul>
		{/if}
	</div>
</div>
