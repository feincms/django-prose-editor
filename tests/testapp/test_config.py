"""Tests for the configuration module."""

from django.test import TestCase, override_settings
from js_asset import static_lazy

from django_prose_editor.config import (
    add_tags_and_attributes,
    allowlist_from_extensions,
    check_legacy_dependencies,
    expand_extensions,
    html_tags,
    js_from_extensions,
)
from django_prose_editor.fields import create_sanitizer


class ConfigFunctionsTestCase(TestCase):
    """Tests for the configuration helper functions."""

    def test_allowlist_from_extensions_basic(self):
        """Test that allowlist_from_extensions generates the correct HTML allowlist."""
        extensions = {
            "Bold": True,
            "Italic": True,
            "Link": True,
        }

        allowlist = allowlist_from_extensions(extensions)

        # Check that the core tags are included
        assert "tags" in allowlist
        assert "attributes" in allowlist

        # Check that the specific tags are included
        assert "strong" in allowlist["tags"]  # Bold
        assert "em" in allowlist["tags"]  # Italic
        assert "a" in allowlist["tags"]  # Link

        # Check that link attributes are included
        assert "a" in allowlist["attributes"]
        assert "href" in allowlist["attributes"]["a"]
        assert "rel" in allowlist["attributes"]["a"]
        assert "title" in allowlist["attributes"]["a"]

        # Verify that js_modules is not included in the allowlist
        assert "js_modules" not in allowlist

    def test_allowlist_from_extensions_complex(self):
        """Test allowlist_from_extensions with more complex extension configurations."""
        extensions = {
            "Heading": {"levels": [1, 2]},
            "CodeBlock": {"languageClassPrefix": "language-"},
            "Link": {"enableTarget": True, "protocols": ["https", "mailto"]},
        }

        allowlist = allowlist_from_extensions(extensions)

        # Check heading levels are limited to h1, h2
        assert "h1" in allowlist["tags"]
        assert "h2" in allowlist["tags"]
        assert "h3" not in allowlist["tags"]

        # Check code block with language classes
        assert "pre" in allowlist["tags"]
        assert "code" in allowlist["tags"]
        assert "pre" in allowlist["attributes"]
        assert "class" in allowlist["attributes"]["pre"]

        # Check link with target and protocols
        assert "a" in allowlist["tags"]
        assert "target" in allowlist["attributes"]["a"]
        assert "url_schemes" in allowlist
        assert "https" in allowlist["url_schemes"]
        assert "mailto" in allowlist["url_schemes"]

    def test_table_render_wrapper_survives_sanitization(self):
        """The wrapper div is only allowed when renderWrapper is enabled."""
        table = "<table><tbody><tr><td><p>1</p></td></tr></tbody></table>"
        wrapped = f'<div class="tableWrapper">{table}</div>'
        rows_and_cells = {"TableRow": True, "TableHeader": True, "TableCell": True}

        sanitize = create_sanitizer(
            {"Table": {"renderWrapper": True}, **rows_and_cells}
        )
        assert sanitize(wrapped) == wrapped

        sanitize = create_sanitizer({"Table": True, **rows_and_cells})
        assert sanitize(wrapped) == table

        sanitize = create_sanitizer(
            {"Table": {"renderWrapper": True}, **rows_and_cells}
        )
        assert (
            sanitize(
                f'<div class="tableWrapper other">{table}</div><div class="x">y</div>'
            )
            == f'{wrapped}<div class="">y</div>'
        )

    @override_settings(
        DJANGO_PROSE_EDITOR_EXTENSIONS=[
            {
                "js": [],
                "extensions": {
                    "CustomExt": html_tags(tags=["div"], attributes={"div": ["class"]})
                },
            }
        ]
    )
    def test_table_render_wrapper_with_div_classes_allowed_elsewhere(self):
        """A class allowed outright on divs takes precedence over tableWrapper."""
        sanitize = create_sanitizer(
            {
                "Table": {"renderWrapper": True},
                "TableRow": True,
                "TableHeader": True,
                "TableCell": True,
                "CustomExt": True,
            }
        )
        assert sanitize('<div class="custom">x</div>') == '<div class="custom">x</div>'

    @override_settings(
        DJANGO_PROSE_EDITOR_EXTENSIONS=[
            {
                "js": [],
                "extensions": {"PathExt": "testapp.test_config.process_path_ext"},
            }
        ]
    )
    def test_processor_dotted_path(self):
        """Processors can be given as dotted paths."""
        sanitize = create_sanitizer({"PathExt": True})
        assert sanitize("<p><kbd>x</kbd></p>") == "<p><kbd>x</kbd></p>"

    @override_settings(
        DJANGO_PROSE_EDITOR_EXTENSIONS=[
            {
                "js": [static_lazy("testapp/blue-bold.js")],
                "extensions": {
                    "CustomExt": html_tags(tags=["div"], attributes={"div": ["class"]})
                },
            },
            {
                "js": [
                    # URLs and import map specifiers are used as-is
                    "https://example.com/another.js",
                    "testapp/mapped",
                ],
                "extensions": {
                    "OtherExt": html_tags(
                        tags=["span"], attributes={"span": ["data-test"]}
                    )
                },
            },
        ]
    )
    def test_js_from_extensions(self):
        """Test that js_from_extensions returns the correct JS modules."""
        extensions = {
            "Bold": True,
            "Italic": True,
            "CustomExt": True,
            "OtherExt": True,
        }

        js_modules = js_from_extensions(extensions)

        # Should be a list of JS modules
        assert isinstance(js_modules, list)

        # Should contain the custom extensions' JS modules
        assert js_modules == [
            "/static/testapp/blue-bold.js",
            "https://example.com/another.js",
            "testapp/mapped",
        ]

        # Test with dependencies
        extensions = {
            "Table": True,  # This should automatically include TableRow, TableCell, etc.
        }

        js_modules = js_from_extensions(extensions)

        # Dependencies don't have their own JS modules, so this should be an empty list
        assert js_modules == []

    def test_js_from_extensions_with_invalid_extension(self):
        """Test that js_from_extensions handles invalid extensions gracefully."""
        extensions = {
            "NonExistentExtension": True,
        }

        js_modules = js_from_extensions(extensions)

        # Should still return a list, just empty
        assert isinstance(js_modules, list)
        assert js_modules == []

    def test_expand_extensions_without_auto_dependencies(self):
        """Test that expand_extensions no longer automatically adds dependent extensions."""
        extensions = {
            "Bold": True,
            "Table": True,
            "Figure": True,
        }

        expanded = expand_extensions(extensions)

        # Original extensions should be preserved
        assert "Bold" in expanded
        assert "Table" in expanded
        assert "Figure" in expanded

        # Dependencies should NOT be automatically added anymore
        assert "TableRow" not in expanded
        assert "TableHeader" not in expanded
        assert "TableCell" not in expanded
        assert "Caption" not in expanded
        assert "Image" not in expanded

        # Core extensions should always be included
        assert "Document" in expanded
        assert "Paragraph" in expanded

    def test_check_legacy_dependencies(self):
        """Test that check_legacy_dependencies correctly identifies missing dependencies."""
        extensions = {
            "Bold": True,
            "BulletList": True,
            "Table": True,
        }

        warnings = check_legacy_dependencies(extensions)

        # Should warn about missing ListItem for BulletList
        assert any(
            "BulletList" in warning and "ListItem" in warning for warning in warnings
        )

        # Should warn about missing Table dependencies
        assert any("Table" in warning and "TableRow" in warning for warning in warnings)
        assert any(
            "Table" in warning and "TableHeader" in warning for warning in warnings
        )
        assert any(
            "Table" in warning and "TableCell" in warning for warning in warnings
        )

        # Should not warn about Bold (no dependencies)
        assert not any("Bold" in warning for warning in warnings)

    def test_check_legacy_dependencies_text_align_and_highlight(self):
        """TextAlign and Highlight work without TextStyle, Color doesn't."""
        warnings = check_legacy_dependencies(
            {"TextAlign": True, "Highlight": True, "Color": True}
        )
        assert warnings == [
            (
                "Extension 'Color' typically requires 'TextStyle' to function properly. "
                "Consider adding 'TextStyle': True to your configuration."
            )
        ]

    def test_highlight_sanitization(self):
        """Highlight renders <mark>, with a color when using multicolor."""
        sanitize = create_sanitizer({"Highlight": True})
        html = (
            '<p><mark data-color="#ff0" style="background-color: #ff0;'
            ' color: inherit">x</mark></p>'
        )
        assert sanitize(html) == html

    def test_check_legacy_dependencies_with_explicit_deps(self):
        """Test that no warnings are generated when dependencies are explicitly included."""
        extensions = {
            "BulletList": True,
            "ListItem": True,
            "Table": True,
            "TableRow": True,
            "TableHeader": True,
            "TableCell": True,
        }

        warnings = check_legacy_dependencies(extensions)

        # Should have no warnings since all dependencies are explicitly included
        assert len(warnings) == 0

    def test_disabled_extensions(self):
        """Test that disabled extensions are properly handled."""
        extensions = {
            "Bold": True,
            "Italic": False,  # Explicitly disabled
            "Table": True,
        }

        expanded = expand_extensions(extensions)

        # Enabled extensions should be present
        assert "Bold" in expanded
        assert "Table" in expanded

        # Disabled extensions should be removed
        assert "Italic" not in expanded

        # Check that disabled extensions don't affect the allowlist
        allowlist = allowlist_from_extensions(extensions)
        assert "strong" in allowlist["tags"]  # Bold
        assert "em" not in allowlist["tags"]  # Italic should be excluded

    def test_image_data_file(self):
        """The file reference of picked images survives sanitization."""
        html = '<img src="/media/a.png" alt="A" data-file="42">'

        for extensions in [{"Image": True}, {"Figure": True}]:
            sanitize = create_sanitizer(extensions)
            assert 'data-file="42"' in sanitize(html)


process_path_ext = html_tags(tags=["kbd"])


def process_custom_style_loom(config, shared_config):
    """Override processor used to verify ``StyleLoom`` can be replaced."""
    add_tags_and_attributes(shared_config, ["kbd"], {"kbd": ["style"]})


def process_user_attribute_filter(config, shared_config):
    """Custom processor that installs an ``attribute_filter`` of its own."""

    def attribute_filter(tag, attr, value):
        if attr == "title" and value == "drop-me":
            return None
        if attr == "style":
            return value.replace("color: red", "color: blue")
        return value

    shared_config.setdefault("attributes", {}).setdefault("p", set()).add("title")
    shared_config["attribute_filter"] = attribute_filter


class StyleLoomSanitizationTestCase(TestCase):
    """StyleLoom sanitization must keep only the configured CSS properties."""

    table_extensions = {
        "Table": True,
        "TableRow": True,
        "TableHeader": True,
        "TableCell": True,
        "StyleLoom": {
            "properties": {
                "width": {"title": "Width", "types": ["table"]},
                "background-color": {"title": "Background", "types": ["tableCell"]},
                "border-style": {
                    "title": "Border style",
                    "types": ["table", "tableCell"],
                    "enum": ["solid", "dashed"],
                },
            }
        },
    }

    def test_per_tag_isolation(self):
        """A property allowed on one tag is stripped from another."""
        sanitize = create_sanitizer(self.table_extensions)
        html = (
            '<table style="width: 100%; background-color: #fff">'
            "<tbody><tr>"
            '<td style="width: 100%; background-color: #f0f0f0">x</td>'
            "</tr></tbody></table>"
        )
        cleaned = sanitize(html)
        assert 'style="width: 100%"' in cleaned
        assert 'style="background-color: #f0f0f0"' in cleaned
        assert "background-color: #fff" not in cleaned
        td_style = cleaned.split("<td", 1)[1].split(">", 1)[0]
        assert "width" not in td_style
        assert "background-color: #f0f0f0" in td_style

    def test_drop_empty_style_attribute(self):
        """Disallowed declarations must not leave an empty style attribute."""
        sanitize = create_sanitizer(
            {"StyleLoom": {"properties": {"max-width": {"types": ["paragraph"]}}}}
        )
        assert sanitize('<p style="position: fixed; z-index: 9999">x</p>') == "<p>x</p>"

    def test_enum_constraint(self):
        """Configured enum values are kept and other values are dropped."""
        sanitize = create_sanitizer(self.table_extensions)
        assert (
            sanitize('<table style="border-style: solid"><tbody></tbody></table>')
            == '<table style="border-style: solid"><tbody></tbody></table>'
        )
        assert (
            sanitize('<table style="border-style: dotted"><tbody></tbody></table>')
            == "<table><tbody></tbody></table>"
        )
        mixed = sanitize(
            '<table style="border-style: dashed; width: 50%"><tbody></tbody></table>'
        )
        assert "border-style: dashed" in mixed
        assert "width: 50%" in mixed

    def test_allowed_styleloom_values_survive(self):
        """Configured properties keep ordinary lengths and colors."""
        sanitize = create_sanitizer(
            {
                "StyleLoom": {
                    "properties": {
                        "font-size": {"types": ["textStyle"]},
                        "max-width": {"types": ["paragraph"]},
                    }
                },
            }
        )
        html = (
            '<p style="max-width: 40em">Hello '
            '<span style="font-size: 0.85em">small</span></p>'
        )
        assert sanitize(html) == html

    def test_textstyle_styleloom_filters_span_styles(self):
        """StyleLoom textStyle filtering applies to span without TextStyle."""
        sanitize = create_sanitizer(
            {
                "StyleLoom": {
                    "properties": {"font-size": {"types": ["textStyle"]}},
                },
            }
        )
        html = '<p><span style="font-size: 0.85em; position: fixed">small</span></p>'
        assert sanitize(html) == '<p><span style="font-size: 0.85em">small</span></p>'

    def test_adversarial_css_is_stripped(self):
        """Malformed or dangerous CSS must not survive StyleLoom sanitization."""
        sanitize = create_sanitizer(
            {
                "StyleLoom": {
                    "properties": {"background-color": {"types": ["paragraph"]}}
                }
            }
        )
        assert (
            sanitize('<p style="BACKGROUND-COLOR: #f0f0f0">x</p>')
            == '<p style="background-color: #f0f0f0">x</p>'
        )
        assert (
            sanitize('<p style=";; background-color: #f0f0f0 ;; ;">x</p>')
            == '<p style="background-color: #f0f0f0">x</p>'
        )

        rejected = [
            '<p style="bg/*x*/: red">x</p>',
            '<p style="background-color: url(/*x*/x)">x</p>',
            '<p style="background-color: url(https://evil.example/x)">x</p>',
            '<p style="background-color: expression(alert(1))">x</p>',
            '<p style="background-color: javascript:alert(1)">x</p>',
            r'<p style="background-color: \75rl(x)">x</p>',
        ]
        for html in rejected:
            cleaned = sanitize(html)
            assert cleaned == "<p>x</p>", html
            assert "style=" not in cleaned
            assert "url(" not in cleaned
            assert "expression(" not in cleaned
            assert "javascript:" not in cleaned

    def test_text_align_keeps_unrestricted_paragraph_styles(self):
        """TextAlign still allows its own paragraph styles beside StyleLoom."""
        sanitize = create_sanitizer(
            {
                "TextAlign": True,
                "StyleLoom": {"properties": {"max-width": {"types": ["paragraph"]}}},
            }
        )
        html = '<p style="text-align: center; max-width: 40em">x</p>'
        assert sanitize(html) == html

    def test_color_and_highlight_keep_existing_styles(self):
        """Color, TextStyle and Highlight keep the styles they already emit."""
        sanitize = create_sanitizer(
            {
                "TextStyle": True,
                "Color": True,
                "Highlight": True,
                "StyleLoom": {
                    "properties": {
                        "font-size": {"types": ["textStyle"]},
                        "max-width": {"types": ["paragraph"]},
                    }
                },
            }
        )
        html = (
            '<p><span style="color: #ff0000">red</span>'
            '<mark data-color="#ff0" style="background-color: #ff0;'
            ' color: inherit">x</mark></p>'
        )
        assert sanitize(html) == html

        highlight_only = create_sanitizer({"Highlight": True})
        highlight_html = (
            '<p><mark data-color="#ff0" style="background-color: #ff0;'
            ' color: inherit">x</mark></p>'
        )
        assert highlight_only(highlight_html) == highlight_html

    @override_settings(
        DJANGO_PROSE_EDITOR_EXTENSIONS=[
            {
                "js": [],
                "extensions": {"UserFilter": process_user_attribute_filter},
            }
        ]
    )
    def test_user_attribute_filter_is_preserved(self):
        """StyleLoom filtering composes with a user-supplied attribute_filter."""
        sanitize = create_sanitizer(
            {
                "UserFilter": True,
                "StyleLoom": {"properties": {"max-width": {"types": ["paragraph"]}}},
            }
        )
        html = (
            '<p title="drop-me" style="color: red; max-width: 40em; '
            'position: fixed">x</p>'
        )
        assert sanitize(html) == '<p style="max-width: 40em">x</p>'

    def test_bluebold_unrestricted_style_is_preserved(self):
        """Custom extensions that allow style keep that permission."""
        sanitize = create_sanitizer(
            {
                "Bold": True,
                "BlueBold": True,
                "StyleLoom": {"properties": {"max-width": {"types": ["paragraph"]}}},
            }
        )
        html = '<p><strong class="blue-bold-text" style="color: blue;">x</strong></p>'
        assert sanitize(html) == html

    @override_settings(
        DJANGO_PROSE_EDITOR_EXTENSIONS=[
            {
                "js": [],
                "extensions": {"StyleLoom": process_custom_style_loom},
            }
        ]
    )
    def test_custom_styleloom_processor_override_is_respected(self):
        """A custom StyleLoom processor is used instead of the built-in one."""
        sanitize = create_sanitizer({"StyleLoom": True})
        html = '<p><kbd style="position: fixed">x</kbd></p>'
        assert sanitize(html) == html
        assert sanitize('<p style="max-width: 40em">x</p>') == "<p>x</p>"
