import "./editor.css"
import "./dialog.css"
import "./fullscreen.css"
import "./menu.css"

export * from "@tiptap/core"
export { Blockquote } from "@tiptap/extension-blockquote"
export { Bold } from "@tiptap/extension-bold"
export { BubbleMenu } from "@tiptap/extension-bubble-menu"
export { Color } from "@tiptap/extension-color"
export { Document } from "@tiptap/extension-document"
export { HardBreak } from "@tiptap/extension-hard-break"
export { Heading } from "@tiptap/extension-heading"
export { Highlight } from "@tiptap/extension-highlight"
export { HorizontalRule } from "@tiptap/extension-horizontal-rule"
export { InvisibleCharacters } from "@tiptap/extension-invisible-characters"
export { Italic } from "@tiptap/extension-italic"
export { BulletList, ListItem } from "@tiptap/extension-list"
export { Paragraph } from "@tiptap/extension-paragraph"
export { Strike } from "@tiptap/extension-strike"
export { Subscript } from "@tiptap/extension-subscript"
export { Superscript } from "@tiptap/extension-superscript"
export { TableCell, TableHeader, TableRow } from "@tiptap/extension-table"
export { Text } from "@tiptap/extension-text"
export { TextAlign } from "@tiptap/extension-text-align"
export { TextStyle } from "@tiptap/extension-text-style"
export { Underline } from "@tiptap/extension-underline"
export {
  Dropcursor,
  Gapcursor,
  Placeholder,
  TrailingNode,
} from "@tiptap/extensions"
export { Plugin } from "@tiptap/pm/state"
export { ClassLoom } from "./classloom.js"
export { Code } from "./code.js"
export { CodeBlock } from "./codeblock.js"
export { Caption, Figure } from "./figure.js"
export { Fullscreen } from "./fullscreen.js"
export * from "./history.js"
export { HTML } from "./html.js"
export { Image } from "./image.js"
export { Link } from "./link.js"
export * from "./menu.js"
export { NodeClass } from "./nodeClass.js"
export { NoSpellCheck } from "./nospellcheck.js"
export { OrderedList } from "./orderedList.js"
export * as pm from "./pm.js"
export { SpecialCharacters, Typographic } from "./specialcharacters.js"
export { StyleLoom } from "./styleloom.js"
export { Table } from "./table.js"
export { TextClass } from "./textClass.js"
export * from "./utils.js"

import { Editor } from "@tiptap/core"
import { crel } from "./utils.js"

function actuallyEmpty(html) {
  const re = /^<(\w+)(\s[^>]*)?><\/\1>$/i
  return re.test(html) ? "" : html
}

export function createTextareaEditor(textarea, extensions) {
  const disabled = textarea.hasAttribute("disabled")

  const element = crel("div", {
    className: `prose-editor ${disabled ? "disabled" : ""}`,
  })
  textarea.before(element)
  element.append(textarea)

  const editor = new Editor({
    element,
    editable: !disabled,
    extensions,
    content: textarea.value,
    onUpdate({ editor }) {
      textarea.value = actuallyEmpty(editor.getHTML())
      textarea.dispatchEvent(new Event("input", { bubbles: true }))
    },
    onDestroy() {
      element.before(textarea)
      element.remove()
    },
  })

  return editor
}

/*
 * Creates editors for all textareas matching the selector, now and when
 * Django admin inlines add more. Editors are created when their textarea
 * comes near the viewport or receives focus: pages with dozens of editors
 * otherwise spend seconds creating editors nobody looks at. Textareas without
 * an editor still submit their value. Pass `{ lazy: false }` to create all
 * editors immediately.
 */
export function initializeEditors(create, selector, { lazy = true } = {}) {
  const pending = new WeakSet()
  const observer =
    lazy && "IntersectionObserver" in window
      ? new IntersectionObserver(
          (entries) => {
            for (const entry of entries) {
              if (entry.isIntersecting) createEditor(entry.target)
            }
          },
          // Start one viewport height early so that editors are usually
          // ready before they scroll into view.
          { rootMargin: "100% 0px" },
        )
      : null

  function createEditor(el) {
    if (!pending.has(el)) return null
    pending.delete(el)
    observer?.unobserve(el)
    return create(el)
  }

  function initializeEditor(container) {
    for (const el of container.querySelectorAll(selector)) {
      if (el.id.includes("__prefix__") || pending.has(el)) continue
      pending.add(el)
      if (observer) {
        observer.observe(el)
      } else {
        create(el)
      }
    }
  }

  if (observer) {
    document.addEventListener("focusin", async (e) => {
      if (!pending.has(e.target)) return
      const editor = await createEditor(e.target)
      editor?.commands.focus()
    })
  }

  function initializeInlines() {
    let o
    if ((o = window.django) && (o = o.jQuery)) {
      o(document).on("formset:added", (e) => {
        initializeEditor(e.target)
      })
    }
  }

  initializeEditor(document)
  initializeInlines()
}
