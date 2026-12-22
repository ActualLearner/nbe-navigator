"""Lightweight in-house HTML to Markdown converter.

Replaces third-party markdownify dependency using BeautifulSoup and
Python standard library. Preserves headings, bold/italic formatting, links,
lists (including nested lists), code blocks, and tables.
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup, NavigableString, Tag


def html_to_markdown(html: str) -> str:  # noqa: C901  # baseline 2026-12; split when next changed
    """Convert an HTML string to clean GitHub-Flavored Markdown."""
    if not html or not html.strip():
        return ""

    soup = BeautifulSoup(html, "html.parser")

    # Remove non-content tags
    for tag in soup(["script", "style", "noscript", "svg", "meta", "link"]):
        tag.decompose()

    # Pre-formatted blocks placeholder to protect code blocks and indentation
    code_blocks: list[str] = []
    for pre in soup.find_all("pre"):
        code_text = pre.get_text()
        idx = len(code_blocks)
        code_blocks.append(f"\n\n```\n{code_text.strip()}\n```\n\n")
        pre.replace_with(soup.new_string(f"___CODE_BLOCK_{idx}___"))

    def process_node(  # noqa: C901  # baseline 2026-12; split when next changed
        node, list_depth: int = 0, list_type: str | None = None, list_index: int = 1
    ) -> str:
        if isinstance(node, NavigableString):
            # In HTML, whitespace & newlines in text flow collapse to spaces
            return re.sub(r"[\r\n\t]+", " ", str(node))

        if not isinstance(node, Tag):
            return ""

        tag = node.name.lower()
        if tag in ("script", "style", "noscript", "svg", "meta", "link", "comments"):
            return ""

        if tag in ("h1", "h2", "h3", "h4", "h5", "h6") or tag == "head":
            if tag.startswith("h") and len(tag) == 2 and tag[1].isdigit():
                level = int(tag[1])
            elif tag == "head":
                rend = str(node.get("rend") or "")
                level = (
                    int(rend[1])
                    if rend.startswith("h") and len(rend) >= 2 and rend[1].isdigit()
                    else 1
                )
            else:
                level = 1
            inner = "".join(process_node(c, list_depth) for c in node.children).strip()
            hashes = "#" * level
            return f"\n\n{hashes} {inner}\n\n" if inner else ""

        if tag == "p":
            inner = "".join(process_node(c, list_depth) for c in node.children).strip()
            return f"\n\n{inner}\n\n" if inner else ""

        if tag == "br":
            return "\n"

        if tag == "hr":
            return "\n\n---\n\n"

        if tag in ("strong", "b"):
            inner = "".join(process_node(c, list_depth) for c in node.children).strip()
            return f"**{inner}**" if inner else ""

        if tag in ("em", "i"):
            inner = "".join(process_node(c, list_depth) for c in node.children).strip()
            return f"*{inner}*" if inner else ""

        if tag == "hi":
            rend = str(node.get("rend") or "").lower()
            inner = "".join(process_node(c, list_depth) for c in node.children).strip()
            if not inner:
                return ""
            if "b" in rend or "bold" in rend:
                return f"**{inner}**"
            if "i" in rend or "italic" in rend:
                return f"*{inner}*"
            return inner

        if tag == "code":
            inner = "".join(process_node(c, list_depth) for c in node.children).strip()
            return f"`{inner}`" if inner else ""

        if tag == "blockquote":
            inner = "".join(process_node(c, list_depth) for c in node.children).strip()
            if not inner:
                return ""
            quoted = "\n".join(f"> {line}" for line in inner.split("\n"))
            return f"\n\n{quoted}\n\n"

        if tag in ("a", "ref"):
            href = str(node.get("href") or node.get("target") or "").strip()
            inner = "".join(process_node(c, list_depth) for c in node.children).strip()
            if not inner:
                return ""
            return f"[{inner}]({href})" if href else inner

        if tag in ("ul", "ol", "list"):
            items = []
            idx = 1
            rend = str(node.get("rend") or "").lower()
            resolved_type = "ol" if (tag == "ol" or "ol" in rend) else "ul"
            for child in node.children:
                if isinstance(child, Tag) and child.name.lower() in ("li", "item"):
                    items.append(process_node(child, list_depth, resolved_type, idx))
                    idx += 1
            list_str = "".join(items)
            return f"\n\n{list_str}\n\n" if list_depth == 0 else list_str

        if tag in ("li", "item"):
            indent = "  " * list_depth
            prefix = f"{list_index}. " if list_type == "ol" else "- "
            inline_parts = []
            sublists = []
            for c in node.children:
                if isinstance(c, Tag) and c.name.lower() in ("ul", "ol", "list"):
                    sublists.append(process_node(c, list_depth + 1))
                else:
                    inline_parts.append(process_node(c, list_depth))
            text = " ".join("".join(inline_parts).split())
            res = f"{indent}{prefix}{text}\n"
            if sublists:
                res += "".join(sublists)
            return res

        if tag == "table":
            rows = []
            for tr in node.find_all(["tr", "row"]):
                cells = []
                for child in tr.children:
                    if isinstance(child, Tag) and child.name.lower() in (
                        "th",
                        "td",
                        "cell",
                    ):
                        # Process child nodes recursively so bold/italic/link
                        # formatting inside cells is preserved (get_text() would
                        # strip all markup).
                        cell_md = "".join(
                            process_node(c, list_depth) for c in child.children
                        ).strip()
                        # Collapse whitespace; escape | so it doesn't break the
                        # Markdown table column separator.
                        cell_md = " ".join(cell_md.split()).replace("|", "\\|")
                        cells.append(cell_md)
                if cells:
                    rows.append(cells)
            if not rows:
                return ""
            max_cols = max(len(r) for r in rows)
            normalized = [r + [""] * (max_cols - len(r)) for r in rows]
            header = normalized[0]
            sep = ["---"] * max_cols
            body = normalized[1:] if len(normalized) > 1 else []
            lines = ["| " + " | ".join(header) + " |", "| " + " | ".join(sep) + " |"]
            for row in body:
                lines.append("| " + " | ".join(row) + " |")
            return "\n\n" + "\n".join(lines) + "\n\n"

        # Default pass-through
        return "".join(
            process_node(c, list_depth, list_type, list_index) for c in node.children
        )

    res = process_node(soup)

    # Format lines preserving list indentation, table lines, and code block markers
    lines = []
    for line in res.split("\n"):
        stripped = line.strip()
        if stripped.startswith("___CODE_BLOCK_"):
            lines.append(stripped)
        elif stripped.startswith("|"):
            lines.append(stripped)
        elif line.startswith("  ") or line.startswith("    "):
            leading_spaces = len(line) - len(line.lstrip(" "))
            lines.append((" " * leading_spaces) + " ".join(line.split()))
        else:
            lines.append(" ".join(line.split()))

    res = "\n".join(lines)
    res = re.sub(r"\n{3,}", "\n\n", res)

    for idx, block in enumerate(code_blocks):
        res = res.replace(f"___CODE_BLOCK_{idx}___", block.strip())

    return res.strip()
