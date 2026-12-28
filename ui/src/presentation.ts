import config from '../../contract/presentation.json' with { type: 'json' };
import type { Lang, Skin, Text, ThemeId } from '../../contract/deck-ui.ts';

export const languages = Object.entries(config.languages) as [Lang, string][];
export const skins = Object.keys(config.skins) as Skin[];
export const isSkin = (id: unknown): id is Skin => typeof id === 'string' && Object.hasOwn(config.skins, id);
export function languageOf(tag: string | null | undefined, fallback: Lang = 'en'): Lang {
  const locale = tag?.toLowerCase() ?? '';
  return languages.find(([code]) => code.toLowerCase() === locale)?.[0]
    ?? languages.find(([code]) => code === locale.split('-')[0])?.[0] ?? fallback;
}

export function textOf(t: Text | null | undefined, lang: Lang): string {
  if (!t) return '';
  if (lang === 'ko') return t.ko;
  return (t.extra && Object.hasOwn(t.extra, lang) && t.extra[lang]) || t.en;
}

export function skinChoices(lang: Lang): [Skin, string][] {
  return skins.map(id => [id, textOf(config.skins[id].label, lang)]);
}

// 첫 프레임의 창과 불러온 뒤의 화면이 같은 바탕색을 쓴다.
export function surface(root: HTMLElement, skin: Skin, dark: boolean) {
  const mode = dark ? 'dark' : 'light';
  root.dataset.theme = mode;
  root.dataset.skin = skin;
  for (const [tone, color] of Object.entries(config.skins[skin].paper)) root.style.setProperty('--paper-' + tone, color);
}

export function darkMode(skin: Skin, mode: ThemeId | 'system', system: boolean) {
  if (mode === 'preset') return config.skins[skin].dark;
  return mode === 'dark' || mode !== 'light' && system;
}
