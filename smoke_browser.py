"""Offline smoke test, executed in the worker after installation."""

from unittest.mock import patch
import browsing


def smoke():
    def resource(url, deadline, origin):
        if url.endswith("app.js"):
            return (
                url,
                b"fetch('/news.json').then(r=>r.json()).then(x=>document.querySelector('main').textContent=x.text)",
            )
        if url.endswith("news.json"):
            return url, b'{"text":"Agent Farm browser test passed"}'
        raise ValueError("Unexpected URL")

    with patch("public_sources.fetch", side_effect=resource):
        text = browsing.render(
            "https://example.org/", b'<main></main><script src="/app.js"></script>'
        )
        if text != "Agent Farm browser test passed":
            raise RuntimeError("Unexpected browser output: " + text[:80])
        print(text)


if __name__ == "__main__":
    smoke()
