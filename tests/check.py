"""End-to-end check of the NegatedFilters plugin on a running Kanboard (tests/env.sh up, then
tests/env.sh check).

Creates a fresh test project (deleting the previous one) with tasks in many combinations of
columns, assignees, categories, tags and swimlanes, some of them closed. Then it checks that
- some positive filters return what the seeded data says (this checks the test data and how
  Kanboard's own filters are understood);
- not_X:v returns exactly the tasks that X:v does not (API searchTasks), for every value form;
- repeated not_X: values are AND-ed ("neither"), while the positive ones are OR-ed;
- the filters work together with other filters, free text and the logged-in user (me);
- the board and the search page show the same tasks as the API.
If Group_assign runs too (tests/extra-plugins), the tasks also get groups and other assignees,
and not_allassignees: is checked as well.

Usage: check.py <kanboard url> <api token> [--seed-only]
"""
import base64
import http.cookiejar
import json
import re
import sys
import urllib.parse
import urllib.request

BASE, TOKEN = sys.argv[1].rstrip("/"), sys.argv[2]
SEED_ONLY = "--seed-only" in sys.argv[3:]
PROJECT = "NegatedFilters test"
PASSWORD = "password123"
APP = ("jsonrpc", TOKEN)
DEV = ("dev.dan", PASSWORD)


def call(method, auth=APP, **params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    cred = base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode()
    req = urllib.request.Request(f"{BASE}/jsonrpc.php", body,
                                 {"Content-Type": "application/json", "Authorization": "Basic " + cred})
    with urllib.request.urlopen(req) as resp:
        data = json.load(resp)
    if "error" in data:
        raise SystemExit(f"{method}: {data['error']}")
    return data["result"]


def has_method(method):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": {}}).encode()
    cred = base64.b64encode(f"{APP[0]}:{APP[1]}".encode()).decode()
    req = urllib.request.Request(f"{BASE}/jsonrpc.php", body,
                                 {"Content-Type": "application/json", "Authorization": "Basic " + cred})
    with urllib.request.urlopen(req) as resp:
        return json.load(resp).get("error", {}).get("code") != -32601


def user(username, name, role="app-user"):
    found = call("getUserByName", username=username)
    if found:
        return int(found["id"])
    return call("createUser", username=username, password=PASSWORD, name=name, role=role)


# --- Test data ---------------------------------------------------------------------------

users = {
    "admin": 1,
    "dev.dan": user("dev.dan", "Developer Dan"),
    "pm.pam": user("pm.pam", "Project Manager Pam"),
    "tester.tom": user("tester.tom", "Tester Tom"),
}

old = call("getProjectByName", name=PROJECT)
if old:
    call("removeProject", project_id=int(old["id"]))
project = call("createProject", name=PROJECT)
for uid in users.values():
    call("addProjectUser", project_id=project, user_id=uid, role="project-member")

# Non-ASCII names on purpose (Kész, Karbantartás).
for title in ("Testing", "Kész"):
    call("addColumn", project_id=project, title=title)
column_ids = {c["title"]: int(c["id"]) for c in call("getColumns", project_id=project)}
columns = list(column_ids)  # Backlog, Ready, Work in progress, Done, Testing, Kész

for name in ("Urgent", "Karbantartás"):
    call("addSwimlane", project_id=project, name=name)
swimlane_ids = {s["name"]: int(s["id"]) for s in call("getActiveSwimlanes", project_id=project)}
swimlanes = list(swimlane_ids)  # Default swimlane, Urgent, Karbantartás

category_ids = {name: call("createCategory", project_id=project, name=name) for name in ("Bug", "Feature")}
categories = [None, "Bug", "Feature"]
owners = [None, "dev.dan", "pm.pam", "tester.tom", "admin"]
tag_sets = [[], ["frontend"], ["backend"], ["frontend", "db"], ["db"]]

# Group_assign: assigned group and other assignees.
GROUP_ASSIGN = has_method("patchTaskGroupAssign")
group_members = {"Frontend team": ["dev.dan", "tester.tom"], "Backend team": ["pm.pam"]}
group_ids = {}
if GROUP_ASSIGN:
    existing = {g["name"]: int(g["id"]) for g in call("getAllGroups")}
    for name, members in group_members.items():
        if name not in existing:
            existing[name] = call("createGroup", name=name)
            for member in members:
                call("addGroupMember", group_id=existing[name], user_id=users[member])
        group_ids[name] = existing[name]
        call("addProjectGroup", project_id=project, group_id=group_ids[name], role="project-member")
groups = [None, "Frontend team", "Backend team"]
other_sets = [[], ["dev.dan"], ["pm.pam", "tester.tom"], [], ["admin"]]

truth = {}
for i in range(40):
    task = {
        "title": ("QR code " if i % 4 == 0 else "") + f"task {i:02d}",
        "column": columns[i % len(columns)],
        "owner": owners[(2 * i + i // 5) % len(owners)],
        "category": categories[(i // 2) % len(categories)],
        "swimlane": swimlanes[(i // 3) % len(swimlanes)],
        "tags": tag_sets[(i + i // 4) % len(tag_sets)],
        "open": i % 7 != 3,
        "group": groups[(i // 4) % len(groups)] if GROUP_ASSIGN else None,
        "others": other_sets[(3 * i + 1) % len(other_sets)] if GROUP_ASSIGN else [],
    }
    tid = call("createTask", project_id=project, title=task["title"],
               column_id=column_ids[task["column"]],
               owner_id=users[task["owner"]] if task["owner"] else 0,
               category_id=category_ids[task["category"]] if task["category"] else 0,
               swimlane_id=swimlane_ids[task["swimlane"]], tags=task["tags"])
    if GROUP_ASSIGN and (task["group"] or task["others"]):
        if not call("patchTaskGroupAssign", id=tid, group_id=group_ids[task["group"]] if task["group"] else 0,
                    other_assignees=[users[u] for u in task["others"]]):
            raise SystemExit(f"patchTaskGroupAssign: {tid}")
    if not task["open"]:
        call("closeTask", task_id=tid)
    truth[tid] = task

print(f"Project {project} ({len(truth)} tasks): {BASE}/?controller=BoardViewController&action=show&project_id={project}")
print(f"Users: admin/admin, dev.dan, pm.pam, tester.tom ({PASSWORD})")
print("Group_assign: " + ("groups and other assignees too" if GROUP_ASSIGN else "not installed, not_allassignees: is skipped"))
if SEED_ONLY:
    sys.exit(0)

# --- Checks ----------------------------------------------------------------------------

ALL = set(truth)
failures = []
passed = 0


def ids(query, auth=APP):
    return {int(t["id"]) for t in call("searchTasks", auth=auth, project_id=project, query=query)}


def where(pred):
    return {tid for tid, t in truth.items() if pred(t)}


def expect(label, got, want):
    global passed
    if got == want:
        passed += 1
    else:
        failures.append(f"{label}: missing {sorted(want - got)}, unexpected {sorted(got - want)}")


# 1. Positive filters against the seeded data (checks the test data and the reading of Kanboard's filters).
expect("column:Kész", ids("column:Kész"), where(lambda t: t["column"] == "Kész"))
expect("assignee:dev.dan", ids("assignee:dev.dan"), where(lambda t: t["owner"] == "dev.dan"))
expect("assignee:nobody", ids("assignee:nobody"), where(lambda t: t["owner"] is None))
expect("category:none", ids("category:none"), where(lambda t: t["category"] is None))
expect("tag:frontend", ids("tag:frontend"), where(lambda t: "frontend" in t["tags"]))
expect("tag:none", ids("tag:none"), where(lambda t: not t["tags"]))
expect("swimlane:Urgent", ids("swimlane:Urgent"), where(lambda t: t["swimlane"] == "Urgent"))

# 2. The negations against the seeded data.
expect("not_column:Kész", ids("not_column:Kész"), where(lambda t: t["column"] != "Kész"))
expect("not_assignee:nobody", ids("not_assignee:nobody"), where(lambda t: t["owner"] is not None))
expect("not_category:Bug", ids("not_category:Bug"), where(lambda t: t["category"] != "Bug"))
expect("not_tag:frontend", ids("not_tag:frontend"), where(lambda t: "frontend" not in t["tags"]))
expect("not_tag:none", ids("not_tag:none"), where(lambda t: bool(t["tags"])))
expect("not_swimlane:Urgent", ids("not_swimlane:Urgent"), where(lambda t: t["swimlane"] != "Urgent"))


def all_assignees(t):
    """Main assignee, members of the assigned group, other assignees (Group_assign)."""
    return {t["owner"]} - {None} | set(group_members.get(t["group"], [])) | set(t["others"])


if GROUP_ASSIGN:
    expect("allassignees:dev.dan", ids("allassignees:dev.dan"), where(lambda t: "dev.dan" in all_assignees(t)))
    expect("not_allassignees:dev.dan", ids("not_allassignees:dev.dan"),
           where(lambda t: "dev.dan" not in all_assignees(t)))
    expect('not_allassignees:"Frontend team"', ids('not_allassignees:"Frontend team"'),
           where(lambda t: t["group"] != "Frontend team"))
    expect("not_allassignees:nobody", ids("not_allassignees:nobody"),
           where(lambda t: bool(t["owner"] or t["group"] or t["others"])))

# 3. not_X:v = everything X:v does not find, for every value form.
POSITIVES = [
    "column:Kész", 'column:"Work in progress"', f"column:{column_ids['Testing']}",
    "assignee:dev.dan", "assignee:Pam", "assignee:nobody", "assignee:anybody",
    f"assignee:{users['tester.tom']}",
    "category:Bug", "category:none", f"category:{category_ids['Feature']}",
    "tag:frontend", "tag:end", "tag:none", "tag:db",
    "swimlane:Urgent", 'swimlane:"Default swimlane"', "swimlane:karbantartás",
]
if GROUP_ASSIGN:
    POSITIVES += ["allassignees:dev.dan", "allassignees:Pam", 'allassignees:"Frontend team"',
                  "allassignees:nobody", f"allassignees:{users['tester.tom']}"]
notes = []
for query in POSITIVES:
    pos = ids(query)
    if not pos or pos == ALL:
        # E.g. old Kanboard versions match tag: by the exact name; the complement is still checked.
        notes.append(f"{query}: {len(pos)} of {len(ALL)} tasks, the probe says little on this Kanboard version")
    expect(f"not_{query}", ids(f"not_{query}"), ALL - pos)

# 4. Repeated values: the positive ones are OR-ed, the negated ones AND-ed ("neither").
MULTI = [
    ("column", ["Kész", "Testing"]),
    ("column", ["Kész", '"Work in progress"', "Done"]),
    ("assignee", ["dev.dan", "nobody"]),
    ("category", ["Bug", "none"]),
    ("tag", ["frontend", "db"]),
    ("swimlane", ["Urgent", "Karbantartás"]),
    ("column", ["Kész", "Kész"]),
]
if GROUP_ASSIGN:
    MULTI += [("allassignees", ['"Backend team"', "admin"]), ("allassignees", ["dev.dan", "nobody"])]
for attribute, values in MULTI:
    union = set().union(*(ids(f"{attribute}:{v}") for v in values))
    # Group_assign's allassignees:nobody adds three conditions, which Kanboard puts into the OR
    # group of the repeated attribute: the positive search is wrong there, the negated one is not.
    if "nobody" not in values or attribute != "allassignees":
        expect(" ".join(f"{attribute}:{v}" for v in values),
               ids(" ".join(f"{attribute}:{v}" for v in values)), union)
    expect(" ".join(f"not_{attribute}:{v}" for v in values),
           ids(" ".join(f"not_{attribute}:{v}" for v in values)), ALL - union)

# 5. Together with other filters and free text.
in_done = ids("column:Kész")
in_testing = ids("column:Testing")
COMBINED = [
    ("assignee:dev.dan not_column:Kész", ids("assignee:dev.dan") - in_done),
    ("not_column:Kész not_assignee:nobody not_tag:none",
     ALL - in_done - ids("assignee:nobody") - ids("tag:none")),
    ("status:open not_column:Kész not_column:Testing", ids("status:open") - in_done - in_testing),
    ("not_column:Kész not_tag:frontend not_column:Testing not_tag:db",
     ALL - in_done - in_testing - ids("tag:frontend") - ids("tag:db")),
    ("QR not_column:Kész", ids("QR") - in_done),
    ("NOT_COLUMN:Kész", ALL - in_done),
    ("not_column:Kész column:Kész", set()),
    ("not_column:NoSuchColumn", ALL),
]
if GROUP_ASSIGN:
    COMBINED += [
        ("not_allassignees:nobody not_column:Kész", ALL - ids("allassignees:nobody") - in_done),
        ("not_allassignees:dev.dan not_assignee:nobody",
         ALL - ids("allassignees:dev.dan") - ids("assignee:nobody")),
    ]
for query, want in COMBINED:
    expect(query, ids(query), want)

# 6. me: the logged-in user (API with the user's password).
mine = where(lambda t: t["owner"] == "dev.dan")
expect("assignee:me (dev.dan)", ids("assignee:me", auth=DEV), mine)
expect("not_assignee:me (dev.dan)", ids("not_assignee:me", auth=DEV), ALL - mine)
if GROUP_ASSIGN:
    expect("not_allassignees:me (dev.dan)", ids("not_allassignees:me", auth=DEV),
           ALL - ids("allassignees:me", auth=DEV))
    # In Group_assign 1.8.4, allassignees:me also returns the tasks of the group whose id
    # equals the user's id (fixed by Group_assign PR #108); a Group_assign bug, not ours.
    extra = ids("allassignees:me", auth=DEV) - where(lambda t: "dev.dan" in all_assignees(t))
    if extra:
        notes.append(f"Group_assign's allassignees:me returns {len(extra)} unexpected tasks "
                     f"(group id = user id, fixed by Group_assign PR #108)")

# 7. UI: the board and the search page show the same as the API (logged in as dev.dan).
jar = http.cookiejar.CookieJar()
web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def page(params, data=None):
    url = f"{BASE}/?{urllib.parse.urlencode(params)}"
    body = urllib.parse.urlencode(data).encode() if data else None
    with web.open(url, body) as resp:
        return resp.read().decode()


login = page({"controller": "AuthController", "action": "login"})
csrf = re.search(r'name="csrf_token" value="([^"]+)"', login).group(1)
page({"controller": "AuthController", "action": "check"},
     {"csrf_token": csrf, "username": DEV[0], "password": DEV[1]})

UI_QUERIES = [
    "not_column:Kész",
    "status:open not_column:Kész not_column:Testing",
    "not_assignee:me",
    "not_tag:frontend not_tag:db",
    "status:open not_swimlane:Urgent not_category:none",
]
if GROUP_ASSIGN:
    UI_QUERIES += ["not_allassignees:me", 'not_allassignees:"Frontend team" not_allassignees:nobody']
for query in UI_QUERIES:
    board = page({"controller": "BoardViewController", "action": "show", "project_id": project, "search": query})
    got = {int(x) for x in re.findall(r'data-task-id="(\d+)"', board)}
    expect(f"board: {query}", got, ids(query, auth=DEV))

    # The search page shows 30 tasks per page (the paginator counts the hits with the filter too).
    got = set()
    for number in range(1, 10):
        search = page({"controller": "SearchController", "action": "index",
                       "search": f"project:{project} {query}", "page": number})
        found = {int(a or b) for a, b in re.findall(r'task_id=(\d+)|/task/(\d+)', search)}
        if found <= got:
            break
        got |= found
    expect(f"search page: {query}", got, ids(query, auth=DEV))

print(f"{passed} checks passed, {len(failures)} failed")
for note in notes:
    print("NOTE", note)
for failure in failures:
    print("FAIL", failure)
sys.exit(1 if failures else 0)
