"""QWeb XML template parser."""

from __future__ import annotations

import re
from xml.etree import ElementTree as ET

from ..models import QwebFileInfo


def parse_qweb_file(path: str, content: str) -> QwebFileInfo:
    """Parse a QWeb XML template file and extract structural information."""
    info = QwebFileInfo(path=path, raw_content=content)

    # Try to parse as XML
    try:
        # Wrap in root if needed (QWeb files may have multiple <t> roots)
        wrapped = content
        if not content.strip().startswith("<?xml"):
            wrapped = f"<templates>{content}</templates>"
        else:
            # Remove XML declaration for parsing
            wrapped = re.sub(r"<\?xml[^?]*\?>", "", content)
            wrapped = f"<templates>{wrapped}</templates>"

        root = ET.fromstring(wrapped)
        _walk_tree(root, info)
    except ET.ParseError:
        # Fallback: regex-based detection
        _regex_fallback(content, info)

    return info


def _walk_tree(element: ET.Element, info: QwebFileInfo) -> None:
    """Walk the XML tree to extract QWeb information."""
    # Check for template names
    tag = _local_name(element.tag)
    if tag == "t" and element.get("t-name"):
        info.template_names.append(element.get("t-name", ""))

    # Check for t-widget usage
    if element.get("t-widget"):
        info.has_t_widget = True

    # Check for t-raw usage
    if element.get("t-raw"):
        info.has_t_raw = True

    # Check for widget.property patterns in attributes
    for attr_val in element.attrib.values():
        if "widget." in attr_val:
            info.has_widget_props = True
            break

    # Check text content
    if element.text and "widget." in element.text:
        info.has_widget_props = True

    for child in element:
        _walk_tree(child, info)


def _local_name(tag: str) -> str:
    """Strip namespace from tag name."""
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _regex_fallback(content: str, info: QwebFileInfo) -> None:
    """Regex-based fallback for malformed XML."""
    # Template names
    for match in re.finditer(r't-name=["\']([^"\']+)["\']', content):
        info.template_names.append(match.group(1))

    info.has_t_widget = "t-widget=" in content
    info.has_t_raw = "t-raw=" in content
    info.has_widget_props = "widget." in content
