/**
 * AI import draft → editor rows (SPEC.md sections 6.8, 9.3). Pure, so
 * `tests/recipeImport.test.ts` can cover the markers and the save block.
 */

import type { Ingredient, ImportIngredient } from './types';

/** Unresolved import marker of an ingredient row; null once confirmed. */
export type DraftMark = 'uncertain' | 'unknown' | null;

export interface DraftRowFields {
	ingredient: Ingredient | null;
	amount_g: number;
	is_optional: boolean;
	mark: DraftMark;
	/** The model's original name, shown on unknown rows and as the new-ingredient name. */
	importName: string;
	estimated: boolean;
	/** Came from an import: then a missing or zero amount blocks saving. */
	imported: boolean;
}

export function draftRow(line: ImportIngredient): DraftRowFields {
	return {
		// TODO(ANNahme): an `uncertain` row pre-selects the suggestion (macros
		// visible at once) but blocks saving until "Meintest du …?" is tapped.
		ingredient: line.ingredient,
		amount_g: line.amount_g ?? 0,
		is_optional: line.is_optional,
		mark: line.status === 'matched' ? null : line.status,
		importName: line.name,
		estimated: line.estimated,
		imported: true
	};
}

/**
 * The editor drops rows without ingredient or amount on save; an imported row
 * must never vanish that way, so it blocks saving until it is resolved.
 */
export function blocksSave(row: Pick<DraftRowFields, 'mark' | 'imported'>, amountG: number): boolean {
	return row.mark !== null || (row.imported && !(amountG > 0));
}
