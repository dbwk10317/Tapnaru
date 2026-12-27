import assert from 'node:assert/strict';
import { test } from 'node:test';
import { inkOf, monogram } from '../src/picture.ts';

test('앱 아이콘이 없으면 이름에서 한두 글자를 골라 같은 색으로 표시한다', () => {
  assert.equal(monogram('My Notes').letters, 'MN');
  assert.equal(monogram('  (한글) 문서').letters, '한');
  assert.equal(monogram('🖌 Studio').letters, 'S');
  assert.equal(monogram('𠮷野家').letters, '𠮷');
  assert.deepEqual(monogram('가람').letters, monogram('가람'.normalize('NFD')).letters);
  assert.deepEqual(monogram(' Notes'), monogram('Notes'));
});

type Dot = [r: number, g: number, b: number, a: number];
const many = (...parts: [Dot, number][]) => parts.flatMap(([dot, n]) => Array.from({ length: n }, () => dot).flat());
const none: Dot = [0, 0, 0, 0];

test('검은 선이나 흰 선으로만 된 앱 그림을 알아본다', () => {
  assert.equal(inkOf(many([[0, 0, 0, 255], 200], [none, 376])), 'black');
  assert.equal(inkOf(many([[34, 34, 38, 255], 150], [[20, 20, 20, 90], 80], [none, 346])), 'black');
  assert.equal(inkOf(many([[255, 255, 255, 255], 200], [none, 376])), 'white');
  assert.equal(inkOf(many([[236, 238, 240, 200], 200], [none, 376])), 'white');
});

test('색이 있거나 판에 그린 그림은 그대로 둔다', () => {
  // 검은 판에 흰 점 몇 개, 흰 종이에 가는 검은 테
  assert.equal(inkOf(many([[31, 31, 31, 255], 350], [[255, 255, 255, 255], 14], [none, 212])), '');
  assert.equal(inkOf(many([[255, 255, 255, 255], 300], [[60, 60, 60, 255], 12], [none, 264])), '');
  // 짙은 파랑과 밝은 노랑은 어느 화면에서도 색으로 갈린다.
  assert.equal(inkOf(many([[20, 40, 140, 255], 300], [none, 276])), '');
  assert.equal(inkOf(many([[250, 240, 40, 255], 300], [none, 276])), '');
  assert.equal(inkOf(many([[0, 174, 66, 255], 576])), '');
});

test('투명한 점의 색은 세지 않고, 빈 그림에는 답하지 않는다', () => {
  assert.equal(inkOf(many([[255, 0, 0, 0], 400], [[0, 0, 0, 255], 176])), 'black');
  assert.equal(inkOf(many([none, 576])), '');
  assert.equal(inkOf([]), '');
});
