import copy
import json
import requests
from collections import deque

import sanity_check_real

def changeView(state, view):
    new_state = copy.deepcopy(state)
    new_state["currentView"] = view
    return new_state

def changeCategory(state, category):
    new_state = copy.deepcopy(state)
    new_state["currentCategory"] = category
    return new_state

def openEmail(state, email_id):
    new_state = copy.deepcopy(state)
    new_state["currentEmailId"] = email_id
    return new_state

def closeEmail(state):
    new_state = copy.deepcopy(state)
    new_state["currentEmailId"] = None
    return new_state

def toggleStar(state, email_id):
    new_state = copy.deepcopy(state)
    email = next((e for e in new_state["emails"] if e["id"] == email_id), None)
    if email:
        if email.get("isStarred"):
            email["isStarred"] = False
            email["starType"] = None
        else:
            email["isStarred"] = True
            email["starType"] = new_state["settings"].get("enabledStars", ["yellow-star"])[0]
    return new_state

def cycleStar(state, email_id):
    new_state = copy.deepcopy(state)
    email = next((e for e in new_state["emails"] if e["id"] == email_id), None)
    if email:
        stars = new_state["settings"].get("enabledStars", ["yellow-star"])
        if not email.get("isStarred"):
            email["isStarred"] = True
            email["starType"] = stars[0]
        else:
            idx = stars.index(email["starType"]) if email.get("starType") in stars else -1
            if idx == len(stars) - 1:
                email["isStarred"] = False
                email["starType"] = None
            else:
                email["starType"] = stars[idx + 1]
    return new_state

def markAsRead(state, email_ids):
    new_state = copy.deepcopy(state)
    for eid in email_ids:
        email = next((e for e in new_state["emails"] if e["id"] == eid), None)
        if email:
            email["isRead"] = True
    return new_state

def markAsUnread(state, email_ids):
    new_state = copy.deepcopy(state)
    for eid in email_ids:
        email = next((e for e in new_state["emails"] if e["id"] == eid), None)
        if email:
            email["isRead"] = False
    return new_state

# Define a set of actions that could be taken by an agent
ACTIONS = [
    ("changeView_inbox", lambda s: changeView(s, 'inbox')),
    ("changeView_starred", lambda s: changeView(s, 'starred')),
    ("changeCategory_primary", lambda s: changeCategory(s, 'primary')),
    ("changeCategory_promotions", lambda s: changeCategory(s, 'promotions')),
    ("openEmail_1", lambda s: openEmail(s, 1)),
    ("closeEmail", lambda s: closeEmail(s)),
    ("toggleStar_1", lambda s: toggleStar(s, 1)),
    ("cycleStar_1", lambda s: cycleStar(s, 1)),
    ("markAsRead_1", lambda s: markAsRead(s, [1])),
    ("markAsUnread_1", lambda s: markAsUnread(s, [1])),
]

def hash_state(state):
    """
    Create a hashable representation of the state subset that matters.
    This prevents infinite loops in our BFS search.
    """
    email1 = next((e for e in state["emails"] if e["id"] == 1), {})
    return (
        state.get("currentView"),
        state.get("currentCategory"),
        state.get("currentEmailId"),
        email1.get("isStarred"),
        email1.get("starType"),
        email1.get("isRead")
    )

def verify_state(state, verifier_func):
    """
    Mock the requests.get call so the verifier checks our in-memory state
    instead of needing an actual running server.
    """
    class MockResponse:
        def __init__(self, json_data):
            self.json_data = json_data
            self.status_code = 200
        def json(self):
            return self.json_data

    original_get = requests.get
    def mock_get(url):
        if url.endswith("/api/state"):
            return MockResponse(state)
        return original_get(url)

    requests.get = mock_get
    try:
        passed, msg = verifier_func("http://mock-server")
    finally:
        requests.get = original_get

    return passed

def run_search(max_depth=4):
    print("Loading seed state from data.js via Node.js...")
    seed_state = sanity_check_real.load_seed_state()

    print("Loading verifier for task_e1...")
    verifier = sanity_check_real.load_verifier("task_e1")

    queue = deque([(seed_state, [])])
    visited = set()
    visited.add(hash_state(seed_state))

    valid_traces = []

    print(f"Starting BFS search (max depth {max_depth})...")
    while queue:
        state, trace = queue.popleft()

        # Check if the current state satisfies the task goal
        if verify_state(state, verifier):
            valid_traces.append(trace)

        # Stop expanding if we've reached the maximum depth
        if len(trace) >= max_depth:
            continue

        # Try all possible actions
        for action_name, action_func in ACTIONS:
            next_state = action_func(state)
            state_hash = hash_state(next_state)

            # Only process new states to avoid cycles
            if state_hash not in visited:
                visited.add(state_hash)
                queue.append((next_state, trace + [action_name]))

    return valid_traces

def main():
    # Run the search with a depth of 5
    valid_traces = run_search(max_depth=5)
    print(f"Found {len(valid_traces)} valid traces to the goal.")

    # Rank traces by efficiency (shortest length first)
    valid_traces.sort(key=len)

    # Prepare the output JSON format
    output = {
        "task_id": "task_e1",
        "instruction": "Star Sarah Chen's Q1 product roadmap email.",
        "optimal_trace_length": len(valid_traces[0]) if valid_traces else None,
        "traces": [
            {
                "rank": i + 1,
                "length": len(trace),
                "actions": trace
            }
            for i, trace in enumerate(valid_traces)
        ]
    }

    # Save the results to a file
    output_filename = "task_e1_traces.json"
    with open(output_filename, "w") as f:
        json.dump(output, f, indent=2)
    print(f"Saved ranked trajectories to {output_filename}")

if __name__ == "__main__":
    main()
