# NegatedFilters

A [Kanboard](https://kanboard.org) plugin that adds **negated search filters**. Kanboard's search
can say what a task should be (`column:"Done"`), but not what it should not be. This plugin adds
the missing "not" / "exclude" side:

| Filter | Finds the tasks that | Example |
|---|---|---|
| `not_column:` | are not in this column | `not_column:"Done"` |
| `not_assignee:` | are not assigned to this user | `not_assignee:me` |
| `not_category:` | are not in this category | `not_category:Bug` |
| `not_tag:` | do not have this tag | `not_tag:frontend` |
| `not_swimlane:` | are not in this swimlane | `not_swimlane:"Maintenance"` |
| `not_allassignees:` | the user is neither the assignee, nor one of the other assignees, nor a member of the assigned group ([Group_assign](https://github.com/creecros/group_assign) only) | `not_allassignees:me` |

`not_X:value` returns exactly the tasks that `X:value` does not: together they are all the tasks,
with no overlap.

## Where it works

Everywhere Kanboard's task search is used:

- the filter box of the board and the list view,
- the search page (across projects),
- the API (`searchTasks`), and with it MCP servers and other API clients,
- other plugins that use Kanboard's search (e.g. Bigboard).

A filter you use often can be saved as a custom filter of the project (project menu → Custom
filters) and picked from the bookmark menu next to the filter box.

## Examples

```
assignee:me not_column:"Done" not_column:"Testing"
```
My tasks that are neither in Done nor in Testing.

```
status:open not_assignee:me not_column:"Done"
```
Open tasks that are not done and not assigned to me.

```
category:Bug not_swimlane:"Maintenance" not_tag:none
```
Bugs outside the Maintenance swimlane that have at least one tag.

```
status:open not_allassignees:me not_column:"Done"
```
Open, not done tasks I have nothing to do with: I am neither the assignee, nor an other assignee,
nor a member of the assigned group (Group_assign).

## Values

`not_X:` accepts the same values as `X:` and matches them the same way. The plugin runs
Kanboard's own filter and turns its result around, so the matching is whatever the installed
Kanboard version does. In Kanboard 1.2.56:

| Filter | Values | Matching |
|---|---|---|
| `not_column:` | column name or id | exact name; case-sensitive on PostgreSQL |
| `not_assignee:` | `me`, `nobody`, `anybody`, user id, username or name | part of the name is enough, case-insensitive |
| `not_category:` | category name or id, `none` | exact name |
| `not_tag:` | tag name, `none` | part of the name is enough, case-insensitive (exact name in old Kanboard versions) |
| `not_swimlane:` | swimlane name | exact name, case-insensitive |
| `not_allassignees:` | `me`, `nobody`, user id, username or name, group name | as Group_assign's `allassignees:` |

Partial matching stays partial in the negation: `not_tag:end` leaves out the tasks tagged
`frontend` and `backend`, and `not_assignee:Dan` the tasks of everyone whose name contains "Dan".

Some useful forms:

- `not_assignee:nobody`: has an assignee (same as `assignee:anybody`),
- `not_category:none`: has a category,
- `not_tag:none`: has at least one tag,
- `not_allassignees:nobody`: has an assignee, an assigned group or other assignees.

Put a value with spaces between double quotes (`not_column:"Work in progress"`). There must be no
space after the colon: `not_column: Done` does not filter by column, it searches for "Done" in
the task titles (the same holds for Kanboard's own filters).

## Several values

- **The same filter more than once:** Kanboard joins the values of a positive filter with OR;
  this plugin joins the values of a negated filter with AND.
  - `column:"Done" column:"Testing"`: in Done **or** in Testing.
  - `not_column:"Done" not_column:"Testing"`: **neither** in Done **nor** in Testing.
- **Different filters** are joined with AND, as always in Kanboard
  (`assignee:me not_column:"Done"`).
- A positive and a negated filter on the same field can be combined:
  `column:"Done" not_column:"Done"` returns nothing.

### Group_assign's `allassignees:`

`not_allassignees:` is the exact complement of Group_assign's `allassignees:`, so it shares its
behaviour:

- **A number** matches a user id and also a group id (`allassignees:<GroupID>` is documented by
  Group_assign).
- **`me` in Group_assign 1.8.4** also matches the tasks of the group whose id happens to
  equal the user's id. This is fixed in Group_assign's master branch
  ([PR #108](https://github.com/creecros/group_assign/pull/108)); `not_allassignees:me` follows
  the installed Group_assign.
- **`nobody` with other values:** Group_assign's `allassignees:nobody` adds three conditions (no
  assignee, no group, no other assignees). In the OR group of a repeated filter Kanboard joins
  them with OR too, so the positive search `allassignees:x allassignees:nobody` returns too much.
  The negated filter builds a separate subquery for every value, so
  `not_allassignees:x not_allassignees:nobody` is right.

## Limitations

- No general negation: there are only these filters. `-column:` or `not (...)` does not work,
  and other filters (`status:`, `color:`, `priority:`, `due:`, ...) have no negated pair.
- `not_assignee:`, like `assignee:`, looks at the main assignee only. For other assignees and
  assigned groups use `not_allassignees:` (Group_assign).
- Kanboard's search syntax help ("View advanced search syntax") does not know these filters;
  this README is their documentation.

## How it works

- The plugin extends Kanboard's search (the `taskLexer` service) with
  `$this->container->extend('taskLexer', ...)`, the same way as Group_assign or KanboardSearchPlugin.
  The plugins work together; the tests check it.
- A `not_X:` filter applies Kanboard's own `X:` filter (`TaskColumnFilter`,
  `TaskAssigneeFilter`, `TaskCategoryFilter`, `TaskTagFilter`, `TaskSwimlaneFilter`, or
  Group_assign's `TaskAllAssigneeFilter`) to a subquery. The subquery is the same task query the
  search runs on (`TaskFinderModel::getExtendedQuery()`), and the condition becomes
  `tasks.id NOT IN (subquery)`. So every value form works as in the positive filter, and if a
  Kanboard version changes the positive filter, the negated one follows. `not_allassignees:`
  exists only if Group_assign's filter class is there.
- **Repeated filters:** for each value of a filter Kanboard (`LexerBuilder::applyFilters`)
  clones the filter and joins the clones' conditions with OR. For a negation that would mean
  "not A or not B", which is true for every task. So the clones share their values (PHP clones
  objects shallowly: an object property is shared by the clones). The first clone that is applied
  adds `NOT IN (A or B)`, the others add nothing. This relies on Kanboard setting the values of
  all clones before applying any of them, which the tests check.
- **One subquery per value:** "A or B" is `tasks.id IN (A) OR tasks.id IN (B)`. A single OR group
  would not do: a positive filter may add several conditions that belong together with AND
  (Group_assign's `allassignees:nobody` adds three), and in an OR group they would be OR-ed.

The SQL of `not_column:Done not_column:Testing not_allassignees:nobody`, shortened:

```sql
SELECT ... FROM tasks LEFT JOIN ...
WHERE (tasks.id NOT IN (SELECT tasks.id FROM tasks LEFT JOIN ...
         WHERE (tasks.id IN (SELECT tasks.id FROM tasks LEFT JOIN ... WHERE columns.title = $1)
             OR tasks.id IN (SELECT tasks.id FROM tasks LEFT JOIN ... WHERE columns.title = $2))))
  AND tasks.id NOT IN (SELECT tasks.id FROM tasks LEFT JOIN ...
         WHERE tasks.owner_id = $3 AND tasks.owner_gp = $4 AND tasks.owner_ms = $5)
  AND tasks.project_id = $6
```

## Installation

Put the plugin into Kanboard's `plugins/` directory, in a folder named `NegatedFilters` (Kanboard
loads a plugin only if its folder has the plugin's name):

```
cd /path/to/kanboard/plugins
git clone https://github.com/nagylzs/NegatedFilters.git
```

or download a release archive and unpack it there. No database changes, no restart: it works from
the next request. To remove it, delete the folder.

The plugin runs on every search, also when a board is opened, so a PHP error in it would break
all boards and searches: after changing the code, run the tests below before deploying.

Requirements: Kanboard ≥ 1.2.20; Group_assign for `not_allassignees:`.

Tested with Kanboard 1.2.20 (PHP 7.4), 1.2.56 and 1.2.58 (PHP 8.5) on PostgreSQL 17, alone and
together with Group_assign 1.8.4 (with PR #108) and KanboardSearchPlugin 1.1.0
([ipunkt/KanboardSearch](https://github.com/ipunkt/KanboardSearch)). SQLite and MySQL were
not tested; the plugin only uses plain `IN` / `NOT IN` subqueries built by Kanboard's query
builder.

## Tests

`tests/` has an end-to-end test that runs Kanboard and PostgreSQL in Docker:

```
tests/env.sh up      # Kanboard + postgres:17, http://127.0.0.1:8093/ (admin/admin)
tests/env.sh check   # fresh test project and the checks
tests/env.sh seed    # only the test project, to try things by hand (dev.dan, pm.pam, tester.tom / password123)
tests/env.sh down
```

`KANBOARD_IMAGE` selects the Kanboard image (default `kanboard/kanboard:v1.2.58`),
`NEGATEDFILTERS_TEST_PORT` the port. The plugin is mounted read-only, changes are visible without
a restart. Other plugins that extend the search can be tried together with it: put them into
`tests/extra-plugins/<PluginName>/` (not in git), then `down` and `up`. With Group_assign there,
the tasks also get groups and other assignees, and `not_allassignees:` is checked as well.

`check` creates a fresh "NegatedFilters test" project: 40 tasks in many combinations of columns,
assignees, categories, tags and swimlanes (some names are non-ASCII on purpose), some of them
closed. Then it checks that

- the positive and the negated filters return what the seeded data says,
- for every value form (name, id, `me`, `nobody`, `anybody`, `none`, part of a name, lower-case
  swimlane name) `not_X:v` and `X:v` together are all the tasks, without overlap,
- repeated negated filters are AND-ed, repeated positive ones OR-ed,
- the filters work together with other filters, free text and an upper-case keyword
  (`NOT_COLUMN:`),
- `me` is the logged-in user (API with the user's password),
- the board and the search page (all pages) show the same tasks as the API.

The test container uses production-like PHP settings (`tests/php-local.ini`): with
`display_errors` on, a PHP notice of another plugin could end up in the response and break the
API's JSON.

## License

MIT, see [LICENSE](LICENSE).
