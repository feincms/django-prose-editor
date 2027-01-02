"""Tests for migration helpers."""

from django.test import SimpleTestCase

from django_prose_editor.migrations import wrap_tables


class WrapTablesTests(SimpleTestCase):
    def test_empty_and_no_table_unchanged(self):
        assert wrap_tables("") == ""
        html = "<p>Hello <strong>world</strong> &amp; friends</p>"
        assert wrap_tables(html) == html

    def test_wraps_bare_table(self):
        html = "<table><tr><td>a</td></tr></table>"
        assert (
            wrap_tables(html)
            == '<div class="tableWrapper"><table><tr><td>a</td></tr></table></div>'
        )

    def test_preserves_table_attributes(self):
        html = '<table class="striped" border="1"><tr><td>a</td></tr></table>'
        assert wrap_tables(html) == f'<div class="tableWrapper">{html}</div>'

    def test_leaves_already_wrapped_table_untouched(self):
        html = '<div class="tableWrapper"><table><tr><td>a</td></tr></table></div>'
        assert wrap_tables(html) == html

    def test_leaves_table_wrapped_with_extra_classes_untouched(self):
        html = (
            '<div class="foo tableWrapper bar"><table><tr><td>a</td></tr></table></div>'
        )
        assert wrap_tables(html) == html

    def test_wraps_table_inside_unrelated_div(self):
        html = '<div class="content"><table><tr><td>a</td></tr></table></div>'
        assert (
            wrap_tables(html)
            == '<div class="content"><div class="tableWrapper"><table><tr><td>a</td></tr></table></div></div>'
        )

    def test_mixed_wrapped_and_unwrapped_tables(self):
        wrapped = '<div class="tableWrapper"><table><tr><td>1</td></tr></table></div>'
        unwrapped = "<table><tr><td>2</td></tr></table>"
        html = f"{wrapped}<p>Between</p>{unwrapped}"
        assert (
            wrap_tables(html)
            == f'{wrapped}<p>Between</p><div class="tableWrapper">{unwrapped}</div>'
        )

    def test_nested_table_wrapped_once(self):
        html = "<table><tr><td><table><tr><td>inner</td></tr></table></td></tr></table>"
        assert wrap_tables(html) == f'<div class="tableWrapper">{html}</div>'

    def test_idempotent(self):
        html = '<p>Intro</p><table><tr><td>a</td></tr></table><div class="tableWrapper"><table><tr><td>b</td></tr></table></div>'
        once = wrap_tables(html)
        assert wrap_tables(once) == once

    def test_preserves_entities_comments_and_self_closing_tags(self):
        html = (
            "<!-- note -->"
            "<p>A&nbsp;&amp;&nbsp;&#39;B&#39;<br/></p>"
            "<table><tr><td>cell&nbsp;1</td></tr></table>"
        )
        expected = (
            "<!-- note -->"
            "<p>A&nbsp;&amp;&nbsp;&#39;B&#39;<br/></p>"
            '<div class="tableWrapper"><table><tr><td>cell&nbsp;1</td></tr></table></div>'
        )
        assert wrap_tables(html) == expected

    def test_closes_unclosed_wrapped_table_at_eof(self):
        html = "<table><tr><td>a</td></tr>"
        assert wrap_tables(html) == f'<div class="tableWrapper">{html}</div>'
