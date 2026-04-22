const fs = require('fs');
const path = require('path');

const appDir = __dirname;
const dataCode = fs.readFileSync(path.join(appDir, 'js', 'data.js'), 'utf8');
const stateCode = fs.readFileSync(path.join(appDir, 'js', 'state.js'), 'utf8');

const script = `
  const localStorage = { getItem: () => null, setItem: () => {} };
  const fetch = () => Promise.resolve();
  ${dataCode}
  ${stateCode}
  AppState;
`;

const AppState = eval(script);
AppState.init();

const state = AppState.getSerializableState();

const actions = [];
for (const key of Object.keys(AppState)) {
  if (typeof AppState[key] === 'function' &&
      !key.startsWith('_') &&
      !key.startsWith('get') &&
      !['subscribe', 'notify', 'init', 'resetToSeedData', 'sortEmails'].includes(key)) {

    // Get function signature
    const fnStr = AppState[key].toString();
    const args = fnStr.match(/^[^\(]*\(\s*([^\)]*)\)/m);
    let params = [];
    if (args && args[1]) {
        params = args[1].split(',').map(s => s.trim());
    }
    actions.push({ name: key, parameters: params });
  }
}

fs.writeFileSync(path.join(appDir, 'states.json'), JSON.stringify([state], null, 2));
fs.writeFileSync(path.join(appDir, 'actions.json'), JSON.stringify(actions, null, 2));

console.log("Extraction complete.");
