import pytest

from app.services.safe_http import validate_public_http_url


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/feed.xml",
        "http://127.0.0.1/admin",
        "http://localhost:8000/",
        "http://user:password@example.com/",
        "http://example.com:8080/",
    ],
)
def test_source_url_requires_valid_public_http_shape(url):
    with pytest.raises(ValueError):
        validate_public_http_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/article",
        "http://example.com:80/feed.xml",
    ],
)
def test_source_url_allows_standard_http_destinations(url):
    validate_public_http_url(url)
