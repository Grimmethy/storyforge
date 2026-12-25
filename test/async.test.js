'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

// web/async.js is a classic browser script with no exports, so load it into a sandbox.
// The sandbox console.error pushes into `sink` so default onError can be observed.
function load(sink) {
  const ctx = {console: {error: (...a) => sink.push(a)}};
  vm.createContext(ctx);
  const src = fs.readFileSync(path.join(__dirname, '..', 'web', 'async.js'), 'utf8');
  vm.runInContext(src + '\n;this.voidPromise = voidPromise; this.voidCall = voidCall;', ctx);
  return ctx;
}
const tick = () => new Promise(r => setImmediate(r));

test('rejected fn is routed to the custom onError with the thrown error', async () => {
  const ctx = load([]);
  const boom = new Error('save failed');
  const seen = [];
  const h = ctx.voidPromise(async () => { throw boom; }, e => seen.push(e));
  assert.equal(h(), undefined);
  await tick();
  assert.deepEqual(seen, [boom]);
});

test('default onError is console.error', async () => {
  const sink = [];
  const ctx = load(sink);
  const boom = new Error('x');
  ctx.voidPromise(async () => { throw boom; })();
  await tick();
  assert.deepEqual(sink, [[boom]]);
});

test('handler runs fn synchronously and returns undefined', () => {
  const ctx = load([]);
  let ran = false;
  const h = ctx.voidPromise(() => { ran = true; return Promise.resolve(1); });
  assert.equal(h(), undefined);
  assert.equal(ran, true);
});

test('successful fn does not call onError', async () => {
  const ctx = load([]);
  const seen = [];
  ctx.voidPromise(async () => 1, e => seen.push(e))();
  await tick();
  assert.deepEqual(seen, []);
});

test('converted click handler: a rejected save reaches onError', async () => {
  const ctx = load([]);
  const seen = [];
  const save = async () => { throw new Error('save 500'); };
  const onclick = ctx.voidPromise(e => { e.stopPropagation(); return save(); }, e => seen.push(e.message));
  assert.equal(onclick({stopPropagation() {}}), undefined);
  await tick();
  assert.deepEqual(seen, ['save 500']);
});

test('voidCall routes an existing promise rejection to onError without throwing', async () => {
  const ctx = load([]);
  const boom = new Error('y');
  const seen = [];
  const r = ctx.voidCall(Promise.reject(boom), e => seen.push(e));
  assert.equal(r, undefined);
  await tick();
  assert.deepEqual(seen, [boom]);
});

test('voidCall default onError is console.error', async () => {
  const sink = [];
  const ctx = load(sink);
  const boom = new Error('z');
  ctx.voidCall(Promise.reject(boom));
  await tick();
  assert.deepEqual(sink, [[boom]]);
});
