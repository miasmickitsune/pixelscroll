// Run from repository root: node tests/frontend/test_file_picker_cancel.cjs
// Lightweight React-component event regression test; no browser required.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const Module = require('node:module');
const path = require('node:path');
const vm = require('node:vm');

const repo = path.resolve(__dirname, '../..');
const frontend = path.join(repo, 'frontend');
const ts = require(require.resolve('typescript', { paths: [frontend] }));
const file = path.join(frontend, 'src/features/characters/CharacterPanel.tsx');
const source = fs.readFileSync(file, 'utf8');
const js = ts.transpileModule(source, {
  fileName: file,
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;

let hooks = [];
let hookIndex = 0;
let firstRender = true;
let selectedUploadResolve;
let uploadCalls = 0;
const createNode = (type, props) => ({ type, props: props || {} });
const jsxRuntime = { jsx: createNode, jsxs: createNode, Fragment: Symbol('Fragment') };
const react = {
  useState(initial) {
    const i = hookIndex++;
    if (!Object.prototype.hasOwnProperty.call(hooks, i)) hooks[i] = initial;
    return [hooks[i], (newValue) => { hooks[i] = typeof newValue === 'function' ? newValue(hooks[i]) : newValue; }];
  },
  useRef(initial) {
    const i = hookIndex++;
    if (!Object.prototype.hasOwnProperty.call(hooks, i)) hooks[i] = { current: initial };
    return hooks[i];
  },
  useEffect(fn) { hookIndex++; if (firstRender) fn(); },
};
const characters = [{ id: 'char-1', name: 'Ada', description: '', key_traits: '', reference_image: null, voice_id: null, voice_speed: 1 }];
const api = {
  listCharacters: async () => characters,
  uploadCharacterSheet: async () => { uploadCalls++; await new Promise((resolve) => { selectedUploadResolve = resolve; }); },
};
const moduleStub = { exports: {} };
vm.runInNewContext(js, {
  exports: moduleStub.exports,
  module: moduleStub,
  require(name) {
    if (name === 'react') return react;
    if (name === 'react/jsx-runtime') return jsxRuntime;
    if (name === 'lucide-react') return new Proxy({}, { get: (_, key) => key });
    if (name === '../../api') return { api };
    throw Error('Unexpected import: ' + name);
  },
}, { filename: file });
const CharacterPanel = moduleStub.exports.default;
const render = () => {
  hookIndex = 0;
  const tree = CharacterPanel({ project: { id: 'p1', genre: 'storyteller', mode: 'single_narrator' } });
  firstRender = false;
  return tree;
};
function findNode(node, predicate) {
  if (Array.isArray(node)) { for (const item of node) { const result = findNode(item, predicate); if (result) return result; } return null; }
  if (!node || typeof node !== 'object') return null;
  if (predicate(node)) return node;
  return findNode(node.props?.children, predicate);
}
const includesText = (node, target) => {
  const text = (value) => Array.isArray(value) ? value.map(text).join('') : typeof value === 'string' ? value : (value?.props ? text(value.props.children) : '');
  return text(node.props?.children).includes(target);
};
const flush = () => new Promise((resolve) => setImmediate(resolve));

(async () => {
  render();
  await flush(); // resolve initial character list
  let tree = render();
  let pickerOpens = 0;
  const fileInput = findNode(tree, n => n.type === 'input' && n.props?.type === 'file' && n.props?.hidden);
  assert.ok(fileInput, 'Hidden sheet input exists');
  const inputRef = fileInput.props.ref;
  inputRef.current = { click: () => { pickerOpens++; } };
  let button = findNode(tree, n => n.type === 'button' && includesText(n, 'Sheet'));
  assert.ok(button, 'Sheet button exists');
  button.props.onClick();
  assert.equal(pickerOpens, 1);
  // Simulate Escape / picker Cancel: browser is allowed NOT to fire onChange.
  tree = render();
  button = findNode(tree, n => n.type === 'button' && includesText(n, 'Sheet'));
  assert.ok(button, 'Sheet button must be ready after native file picker cancellation');
  assert.equal(button.props.disabled, false);
  assert.equal(uploadCalls, 0, 'No upload starts on picker cancel');
  button.props.onClick();
  assert.equal(pickerOpens, 2, 'Picker reopens immediately');

  const currentInput = findNode(render(), n => n.type === 'input' && n.props?.type === 'file' && n.props?.hidden);
  const eventInput = { files: [{ name: 'image.png' }], value: 'some-path' };
  currentInput.props.onChange({ target: eventInput, currentTarget: eventInput });
  tree = render();
  button = findNode(tree, n => n.type === 'button' && includesText(n, 'Uploading…'));
  assert.ok(button, 'Uploading starts once a file is actually selected');
  assert.equal(button.props.disabled, true);
  assert.equal(uploadCalls, 1);
  assert.equal(eventInput.value, '', 'File input reset for repeated selections');
  selectedUploadResolve();
  await flush();
  tree = render();
  button = findNode(tree, n => n.type === 'button' && includesText(n, 'Sheet'));
  assert.ok(button, 'Sheet button is restored after upload succeeds');
  assert.equal(button.props.disabled, false);
  console.log('PASS: cancel does not stick; picker reopens; upload state only for a chosen file');
})().catch(error => { console.error(error); process.exitCode = 1; });
