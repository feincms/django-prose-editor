"""
Configuration system for Django Prose Editor.

This module provides a way to define editor extensions and generate
corresponding sanitization rules for server-side HTML cleaning.
"""

import re
import warnings
from typing import Any

from django.conf import settings
from django.utils.module_loading import import_string


DEFAULT_MENU_GROUPS = [
    {"group": "blockType -lists", "type": "dropdown", "minItems": 2},
    {"group": "lists"},
    {"group": "nodes -blockType -lists"},
    {"group": "marks"},
    {"group": "nodeClass", "type": "dropdown"},
    {"group": "textClass", "type": "dropdown"},
    {"group": "link"},
    {"group": "textAlign"},
    {"group": "table"},
    {"group": "history"},
    {"group": "utility"},
]


def add_tags_and_attributes(shared_config, tags, attributes):
    # Add tags to the config
    shared_config["tags"].update(tags)

    # Add attributes to the config
    if attributes:
        for tag, allowed_attrs in attributes.items():
            if tag not in shared_config["attributes"]:
                shared_config["attributes"][tag] = set()
            shared_config["attributes"][tag].update(allowed_attrs)


def html_tags(tags, attributes=None):
    """
    Create a simple processor function that adds tags and attributes to the sanitization config.

    Args:
        tags: List of HTML tags
        attributes: Dict mapping tags to allowed attributes

    Returns:
        A processor function that updates the shared config
    """

    def processor(extension_config, shared_config):
        add_tags_and_attributes(shared_config, tags, attributes)

    return processor


def add_allowed_classes(shared_config, classes):
    """
    Allow individual class values on tags, using nh3's ``allowed_classes``.

    Narrower than allowing the ``class`` attribute as a whole, which accepts
    any value.
    """
    allowed_classes = shared_config.setdefault("allowed_classes", {})
    for tag, values in classes.items():
        allowed_classes.setdefault(tag, set()).update(values)


def process_heading(config, shared_config):
    """Process Heading extension configuration."""
    levels = (
        c if isinstance(config, dict) and (c := config.get("levels")) else range(1, 7)
    )
    tags = [f"h{level}" for level in levels]
    add_tags_and_attributes(shared_config, tags, None)


def process_link(config, shared_config):
    """Process Link extension configuration."""
    # Prepare tags and attributes
    tags = ["a"]
    attributes = {"a": ["href", "rel", "title"]}
    # If rel is in the list of allowed attributes link_rel has to be set to
    # None.
    shared_config["link_rel"] = None

    # Include target attribute unless explicitly disabled
    target_allowed = True
    if isinstance(config, dict):
        if "enableTarget" in config:
            target_allowed = bool(config["enableTarget"])

        # Include URL schemes if specified (for nh3 sanitization)
        if "protocols" in config:
            if "url_schemes" not in shared_config:
                shared_config["url_schemes"] = set()
            shared_config["url_schemes"].update(config["protocols"])

    # Add target attribute if allowed
    if target_allowed:
        attributes["a"].append("target")

    # Add tags and attributes to the shared config
    add_tags_and_attributes(shared_config, tags, attributes)


# Additional processors for other extensions
def process_code_block(config, shared_config):
    """Process CodeBlock extension configuration."""
    # Prepare tags and attributes
    tags = ["pre", "code"]
    attributes = {}

    # Include language attribute if supported
    if isinstance(config, dict) and config.get("languageClassPrefix"):
        attributes["pre"] = ["class"]
        attributes["code"] = ["class"]

    # Add tags and attributes to the shared config
    add_tags_and_attributes(shared_config, tags, attributes)


def process_figure(config, shared_config):
    """Process Figure extension configuration."""
    # Prepare tags and attributes
    tags = ["figure", "figcaption", "img"]
    attributes = {
        "img": ["src", "alt", "width", "height", "data-file"],
        "figure": ["class"],
    }

    # Add tags and attributes to the shared config
    add_tags_and_attributes(shared_config, tags, attributes)


def process_table(config, shared_config):
    """Process Table extension configuration."""
    tags = ["table", "tbody", "thead", "tr", "th", "td"]
    attributes = {
        "th": ["rowspan", "colspan"],
        "td": ["rowspan", "colspan"],
    }

    add_tags_and_attributes(shared_config, tags, attributes)

    # renderWrapper wraps the table in <div class="tableWrapper">; allow that
    # class only, not arbitrary classes on any div.
    if isinstance(config, dict) and config.get("renderWrapper"):
        add_tags_and_attributes(shared_config, ["div"], None)
        add_allowed_classes(shared_config, {"div": ["tableWrapper"]})


def process_image(config, shared_config):
    """Process Image extension configuration."""
    # Prepare tags and attributes
    tags = ["img"]
    attributes = {
        "img": ["src", "alt", "width", "height", "data-file"],
    }

    # Add tags and attributes to the shared config
    add_tags_and_attributes(shared_config, tags, attributes)


def process_text_align(config, shared_config):
    """Process TextAlign extension configuration."""
    # Text align typically uses classes, not new tags
    tags = []
    # Text align adds style and class attributes to various elements
    attributes = {
        "p": ["style", "class"],
        "h1": ["style", "class"],
        "h2": ["style", "class"],
        "h3": ["style", "class"],
        "h4": ["style", "class"],
        "h5": ["style", "class"],
        "h6": ["style", "class"],
        "blockquote": ["style", "class"],
    }

    # Add tags and attributes to the shared config
    add_tags_and_attributes(shared_config, tags, attributes)


def process_color_highlight(config, shared_config):
    """Process Color and Highlight extension configuration."""
    # Prepare tags and attributes
    tags = ["span"]
    attributes = {
        "span": ["style", "class"],
    }

    # Add tags and attributes to the shared config
    add_tags_and_attributes(shared_config, tags, attributes)


def process_highlight(config, shared_config):
    """Process Highlight extension configuration."""
    # Tiptap's Highlight is a mark of its own; with multicolor, it renders
    # data-color and a background-color style.
    add_tags_and_attributes(shared_config, ["mark"], {"mark": ["style", "data-color"]})


def process_class_loom(config, shared_config):
    """Process ClassLoom extension configuration."""
    if not isinstance(config, dict) or "groups" not in config:
        return

    # Map ProseMirror node/mark types to their HTML tags
    type_tags = {
        "paragraph": ["p"],
        "heading": ["h1", "h2", "h3", "h4", "h5", "h6"],
        "table": ["table"],
        "tableRow": ["tr"],
        "tableCell": ["td", "th"],
        "tableHeader": ["th"],
        "listItem": ["li"],
        "bulletList": ["ul"],
        "orderedList": ["ol"],
        "blockquote": ["blockquote"],
        "codeBlock": ["pre"],
        "italic": ["em"],
        "bold": ["strong"],
        "strike": ["s"],
        "underline": ["u"],
        "subscript": ["sub"],
        "superscript": ["sup"],
        "code": ["code"],
        "link": ["a"],
        "highlight": ["mark"],
        "textStyle": ["span"],
    }

    for group in config["groups"].values():
        group_type = group.get("type")
        if group_type == "text":
            # ClassLoom text type renders as <span> marks
            add_tags_and_attributes(shared_config, ["span"], {"span": ["class"]})
        elif group_type in type_tags:
            tags = type_tags[group_type]
            add_tags_and_attributes(shared_config, [], {tag: ["class"] for tag in tags})


# StyleLoom records allowed CSS properties here until sanitization is finalized.
_STYLE_LOOM_STYLES = "_style_loom_styles"

_CSS_PROPERTY_RE = re.compile(r"^-?[a-z]+(?:-[a-z0-9]+)*$")
_UNSAFE_CSS_RE = re.compile(
    r"url\s*\(|expression\s*\(|javascript\s*:|vbscript\s*:|"
    r"-moz-binding|behavior\s*:|@import|/\*|\*/|\\|[\x00-\x1f<>{}]",
    re.IGNORECASE,
)


def _style_loom_html_tags(pm_type):
    """Map a StyleLoom ProseMirror type to the HTML tags it renders as."""
    type_tags = {
        "paragraph": ["p"],
        "heading": ["h1", "h2", "h3", "h4", "h5", "h6"],
        "table": ["table"],
        "tableRow": ["tr"],
        "tableCell": ["td", "th"],
        "tableHeader": ["th"],
        "listItem": ["li"],
        "bulletList": ["ul"],
        "orderedList": ["ol"],
        "blockquote": ["blockquote"],
        "codeBlock": ["pre"],
        "italic": ["em"],
        "bold": ["strong"],
        "strike": ["s"],
        "underline": ["u"],
        "subscript": ["sub"],
        "superscript": ["sup"],
        "code": ["code"],
        "link": ["a"],
        "highlight": ["mark"],
        "textStyle": ["span"],
    }
    return type_tags.get(pm_type, [])


def _merge_style_loom_property(styles, tag, css_property, enum):
    """Record an allowed CSS property, widening enum constraints when needed."""
    tag_styles = styles.setdefault(tag, {})
    if css_property not in tag_styles:
        tag_styles[css_property] = set(enum) if enum else None
        return
    if tag_styles[css_property] is None or not enum:
        # An unconstrained allowance covers any later enum restriction.
        tag_styles[css_property] = None
        return
    tag_styles[css_property].update(enum)


def process_style_loom(config, shared_config):
    """Process StyleLoom extension configuration."""
    if not isinstance(config, dict) or "properties" not in config:
        return

    styles = shared_config.setdefault(_STYLE_LOOM_STYLES, {})

    for raw_property, prop_config in config["properties"].items():
        if not isinstance(raw_property, str) or not isinstance(prop_config, dict):
            continue
        css_property = raw_property.strip().lower()
        if not _CSS_PROPERTY_RE.match(css_property):
            continue
        enum = prop_config.get("enum")
        if enum is not None:
            enum = [str(value) for value in enum]

        for pm_type in prop_config.get("types", []):
            tags = _style_loom_html_tags(pm_type)
            if not tags:
                continue
            if pm_type == "textStyle":
                add_tags_and_attributes(shared_config, ["span"], {"span": ["style"]})
            else:
                add_tags_and_attributes(
                    shared_config, [], {tag: ["style"] for tag in tags}
                )
            for tag in tags:
                _merge_style_loom_property(styles, tag, css_property, enum)


def _css_value_allowed(value, enum):
    """Return whether a CSS value is safe and, if configured, in ``enum``."""
    if not value or _UNSAFE_CSS_RE.search(value):
        return False
    if enum is None:
        return True
    lowered = value.lower()
    return any(lowered == allowed.lower() for allowed in enum)


def filter_style_loom_style(value, allowed_properties):
    """
    Keep only configured StyleLoom declarations from an inline ``style`` value.

    Property names are matched case-insensitively. Declarations with unknown
    properties, disallowed ``enum`` values, or unsafe CSS are dropped. Returns
    ``None`` when nothing remains so the empty ``style`` attribute can be removed.
    """
    kept = []
    for raw_declaration in value.split(";"):
        declaration = raw_declaration.strip()
        if not declaration or ":" not in declaration:
            continue
        raw_property, _, raw_value = declaration.partition(":")
        css_property = raw_property.strip().lower()
        css_value = raw_value.strip()
        if css_property not in allowed_properties:
            continue
        if not _CSS_PROPERTY_RE.match(css_property):
            continue
        if not _css_value_allowed(css_value, allowed_properties[css_property]):
            continue
        kept.append(f"{css_property}: {css_value}")
    if not kept:
        return None
    return "; ".join(kept)


def _tags_allowing_style(nh3_config):
    """Return tags that already allow the ``style`` attribute."""
    return {
        tag
        for tag, attributes in nh3_config["attributes"].items()
        if "style" in attributes
    }


def finalize_style_loom_styles(nh3_config, unrestricted_style_tags):
    """
    Restrict StyleLoom ``style`` attributes to the configured CSS properties.

    Tags that another extension already allowed ``style`` on keep that broader
    permission. An existing ``attribute_filter`` is wrapped rather than replaced.
    """
    styles = nh3_config.pop(_STYLE_LOOM_STYLES, None)
    if not styles:
        return

    existing_filter = nh3_config.get("attribute_filter")
    unrestricted = set(unrestricted_style_tags)
    allow_all_styles = "*" in unrestricted

    def attribute_filter(tag, attr, value):
        if existing_filter is not None:
            value = existing_filter(tag, attr, value)
            if value is None:
                return None
        if attr != "style" or allow_all_styles or tag in unrestricted:
            return value
        allowed_properties = styles.get(tag)
        if allowed_properties is None:
            return value
        return filter_style_loom_style(value, allowed_properties)

    nh3_config["attribute_filter"] = attribute_filter


def process_node_class(config, shared_config):
    """Process NodeClass extension configuration."""
    if not isinstance(config, dict) or "cssClasses" not in config:
        return

    css_classes = config["cssClasses"]
    if not isinstance(css_classes, dict):
        return

    # Map of node types to their HTML tags that need class attributes
    node_type_tags = {
        "paragraph": ["p"],
        "heading": ["h1", "h2", "h3", "h4", "h5", "h6"],
        "table": ["table"],
        "tableRow": ["tr"],
        "tableCell": ["td", "th"],
        "tableHeader": ["th"],
        "listItem": ["li"],
        "bulletList": ["ul"],
        "orderedList": ["ol"],
        "blockquote": ["blockquote"],
        "codeBlock": ["pre"],
    }

    # Collect all tags that need class attributes
    tags_needing_class = set()

    for node_type, classes in css_classes.items():
        if node_type in node_type_tags and classes:
            tags_needing_class.update(node_type_tags[node_type])

    # Add class attribute to all relevant tags
    if tags_needing_class:
        attributes = {tag: ["class"] for tag in tags_needing_class}
        add_tags_and_attributes(shared_config, [], attributes)


# Default extension mapping with processors as the single source of truth
EXTENSION_MAPPING = {
    # Core formatting
    "Bold": html_tags(["strong"]),
    "Italic": html_tags(["em"]),
    "Strike": html_tags(["s"]),
    "Underline": html_tags(["u"]),
    "Subscript": html_tags(["sub"]),
    "Superscript": html_tags(["sup"]),
    # Code extensions
    "Code": html_tags(["code"]),
    "CodeBlock": process_code_block,
    # Text styling
    "Color": process_color_highlight,
    "Highlight": process_highlight,
    "TextAlign": process_text_align,
    "TextStyle": process_color_highlight,
    # Structure
    "Heading": process_heading,
    "Paragraph": html_tags(["p"]),
    "HardBreak": html_tags(["br"]),
    "BulletList": html_tags(["ul"]),
    "OrderedList": html_tags(["ol"], {"ol": ["start", "type", "data-type"]}),
    "ListItem": html_tags(["li"]),
    "Blockquote": html_tags(["blockquote"]),
    "HorizontalRule": html_tags(["hr"]),
    # Media and figures
    "Image": process_image,
    "Figure": process_figure,
    "Caption": html_tags(["figcaption"]),
    # Advanced extensions
    "Link": process_link,
    "Table": process_table,
    "TableRow": html_tags([]),
    "TableHeader": html_tags([]),
    "TableCell": html_tags([]),
    # Special extensions (these don't produce HTML elements)
    "History": html_tags([]),
    "HTML": html_tags([]),
    "SpecialCharacters": html_tags([]),
    "Typographic": html_tags([]),  # Deprecated alias of SpecialCharacters
    "Document": html_tags([]),
    "Text": html_tags([]),
    "Dropcursor": html_tags([]),
    "Gapcursor": html_tags([]),
    "Menu": html_tags([]),
    "NoSpellCheck": html_tags([]),
    "ClassLoom": process_class_loom,
    "NodeClass": process_node_class,
    "StyleLoom": process_style_loom,
    "TextClass": html_tags(["span"], {"span": ["class"]}),
    "Placeholder": html_tags([]),
}

# DEPRECATED: This dictionary is no longer used for automatic dependency management
# but kept for backwards compatibility checking
LEGACY_EXTENSION_DEPENDENCIES = {
    "BulletList": ["ListItem"],
    "OrderedList": ["ListItem"],
    "Table": ["TableRow", "TableHeader", "TableCell"],
    "Figure": ["Caption", "Image"],
    "Color": ["TextStyle"],
}


def expand_extensions(extensions: dict[str, Any]) -> dict[str, Any]:
    """
    Expand extension configuration by applying defaults.

    Args:
        extensions: Dictionary of extension configurations

    Returns:
        Expanded extension configuration
    """

    expanded = {
        # Core extensions
        "Document": True,
        "Dropcursor": True,
        "Gapcursor": True,
        "Paragraph": True,
        "Text": True,
        "Menu": {
            "groups": getattr(
                settings, "DJANGO_PROSE_EDITOR_MENU_GROUPS", DEFAULT_MENU_GROUPS
            )
        },
        "NoSpellCheck": True,
        # Enable history by default unless explicitly disabled
        "History": True,
    }

    # Include user-specified extensions
    expanded.update(extensions)

    # Filter out disabled extensions
    expanded = {
        extension: config
        for extension, config in expanded.items()
        if config is not False
    }

    # Check for legacy dependency issues and warn
    dependency_warnings = check_legacy_dependencies(extensions)
    for warning_msg in dependency_warnings:
        warnings.warn(
            warning_msg,
            UserWarning,
            stacklevel=3,  # Point to the calling code, not this function
        )

    return expanded


def check_legacy_dependencies(extensions: dict[str, Any]) -> list[str]:
    """
    Check if the extension configuration relies on legacy automatic dependency management.

    This function identifies configurations that would have worked with automatic
    dependency resolution but may now be incomplete.

    Args:
        extensions: Dictionary of extension configurations (raw, not expanded)

    Returns:
        List of warning messages about missing dependencies
    """
    warnings = []

    # Filter enabled extensions (don't call expand_extensions to avoid recursion)
    enabled_extensions = {
        extension: config
        for extension, config in extensions.items()
        if config is not False
    }

    for extension, deps in LEGACY_EXTENSION_DEPENDENCIES.items():
        if extension in enabled_extensions:
            for dep in deps:
                if dep not in enabled_extensions:
                    warnings.append(
                        f"Extension '{extension}' typically requires '{dep}' to function properly. "
                        f"Consider adding '{dep}': True to your configuration."
                    )

    return warnings


def js_from_extensions(
    extensions: dict[str, Any],
) -> list[str]:
    """
    Get JavaScript modules required by the enabled extensions.

    Args:
        extensions: Dictionary of extension configurations

    Returns:
        List of JavaScript module URLs
    """
    expanded = set(expand_extensions(extensions))
    js_modules = {}

    extensions = getattr(settings, "DJANGO_PROSE_EDITOR_EXTENSIONS", [])
    for group in extensions:
        if (js := group.get("js")) and expanded & group["extensions"].keys():
            # str() resolves lazy strings such as ``static_lazy`` paths.
            js_modules.update((str(path), None) for path in js)

    return list(js_modules)


def allowlist_from_extensions(
    extensions: dict[str, Any],
) -> dict[str, Any]:
    """
    Generate HTML sanitization config from extension configuration.

    This function collects configuration from all extension processors into a unified
    configuration dictionary suitable for nh3 HTML sanitization.

    Each processor function should accept two arguments:
    1. extension_config: The extension-specific configuration
    2. shared_config: The shared configuration dictionary to update

    Processors should directly modify the shared_config dictionary with their
    required HTML elements, attributes, and other nh3 parameters.

    Args:
        extensions: Dictionary of extension configurations

    Returns:
        Dictionary with sanitization config
    """
    expanded = expand_extensions(extensions)

    # Initialize the combined configuration with empty sets
    nh3_config = {
        "tags": set(),
        "attributes": {},
    }

    extensions = getattr(settings, "DJANGO_PROSE_EDITOR_EXTENSIONS", [])
    processors = EXTENSION_MAPPING.copy()
    for group in extensions:
        processors |= group["extensions"]

    # Run the built-in StyleLoom processor last so tags that already allow
    # ``style`` from other extensions can keep that broader permission.
    # A custom processor registered as ``StyleLoom`` is not deferred.
    deferred_style_loom = []
    for extension, config in expanded.items():
        processor = processors[extension]
        if isinstance(processor, str):
            processor = processors[extension] = import_string(processor)
        if processor is process_style_loom:
            deferred_style_loom.append((processor, config))
            continue
        processor(config, nh3_config)

    unrestricted_style_tags = _tags_allowing_style(nh3_config)
    for processor, config in deferred_style_loom:
        processor(config, nh3_config)

    # nh3 panics when a tag's class attribute is both allowed outright and
    # restricted to some values. Allowing it outright already covers them.
    if allowed_classes := nh3_config.get("allowed_classes"):
        for tag, attributes in nh3_config["attributes"].items():
            if "class" in attributes:
                allowed_classes.pop(tag, None)

    finalize_style_loom_styles(nh3_config, unrestricted_style_tags)

    return nh3_config
