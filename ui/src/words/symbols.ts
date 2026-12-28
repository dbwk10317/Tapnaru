import type { Lang, Text } from '../../../contract/deck-ui.ts';
import registry from '../../../contract/icons.json' with { type: 'json' };
import { textOf } from '../presentation.ts';

export const symbols: Record<string, Text> = Object.fromEntries(
  Object.entries(registry.icons).map(([id, label]) => ['symbol.' + id, label])
);
export function symbolName(id: string, lang: Lang) {
  return textOf(symbols['symbol.' + id] ?? symbols['symbol.key'], lang);
}
