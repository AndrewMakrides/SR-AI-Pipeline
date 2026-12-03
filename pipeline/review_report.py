"""Offline PDF comparison reports; annotations never modify parse artifacts."""
from __future__ import annotations

import html
from html.parser import HTMLParser
import json
from pathlib import Path

CHECKS = ('completeness', 'numbers', 'headers', 'caption_footnotes', 'continuity', 'provenance')


class _SafeTable(HTMLParser):
    """Preserve table semantics without allowing document scripts or remote assets."""
    allowed = {'table', 'thead', 'tbody', 'tfoot', 'tr', 'th', 'td', 'caption', 'p', 'br', 'b', 'strong', 'i', 'em', 'sup', 'sub'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.blocked = 0

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style'}:
            self.blocked += 1
        if self.blocked or tag not in self.allowed:
            return
        safe = ''
        for name, value in attrs:
            if name in {'rowspan', 'colspan'} and value and value.isdigit() and 0 < int(value) <= 10000:
                safe += f' {name}="{int(value)}"'
        self.out.append(f'<{tag}{safe}>')

    def handle_endtag(self, tag):
        if tag in {'script', 'style'}:
            self.blocked = max(0, self.blocked - 1)
            return
        if not self.blocked and tag in self.allowed and tag != 'br':
            self.out.append(f'</{tag}>')

    def handle_data(self, data):
        if not self.blocked:
            self.out.append(html.escape(data))


def safe_table_html(value: str) -> str:
    parser = _SafeTable()
    parser.feed(value)
    return ''.join(parser.out)


class _SafeMarkdown(_SafeTable):
    """Keep document formatting and local figures without active HTML."""
    allowed = _SafeTable.allowed | {'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
        'ul', 'ol', 'li', 'blockquote', 'pre', 'code', 'hr', 'a', 'img', 'del'}

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style'}:
            self.blocked += 1
        if self.blocked or tag not in self.allowed:
            return
        safe = []
        for name, value in attrs:
            if not value:
                continue
            if name in {'rowspan', 'colspan'} and tag in {'td', 'th'} and value.isdigit() and 0 < int(value) <= 10000:
                safe.append((name, str(int(value))))
            elif name == 'id' and tag == 'a':
                safe.append(('id', 'reading-' + value))
            elif name == 'href' and tag == 'a' and value.startswith('#'):
                safe.append(('href', '#reading-' + value[1:]))
            elif tag == 'img' and name == 'src':
                try:
                    _validate_image_path(value, 'figures')
                except ValueError:
                    continue
                safe.append(('src', value))
            elif tag == 'img' and name == 'alt':
                safe.append(('alt', value))
        if tag == 'img' and not any(name == 'src' for name, _ in safe):
            return
        attributes = ''.join(f' {name}="{html.escape(value, quote=True)}"' for name, value in safe)
        self.out.append(f'<{tag}{attributes}>')

    def handle_endtag(self, tag):
        if tag not in {'img', 'hr'}:
            super().handle_endtag(tag)


def render_document_markdown(value: str) -> str:
    import markdown
    parser = _SafeMarkdown()
    parser.feed(markdown.markdown(value, extensions=['tables', 'sane_lists']))
    return ''.join(parser.out)


def _validate_image_path(value: str, directory: str) -> None:
    image = Path(value)
    if "\\" in str(image) or image.is_absolute() or '..' in image.parts or ':' in str(image) or not image.parts or image.parts[0] != directory or image.suffix.lower() not in {'.png', '.jpg', '.jpeg'}:
        raise ValueError(f'Image must be a relative path within {directory}/')


def write_report(report_dir: Path, payload: dict) -> Path:
    """Compare original pages with formatted generated Markdown, offline."""
    from pipeline.storage import atomic_text

    report_dir = Path(report_dir)
    pages = []
    for page in payload['pages']:
        _validate_image_path(page['image'], 'pages')
        pages.append({'number': page['number'], 'image': page['image']})
    # Render the actual exports; retain their exact text for downloads.
    # Embedding text keeps file:// reports usable without fetch or a server.
    prepared = {
        'source_name': payload['source_name'],
        'pages': pages,
        'markdown': {name: (report_dir / name).read_text(encoding='utf-8')
                     for name in ('document.md', 'document.raw.md')},
    }
    prepared['rendered_markdown'] = {name: render_document_markdown(text)
                                     for name, text in prepared['markdown'].items()}
    assets = Path(__file__).with_name('report_assets')
    data = json.dumps(prepared, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    template = (assets / 'report.html').read_text()
    template = template.replace('__REPORT_STYLE__', (assets / 'report.css').read_text()).replace('__REPORT_SCRIPT__', (assets / 'report.js').read_text()).replace('__REPORT_DATA__', data)
    output = report_dir / 'report.html'
    atomic_text(output, template)
    return output
