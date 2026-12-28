import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

from safety import safe_markdown, safe_url


def test_outside_text_cannot_form_an_image_or_link():
    attack = "Fine ![x](https://bad.example/?d=secret) and [click][r]\n[r]: https://bad.example"
    cleaned = safe_markdown(attack)
    assert "[" not in cleaned and "]" not in cleaned


def test_only_https_links_are_kept_and_they_cannot_break_out():
    assert safe_url("javascript:alert(1)") == "" and safe_url(None) == ""
    assert safe_url("https://a.example/x?y=1") == "https://a.example/x?y=1"
    broken_out = safe_url("https://a.example/) ![x](https://bad.example")
    assert not any(c in broken_out for c in "()[] ")
