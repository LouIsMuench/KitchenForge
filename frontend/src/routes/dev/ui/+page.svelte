<script lang="ts">
	import { ICON_NAMES } from '$lib/icons';
	import BottomStack from '$lib/components/ui/BottomStack.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Card from '$lib/components/ui/Card.svelte';
	import CheckRow from '$lib/components/ui/CheckRow.svelte';
	import Chip from '$lib/components/ui/Chip.svelte';
	import ConfirmDialog from '$lib/components/ui/ConfirmDialog.svelte';
	import Dialog from '$lib/components/ui/Dialog.svelte';
	import EmptyState from '$lib/components/ui/EmptyState.svelte';
	import Field from '$lib/components/ui/Field.svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import IconButton from '$lib/components/ui/IconButton.svelte';
	import LinearProgress from '$lib/components/ui/LinearProgress.svelte';
	import ListItem from '$lib/components/ui/ListItem.svelte';
	import Menu from '$lib/components/ui/Menu.svelte';
	import NumberField from '$lib/components/ui/NumberField.svelte';
	import Segmented from '$lib/components/ui/Segmented.svelte';
	import Select from '$lib/components/ui/Select.svelte';
	import Sheet from '$lib/components/ui/Sheet.svelte';
	import Skeleton from '$lib/components/ui/Skeleton.svelte';
	import Snackbar from '$lib/components/ui/Snackbar.svelte';
	import StatusBadge from '$lib/components/ui/StatusBadge.svelte';
	import Stepper from '$lib/components/ui/Stepper.svelte';
	import Switch from '$lib/components/ui/Switch.svelte';
	import Tabs from '$lib/components/ui/Tabs.svelte';
	import TopAppBar from '$lib/components/ui/TopAppBar.svelte';

	// Phase 11a dev-only gallery: every primitive in every state, light and dark.
	let dark = $state(false);
	let name = $state('Hähnchenbrust');
	let grams = $state<number | null>(150);
	let unit = $state('g');
	let wake = $state(true);
	let checked = $state(true);
	let source = $state<'session' | 'manual'>('session');
	let tab = $state<'a' | 'b'>('a');
	let chipOn = $state(true);
	let dialogOpen = $state(false);
	let sheetOpen = $state(false);
	let confirmOpen = $state(false);
	let snackOpen = $state(false);
	let servings = $state(2);
	let showStack = $state(false);

	$effect(() => {
		document.documentElement.classList.toggle('dark', dark);
	});
</script>

<TopAppBar title="UI-Galerie" subtitle="Phase 11a · nur im Dev-Server" back="/">
	{#snippet actions()}
		<IconButton icon={dark ? 'light_mode' : 'dark_mode'} label="Thema wechseln" onclick={() => (dark = !dark)} />
		<Menu
			items={[
				{ label: 'Bearbeiten', icon: 'edit', onclick: () => {} },
				{ label: 'Löschen', icon: 'delete', danger: true, onclick: () => (confirmOpen = true) }
			]}
		/>
	{/snippet}
</TopAppBar>

<div class="flex flex-col gap-6 pb-40">
	<section class="flex flex-col gap-2" data-gallery="type">
		<h2 class="type-title-s">Typo</h2>
		<p class="type-display font-num">552</p>
		<p class="type-title-l">Title L Rezepte</p>
		<p class="type-title-m">Title M Kartentitel</p>
		<p class="type-title-s">Title S Abschnitt</p>
		<p class="type-body-xl">Body XL: Reis 12 Minuten köcheln lassen.</p>
		<p class="type-body-l">Body L Fließtext</p>
		<p class="type-body-m text-text-2">Body M Unterzeile</p>
		<p class="type-label-l">Label L Button</p>
		<p class="type-label-m text-text-2">Label M Feld-Label</p>
		<p class="type-caption text-text-3">Caption Hinweis · <span class="font-num">12:34</span></p>
	</section>

	<section class="flex flex-wrap gap-2" data-gallery="buttons">
		<Button>Kochmodus starten</Button>
		<Button variant="tonal" icon="takeout_dining">Einräumen</Button>
		<Button variant="outlined">Outlined</Button>
		<Button variant="text">Text</Button>
		<Button variant="danger" icon="delete">Löschen</Button>
		<Button loading>Speichern</Button>
		<Button disabled>Deaktiviert</Button>
		<Button href="/" icon="home">Als Link</Button>
		<IconButton icon="edit" label="Bearbeiten" />
		<IconButton icon="add" label="Hinzufügen" variant="tonal" />
		<IconButton icon="check" label="Fertig" variant="filled" />
		<IconButton icon="delete" label="Löschen" disabled />
	</section>

	<Card>
		<div class="flex flex-col gap-4" data-gallery="fields">
			<Field label="Name" bind:value={name} hint="Wie im Laden" />
			<Field label="Barcode" value="12ab" error="Nur Ziffern erlaubt" />
			<NumberField label="Menge" bind:value={grams} unit="g" min={0} max={5000} />
			<NumberField label="Fett pro 100 g" value={null} placeholder="z. B. 4,5" hint="Leer = unbekannt" />
			<NumberField label="Gesperrt" value={3} disabled />
			<Select label="Einheit" bind:value={unit} options={[{ value: 'g', label: 'Gramm' }, { value: 'stk', label: 'Stück' }]} />
			<Switch label="Bildschirm anlassen" hint="Wake Lock im Kochmodus" bind:checked={wake} />
			<Switch label="Deaktiviert" disabled />
			<CheckRow label="200 g Hähnchenbrust" supporting="roh" bind:checked />
			<CheckRow label="150 g Reis" />
			<Segmented
				label="Quelle"
				bind:value={source}
				options={[{ value: 'session', label: 'Kochsession', icon: 'skillet' }, { value: 'manual', label: 'Manuell', icon: 'edit' }]}
			/>
			<p class="type-caption text-text-3">Menge: {grams ?? 'leer'} · Quelle: {source}</p>
		</div>
	</Card>

	<Tabs label="Mealprep" bind:value={tab} tabs={[{ value: 'a', label: 'Inventar', count: 4 }, { value: 'b', label: 'Einräumen' }]}>
		<p class="py-3 type-body-m">Panel {tab}</p>
	</Tabs>

	<section class="flex flex-wrap gap-2" data-gallery="chips">
		<Chip kind="filter" label="Mealprep" bind:selected={chipOn} />
		<Chip kind="filter" label="Vegetarisch" />
		<Chip label="Filter" icon="filter_list" />
		<Chip kind="input" label="Bowl" icon="restaurant" onremove={() => {}} />
		<StatusBadge status="ok" label="Sofort kochbar" />
		<StatusBadge status="warn" label="1 fehlt" />
		<StatusBadge status="bad" label="Nicht einfrieren" />
		<StatusBadge status="info" label="Hinweis" />
		<StatusBadge status="neutral" label="Unbekannt" />
	</section>

	<Card class="p-2">
		<ListItem headline="Zutatenverwaltung" supporting="77 Zutaten" icon="kitchen" href="/zutaten" />
		<ListItem headline="Glasbox 1L" supporting="450 g · Vorratsdose" icon="scale">
			{#snippet trailing()}<IconButton icon="delete" label="Glasbox 1L löschen" />{/snippet}
		</ListItem>
	</Card>

	<section class="flex flex-col gap-3" data-gallery="misc">
		<Stepper label="Portionen" bind:value={servings} unit="Portionen" />
		<LinearProgress label="Schritt 2 von 5" value={2} max={5} />
		<div class="flex flex-col gap-2"><Skeleton class="h-24 w-full" /><Skeleton class="h-4 w-2/3" /></div>
		<EmptyState icon="grocery" title="Der Vorrat ist leer" text="Lege an, was zu Hause ist, dann zeigt KitchenForge, was du kochen kannst.">
			{#snippet action()}<Button icon="add">Zutat hinzufügen</Button>{/snippet}
		</EmptyState>
	</section>

	<section class="flex flex-wrap gap-2" data-gallery="overlays">
		<Button variant="outlined" onclick={() => (dialogOpen = true)}>Dialog</Button>
		<Button variant="outlined" onclick={() => (sheetOpen = true)}>Sheet</Button>
		<Button variant="outlined" onclick={() => (confirmOpen = true)}>Bestätigen</Button>
		<Button variant="outlined" onclick={() => (snackOpen = true)}>Snackbar</Button>
		<Button variant="outlined" onclick={() => (showStack = !showStack)}>BottomStack</Button>
	</section>

	<section data-gallery="icons">
		<h2 class="mb-2 type-title-s">Icons ({ICON_NAMES.length})</h2>
		<ul class="grid grid-cols-4 gap-2 sm:grid-cols-6">
			{#each ICON_NAMES as icon (icon)}
				<li class="flex flex-col items-center gap-1 rounded-xl bg-surface p-2 text-center">
					<Icon name={icon} />
					<span class="type-caption break-all text-text-3">{icon}</span>
				</li>
			{/each}
		</ul>
	</section>
</div>

<Dialog bind:open={dialogOpen} title="Zutat bearbeiten" dismissable={false}>
	<Field label="Name" bind:value={name} />
	{#snippet actions()}
		<Button variant="text" onclick={() => (dialogOpen = false)}>Abbrechen</Button>
		<Button onclick={() => (dialogOpen = false)}>Speichern</Button>
	{/snippet}
</Dialog>
<Sheet bind:open={sheetOpen} title="Filter">
	<div class="flex flex-wrap gap-2 py-2">
		<Chip kind="filter" label="Mealprep" bind:selected={chipOn} /><Chip kind="filter" label="Bowl" />
	</div>
	{#snippet actions()}<Button full onclick={() => (sheetOpen = false)}>3 Rezepte zeigen</Button>{/snippet}
</Sheet>
<ConfirmDialog
	bind:open={confirmOpen}
	title="Rezept löschen?"
	message="Das Rezept und seine Kochsessions werden endgültig gelöscht."
	confirmLabel="Löschen"
	onconfirm={() => (confirmOpen = false)}
/>
<Snackbar bind:open={snackOpen} message="Als verbraucht markiert." actionLabel="Rückgängig" onaction={() => {}} />
{#if showStack}
	<BottomStack>
		<div class="mx-4 mb-2 flex items-center gap-2 rounded-full bg-text px-4 py-2 text-bg shadow-2">
			<Icon name="timer" /><span class="flex-1 font-num type-title-m">04:59</span>
		</div>
		<div class="flex gap-2 border-t border-border bg-bg px-4 py-3">
			<Button variant="tonal" icon="takeout_dining" aria-label="Mealprep einräumen">Einräumen</Button>
			<Button full icon="skillet">Kochmodus starten</Button>
		</div>
	</BottomStack>
{/if}
