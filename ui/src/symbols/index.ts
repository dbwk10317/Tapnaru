import type { Family } from './form.ts';
import { affinity } from './affinity.ts';
import { blender } from './blender.ts';
import { code } from './code.ts';
import { common } from './common.ts';
import { auxiliary, controls } from './controls.ts';
import { editing } from './editing.ts';
import { general } from './general.ts';
import { image } from './image.ts';
import { menus } from './menus.ts';
import { mesh } from './mesh.ts';
import { resolve } from './resolve.ts';
import { sculpt } from './sculpt.ts';
import { timeline } from './timeline.ts';
import { video } from './video.ts';
import { web } from './web.ts';

export const models: Family = {
  ...general, ...common, ...controls,
  ...video, ...resolve, ...timeline, ...editing,
  ...blender, ...menus, ...mesh, ...sculpt,
  ...web, ...code, ...image, ...affinity,
};
export const tools: Family = auxiliary;
export const shared: Record<string, string> = { audio: 'volume-up', mute: 'sound-off' };
