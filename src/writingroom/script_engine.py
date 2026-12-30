import difflib
import re
import xml.etree.ElementTree as ET
from typing import Any


class ScriptParseError(ValueError):
    """Raised when a screenplay file cannot be parsed."""


_SCENE_HEADING_RE = re.compile(
    r"^(?:INT\.|EXT\.|INT\./EXT\.|I/E\.|EST\.)\s+.+$",
    re.IGNORECASE,
)
_TITLE_KEY_RE = re.compile(r"^([A-Za-z][A-Za-z0-9 _-]{0,30}):\s*(.*)$")


def _is_scene_heading(line: str) -> bool:
    stripped = line.strip()
    if stripped.startswith(".") and len(stripped) > 1 and not stripped.startswith(".."):
        return True
    return bool(_SCENE_HEADING_RE.match(stripped))


def _is_transition(line: str) -> bool:
    stripped = line.strip()
    if stripped.startswith(">") and not stripped.endswith("<"):
        return True
    return stripped.isupper() and (stripped.endswith("TO:") or stripped in {"FADE OUT.", "FADE IN:"})


def _is_character_cue(line: str) -> bool:
    stripped = line.strip()
    if not stripped or _is_scene_heading(stripped) or _is_transition(stripped):
        return False
    # Strip trailing (V.O.), (O.S.), (CONT'D) etc. before checking uppercase
    base = re.sub(r"\s*\([^)]+\)\s*$", "", stripped).strip()
    return bool(base) and base == base.upper() and any(c.isalpha() for c in base)


def parse_fountain(text: str) -> dict[str, Any]:
    if not text or not text.strip():
        raise ScriptParseError("Empty Fountain script")

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    title_page: dict[str, str] = {}
    idx = 0

    # Parse optional leading title page block
    if lines and _TITLE_KEY_RE.match(lines[0]):
        while idx < len(lines) and lines[idx].strip() != "":
            match = _TITLE_KEY_RE.match(lines[idx])
            if match:
                title_page[match.group(1).strip()] = match.group(2).strip()
            idx += 1
        while idx < len(lines) and lines[idx].strip() == "":
            idx += 1

    scenes: list[dict[str, Any]] = []
    current_scene: dict[str, Any] | None = None
    in_dialogue = False
    prev_blank = True

    def ensure_scene(heading: str = "OPENING") -> dict[str, Any]:
        nonlocal current_scene
        if current_scene is None:
            current_scene = {
                "scene_number": len(scenes) + 1,
                "heading": heading,
                "elements": [],
            }
            scenes.append(current_scene)
        return current_scene

    for i in range(idx, len(lines)):
        raw = lines[i]
        stripped = raw.strip()

        if stripped == "":
            in_dialogue = False
            prev_blank = True
            continue

        if _is_scene_heading(stripped):
            heading = stripped[1:].strip() if stripped.startswith(".") else stripped
            current_scene = {
                "scene_number": len(scenes) + 1,
                "heading": heading,
                "elements": [],
            }
            scenes.append(current_scene)
            in_dialogue = False
            prev_blank = False
            continue

        scene = ensure_scene()

        if _is_transition(stripped):
            transition_text = stripped[1:].strip() if stripped.startswith(">") else stripped
            scene["elements"].append({"type": "transition", "text": transition_text})
            in_dialogue = False
        elif in_dialogue:
            if stripped.startswith("(") and stripped.endswith(")"):
                scene["elements"].append({"type": "parenthetical", "text": stripped})
            else:
                scene["elements"].append({"type": "dialogue", "text": stripped})
        elif prev_blank and _is_character_cue(stripped):
            # Look ahead: only treat as character cue if next non-empty line exists before blank
            has_next = i + 1 < len(lines) and lines[i + 1].strip() != ""
            if has_next:
                scene["elements"].append({"type": "character", "text": stripped})
                in_dialogue = True
            else:
                scene["elements"].append({"type": "action", "text": stripped})
        else:
            scene["elements"].append({"type": "action", "text": stripped})

        prev_blank = False

    if not scenes:
        raise ScriptParseError("No scenes or content found in Fountain script")

    return {"title_page": title_page, "scenes": scenes}


_FDX_TYPE_MAP = {
    "Action": "action",
    "Character": "character",
    "Parenthetical": "parenthetical",
    "Dialogue": "dialogue",
    "Transition": "transition",
}


def parse_fdx(xml_text: str) -> dict[str, Any]:
    if not xml_text or not xml_text.strip():
        raise ScriptParseError("Empty FDX script")

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ScriptParseError(f"Invalid FDX XML: {exc}") from exc

    if root.tag != "FinalDraft":
        raise ScriptParseError("Root element must be <FinalDraft>")

    content = root.find("Content")
    if content is None:
        raise ScriptParseError("Missing <Content> element in FDX")

    scenes: list[dict[str, Any]] = []
    current_scene: dict[str, Any] | None = None

    for para in content.findall("Paragraph"):
        para_type = para.attrib.get("Type", "Action")
        text_parts = [t.text for t in para.findall("Text") if t.text]
        text = "".join(text_parts).strip()
        if not text:
            continue

        if para_type == "Scene Heading":
            current_scene = {
                "scene_number": len(scenes) + 1,
                "heading": text,
                "elements": [],
            }
            scenes.append(current_scene)
        else:
            if current_scene is None:
                current_scene = {
                    "scene_number": len(scenes) + 1,
                    "heading": "OPENING",
                    "elements": [],
                }
                scenes.append(current_scene)
            el_type = _FDX_TYPE_MAP.get(para_type, "action")
            current_scene["elements"].append({"type": el_type, "text": text})

    if not scenes:
        raise ScriptParseError("No scenes found in FDX script")

    return {"title_page": {}, "scenes": scenes}


def _element_key(el: dict[str, Any]) -> tuple[str, str]:
    return (el.get("type", ""), el.get("text", ""))


def _diff_elements(
    prev_elements: list[dict[str, Any]], curr_elements: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], bool]:
    prev_keys = [_element_key(e) for e in prev_elements]
    curr_keys = [_element_key(e) for e in curr_elements]
    matcher = difflib.SequenceMatcher(None, prev_keys, curr_keys)

    result: list[dict[str, Any]] = []
    changed = False

    for tag, _i1, _i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for el in curr_elements[j1:j2]:
                result.append({**el, "revised": False})
        elif tag in ("replace", "insert"):
            changed = True
            for el in curr_elements[j1:j2]:
                result.append({**el, "revised": True})
        elif tag == "delete":
            changed = True

    return result, changed


def diff_scripts(prev_script: dict[str, Any], curr_script: dict[str, Any]) -> dict[str, Any]:
    prev_scenes = prev_script.get("scenes", [])
    curr_scenes = curr_script.get("scenes", [])

    prev_headings = [s["heading"] for s in prev_scenes]
    curr_headings = [s["heading"] for s in curr_scenes]
    matcher = difflib.SequenceMatcher(None, prev_headings, curr_headings)

    diff_scenes: list[dict[str, Any]] = []
    summary = {"added": 0, "modified": 0, "unchanged": 0, "removed": 0}

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for p_idx, c_idx in zip(range(i1, i2), range(j1, j2), strict=True):
                p_scene = prev_scenes[p_idx]
                c_scene = curr_scenes[c_idx]
                elements, changed = _diff_elements(p_scene["elements"], c_scene["elements"])
                status = "modified" if changed else "unchanged"
                summary[status] += 1
                diff_scenes.append(
                    {
                        "scene_number": c_scene["scene_number"],
                        "heading": c_scene["heading"],
                        "status": status,
                        "elements": elements,
                    }
                )
        elif tag == "insert":
            for c_scene in curr_scenes[j1:j2]:
                summary["added"] += 1
                diff_scenes.append(
                    {
                        "scene_number": c_scene["scene_number"],
                        "heading": c_scene["heading"],
                        "status": "added",
                        "elements": [{**el, "revised": True} for el in c_scene["elements"]],
                    }
                )
        elif tag == "delete":
            summary["removed"] += i2 - i1
        elif tag == "replace":
            # Pair overlapping positions as modified, extras as added/removed
            overlap = min(i2 - i1, j2 - j1)
            for offset in range(overlap):
                p_scene = prev_scenes[i1 + offset]
                c_scene = curr_scenes[j1 + offset]
                elements, _ = _diff_elements(p_scene["elements"], c_scene["elements"])
                summary["modified"] += 1
                diff_scenes.append(
                    {
                        "scene_number": c_scene["scene_number"],
                        "heading": c_scene["heading"],
                        "status": "modified",
                        "elements": elements,
                    }
                )
            for c_scene in curr_scenes[j1 + overlap : j2]:
                summary["added"] += 1
                diff_scenes.append(
                    {
                        "scene_number": c_scene["scene_number"],
                        "heading": c_scene["heading"],
                        "status": "added",
                        "elements": [{**el, "revised": True} for el in c_scene["elements"]],
                    }
                )
            if (i2 - i1) > overlap:
                summary["removed"] += (i2 - i1) - overlap

    return {"summary": summary, "scenes": diff_scenes}
