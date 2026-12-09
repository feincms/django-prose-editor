from django.db import models

from django_prose_editor.fields import ProseEditorField
from django_prose_editor.sanitized import SanitizedProseEditorField


class ProseEditorModel(models.Model):
    description = ProseEditorField()

    def __str__(self):
        return self.description


class SanitizedProseEditorModel(models.Model):
    description = SanitizedProseEditorField()

    def __str__(self):
        return self.description


class TableProseEditorModel(models.Model):
    description = ProseEditorField(
        config={
            "types": [
                "Blockquote",
                "Bold",
                "BulletList",
                "Heading",
                "HorizontalRule",
                "Italic",
                "Link",
                "ListItem",
                "OrderedList",
                "Strike",
                "Subscript",
                "Superscript",
                "Underline",
                "Table",
                "TableRow",
                "TableHeader",
                "TableCell",
            ],
            "history": True,
            "html": True,
            "typographic": True,
        }
    )

    def __str__(self):
        return self.description


class TableWrapperProseEditorModel(models.Model):
    description = ProseEditorField(
        config={
            "extensions": {
                "Table": {"renderWrapper": True},
                "TableRow": True,
                "TableHeader": True,
                "TableCell": True,
            }
        },
    )

    def __str__(self):
        return self.description


class ConfigurableProseEditorModel(models.Model):
    description = ProseEditorField(
        config={
            "extensions": {
                "Bold": True,
                "Italic": True,
                "Table": True,
                "TableRow": True,
                "TableHeader": True,
                "TableCell": True,
                "Heading": {"levels": [1, 2, 3]},  # Limit to h1, h2, h3
                "BlueBold": True,
                "HTML": True,
                "SpecialCharacters": True,
                "CodeBlock": True,
                "BulletList": True,
                "OrderedList": True,
                "ListItem": True,
                "TextClass": {"cssClasses": ["highlight"]},
                "NodeClass": {
                    "cssClasses": {
                        "paragraph": ["highlight"],
                        "bold": ["emphasis", "important"],
                    }
                },
            }
        },
        sanitize=True,
    )

    def __str__(self):
        return self.description


class ClassLoomProseEditorModel(models.Model):
    description = ProseEditorField(
        config={
            "extensions": {
                "Bold": True,
                "Italic": True,
                "Table": True,
                "TableRow": True,
                "TableHeader": True,
                "TableCell": True,
                "ClassLoom": {
                    "groups": {
                        "paragraphColors": {
                            "title": "Color",
                            "type": "paragraph",
                            "classes": [
                                {"className": "color-red", "title": "Red"},
                                {"className": "color-blue", "title": "Blue"},
                                {"className": "color-green", "title": "Green"},
                            ],
                        },
                        "tableLayout": {
                            "title": "Table layout",
                            "type": "table",
                            "combinable": True,
                            "classes": [
                                {"className": "table--auto", "title": "Auto layout"},
                                {
                                    "className": "table--no-borders",
                                    "title": "No borders",
                                },
                            ],
                        },
                    },
                },
                "Menu": {
                    "groups": [
                        {"group": "classLoom:paragraphColors"},
                        {"group": "table"},
                        {"group": "classLoom:tableLayout"},
                        {"group": "history"},
                    ],
                },
            }
        }
    )

    def __str__(self):
        return self.description


class FigureProseEditorModel(models.Model):
    description = ProseEditorField(
        extensions={
            "Figure": {
                "pickerUrl": "/admin/cabinet/file/",
            },
            "Caption": True,
            "Image": True,
        }
    )

    def __str__(self):
        return self.description


class StyleLoomProseEditorModel(models.Model):
    description = ProseEditorField(
        config={
            "extensions": {
                "TextStyle": True,
                "StyleLoom": {
                    "contexts": {
                        "block": {
                            "title": "Block styles",
                            "groups": "marks",
                            "types": ["paragraph"],
                        },
                        "styles": {
                            "title": "Text styles",
                            "groups": "marks",
                        },
                    },
                    "properties": {
                        "font-size": {"title": "Font size", "types": ["textStyle"]},
                        "max-width": {"title": "Max width", "types": ["paragraph"]},
                    },
                },
            }
        }
    )

    def __str__(self):
        return self.description


class InlineParentModel(models.Model):
    name = models.CharField(max_length=100)

    def __str__(self):
        return self.name


class InlineProseEditorModel(models.Model):
    parent = models.ForeignKey(InlineParentModel, on_delete=models.CASCADE)
    description = ProseEditorField()

    def __str__(self):
        return self.description
