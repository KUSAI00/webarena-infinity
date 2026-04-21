import json
import subprocess
import os
import sys

# Add verifier
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'real-tasks'))

def load_task(task_id):
    with open('real-tasks.json', 'r') as f:
        tasks = json.load(f)
    return next((t for t in tasks if t['id'] == task_id), None)

def evaluate_states(states, verifier_module):
    passed_idx = []
    class MockResponse:
        def __init__(self, json_data):
            self.json_data = json_data
            self.status_code = 200
        def json(self):
            return self.json_data

    import requests
    original_get = requests.get

    for i, state in enumerate(states):
        def mock_get(url):
            return MockResponse(state)
        requests.get = mock_get

        passed, msg = verifier_module.verify('http://mock_url')
        if passed:
            passed_idx.append(i)

    requests.get = original_get
    return passed_idx

def generate_seed():
    import sanity_check_function
    return sanity_check_function.generate_seed_state()

def run_batch_node(requests):
    proc = subprocess.run(
        ['node', 'batch_node.js'],
        input=json.dumps(requests),
        capture_output=True,
        text=True,
        cwd=os.path.dirname(os.path.abspath(__file__))
    )
    return json.loads(proc.stdout)

def get_hash(state, trace):
    e1 = next((e for e in state.get('emails', []) if e.get('id') == 1), None)
    return json.dumps(e1, sort_keys=True) + f"|depth:{len(trace)}"

def main():
    task_id = "task_e1"

    # Load verifier
    import importlib
    verifier_module = importlib.import_module("task_e1")

    seed_state = generate_seed()

    # Generate node script
    node_script = """
const fs = require('fs');
const vm = require('vm');

global.localStorage = { setItem: () => {}, getItem: () => null };
global.fetch = () => Promise.resolve({ catch: () => {} });
global.console = { error: () => {}, log: () => {} };

vm.runInThisContext(fs.readFileSync('js/data.js', 'utf8'));
vm.runInThisContext(fs.readFileSync('js/state.js', 'utf8'));

const chunks = [];
process.stdin.on('data', data => chunks.push(data));
process.stdin.on('end', () => {
    const input = Buffer.concat(chunks).toString('utf8');
    if (!input.trim()) return;
    const requests = JSON.parse(input);
    const responses = requests.map(req => {
        const state = JSON.parse(JSON.stringify(req.state));
        Object.assign(AppState, state);
        try {
            vm.runInThisContext('AppState.' + req.action);
        } catch(e) {}
        return AppState.getSerializableState();
    });
    process.stdout.write(JSON.stringify(responses));
});
"""
    with open('apps/gmail/batch_node.js', 'w') as f:
        f.write(node_script)

    actions = [
        "toggleStar(1)",
        "cycleStar(1)",
        "markAsRead([1])",
        "markAsUnread([1])",
        "archiveEmails([1])",
        "moveToInbox([1])",
        "trashEmails([1])"
    ]

    queue = [{"state": seed_state, "trace": []}]
    visited = set()
    valid_traces = []
    max_depth = 4

    current_depth_queue = queue

    for depth in range(max_depth + 1):
        if not current_depth_queue:
            break

        print(f"Depth {depth}: Queue size {len(current_depth_queue)}")

        # Verify current states
        states = [q['state'] for q in current_depth_queue]
        passed_indices = set(evaluate_states(states, verifier_module))

        for i in passed_indices:
            valid_traces.append(current_depth_queue[i]['trace'])

        if depth == max_depth:
            break

        next_depth_queue = []
        batch_requests = []
        batch_context = []

        for i, current in enumerate(current_depth_queue):
            if i in passed_indices:
                continue # We reached the goal, stop exploring this branch

            state = current['state']
            trace = current['trace']

            for action in actions:
                batch_requests.append({
                    "state": state,
                    "action": action
                })
                batch_context.append(trace + [action])

        # Run node in chunks to avoid blowing up memory/stdin limits
        chunk_size = 500
        for i in range(0, len(batch_requests), chunk_size):
            chunk_reqs = batch_requests[i:i+chunk_size]
            chunk_ctxs = batch_context[i:i+chunk_size]

            new_states = run_batch_node(chunk_reqs)

            for new_state, new_trace in zip(new_states, chunk_ctxs):
                h = get_hash(new_state, new_trace)
                if h not in visited:
                    visited.add(h)
                    next_depth_queue.append({
                        "state": new_state,
                        "trace": new_trace
                    })

        current_depth_queue = next_depth_queue

    valid_traces.sort(key=len)

    output = {
        "task": task_id,
        "optimal_length": len(valid_traces[0]) if valid_traces else 0,
        "total_valid_traces": len(valid_traces),
        "traces": [{"length": len(t), "actions": t} for t in valid_traces]
    }

    with open(f'apps/gmail/traces_{task_id}.json', 'w') as f:
        json.dump(output, f, indent=2)

    print(f"Found {len(valid_traces)} valid traces. Saved to traces_{task_id}.json")

    # Clean up batch_node.js
    if os.path.exists('apps/gmail/batch_node.js'):
        os.remove('apps/gmail/batch_node.js')

if __name__ == '__main__':
    main()
