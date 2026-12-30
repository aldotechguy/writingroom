import pytest

from writingroom.script_engine import ScriptParseError, diff_scripts, parse_fdx, parse_fountain

SAMPLE_FOUNTAIN = """Title: THE LAST DRAFT
Credit: Written by
Author: Ada Lovelace

INT. COFFEE SHOP - NIGHT

Rain lashes the window. MAYA (30s) stares at a blinking cursor.

MAYA
(whispering)
Just one good scene.

CUT TO:

EXT. STREET - NIGHT

Maya steps into the rain.
"""

SAMPLE_FDX = """<?xml version="1.0" encoding="UTF-8" standalone="no" ?>
<FinalDraft DocumentType="Script" Template="No" Version="5">
  <Content>
    <Paragraph Type="Scene Heading">
      <Text>INT. COFFEE SHOP - NIGHT</Text>
    </Paragraph>
    <Paragraph Type="Action">
      <Text>Rain lashes the window. MAYA (30s) stares at a blinking cursor.</Text>
    </Paragraph>
    <Paragraph Type="Character">
      <Text>MAYA</Text>
    </Paragraph>
    <Paragraph Type="Parenthetical">
      <Text>(whispering)</Text>
    </Paragraph>
    <Paragraph Type="Dialogue">
      <Text>Just one good scene.</Text>
    </Paragraph>
    <Paragraph Type="Transition">
      <Text>CUT TO:</Text>
    </Paragraph>
    <Paragraph Type="Scene Heading">
      <Text>EXT. STREET - NIGHT</Text>
    </Paragraph>
    <Paragraph Type="Action">
      <Text>Maya steps into the rain.</Text>
    </Paragraph>
  </Content>
</FinalDraft>
"""


def test_parse_fountain_extracts_title_and_scenes():
    parsed = parse_fountain(SAMPLE_FOUNTAIN)
    assert parsed["title_page"]["Title"] == "THE LAST DRAFT"
    assert parsed["title_page"]["Author"] == "Ada Lovelace"
    assert len(parsed["scenes"]) == 2

    scene_1 = parsed["scenes"][0]
    assert scene_1["heading"] == "INT. COFFEE SHOP - NIGHT"
    types = [el["type"] for el in scene_1["elements"]]
    assert types == ["action", "character", "parenthetical", "dialogue", "transition"]
    assert scene_1["elements"][1]["text"] == "MAYA"
    assert scene_1["elements"][3]["text"] == "Just one good scene."

    scene_2 = parsed["scenes"][1]
    assert scene_2["heading"] == "EXT. STREET - NIGHT"
    assert scene_2["elements"][0]["text"] == "Maya steps into the rain."


def test_parse_fdx_matches_canonical_scene_structure():
    parsed = parse_fdx(SAMPLE_FDX)
    assert len(parsed["scenes"]) == 2
    assert parsed["scenes"][0]["heading"] == "INT. COFFEE SHOP - NIGHT"
    assert parsed["scenes"][0]["elements"][0]["type"] == "action"
    assert parsed["scenes"][0]["elements"][2]["type"] == "parenthetical"
    assert parsed["scenes"][0]["elements"][3]["text"] == "Just one good scene."
    assert parsed["scenes"][1]["heading"] == "EXT. STREET - NIGHT"


def test_parse_invalid_fdx_raises_script_parse_error():
    with pytest.raises(ScriptParseError):
        parse_fdx("<not-valid-xml")


def test_diff_scripts_detects_added_modified_and_unchanged_scenes():
    v1 = parse_fountain(SAMPLE_FOUNTAIN)
    v2_text = """INT. COFFEE SHOP - NIGHT

Rain lashes the window. MAYA (30s) stares at a blinking cursor.

MAYA
(whispering)
Just one great scene.

CUT TO:

EXT. STREET - NIGHT

Maya steps into the rain.

INT. SUBWAY - NIGHT

Maya boards the train.
"""
    v2 = parse_fountain(v2_text)
    diff = diff_scripts(v1, v2)

    assert diff["summary"]["modified"] == 1
    assert diff["summary"]["unchanged"] == 1
    assert diff["summary"]["added"] == 1
    assert diff["summary"]["removed"] == 0

    assert diff["scenes"][0]["status"] == "modified"
    assert any(el.get("revised") is True for el in diff["scenes"][0]["elements"])
    assert diff["scenes"][1]["status"] == "unchanged"
    assert diff["scenes"][2]["status"] == "added"
