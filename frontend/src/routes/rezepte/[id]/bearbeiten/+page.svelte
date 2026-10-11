<script lang="ts">
	import { page } from '$app/state';
	import RecipeEditor from '$lib/components/RecipeEditor.svelte';

	// SPEC.md section 9.3: /rezepte/[id]/bearbeiten edits an existing recipe.
	const recipeId = $derived(Number(page.params.id));
</script>

<svelte:head>
	<title>Rezept bearbeiten · KitchenForge</title>
</svelte:head>

{#key recipeId}
	<RecipeEditor {recipeId} />
{/key}
