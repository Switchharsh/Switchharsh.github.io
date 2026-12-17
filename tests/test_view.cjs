// Run with node tests/test_view.cjs; exercises routing without a browser.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '..', 'view.js'), 'utf8');

function simulate(address, saved, blocked = false) {
    const current = new URL(address);
    const state = { saved, redirected: null, replaced: null };
    const callbacks = {};
    const links = ['poster', 'scanner'].map(view => ({
        dataset: { view },
        addEventListener(event, callback) { this[event] = callback; }
    }));
    const storage = {
        getItem() { if (blocked) throw new Error('blocked'); return state.saved; },
        setItem(key, value) { if (blocked) throw new Error('blocked'); state.saved = value; }
    };
    current.replace = target => { state.redirected = target; };
    const context = {
        URL,
        location: current,
        localStorage: storage,
        history: { replaceState(data, title, target) { state.replaced = target; current.href = new URL(target, current).href; } },
        document: {
            addEventListener(event, callback) { callbacks[event] = callback; },
            querySelectorAll() { return links; }
        },
        window: { addEventListener(event, callback) { callbacks[event] = callback; } }
    };
    vm.runInNewContext(source, context);
    callbacks.DOMContentLoaded();
    return { state, links, current, callbacks };
}

const pairs = {
    'page-title': 'report', 'main-content': 'report', about: 's1', projects: 's2',
    experience: 's3', recognition: 's5', awards: 's5', contact: 's6',
    'p-vlm3d': 'f-vlm3d', 'p-grounding': 'f-grounding', 'p-translation': 'f-translation',
    'siemens-energy': 'siemens-energy', papers: 'papers'
};
for (const [from, to] of Object.entries(pairs)) {
    const { state } = simulate(`https://example.test/index.html?ref=test#${from}`, 'scanner');
    assert.equal(state.redirected, `https://example.test/scanner.html?ref=test#${to}`);
}
for (const [from, to] of Object.entries({ s1: 'about', s2: 'projects', s3: 'experience', s4: 'projects', s5: 'recognition', s6: 'contact', 'f-translation': 'p-translation' })) {
    const { links } = simulate(`https://example.test/scanner.html?ref=test#${from}`, 'scanner');
    assert.equal(links[0].href, `https://example.test/index.html?ref=test&view=poster#${to}`);
}
for (const blocked of [false, true]) {
    const { state } = simulate('https://example.test/?view=poster&ref=test#experience', 'scanner', blocked);
    assert.equal(state.redirected, null);
    assert.equal(state.replaced, '/?ref=test#experience');
}
const dynamic = simulate('https://example.test/index.html#about', null);
dynamic.current.hash = '#experience';
dynamic.callbacks.hashchange();
assert.equal(dynamic.links[1].href, 'https://example.test/scanner.html#s3');
dynamic.links[1].click();
assert.equal(dynamic.state.saved, 'scanner');
assert.equal(simulate('https://example.test/', null, true).state.redirected, null);
assert.equal(simulate('https://example.test/scanner.html', 'scanner').state.redirected, null);
console.log('PASS: 26 routing, storage, parameter and view-switch scenarios');
