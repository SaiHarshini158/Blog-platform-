import hmac
import html
import math
import os
import re
import secrets
import uuid
from urllib.parse import urljoin, urlparse

from flask import current_app, request, session
from markupsafe import Markup
from sqlalchemy import select
from werkzeug.utils import secure_filename

from app.extensions import db


AVATAR_PALETTE = [
    "#2b59c3",
    "#0f766e",
    "#b45309",
    "#9f1239",
    "#4338ca",
    "#15803d",
    "#7c2d12",
    "#0369a1",
]


def slugify(value: str, max_length: int = 80) -> str:
    value = value.lower().strip()
    value = re.sub(r"[^\w\s-]", "", value)
    value = re.sub(r"[\s_-]+", "-", value).strip("-")
    if not value:
        return "post"
    return value[:max_length].rstrip("-") or "post"


def generate_unique_slug(model, title: str, exclude_id: int | None = None) -> str:
    base = slugify(title, max_length=160)
    candidate = base
    counter = 2
    while True:
        stmt = select(model).where(model.slug == candidate)
        if exclude_id is not None:
            stmt = stmt.where(model.id != exclude_id)
        if db.session.scalar(stmt) is None:
            return candidate
        candidate = f"{base}-{counter}"
        counter += 1


def estimate_reading_time(text: str) -> int:
    words = len(re.findall(r"\w+", text or ""))
    return max(1, math.ceil(words / 200))


def generate_csrf_token() -> str:
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(32)
    return session["_csrf_token"]


def validate_csrf_token() -> bool:
    session_token = session.get("_csrf_token")
    submitted_token = (
        request.form.get("csrf_token")
        or request.headers.get("X-CSRFToken")
        or request.headers.get("X-CSRF-Token")
    )
    if not session_token or not submitted_token:
        return False
    return hmac.compare_digest(session_token, submitted_token)


def is_safe_url(target: str) -> bool:
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


def is_safe_href(url: str, allow_relative: bool = True) -> bool:
    url = url.strip()
    if not url:
        return False
    if allow_relative and url.startswith("/") and not url.startswith("//"):
        return True
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def save_uploaded_image(file_storage) -> str | None:
    if not file_storage or not file_storage.filename:
        return None
    filename = secure_filename(file_storage.filename)
    if "." not in filename:
        return None
    ext = filename.rsplit(".", 1)[1].lower()
    allowed = current_app.config["ALLOWED_IMAGE_EXTENSIONS"]
    if ext not in allowed:
        raise ValueError(f"Unsupported image format '.{ext}'. Allowed: {', '.join(sorted(allowed))}.")

    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex[:12]}.{ext}"
    dest = os.path.join(upload_dir, unique_name)
    file_storage.save(dest)
    return f"/static/uploads/{unique_name}"


def _format_inline(text: str) -> str:
    code_spans: list[str] = []

    def _store_code(match: re.Match) -> str:
        code_html = f"<code>{html.escape(match.group(1))}</code>"
        code_spans.append(code_html)
        return f"\x00CODE{len(code_spans) - 1}\x00"

    escaped = html.escape(text, quote=True)
    escaped = re.sub(r"`([^`]+)`", _store_code, escaped)

    # Images ![alt](url)
    def _replace_image(match: re.Match) -> str:
        alt_text = match.group(1)
        raw_url = html.unescape(match.group(2)).strip()
        if not is_safe_href(raw_url, allow_relative=True):
            return match.group(0)
        safe_url = html.escape(raw_url, quote=True)
        return f'<img src="{safe_url}" alt="{alt_text}" loading="lazy">'

    escaped = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", _replace_image, escaped)

    # Links [label](url)
    def _replace_link(match: re.Match) -> str:
        label = match.group(1)
        raw_url = html.unescape(match.group(2)).strip()
        if not is_safe_href(raw_url, allow_relative=True):
            return label
        safe_url = html.escape(raw_url, quote=True)
        attrs = ' target="_blank" rel="noopener noreferrer"' if raw_url.startswith("http") else ""
        return f'<a href="{safe_url}"{attrs}>{label}</a>'

    escaped = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", _replace_link, escaped)

    # Bold, italic, strikethrough
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"__(.+?)__", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"~~(.+?)~~", r"<del>\1</del>", escaped)
    escaped = re.sub(r"(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<em>\1</em>", escaped)
    escaped = re.sub(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", r"<em>\1</em>", escaped)

    for idx, code_html in enumerate(code_spans):
        escaped = escaped.replace(f"\x00CODE{idx}\x00", code_html)
    return escaped


def render_markdown(markdown_text: str) -> Markup:
    """Render Markdown safely to HTML, escaping any raw HTML."""
    if not markdown_text:
        return Markup("")

    lines = markdown_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Fenced code block
        fence_match = re.match(r"^```([a-zA-Z0-9_+-]*)\s*$", stripped)
        if fence_match:
            lang = fence_match.group(1)
            i += 1
            code_lines: list[str] = []
            while i < n and not re.match(r"^```\s*$", lines[i].strip()):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            lang_attr = f' class="language-{html.escape(lang, quote=True)}"' if lang else ""
            code_body = html.escape("\n".join(code_lines))
            out.append(f"<pre><code{lang_attr}>{code_body}</code></pre>")
            continue

        # Horizontal rule
        if re.match(r"^(?:-{3,}|\*{3,}|_{3,})$", stripped):
            out.append("<hr>")
            i += 1
            continue

        # Heading
        heading_match = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if heading_match:
            level = len(heading_match.group(1))
            content = _format_inline(heading_match.group(2).strip())
            out.append(f"<h{level}>{content}</h{level}>")
            i += 1
            continue

        # Blockquote
        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                quote_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            quote_html = "<br>".join(_format_inline(q) for q in quote_lines if q)
            out.append(f"<blockquote><p>{quote_html}</p></blockquote>")
            continue

        # Unordered list
        if re.match(r"^[-*+]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^\s*[-*+]\s+", lines[i]):
                item_text = re.sub(r"^\s*[-*+]\s+", "", lines[i])
                items.append(f"<li>{_format_inline(item_text.strip())}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue

        # Ordered list
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\s*\d+\.\s+", lines[i]):
                item_text = re.sub(r"^\s*\d+\.\s+", "", lines[i])
                items.append(f"<li>{_format_inline(item_text.strip())}</li>")
                i += 1
            out.append("<ol>" + "".join(items) + "</ol>")
            continue

        # Paragraph
        para_lines: list[str] = []
        while i < n:
            cur = lines[i].strip()
            if (
                not cur
                or cur.startswith("```")
                or cur.startswith(">")
                or re.match(r"^#{1,6}\s+", cur)
                or re.match(r"^(?:-{3,}|\*{3,}|_{3,})$", cur)
                or re.match(r"^[-*+]\s+", cur)
                or re.match(r"^\d+\.\s+", cur)
            ):
                break
            para_lines.append(_format_inline(cur))
            i += 1
        if para_lines:
            out.append(f"<p>{'<br>'.join(para_lines)}</p>")

    return Markup("\n".join(out))
