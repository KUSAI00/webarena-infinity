import re
import json
import os
import networkx as nx
import matplotlib.pyplot as plt

def extract_states():
    # Dynamically extract states from views.js
    views_js_path = os.path.join("apps", "gmail", "js", "views.js")
    with open(views_js_path, "r") as f:
        content = f.read()

    states = []

    # Extract states from "const states = {" block
    states_block_match = re.search(r"const states = \{(.*?)\};", content, re.DOTALL)
    if states_block_match:
        states_block = states_block_match.group(1)
        # Find all keys in the states dict
        state_keys = re.findall(r"^\s+([a-zA-Z0-9_]+):\s+\{", states_block, re.MULTILINE)

        for key in state_keys:
            if key == "search":
                desc = "Search view showing results"
            elif key == "label":
                desc = "Label view showing emails with a specific label"
            else:
                desc = f"{key.capitalize()} view showing list of emails"

            states.append({
                "id": key,
                "description": desc,
                "type": "list"
            })

    # Add other known states from app.js navigation paths
    app_js_path = os.path.join("apps", "gmail", "js", "app.js")
    with open(app_js_path, "r") as f:
        content = f.read()

    # Detail views based on parseRoute
    states.append({
        "id": "email",
        "description": "Detail view of a specific email thread",
        "type": "detail"
    })

    states.append({
        "id": "settings",
        "description": "Settings page",
        "type": "detail"
    })

    # Modals / Overlays
    # We can infer these by looking for things like composeOpen or showing dialogs
    if "openCompose" in content:
        states.append({
            "id": "compose",
            "description": "Compose new email form overlay",
            "type": "form"
        })

    if "open-quick-settings" in content:
        states.append({
            "id": "quick_settings",
            "description": "Quick settings overlay",
            "type": "form"
        })

    # Look for dialogs
    dialog_methods = re.findall(r"show([A-Za-z]+)Dialog\(", content)
    for method in dialog_methods:
        state_id = re.sub(r'(?<!^)(?=[A-Z])', '_', method).lower()
        states.append({
            "id": state_id,
            "description": f"Dialog for {method}",
            "type": "form"
        })

    return states

def build_transitions(states):
    app_js_path = os.path.join("apps", "gmail", "js", "app.js")
    with open(app_js_path, "r") as f:
        content = f.read()

    actions = []

    # Extract actions from handleAction switch statement
    switch_match = re.search(r"handleAction\(action, el\) \{.*switch \(action\) \{(.*?)^\s+\}", content, re.DOTALL | re.MULTILINE)

    extracted_actions = []
    if switch_match:
        switch_block = switch_match.group(1)
        action_matches = re.findall(r"case\s+'([a-zA-Z0-9_-]+)':", switch_block)
        extracted_actions = action_matches

    # We can't purely statically deduce the exact transitions without a JS AST parser tracking state changes.
    # We'll programmatically define rules based on the action names extracted.

    list_views = [s["id"] for s in states if s["type"] == "list"]

    for act in extracted_actions:
        if act == "compose":
            actions.append({"id": act, "from_state": "any", "to_state": "compose", "description": "Open compose window"})
        elif act in ["close-compose", "send-email", "discard-draft"]:
            actions.append({"id": act, "from_state": "compose", "to_state": "any", "description": f"{act.replace('-', ' ')}"})
        elif act == "open-settings":
            actions.append({"id": act, "from_state": "any", "to_state": "settings", "description": "Open full settings view"})
        elif act in ["close-settings", "save-settings", "cancel-settings"]:
            actions.append({"id": act, "from_state": "settings", "to_state": "any", "description": f"{act.replace('-', ' ')}"})
        elif act == "open-quick-settings":
            actions.append({"id": act, "from_state": "any", "to_state": "quick_settings", "description": "Open quick settings"})
        elif act == "close-quick-settings":
            actions.append({"id": act, "from_state": "quick_settings", "to_state": "any", "description": "Close quick settings"})
        elif act == "search":
            for v in list_views + ["email", "settings"]:
                actions.append({"id": act, "from_state": v, "to_state": "search", "description": "Perform search", "parameters": ["query"]})
        elif act == "back-to-list":
            actions.append({"id": act, "from_state": "email", "to_state": "inbox", "description": "Return to list"})
        elif act == "create-label":
            actions.append({"id": act, "from_state": "any", "to_state": "create_label", "description": "Open create label dialog"})
        elif act == "edit-label":
            actions.append({"id": act, "from_state": "any", "to_state": "edit_label", "description": "Open edit label dialog"})
        elif act == "create-filter":
            actions.append({"id": act, "from_state": "any", "to_state": "create_filter", "description": "Open create filter dialog"})
        elif act == "close-modal":
            actions.append({"id": act, "from_state": "create_label", "to_state": "any", "description": "Close dialog"})
            actions.append({"id": act, "from_state": "edit_label", "to_state": "any", "description": "Close dialog"})
            actions.append({"id": act, "from_state": "create_filter", "to_state": "any", "description": "Close dialog"})
        else:
            # Assume it's a mutation on the current view
            for v in list_views + ["email"]:
                actions.append({"id": act, "from_state": v, "to_state": v, "description": f"Perform {act}"})

    # Also we need to programmatically extract the navigation links from JS (e.g., from parseRoute validViews)
    valid_views_match = re.search(r"const validViews = \[([^\]]+)\]", content)
    if valid_views_match:
        views_str = valid_views_match.group(1)
        # Parse the string array
        views = [v.strip(" '\n") for v in views_str.split(",") if v.strip(" '\n")]

        for from_v in views + ["email", "settings"]:
            for to_v in views:
                if from_v != to_v:
                    actions.append({
                        "id": f"navigate-{to_v}",
                        "from_state": from_v,
                        "to_state": to_v,
                        "description": f"Navigate to {to_v}"
                    })

    # Add implied action for opening an email thread
    for v in list_views:
        actions.append({"id": "open_email", "from_state": v, "to_state": "email", "description": "Open email thread"})

    return actions

def main():
    states = extract_states()
    actions = build_transitions(states)

    # Resolve 'any' states
    final_actions = []
    all_state_ids = [s["id"] for s in states]

    for action in actions:
        if action["from_state"] == "any" and action["to_state"] != "any":
            for s_id in all_state_ids:
                if s_id != action["to_state"]:
                    new_action = dict(action)
                    new_action["from_state"] = s_id
                    final_actions.append(new_action)
        elif action["to_state"] == "any" and action["from_state"] != "any":
            list_views = [s["id"] for s in states if s["type"] == "list"] + ["email", "settings"]
            for v in list_views:
                new_action = dict(action)
                new_action["to_state"] = v
                final_actions.append(new_action)
        else:
            final_actions.append(action)

    transitions = []
    # Use a set to avoid duplicates
    seen = set()
    for a in final_actions:
        t_key = (a["from_state"], a["id"], a["to_state"])
        if t_key not in seen:
            seen.add(t_key)
            transitions.append({
                "from": a["from_state"],
                "action": a["id"],
                "to": a["to_state"]
            })

    graph_data = {
        "app": "gmail",
        "states": states,
        "actions": final_actions,
        "transitions": transitions
    }

    with open("gmail_state_graph.json", "w") as f:
        json.dump(graph_data, f, indent=2)

    visualize_graph(graph_data)

def visualize_graph(graph_data):
    G = nx.DiGraph()

    color_map = {"list": "skyblue", "detail": "lightgreen", "form": "orange"}

    node_colors = []
    for state in graph_data["states"]:
        G.add_node(state["id"])

    for node in G.nodes():
        state = next((s for s in graph_data["states"] if s["id"] == node), None)
        node_colors.append(color_map.get(state["type"], "lightgray"))

    for t in graph_data["transitions"]:
        G.add_edge(t["from"], t["to"], label=t["action"])

    plt.figure(figsize=(24, 16))
    pos = nx.spring_layout(G, k=0.5, iterations=50)

    nx.draw_networkx_nodes(G, pos, node_color=node_colors, node_size=3000, alpha=0.8)
    nx.draw_networkx_edges(G, pos, edge_color="gray", arrows=True, arrowsize=20, alpha=0.5, connectionstyle="arc3,rad=0.1")
    nx.draw_networkx_labels(G, pos, font_size=12, font_family="sans-serif", font_weight="bold")

    edge_labels = {}
    for t in graph_data["transitions"]:
        edge = (t["from"], t["to"])
        if edge[0] != edge[1]:
            if edge not in edge_labels:
                edge_labels[edge] = []
            if t["action"] not in edge_labels[edge]:
                edge_labels[edge].append(t["action"])

    final_edge_labels = {}
    for edge, actions in edge_labels.items():
        if len(actions) > 2:
            final_edge_labels[edge] = f"{actions[0]},\n{actions[1]},\n+{len(actions)-2} more"
        else:
            final_edge_labels[edge] = ",\n".join(actions)

    nx.draw_networkx_edge_labels(G, pos, edge_labels=final_edge_labels, font_size=8, font_color="darkred", alpha=0.7)

    plt.title("Gmail App State Transition Graph", size=24)
    plt.axis("off")
    plt.tight_layout()

    plt.savefig("gmail_state_graph.png", dpi=200, bbox_inches="tight")
    print(f"Graph saved to gmail_state_graph.png")
    print(f"Graph Summary: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")

if __name__ == "__main__":
    main()
