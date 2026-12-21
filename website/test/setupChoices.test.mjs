import test from 'node:test';
import assert from 'node:assert/strict';
import { deliveryLists, describeList, orderSources, packs } from '../src/setupChoices.js';

test('automatic delivery keeps copies visible and distinct from other recipients', () => {
  const [a,b] = deliveryLists([{ to:' ONE@EXAMPLE.COM, one@example.com ', cc:'', bcc:'two@example.com' }, {to:'other@example.com', cc:'', bcc:''}]);
  assert.deepEqual(a, {to:['one@example.com'],cc:[],bcc:['two@example.com']});
  assert.equal(describeList(a), 'To one@example.com · Bcc two@example.com');
  assert.deepEqual(b.to,['other@example.com']);
});
test('starter packs only prioritize available sources and preserve all other options', () => {
  const types = ['imap','outlook','github'];
  assert.deepEqual(orderSources(types,packs[2]), ['github','outlook','imap']);
  assert.deepEqual(orderSources(types),types);
});
