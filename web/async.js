'use strict';
// Fire-and-forget helpers for UI event handlers (classic script, loaded before app.js).
// voidPromise(fn, onError) returns a plain `() => void` handler. It calls fn() and routes a
// rejection to onError (default console.error) instead of leaving it unhandled.
// The wrapper does NOT await fn. Logic that depends on completion (busy flags, serialized
// submits) must stay a plain async function that awaits its own work.
// voidCall(promise, onError) attaches the same routing to a promise that already exists.
function voidCall(promise, onError = console.error) {
  promise.catch(onError);
}
function voidPromise(fn, onError = console.error) {
  return (...args) => { voidCall(new Promise(res => res(fn(...args))), onError); };
}
