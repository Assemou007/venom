import pytest

from venom.tools.web import _extract_text, _validate_public_url


def test_extract_text_removes_scripts_and_keeps_paragraphs():
    html = "<h1>Titre</h1><script>alert('x')</script><p>Bonjour <b>Carlos</b>.</p>"
    text = _extract_text(html)
    assert "Titre" in text
    assert "Bonjour Carlos" in text
    assert "alert" not in text


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000",
        "http://localhost:11434",
        "http://192.168.1.10",
        "ftp://example.com",
    ],
)
def test_private_or_invalid_urls_are_rejected(url):
    with pytest.raises(ValueError):
        _validate_public_url(url)
