# Agent Notes for django-prose-editor

This document contains information for AI agents working on this project.

## Project Structure

- **Python/Django Backend**: Django app in `django_prose_editor/`
- **JavaScript/TypeScript Frontend**: Tiptap editor extensions in `src/`
- **Tests**: Python tests in `tests/`, uses Playwright for E2E tests
- **Documentation**: ReStructuredText files in `docs/`

## Running Tests

Use `tox` to run tests:

```bash
# Run tests with Python 3.13 and Django 5.2
tox -e py313-dj52
```

Tests include both unit tests and Playwright E2E tests. The test suite will automatically install Chromium if needed.

## JavaScript Development

The project uses:

- **Tiptap** for the rich text editor
- **rslib** for building JavaScript modules
- **prek** for linting and formatting (Rust-based pre-commit alternative, runs Biome and other tools)

JavaScript source files are in `src/` and get built into `django_prose_editor/static/`.

**IMPORTANT**: After modifying JavaScript files in `src/`, you MUST rebuild with:

```bash
yarn prod
```

You might have to prepend `mise x --` for this to work.

The tests run against the compiled JavaScript in `django_prose_editor/static/`, not the source files.

Dependabot's npm pull requests only change `package.json` and `yarn.lock`. The
`commit-assets` job in `.github/workflows/js-build.yml` commits the rebuilt
assets and a change log entry to them and starts the build check and the tests
again for that commit.
Only those later runs test the updated packages. GitHub also asks for an approval
to run the workflows; this can be ignored, it only runs the same checks twice.

## Documentation

Documentation is written in ReStructuredText (`.rst`) format in the `docs/` directory.

When modifying extensions or features:

1. Update the relevant `.rst` file in `docs/`
2. Include code examples in both Python and JavaScript
3. Document configuration options, usage patterns, and HTML output

## Code Organization

### Tiptap Extensions

- Extensions are in `src/`
- Each extension typically exports a Tiptap extension object
- Extensions can add attributes to nodes/marks using `addGlobalAttributes()`
- Menu items are added via `addMenuItems({ buttons, menu })`

### Key Patterns

**Distinguishing Nodes vs Marks:**

```javascript
const isNodeType = (editor, typeName) => {
  return !!editor.state.schema.nodes[typeName]
}
```

**Getting Applicable Items:**

- For nodes: Walk up the document tree from the selection
- For marks: Check marks at the current selection position

**Menu Items:**

- Use `active()` to determine if option should be highlighted
- Use `hidden()` to determine if option should be shown
- For marks: Hide when selection is empty or mark type not active
- For nodes: Hide when node type is not in ancestor chain

## Commit Style

Commit without the `Co-Authored-By` attribution line (no `--co-author` / no `Co-Authored-By: Claude` trailer).

Committing feature by feature (one focused commit per logical change, rather than one large batched commit) is appreciated.

## Testing Workflow

1. Make code changes
2. **If you modified JavaScript**: Run `yarn prod` to rebuild
3. Run linting/formatting: `prek run --all-files` (or let it run on commit)
4. Run tests: `tox -e py313-dj52`
5. Verify all tests pass (63 passed, 4 skipped expected as of 2026-11-26)
6. Update documentation if needed

## Test Structure

### E2E Test Files

- `tests/testapp/test_prose_editor_e2e.py` — general editor, formatting, tables, configurable, HTML, NodeClass, StyleLoom tests
- `tests/testapp/test_classloom_e2e.py` — ClassLoom extension tests (paragraph colors + table layout)
- `tests/testapp/e2e_utils.py` — shared `login(page, live_server)` helper imported by both e2e files

### Test Models in `tests/testapp/models.py`

- `ProseEditorModel` — bare field
- `TableProseEditorModel` — includes Table, OrderedList etc.
- `ConfigurableProseEditorModel` — BlueBold, HTML, NodeClass, TextClass, etc.
- `StyleLoomProseEditorModel` — StyleLoom with font-size and max-width
- `ClassLoomProseEditorModel` — ClassLoom with two groups:
  - `paragraphColors` (non-combinable, type `paragraph`, classes: `color-red`, `color-blue`, `color-green`)
  - `tableLayout` (combinable, type `table`, classes: `table--auto`, `table--no-borders`)

### E2E Test Stability

- The test DB is a temporary SQLite _file_ (see `tests/testapp/settings.py`), and both `NAME` and `TEST.NAME` point to it. With `:memory:`, pytest-django's live server shares one connection across the test thread and all request threads, which caused random `InterfaceError: bad parameter or other API misuse`, session 500s and even segfaults in CI. `NAME` must not be `:memory:` either: the session-scoped live server checks it _before_ the test DB is set up. Verify with `live_server.thread.connections_override == {}`.
- Use `save(page)` from `e2e_utils` instead of clicking `_save` directly: it waits for the admin success message before the test queries the ORM. `login()` likewise waits for the redirect to `/admin/`.

### Admin Theme and CSS Variables

The editor CSS follows the shared admin theme contract (see the "Admin Theme"
journal note, 2026-11-26): every colour comes from Django's admin variables
(with fallbacks) or a `--prose-editor-*` variable documented in
`docs/forms.rst`. Internal shorthands (`--_b`, `--_mb`, `--_ia`, ...) are
defined in `src/editor.css`. Don't add literal colours.

- Django's admin sets `overflow: hidden` on `.form-row`, which breaks the
  sticky menubar; `src/editor.css` switches rows containing an editor to
  `overflow: clip` plus `display: flow-root`. Tabular inline rows
  (`.tabular .form-row`) are excluded: they must stay table rows to line up
  with the column headings.
- The menubar shadow only shows while stuck, via a `scroll-state(stuck: top)`
  container query on the menubar's `::after` (Chromium only, progressive).
- Before/after screenshots: a throwaway Playwright test in
  `tests/testapp/` using `page.emulate_media(color_scheme="dark")` works;
  don't commit it.

### TableView Node Attribute Fix

Tiptap's `TableView.update()` only re-renders column widths but does not sync node attribute changes (e.g. `class` set via ClassLoom) back to the `<table>` DOM element. Our `Table` extension in `src/table.js` overrides `addNodeView()` to patch `update()` so it also applies `node.attrs.class` to `tableView.table` after every update. This is worth proposing upstream to `@tiptap/extension-table`.

### ClassLoom E2E Pattern

ClassLoom dropdowns expose picker items with `data-name` attributes (e.g. `classLoom:paragraphColors:color-red`). Tests use these to find and click options without depending on visible text:

```python
def _apply_classloom_class(page, group_ident, class_name):
    page.locator(".prose-menubar__dropdown").filter(
        has=page.locator(f"[data-name='{group_ident}:default']")
    ).locator(".prose-menubar__selected").click()
    page.locator(f"[data-name='{group_ident}:{class_name}']").click()
```

## Common Tasks

### Adding Support for Both Nodes and Marks

When an extension needs to support both nodes and marks:

1. Use a single configuration object (e.g., `cssClasses`)
2. Check the schema at runtime to determine if type is node or mark
3. Handle nodes with `setNodeAttribute()` and transactions
4. Handle marks with `setMark()` and `isActive()`
5. Update menu `hidden()` logic appropriately for each type

### Configuration Options

Extensions are configured in two ways:

- **Python**: Via `ProseEditorField(extensions={...})`
- **JavaScript**: Via `Extension.configure({...})`

Keep both configuration methods documented and in sync.

## ProseMirror/Tiptap Patterns

### Modifying Mark Attributes

**Important**: Use Tiptap's `updateAttributes()` command to modify mark attributes. This preserves all other attributes automatically:

```javascript
// ✅ CORRECT - Updates only the specified attribute, preserves others
editor
  .chain()
  .extendMarkRange(typeName)
  .updateAttributes(typeName, { class: "newValue" })
  .run()

// To remove an attribute, set it to null
editor
  .chain()
  .extendMarkRange(typeName)
  .updateAttributes(typeName, { class: null })
  .run()
```

This automatically preserves other attributes like `href` on links, `src` on images, etc. without needing to manually spread existing attributes.

### Extending Mark Range

When working with marks at a collapsed selection (cursor position), use `extendMarkRange()` to select the entire mark:

```javascript
editor
  .chain()
  .extendMarkRange("bold") // Selects entire bold region
  .setMark("bold", { class: "emphasis" })
  .run()
```

### Checking Active Marks

To check if a mark exists at the cursor position, use the resolved position's marks, not just `isActive()`:

```javascript
const { state } = editor
const { $from } = state.selection
const markType = state.schema.marks[typeName]
const marks = $from.marks()
const hasMark = marks.some((mark) => mark.type === markType)
```

The `isActive()` method can be unreliable at mark boundaries or with collapsed selections.
