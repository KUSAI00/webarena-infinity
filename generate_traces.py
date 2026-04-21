import json
import random
import sys
import copy

# Mocking requests to avoid running a server for every check
class MockResponse:
    def __init__(self, json_data, status_code):
        self.json_data = json_data
        self.status_code = status_code
    def json(self):
        return self.json_data

def generate_traces():
    import apps.gmail.sanity_check_real as scr
    seed_state = scr.load_seed_state()

    # We load the verifier dynamically
    import importlib.util
    spec = importlib.util.spec_from_file_location("task_e1", "apps/gmail/real-tasks/task_e1.py")
    task_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(task_module)

    # Let's define some actions
    def toggle_star(state, email_id):
        email = next((e for e in state["emails"] if e["id"] == email_id), None)
        if email:
            email["isStarred"] = not email.get("isStarred", False)
            email["starType"] = "yellow-star" if email["isStarred"] else None
        return f"toggleStar({email_id})"

    def mark_as_read(state, email_id):
        email = next((e for e in state["emails"] if e["id"] == email_id), None)
        if email:
            email["isRead"] = True
        return f"markAsRead({email_id})"

    def mark_as_unread(state, email_id):
        email = next((e for e in state["emails"] if e["id"] == email_id), None)
        if email:
            email["isRead"] = False
        return f"markAsUnread({email_id})"

    def archive_email(state, email_id):
        email = next((e for e in state["emails"] if e["id"] == email_id), None)
        if email:
            email["isArchived"] = True
        return f"archiveEmail({email_id})"

    # To ensure we eventually hit the goal, we restrict our action space to a few emails.
    # The goal is to star email 1.
    action_space = [
        lambda s: toggle_star(s, 1),
        lambda s: toggle_star(s, 2),
        lambda s: mark_as_read(s, 1),
        lambda s: mark_as_read(s, 2),
        lambda s: mark_as_unread(s, 1),
        lambda s: archive_email(s, 2),
    ]

    traces = []

    for i in range(10):
        state = copy.deepcopy(seed_state)
        trace = []

        while True:
            # Pick a random action
            action_func = random.choice(action_space)
            action_name = action_func(state)
            trace.append(action_name)

            # Check goal using monkeypatched requests
            import requests
            original_get = requests.get

            def mock_get(url):
                return MockResponse(state, 200)

            requests.get = mock_get
            passed, msg = task_module.verify("mock_url")
            requests.get = original_get

            if passed:
                traces.append(trace)
                break

            # Failsafe for infinite loops
            if len(trace) > 100:
                break

    # Rank traces by efficiency (length)
    ranked_traces = sorted(traces, key=len)

    output = {
        "task_id": "task_e1",
        "ranked_traces": [{"rank": i+1, "length": len(t), "actions": t} for i, t in enumerate(ranked_traces)]
    }

    with open("ranked_traces.json", "w") as f:
        json.dump(output, f, indent=2)

    print("Generated 10 traces and saved to ranked_traces.json")

if __name__ == "__main__":
    generate_traces()
