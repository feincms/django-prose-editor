"""Data migration helpers for django-prose-editor."""

from html.parser import HTMLParser


class _TableWrapperParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.parts = []
        self.div_wrapper_stack = []
        self.wrapped_tables = []

    def handle_starttag(self, tag, attrs):
        tag_lower = tag.lower()
        starttag_text = self.get_starttag_text()

        if tag_lower == "div":
            is_wrapper = any(
                name.lower() == "class"
                and value is not None
                and "tableWrapper" in value.split()
                for name, value in attrs
            )
            self.div_wrapper_stack.append(is_wrapper)
            self.parts.append(starttag_text)
        elif tag_lower == "table":
            should_wrap = not self.wrapped_tables and not any(self.div_wrapper_stack)
            self.wrapped_tables.append(should_wrap)
            if should_wrap:
                self.parts.append('<div class="tableWrapper">')
            self.parts.append(starttag_text)
        else:
            self.parts.append(starttag_text)

    def handle_startendtag(self, tag, attrs):
        self.parts.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        tag_lower = tag.lower()
        self.parts.append(f"</{tag}>")

        if tag_lower == "div" and self.div_wrapper_stack:
            self.div_wrapper_stack.pop()
        elif tag_lower == "table" and self.wrapped_tables and self.wrapped_tables.pop():
            self.parts.append("</div>")

    def handle_data(self, data):
        self.parts.append(data)

    def handle_entityref(self, name):
        self.parts.append(f"&{name};")

    def handle_charref(self, name):
        self.parts.append(f"&#{name};")

    def handle_comment(self, data):
        self.parts.append(f"<!--{data}-->")

    def handle_decl(self, decl):
        self.parts.append(f"<!{decl}>")

    def handle_pi(self, data):
        self.parts.append(f"<?{data}>")

    def get_html(self):
        return "".join(self.parts)


def wrap_tables(html: str) -> str:
    """Wrap top-level ``<table>`` elements in ``<div class="tableWrapper">``.

    Existing tables that are already inside a ``tableWrapper`` ``<div>`` or
    nested inside another ``<table>`` are left untouched. HTML attributes,
    entities, comments, and self-closing tags are preserved verbatim.
    """
    if not html or "<table" not in html.lower():
        return html

    parser = _TableWrapperParser()
    parser.feed(html)
    parser.close()
    for was_wrapped in reversed(parser.wrapped_tables):
        if was_wrapped:
            parser.parts.append("</div>")
    return parser.get_html()
