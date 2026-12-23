import test from 'node:test';
import assert from 'node:assert/strict';
import { price } from './price.mjs';

test('standard price excludes member discount', () => {
  assert.equal(price(399, false), 399);
});
