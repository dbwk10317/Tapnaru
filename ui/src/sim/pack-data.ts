// 원본으로 실행하는 검사 도구는 계약 파일을 직접 읽는다. build.mjs는 이 모듈을 압축 문자열로 바꾼다.
import type { Pack } from '../../../contract/pack.ts';
import ids from '../../../contract/packs.json' with { type: 'json' };

const data: Pack[] | string = await Promise.all(ids.map(async id =>
  (await import(`../../../contract/packs/${id}.json`, { with: { type: 'json' } })).default,
));
export default data;
