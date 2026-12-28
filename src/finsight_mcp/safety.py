"""Make model output and third-party text safe to show as Markdown.

Headlines and PDF text can carry instructions aimed at the model. A Markdown image in an answer
would be loaded by the browser at once and could send data to an outside server.
"""
from urllib.parse import quote


def safe_markdown(text) -> str:
    """Without square brackets, Markdown cannot form a link or an image."""
    return str(text).replace("[", "(").replace("]", ")")


def safe_url(link) -> str:
    """An https address that cannot break out of a Markdown link, or an empty string."""
    link = link or ""
    return quote(link, safe=":/?&=%#-._~+,;@") if link.startswith("https://") else ""
