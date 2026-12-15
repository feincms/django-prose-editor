import base64
import contextlib
import json
import re
import sys

import pytest
from cabinet.models import File as CabinetFile, Folder
from django.core.files.base import ContentFile
from playwright.sync_api import Error as PlaywrightError, expect

from testapp.e2e_utils import login as _login, save as _save
from testapp.models import (
    ConfigurableProseEditorModel,
    FigureProseEditorModel,
    ProseEditorModel,
    StyleLoomProseEditorModel,
    TableProseEditorModel,
    TableWrapperProseEditorModel,
)


# macOS has no End-of-line key binding; Cmd+Right moves to the end of the line.
LINE_END = "Meta+ArrowRight" if sys.platform == "darwin" else "End"


@pytest.mark.django_db
@pytest.mark.e2e
def test_prose_editor_admin_form(page, live_server):
    """Test that the prose editor loads and works in the admin."""
    _login(page, live_server)

    # Wait for the admin index page to load
    page.wait_for_url(f"{live_server.url}/admin/")

    # Go to the add page
    page.goto(f"{live_server.url}/admin/testapp/proseeditormodel/add/")

    # Check that the prose editor is loaded
    editor_container = page.locator(".prose-editor")
    expect(editor_container).to_be_visible()

    # Check that the toolbar is visible
    toolbar = page.locator(".prose-menubar")
    expect(toolbar).to_be_visible()

    # Type some content into the editor
    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()
    editor.type("Hello, Playwright!")

    # Save the form
    _save(page)

    # Check that we've been redirected to the changelist page
    expect(page).to_have_url(f"{live_server.url}/admin/testapp/proseeditormodel/")

    # Check that the model was created
    model = ProseEditorModel.objects.first()
    assert model is not None
    assert "Hello, Playwright!" in model.description


@pytest.mark.django_db
@pytest.mark.e2e
def test_prose_editor_formatting(page, live_server):
    """Test formatting functionality in the prose editor."""
    _login(page, live_server)

    # Go to the add page
    page.goto(f"{live_server.url}/admin/testapp/proseeditormodel/add/")

    # Click in the editor
    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()
    editor.type("Format this text")

    # Select the text
    editor.press("ControlOrMeta+a")

    # Make it bold
    bold_button = page.locator(".prose-menubar__button[title='bold']")
    bold_button.click()

    # Save the form
    _save(page)

    # Check the model content contains bold formatting
    model = ProseEditorModel.objects.first()
    assert model is not None
    assert "<strong>Format this text</strong>" in model.description


@pytest.mark.django_db
@pytest.mark.e2e
def test_prose_editor_menubar_sticks(page, live_server):
    """The menubar sticks to the top of the viewport, also inside .form-row."""
    paragraphs = "".join(f"<p>Paragraph {i}</p>" for i in range(80))
    obj = ProseEditorModel.objects.create(description=paragraphs)
    _login(page, live_server)
    page.set_viewport_size({"width": 1100, "height": 600})
    page.goto(f"{live_server.url}/admin/testapp/proseeditormodel/{obj.pk}/change/")

    menubar = page.locator(".prose-editor > .prose-menubar")
    expect(menubar).to_be_visible()
    assert menubar.evaluate("el => el.getBoundingClientRect().top") > 50
    # No shadow at rest
    assert menubar.evaluate("el => getComputedStyle(el, '::after').boxShadow") == "none"

    page.locator(".prose-editor > .ProseMirror p").nth(40).scroll_into_view_if_needed()
    page.wait_for_function(
        "() => document.querySelector('.prose-menubar').getBoundingClientRect().top === 0"
    )
    # Shadow while stuck
    page.wait_for_function(
        """() => getComputedStyle(
            document.querySelector('.prose-menubar'), '::after'
        ).boxShadow !== 'none'"""
    )


@pytest.mark.django_db
@pytest.mark.e2e
def test_tabular_inline_columns_stay_aligned(page, live_server):
    """Rows with an editor must stay table rows; otherwise each row becomes its
    own table and the column headings no longer line up with the fields."""
    _login(page, live_server)
    page.goto(f"{live_server.url}/admin/testapp/inlineparentmodel/add/")

    expect(page.locator("tr.form-row .prose-editor")).to_be_visible()

    heading = page.locator(".tabular th.column-description").bounding_box()
    cell = page.locator(".tabular tr.form-row td.field-description").first
    assert heading["x"] == cell.bounding_box()["x"]


@pytest.mark.django_db
@pytest.mark.e2e
def test_prose_editor_menubar_idle_opacity(page, live_server):
    """--prose-editor-menubar-idle-opacity hides the menubar without focus."""
    _login(page, live_server)
    page.goto(f"{live_server.url}/admin/testapp/proseeditormodel/add/")

    menubar = page.locator(".prose-editor > .prose-menubar")
    expect(menubar).to_have_css("opacity", "1")

    page.add_style_tag(content=":root { --prose-editor-menubar-idle-opacity: 0 }")
    page.get_by_role("heading", name="Add prose editor model").click()
    expect(menubar).to_have_css("opacity", "0")
    height = menubar.evaluate("el => el.offsetHeight")
    assert height > 0

    page.locator(".prose-editor > .ProseMirror").click()
    expect(menubar).to_have_css("opacity", "1")
    assert menubar.evaluate("el => el.offsetHeight") == height

    # Keyboard users can still reach the buttons
    page.get_by_role("heading", name="Add prose editor model").click()
    expect(menubar).to_have_css("opacity", "0")
    menubar.locator("button").first.focus()
    expect(menubar).to_have_css("opacity", "1")


@pytest.mark.django_db
@pytest.mark.e2e
def test_prose_editor_table_creation(page, live_server):
    """Test table insertion in a TableProseEditorModel."""
    _login(page, live_server)

    # Go to the add page for the TableProseEditorModel
    page.goto(f"{live_server.url}/admin/testapp/tableproseeditormodel/add/")

    # Click in the editor to focus it
    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()
    editor.type("Test content before table")
    editor.press("Enter")
    editor.press("Enter")

    # Verify that the table button is present (this verifies the Table extension is loaded)
    table_button = page.locator(".prose-menubar__button[title='Insert table']")
    expect(table_button).to_be_visible()

    # Click the table button to open the dialog
    table_button.click()

    # Check that the dialog appears
    dialog = page.locator(".prose-editor-dialog")
    expect(dialog).to_be_visible()

    # Fill in the dialog form with specific values
    page.fill("input[name='rows']", "4")
    page.fill("input[name='cols']", "5")
    page.locator("select[name='withHeaderRow']").select_option("Yes")

    # Submit the dialog
    dialog.locator("button[type='submit']").click()

    # Wait for the table to be visible
    table = editor.locator("table")
    table.wait_for(state="visible", timeout=5000)

    # Verify table structure
    expect(editor.locator("tr")).to_have_count(4)  # 1 header + 3 data rows
    expect(editor.locator("th")).to_have_count(5)  # 5 header cells

    # Verify that table manipulation buttons exist (they may be hidden until table is activated)
    # This confirms that table extensions are properly loaded
    add_column_button = page.locator(".prose-menubar__button[title='Add column']")
    expect(add_column_button).to_have_count(1)

    delete_column_button = page.locator(".prose-menubar__button[title='Delete column']")
    expect(delete_column_button).to_have_count(1)

    # Save the form
    _save(page)

    # Check the model content contains a table structure
    model = TableProseEditorModel.objects.first()
    assert model is not None
    html_content = model.description.lower()

    # Verify saved content has table components with the structure we defined
    assert "table" in html_content
    assert "tbody" in html_content  # Table uses tbody
    assert "tr" in html_content  # Has rows
    assert "th" in html_content  # Has header cells (th) in the first row
    assert "td" in html_content  # Has data cells (td) in subsequent rows

    # Also verify the correct number of rows and header cells
    assert html_content.count("<tr>") == 4  # 4 rows total
    assert html_content.count("<th") == 5  # 5 header cells


@pytest.mark.django_db
@pytest.mark.e2e
def test_prose_editor_table_html_output(page, live_server):
    """Table renderHTML emits clean HTML: no colgroup, no width/min-width styles."""
    _login(page, live_server)

    page.goto(f"{live_server.url}/admin/testapp/tableproseeditormodel/add/")

    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()

    table_button = page.locator(".prose-menubar__button[title='Insert table']")
    table_button.click()

    dialog = page.locator(".prose-editor-dialog")
    dialog.locator("button[type='submit']").click()

    editor.locator("table").wait_for(state="visible", timeout=5000)
    expect(editor.locator("div.tableWrapper > table")).to_have_count(1)

    _save(page)

    model = TableProseEditorModel.objects.first()
    assert model is not None
    html = model.description

    assert "colgroup" not in html
    assert "min-width" not in html
    # Only the editor DOM (TableView) has a wrapper without renderWrapper.
    assert "tableWrapper" not in html
    # width as an attribute or inline style value should not appear on table cells
    assert re.search(r"<t[hd][^>]*\bwidth\b", html) is None


@pytest.mark.django_db
@pytest.mark.e2e
def test_prose_editor_table_render_wrapper(page, live_server):
    """renderWrapper saves exactly one tableWrapper, also when saving again."""
    _login(page, live_server)

    page.goto(f"{live_server.url}/admin/testapp/tablewrapperproseeditormodel/add/")

    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()
    page.locator(".prose-menubar__button[title='Insert table']").click()
    page.locator(".prose-editor-dialog button[type='submit']").click()
    editor.locator("table").wait_for(state="visible", timeout=5000)

    _save(page)

    model = TableWrapperProseEditorModel.objects.get()
    assert model.description.count('<div class="tableWrapper"><table') == 1
    assert model.description.count("tableWrapper") == 1

    page.goto(
        f"{live_server.url}/admin/testapp/tablewrapperproseeditormodel/{model.pk}/change/"
    )
    editor.locator("table").wait_for(state="visible", timeout=5000)
    editor.locator("td").first.click()
    page.keyboard.press(LINE_END)
    page.keyboard.type("Cell")
    _save(page)

    model.refresh_from_db()
    assert "Cell" in model.description
    assert model.description.count('<div class="tableWrapper"><table') == 1
    assert model.description.count("tableWrapper") == 1


@pytest.mark.django_db
@pytest.mark.e2e
def test_prose_editor_table_render_wrapper_legacy_content(page, live_server):
    """Tables saved without a wrapper get one when they are saved again."""
    model = TableWrapperProseEditorModel.objects.create(
        description="<table><tbody><tr><td><p>Old</p></td></tr></tbody></table>"
    )
    _login(page, live_server)

    page.goto(
        f"{live_server.url}/admin/testapp/tablewrapperproseeditormodel/{model.pk}/change/"
    )
    editor = page.locator(".prose-editor > .ProseMirror")
    editor.locator("td").first.click()
    page.keyboard.press(LINE_END)
    page.keyboard.type(" and new")
    _save(page)

    model.refresh_from_db()
    assert "Old and new" in model.description
    assert model.description.count('<div class="tableWrapper"><table') == 1
    assert model.description.count("tableWrapper") == 1


@pytest.mark.django_db
@pytest.mark.e2e
def test_prose_editor_ordered_list_attributes(page, live_server):
    """Test ordered list creation and attribute modification."""
    _login(page, live_server)

    # Go to the add page for the TableProseEditorModel (which has OrderedList extension)
    page.goto(f"{live_server.url}/admin/testapp/tableproseeditormodel/add/")

    # Click in the editor to focus it
    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()
    editor.type("Test content before list")
    editor.press("Enter")
    editor.press("Enter")

    # Verify that the ordered list button is present
    ordered_list_button = page.locator(".prose-menubar__button[title='ordered list']")
    expect(ordered_list_button).to_be_visible()

    # Click the ordered list button to create a list
    ordered_list_button.click()

    # Type list items
    editor.type("First item")
    editor.press("Enter")
    editor.type("Second item")
    editor.press("Enter")
    editor.type("Third item")

    # Verify the list was created
    ol_element = editor.locator("ol")
    expect(ol_element).to_be_visible()

    # Look for the List properties button in the toolbar
    list_properties_button = page.locator(
        ".prose-menubar__button[title='List properties']"
    )

    # It should be visible now that we have an active ordered list
    expect(list_properties_button).to_be_visible()

    # Click the list properties button
    list_properties_button.click()

    # Check that the list properties dialog appears
    dialog = page.locator(".prose-editor-dialog")
    expect(dialog).to_be_visible()

    # Change list type to uppercase letters
    page.locator("select[name='listType']").select_option("A, B, C, ...")

    # Change start value to 5
    page.fill("input[name='start']", "5")

    # Submit the dialog
    dialog.locator("button[type='submit']").click()

    # Verify the list has been updated with the new attributes
    updated_ol = editor.locator("ol")
    expect(updated_ol).to_have_attribute("type", "A")
    expect(updated_ol).to_have_attribute("data-type", "upper-alpha")
    expect(updated_ol).to_have_attribute("start", "5")

    # Save the form
    _save(page)

    # Check the model content contains the ordered list with correct attributes
    model = TableProseEditorModel.objects.first()
    assert model is not None
    html_content = model.description

    # Verify the saved content has the ordered list with the attributes we set
    assert "<ol" in html_content
    assert 'type="A"' in html_content
    assert 'data-type="upper-alpha"' in html_content
    assert 'start="5"' in html_content
    assert "<li>" in html_content
    assert "First item" in html_content
    assert "Second item" in html_content
    assert "Third item" in html_content


@pytest.mark.django_db
@pytest.mark.e2e
def test_prose_editor_ordered_list_without_type_attribute(page, live_server):
    """Loading a legacy <ol> without type/data-type attributes must not crash the editor."""
    _login(page, live_server)

    model = TableProseEditorModel.objects.create(
        description="<ol><li>First item</li><li>Second item</li></ol>"
    )

    console_errors = []

    def on_console(msg):
        # Django < 6.1's RelatedObjectLookups.js registers an ``unload``
        # listener, which recent Chromium versions block by default.
        if msg.type == "error" and "unload is not allowed" not in msg.text:
            console_errors.append(msg.text)

    page.on("console", on_console)
    page.on("pageerror", lambda exc: console_errors.append(str(exc)))

    page.goto(
        f"{live_server.url}/admin/testapp/tableproseeditormodel/{model.id}/change/"
    )

    editor = page.locator(".prose-editor > .ProseMirror")
    expect(editor).to_be_visible()

    ol_element = editor.locator("ol")
    expect(ol_element).to_be_visible()
    expect(ol_element).to_have_attribute("data-type", "decimal")

    assert not console_errors, f"Unexpected console errors: {console_errors}"


@pytest.mark.django_db
@pytest.mark.e2e
def test_prose_editor_ordered_list_html_type_attribute_only(page, live_server):
    """An <ol type="..."> without data-type (e.g. hand-written HTML) is normalized."""
    _login(page, live_server)

    model = TableProseEditorModel.objects.create(
        description='<ol type="A"><li>First item</li></ol>'
    )

    page.goto(
        f"{live_server.url}/admin/testapp/tableproseeditormodel/{model.id}/change/"
    )

    editor = page.locator(".prose-editor > .ProseMirror")
    ol_element = editor.locator("ol")
    expect(ol_element).to_have_attribute("data-type", "upper-alpha")
    expect(ol_element).to_have_attribute("type", "A")


@pytest.mark.django_db
@pytest.mark.e2e
def test_prose_editor_ordered_list_css_list_style_type_paste(page, live_server):
    """An <ol> with only CSS list-style-type (typical of Word/Google Docs pastes)
    is normalized using Tiptap's own upstream parsing, without a data-type attribute."""
    _login(page, live_server)

    model = TableProseEditorModel.objects.create(
        description=(
            '<ol style="list-style-type: upper-roman"><li>First item</li></ol>'
        )
    )

    page.goto(
        f"{live_server.url}/admin/testapp/tableproseeditormodel/{model.id}/change/"
    )

    editor = page.locator(".prose-editor > .ProseMirror")
    ol_element = editor.locator("ol")
    expect(ol_element).to_have_attribute("data-type", "upper-roman")


@pytest.mark.django_db
@pytest.mark.e2e
def test_configurable_prose_editor_admin(page, live_server):
    """Test that the configurable prose editor loads in the admin with the BlueBold extension."""
    _login(page, live_server)

    # Go to the add page for ConfigurableProseEditorModel
    page.goto(f"{live_server.url}/admin/testapp/configurableproseeditormodel/add/")

    # Check that the prose editor is loaded
    editor_container = page.locator(".prose-editor")
    expect(editor_container).to_be_visible()

    # The data attribute is on the textarea element inside the prose editor, not on the div
    # The textarea is hidden by the editor UI, so we don't check if it's visible
    textarea = page.locator(".prose-editor textarea")

    # Get the configurable data attribute from the textarea
    configurable_attr = textarea.get_attribute("data-django-prose-editor-configurable")
    assert configurable_attr is not None

    # Parse the configuration JSON
    config = json.loads(configurable_attr)

    # Verify BlueBold extension is present in the configuration
    assert "BlueBold" in config["extensions"]

    # Check the <head> for the blue-bold.js script in the import map or as a script tag
    page_content = page.content()
    assert "blue-bold.js" in page_content, (
        "BlueBold JS file reference not found in page content"
    )

    # Verify other expected extensions are present
    assert "Bold" in config["extensions"]
    assert "Italic" in config["extensions"]
    assert "Table" in config["extensions"]
    assert "Heading" in config["extensions"]

    # Verify Heading is configured with correct levels
    assert "levels" in config["extensions"]["Heading"]
    assert config["extensions"]["Heading"]["levels"] == [1, 2, 3]

    # Verify the BlueBold JS module is included in the configuration
    assert "js_modules" in config
    assert any("blue-bold.js" in js_path for js_path in config["js_modules"])

    # Add content using the editor to test BlueBold extension
    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()

    # Wait for editor to be focused and ready
    editor.wait_for(state="visible", timeout=5000)
    page.wait_for_timeout(500)  # Brief wait for editor initialization

    # Test keyboard shortcut for BlueBold
    editor.type("Keyboard shortcut test")
    page.wait_for_timeout(100)  # Wait for typing to complete
    editor.press("ControlOrMeta+a")  # Select all text
    page.wait_for_timeout(100)  # Wait for selection
    editor.press("ControlOrMeta+Shift+b")  # Apply BlueBold with shortcut

    # Move cursor to end and add new paragraph
    editor.press(LINE_END)
    editor.press("Enter")
    editor.press("Enter")
    page.wait_for_timeout(100)  # Wait for cursor positioning

    # Test input rule for BlueBold with the more specific pattern
    editor.type("**blue:Input rule test**")
    page.wait_for_timeout(200)  # Wait for input rule processing

    # Add another paragraph to check generated HTML
    editor.press("Enter")
    editor.press("Enter")
    editor.type("Regular text after BlueBold tests")
    page.wait_for_timeout(200)  # Wait for final typing to complete

    # Save the form
    _save(page)

    # Verify the model was created with the content
    model = ConfigurableProseEditorModel.objects.first()
    assert model is not None

    # Verify BlueBold formatting is in the saved HTML
    html_content = model.description

    # Print debug output with clear markers
    print("\n==== SAVED HTML CONTENT ====")
    print(html_content)
    print("==== END SAVED HTML CONTENT ====\n")

    # The HTML will contain a strong tag with appropriate attributes
    assert "<strong" in html_content.lower(), "Missing <strong> tag in saved HTML"
    assert 'style="color: blue;"' in html_content, (
        "Missing blue color style in saved HTML"
    )
    assert 'class="blue-bold-text"' in html_content, (
        "Missing blue-bold-text class in saved HTML"
    )
    assert "Keyboard shortcut test" in html_content, (
        "Missing keyboard shortcut test text"
    )
    assert "Input rule test" in html_content, "Missing input rule test text"

    # Go to the change page to see if formatting is preserved
    page.goto(
        f"{live_server.url}/admin/testapp/configurableproseeditormodel/{model.id}/change/"
    )

    # Verify the editor loads with content
    editor_with_content = page.locator(".prose-editor > .ProseMirror")
    expect(editor_with_content).to_be_visible()

    # Print the editor content for debugging
    editor_html = editor_with_content.evaluate("el => el.innerHTML")

    print("\n==== EDITOR HTML AFTER RELOAD ====")
    print(editor_html)
    print("==== END EDITOR HTML AFTER RELOAD ====\n")

    # Verify that we see the blue-bold formatted content in some form
    # Checking strong elements exist rather than specific class
    assert "Keyboard shortcut test" in editor_html
    assert "Input rule test" in editor_html


@pytest.mark.django_db
@pytest.mark.e2e
def test_html_extension_edit_and_prettify_button(page, live_server):
    """Test the HTML extension with edit functionality and on-demand prettification button."""
    _login(page, live_server)

    # Go to the add page for ConfigurableProseEditorModel (which has HTML and CodeBlock extensions enabled)
    page.goto(f"{live_server.url}/admin/testapp/configurableproseeditormodel/add/")

    # Check that the prose editor is loaded
    editor_container = page.locator(".prose-editor")
    expect(editor_container).to_be_visible()

    # Add some initial content to the editor
    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()
    editor.type("Initial content for HTML test")

    # Look for the HTML edit button in the toolbar (material icon "code" with title "edit HTML")
    html_button = page.locator(".prose-menubar__button[title='edit HTML']")
    expect(html_button).to_be_visible()

    # Click the HTML edit button to open the dialog
    html_button.click()

    # Check that the HTML dialog appears
    dialog = page.locator(".prose-editor-dialog")
    expect(dialog).to_be_visible()

    # Check that the textarea contains the current content
    html_textarea = dialog.locator("textarea[name='html']")
    expect(html_textarea).to_be_visible()

    # Get the initial HTML content
    initial_html = html_textarea.input_value()
    assert "Initial content for HTML test" in initial_html

    # Clear and enter new HTML with nested structure (not prettified yet)
    html_content = "<div><h1>Test Header</h1><p>Paragraph content</p><pre>    Preformatted text\n    with    whitespace\n        and indentation\n        that should be preserved</pre><div><ul><li>List item 1</li><li>List item 2</li></ul></div></div>"
    html_textarea.fill(html_content)

    # Test the Prettify button - it should be visible in the dialog
    prettify_button = dialog.locator("button:has-text('Prettify')")
    expect(prettify_button).to_be_visible()

    # Click the Prettify button to format the HTML
    prettify_button.click()

    # Verify that the HTML is now prettified in the textarea
    prettified_content = html_textarea.input_value()
    print("\n==== PRETTIFIED CONTENT AFTER BUTTON CLICK ====")
    print(prettified_content)
    print("==== END PRETTIFIED CONTENT ====\n")

    # Verify prettification worked: should have proper formatting
    assert "<h1>Test Header</h1>" in prettified_content
    assert "  <li>" in prettified_content  # List items should be indented

    # Most importantly: verify <pre> content whitespace is preserved
    assert (
        "    Preformatted text\n    with    whitespace\n        and indentation\n        that should be preserved"
        in prettified_content
    )

    # Submit the dialog
    dialog.locator("button[type='submit']").click()

    # Wait for dialog to close
    expect(dialog).not_to_be_visible()

    # Save the form
    _save(page)

    # Check that the model was created
    model = ConfigurableProseEditorModel.objects.first()
    assert model is not None

    saved_html = model.description
    print("\n==== SAVED HTML FROM HTML EXTENSION ====")
    print(saved_html)
    print("==== END SAVED HTML ====\n")

    # Verify that the HTML contains all the expected elements
    assert "<h1>Test Header</h1>" in saved_html
    assert "<p>Paragraph content</p>" in saved_html
    assert "<pre>" in saved_html
    assert "Preformatted text" in saved_html
    assert "<ul>" in saved_html
    assert "<li><p>List item 1</p></li>" in saved_html
    assert "<li><p>List item 2</p></li>" in saved_html

    # Verify that the <pre><code> content preserves whitespace (CodeBlock extension uses <pre><code>)
    # The whitespace and indentation inside should be preserved exactly
    assert (
        "    Preformatted text\n    with    whitespace\n        and indentation\n        that should be preserved"
        in saved_html
    )

    # Verify that other elements are prettified (have proper formatting)
    # The HTML should be nicely formatted for other elements but not inside <pre>
    lines = saved_html.split("\n")
    # Should have multiple lines due to prettification
    assert len(lines) > 1

    # Go to the edit page to test that HTML can be edited again
    page.goto(
        f"{live_server.url}/admin/testapp/configurableproseeditormodel/{model.id}/change/"
    )

    # Verify the editor loads with the saved content
    editor_loaded = page.locator(".prose-editor > .ProseMirror")
    expect(editor_loaded).to_be_visible()

    # Click the HTML edit button again to test that HTML is not automatically prettified
    html_button_edit = page.locator(".prose-menubar__button[title='edit HTML']")
    html_button_edit.click()

    # Check that the dialog shows the current HTML (not automatically prettified)
    dialog_edit = page.locator(".prose-editor-dialog")
    expect(dialog_edit).to_be_visible()

    html_textarea_edit = dialog_edit.locator("textarea[name='html']")
    current_html = html_textarea_edit.input_value()

    print("\n==== CURRENT HTML IN DIALOG (SHOULD NOT BE AUTO-PRETTIFIED) ====")
    print(current_html)
    print("==== END CURRENT HTML ====\n")

    # Verify the HTML is NOT automatically prettified when dialog opens
    # The saved HTML should be compact/unprettified initially
    assert "<h1>Test Header</h1>" in current_html
    assert "<pre>" in current_html

    # Check that Prettify button is available
    prettify_button_edit = dialog_edit.locator("button:has-text('Prettify')")
    expect(prettify_button_edit).to_be_visible()

    # Click Prettify button to format the HTML on demand
    prettify_button_edit.click()

    # Now verify the HTML becomes prettified
    prettified_html_edit = html_textarea_edit.input_value()

    print("\n==== HTML AFTER CLICKING PRETTIFY BUTTON ====")
    print(prettified_html_edit)
    print("==== END PRETTIFIED HTML ====\n")

    # Verify the HTML is now prettified (properly indented and formatted)
    assert "<h1>Test Header</h1>" in prettified_html_edit  # Top level elements
    assert "<pre>" in prettified_html_edit
    assert "  <li>" in prettified_html_edit  # List items should be indented

    # Most importantly: verify that <pre><code> content is NOT modified by prettification
    # The key test: the original complex whitespace should be preserved
    assert "    Preformatted text" in prettified_html_edit
    assert "with    whitespace" in prettified_html_edit
    assert "and indentation" in prettified_html_edit
    assert "that should be preserved" in prettified_html_edit

    # Close dialog without changes - click Cancel button specifically
    cancel_button = dialog_edit.locator("button:has-text('Cancel')")
    cancel_button.click()
    expect(dialog_edit).not_to_be_visible()


@pytest.mark.django_db
@pytest.mark.e2e
def test_nodeclass_textclass(live_server, page):
    _login(page, live_server)

    page.goto(f"{live_server.url}/admin/testapp/configurableproseeditormodel/add/")

    # Check that the prose editor is loaded
    editor_container = page.locator(".prose-editor")
    expect(editor_container).to_be_visible()

    page.get_by_role("textbox").fill("Blubbering Hello World")
    page.locator("div").filter(has_text=re.compile(r"^default$")).click()
    page.locator("div").filter(has_text=re.compile(r"^Block style$")).click()
    page.get_by_text("paragraph: highlight").click()

    word_select_left = (
        "Alt+Shift+ArrowLeft" if sys.platform == "darwin" else "Control+Shift+ArrowLeft"
    )
    # Refocusing the editor restores its selection asynchronously; move the
    # caret explicitly and wait for the selection before applying the mark.
    page.get_by_role("textbox").press(LINE_END)
    page.get_by_role("textbox").press(word_select_left)
    page.wait_for_function("() => window.getSelection().toString() === 'World'")
    page.locator("div").filter(has_text=re.compile(r"^default$")).click()
    page.get_by_text("highlight", exact=True).click()

    _save(page)

    # Check that we've been redirected to the changelist page
    expect(page).to_have_url(
        f"{live_server.url}/admin/testapp/configurableproseeditormodel/"
    )

    # Check that the model was created
    model = ConfigurableProseEditorModel.objects.first()
    assert model is not None
    assert (
        model.description
        == '<p class="highlight">Blubbering Hello <span class="highlight">World</span></p>'
    )


@pytest.mark.django_db
@pytest.mark.e2e
def test_nodeclass_mark_css_class(live_server, page):
    """Test NodeClass extension with mark CSS classes (e.g., bold with emphasis class)."""
    _login(page, live_server)

    page.goto(f"{live_server.url}/admin/testapp/configurableproseeditormodel/add/")

    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()
    editor.type("Important text")

    # Select all and make bold
    editor.press("ControlOrMeta+a")
    page.locator(".prose-menubar__button[title='bold']").click()

    # Click on the bold text in the editor to place cursor inside
    page.locator(".prose-editor strong").click()

    # Apply emphasis class to the bold mark at cursor position
    page.locator("div").filter(has_text=re.compile(r"^Block style$")).click()
    page.get_by_text("bold: emphasis").click()

    _save(page)

    # Verify saved content
    model = ConfigurableProseEditorModel.objects.first()
    assert model is not None
    assert '<strong class="emphasis">Important text</strong>' in model.description


@pytest.mark.django_db
@pytest.mark.e2e
def test_nodeclass_mark_switch_class(live_server, page):
    """Test switching between different CSS classes on the same mark."""
    _login(page, live_server)

    page.goto(f"{live_server.url}/admin/testapp/configurableproseeditormodel/add/")

    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()
    editor.type("Important text")

    # Select all and make bold
    editor.press("ControlOrMeta+a")
    page.locator(".prose-menubar__button[title='bold']").click()

    # Click on the bold text and apply emphasis class
    page.locator(".prose-editor strong").click()
    page.locator("div").filter(has_text=re.compile(r"^Block style$")).click()
    page.get_by_text("bold: emphasis").click()

    # Now switch to important class
    page.locator(".prose-editor strong").click()
    page.locator("div").filter(has_text=re.compile(r"^Block style$")).click()
    page.get_by_text("bold: important").click()

    _save(page)

    # Verify the class was switched to important
    model = ConfigurableProseEditorModel.objects.first()
    assert model is not None
    assert '<strong class="important">Important text</strong>' in model.description


@pytest.mark.django_db
@pytest.mark.e2e
def test_nodeclass_reset_classes(live_server, page):
    """Test the reset classes functionality for both nodes and marks."""
    _login(page, live_server)

    page.goto(f"{live_server.url}/admin/testapp/configurableproseeditormodel/add/")

    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()
    editor.type("Important text")

    # Apply paragraph highlight class (without selection, just click in paragraph)
    editor.click()
    page.locator("div").filter(has_text=re.compile(r"^Block style$")).click()
    page.get_by_text("paragraph: highlight").click()

    # Make text bold and apply emphasis class
    editor.press("ControlOrMeta+a")
    page.locator(".prose-menubar__button[title='bold']").click()
    page.locator(".prose-editor strong").click()
    page.locator("div").filter(has_text=re.compile(r"^Block style$")).click()
    page.get_by_text("bold: emphasis").click()

    # Now clear paragraph class
    page.locator(".prose-editor strong").click()
    page.locator("div").filter(has_text=re.compile(r"^Block style$")).click()
    page.get_by_text("paragraph: default").click()

    # Clear bold class
    page.locator("div").filter(has_text=re.compile(r"^Block style$")).click()
    page.get_by_text("bold: default").click()

    _save(page)

    # Verify both classes were removed
    model = ConfigurableProseEditorModel.objects.first()
    assert model is not None
    # Should have bold but no classes
    assert "<strong>Important text</strong>" in model.description
    # Should not have emphasis class
    assert 'class="emphasis"' not in model.description
    # Should not have highlight class
    assert 'class="highlight"' not in model.description


@pytest.mark.django_db
@pytest.mark.e2e
def test_actually_empty(live_server, page):
    _login(page, live_server)

    page.goto(f"{live_server.url}/admin/testapp/configurableproseeditormodel/add/")

    editor = page.locator(".prose-editor > .ProseMirror")
    element = page.locator("#id_description")

    editor.click()
    editor.type("Hello, Playwright!")
    expect(element).to_have_value("<p>Hello, Playwright!</p>")
    editor.press("ControlOrMeta+a")
    editor.press("Delete")
    expect(element).to_have_value("")


@pytest.mark.django_db
@pytest.mark.e2e
def test_special_characters(live_server, page):
    """Non-breaking spaces and soft hyphens are decorated, not changed."""
    _login(page, live_server)

    page.goto(f"{live_server.url}/admin/testapp/configurableproseeditormodel/add/")

    editor = page.locator(".prose-editor > .ProseMirror")
    element = page.locator("#id_description")

    editor.click()
    editor.type("a\u00a0b\u00adc")

    expect(editor.locator(".prose-editor-nbsp")).to_have_count(1)
    expect(editor.locator(".prose-editor-shy")).to_have_count(1)
    expect(element).to_have_value("<p>a&nbsp;b\u00adc</p>")


@pytest.mark.django_db
@pytest.mark.e2e
def test_styleloom_block_style(live_server, page):
    """Test StyleLoom applies an inline style to a block node (paragraph)."""
    _login(page, live_server)
    page.goto(f"{live_server.url}/admin/testapp/styleloomproseeditormodel/add/")

    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()
    editor.type("Styled paragraph")

    # Block styles button is visible when cursor is inside a paragraph
    block_button = page.locator(".prose-menubar__button:has-text('Block styles')")
    expect(block_button).to_be_visible()

    block_button.click()

    dialog = page.locator(".prose-editor-dialog")
    expect(dialog).to_be_visible()
    expect(dialog.locator(".prose-editor-dialog-title")).to_have_text("Block styles")

    page.fill("input[name='max-width']", "400px")
    dialog.locator("button[type='submit']").click()
    expect(dialog).not_to_be_visible()

    _save(page)

    model = StyleLoomProseEditorModel.objects.first()
    assert model is not None
    assert "max-width: 400px" in model.description
    assert "Styled paragraph" in model.description


@pytest.mark.django_db
@pytest.mark.e2e
def test_styleloom_text_style(live_server, page):
    """Test StyleLoom applies an inline style to a text selection via textStyle mark."""
    _login(page, live_server)
    page.goto(f"{live_server.url}/admin/testapp/styleloomproseeditormodel/add/")

    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()
    editor.type("Styled text")

    # Text styles button is hidden until text is selected
    text_button = page.locator(".prose-menubar__button:has-text('Text styles')")
    expect(text_button).to_be_hidden()

    editor.press("ControlOrMeta+a")
    expect(text_button).to_be_visible()

    text_button.click()

    dialog = page.locator(".prose-editor-dialog")
    expect(dialog).to_be_visible()
    expect(dialog.locator(".prose-editor-dialog-title")).to_have_text("Text styles")

    page.fill("input[name='font-size']", "18px")
    dialog.locator("button[type='submit']").click()
    expect(dialog).not_to_be_visible()

    _save(page)

    model = StyleLoomProseEditorModel.objects.first()
    assert model is not None
    assert "font-size: 18px" in model.description
    assert "Styled text" in model.description


@pytest.mark.django_db
@pytest.mark.e2e
def test_styleloom_dialog_shows_current_value(live_server, page):
    """Test that reopening the StyleLoom dialog shows the previously set value."""
    _login(page, live_server)
    page.goto(f"{live_server.url}/admin/testapp/styleloomproseeditormodel/add/")

    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()
    editor.type("Some text")

    # Apply max-width
    block_button = page.locator(".prose-menubar__button:has-text('Block styles')")
    block_button.click()
    dialog = page.locator(".prose-editor-dialog")
    page.fill("input[name='max-width']", "300px")
    dialog.locator("button[type='submit']").click()
    expect(dialog).not_to_be_visible()

    # Button should now be active (style is set)
    expect(block_button).to_have_class(re.compile(r"\bactive\b"))

    # Reopen and verify the value is pre-filled
    block_button.click()
    expect(dialog).to_be_visible()
    expect(page.locator("input[name='max-width']")).to_have_value("300px")

    # Change it
    page.fill("input[name='max-width']", "600px")
    dialog.locator("button[type='submit']").click()

    _save(page)

    model = StyleLoomProseEditorModel.objects.first()
    assert model is not None
    assert "max-width: 600px" in model.description


@pytest.mark.django_db
@pytest.mark.e2e
def test_styleloom_clear_style(live_server, page):
    """Test that clearing a StyleLoom property removes the style attribute."""
    _login(page, live_server)
    page.goto(f"{live_server.url}/admin/testapp/styleloomproseeditormodel/add/")

    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()
    editor.type("Some text")

    # Apply max-width
    block_button = page.locator(".prose-menubar__button:has-text('Block styles')")
    block_button.click()
    dialog = page.locator(".prose-editor-dialog")
    page.fill("input[name='max-width']", "200px")
    dialog.locator("button[type='submit']").click()
    expect(dialog).not_to_be_visible()

    # Reopen and clear the value
    block_button.click()
    expect(dialog).to_be_visible()
    page.fill("input[name='max-width']", "")
    dialog.locator("button[type='submit']").click()
    expect(dialog).not_to_be_visible()

    _save(page)

    model = StyleLoomProseEditorModel.objects.first()
    assert model is not None
    assert "style=" not in model.description
    assert "Some text" in model.description


@pytest.mark.django_db
@pytest.mark.e2e
def test_figure_picker_url(page, live_server):
    """pickerUrl shows a Browse button; selecting a file in the cabinet popup populates the URL."""
    folder = Folder.objects.create(name="Test")
    cabinet_file = CabinetFile(folder=folder)
    cabinet_file.download_file.save(
        "test-image.png",
        # 1x1 PNG, so that the image is visible and clickable in the editor
        ContentFile(
            base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8"
                "z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg=="
            )
        ),
        save=True,
    )

    _login(page, live_server)
    page.goto(f"{live_server.url}/admin/testapp/figureproseeditormodel/add/")

    editor = page.locator(".prose-editor > .ProseMirror")
    editor.click()

    figure_button = page.locator(".prose-menubar__button[title='figure']")
    expect(figure_button).to_be_visible()
    figure_button.click()

    dialog = page.locator(".prose-editor-dialog")
    expect(dialog).to_be_visible()

    browse_button = dialog.locator("button:has-text('Browse...')")
    expect(browse_button).to_be_visible()

    with page.expect_popup() as popup_info:
        browse_button.click()
    popup = popup_info.value
    popup.wait_for_load_state()

    assert "/admin/cabinet/file/" in popup.url
    assert "CKEditorFuncNum=" in popup.url

    popup.get_by_role("navigation", name="Folders").get_by_role(
        "link", name="Test"
    ).click()
    # Selecting a file closes the popup, possibly before click() returns. A
    # click which really fails still fails the test since the popup won't close.
    with popup.expect_event("close"), contextlib.suppress(PlaywrightError):
        popup.locator("[data-ckeditor-function]").first.click()

    image_url_input = dialog.locator("input[name='imageUrl']")
    expect(image_url_input).not_to_have_value("")

    dialog.locator("button[type='submit']").click()
    expect(dialog).not_to_be_visible()

    _save(page)

    model = FigureProseEditorModel.objects.first()
    assert model is not None
    assert "<img" in model.description
    assert "test-image" in model.description
    assert f'data-file="{cabinet_file.pk}"' in model.description

    # Changing the URL by hand drops the file reference
    page.goto(
        f"{live_server.url}/admin/testapp/figureproseeditormodel/{model.pk}/change/"
    )
    editor.locator("img").click()
    page.locator(".prose-menubar__button[title='figure']").click()
    expect(dialog).to_be_visible()
    image_url_input.fill("/media/elsewhere.png")
    dialog.locator("button[type='submit']").click()
    expect(dialog).not_to_be_visible()

    _save(page)

    model.refresh_from_db()
    assert "/media/elsewhere.png" in model.description
    assert "data-file" not in model.description


"""
def test_codegen_helper(live_server):
    print(f"Live server URL: {live_server.url}")

    User.objects.create_superuser("admin", "admin@example.com", "password")

    import subprocess
    subprocess.Popen(["playwright", "codegen", f"{live_server.url}/admin/"])

    input("Press Enter when done with codegen...")
"""


def _open_change_page_with_the_form_below_the_fold(page, live_server):
    """Open the change page (the add page autofocuses the first field) with a
    spacer several viewports high before the form."""
    obj = ProseEditorModel.objects.create(description="<p>Initial</p>")
    url = f"{live_server.url}/admin/testapp/proseeditormodel/{obj.pk}/change/"

    def handle(route):
        response = route.fetch()
        body = response.text().replace(
            '<div id="content-main">',
            '<div style="height:5000px"></div><div id="content-main">',
            1,
        )
        route.fulfill(response=response, body=body)

    page.route(url, handle)
    page.goto(url)
    expect(page.locator("#id_description")).to_be_attached()
    return obj


@pytest.mark.django_db
@pytest.mark.e2e
def test_prose_editor_lazy_initialization_on_scroll(page, live_server):
    """Editors are only created when their textarea comes near the viewport."""
    _login(page, live_server)
    obj = _open_change_page_with_the_form_below_the_fold(page, live_server)
    expect(page.locator(".prose-editor")).to_have_count(0)

    page.locator("#id_description").scroll_into_view_if_needed()
    editor = page.locator(".prose-editor > .ProseMirror")
    expect(editor).to_be_visible()
    editor.click()
    page.keyboard.press("ControlOrMeta+a")
    page.keyboard.type("Created lazily")
    _save(page)

    obj.refresh_from_db()
    assert obj.description == "<p>Created lazily</p>"


@pytest.mark.django_db
@pytest.mark.e2e
def test_prose_editor_lazy_initialization_on_focus(page, live_server):
    """Focusing a textarea without an editor creates it and focuses it."""
    _login(page, live_server)
    _open_change_page_with_the_form_below_the_fold(page, live_server)
    expect(page.locator(".prose-editor")).to_have_count(0)

    # Focus without scrolling, e.g. by tabbing into the field.
    page.evaluate(
        "document.getElementById('id_description').focus({preventScroll: true})"
    )
    editor = page.locator(".prose-editor > .ProseMirror")
    expect(editor).to_be_attached()
    expect(editor).to_be_focused()
