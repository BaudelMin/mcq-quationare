"""Jinja2 environment used by the site's templates."""
from django.conf import settings
from django.contrib import messages
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
import re

from jinja2 import Environment
from markupsafe import Markup, escape


def url(name, *args, **kwargs):
    return reverse(name, args=args or None, kwargs=kwargs or None)


def localtime(value, fmt="%Y-%m-%d %H:%M"):
    if not value:
        return ""
    return timezone.localtime(value).strftime(fmt)


def score(value):
    """Format a score: 12.0 -> '12', 11.6 -> '11.6'."""
    value = round(float(value or 0), 2)
    return f"{value:g}"


_CODE_BLOCK = re.compile(r"```\n?(.*?)\n?```", re.S)
_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_SUP = re.compile(r"\^\{([^{}]*)\}")
_SUB = re.compile(r"_\{([^{}]*)\}")


def rich(text):
    """Escape question text, then render the importer's light markup as HTML."""
    html = str(escape(text or ""))
    blocks = []

    def keep_block(m):
        blocks.append(f'<pre class="code"><code>{m.group(1)}</code></pre>')
        return f"\x00{len(blocks) - 1}\x00"

    html = _CODE_BLOCK.sub(keep_block, html)
    html = _INLINE_CODE.sub(r"<code>\1</code>", html)
    html = _SUP.sub(r"<sup>\1</sup>", html)
    html = _SUB.sub(r"<sub>\1</sub>", html)
    html = html.replace("\n", "<br>")
    html = re.sub(r"\x00(\d+)\x00", lambda m: blocks[int(m.group(1))], html)
    return Markup(html)


def environment(**options):
    options.setdefault("autoescape", True)
    env = Environment(**options)
    env.globals.update(
        {
            "static": static,
            "url": url,
            "get_messages": messages.get_messages,
            "settings": settings,
            "LETTERS": "ABCD",
        }
    )
    env.filters.update({"localtime": localtime, "score": score, "rich": rich})
    return env
