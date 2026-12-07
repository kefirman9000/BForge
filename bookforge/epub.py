"""Minimal, valid EPUB 3 writer for Kindle (KDP accepts EPUB uploads)."""
import datetime
import html
import uuid
import zipfile

from .typeset import paragraphs, smart_quotes

CSS = """body { font-family: serif; line-height: 1.45; margin: 0 5%; }
h1 { text-align: center; font-weight: normal; font-style: italic; margin: 2.5em 0 1.6em; font-size: 1.6em; }
p.num { text-align: center; letter-spacing: 0.3em; font-size: 0.8em; margin-top: 3em; text-indent: 0; }
p { text-indent: 1.4em; margin: 0; text-align: justify; }
p.first { text-indent: 0; }
p.brk { text-align: center; text-indent: 0; margin: 1em 0; }
.title { text-align: center; margin-top: 30%; }
.title h1 { font-style: normal; font-weight: bold; font-size: 2em; margin: 0 0 .5em; }
.title p, .copy p { text-indent: 0; text-align: center; }
.copy p { font-size: 0.8em; margin-bottom: 1em; }
img.cover { width: 100%; }
"""


def _xhtml(title, body):
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="en" xml:lang="en">
<head><meta charset="utf-8"/><title>{html.escape(title)}</title>
<link rel="stylesheet" type="text/css" href="style.css"/></head>
<body>
{body}
</body>
</html>"""


def build_epub(path, state, author, cover_jpg=None, numbered_chapters=True, language="en"):
    from .typeset import number_words
    b = state["bible"]
    title = b.get("title", "Untitled")
    uid = "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, title + (author or "")))
    now = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    files = []  # (id, href, media, content, in_spine)
    if cover_jpg:
        with open(cover_jpg, "rb") as f:
            files.append(("cover-image", "cover.jpg", "image/jpeg", f.read(), False))
        files.append(("cover", "cover.xhtml", "application/xhtml+xml",
                      _xhtml("Cover", '<div><img class="cover" src="cover.jpg" alt="Cover"/></div>'), True))
    tp = (f'<div class="title"><h1>{html.escape(title)}</h1>'
          + (f'<p><i>{html.escape(b.get("subtitle", ""))}</i></p>' if b.get("subtitle") else "")
          + f'<p>{html.escape(author or "")}</p></div>')
    files.append(("titlepage", "title.xhtml", "application/xhtml+xml", _xhtml(title, tp), True))
    year = datetime.date.today().year
    cp = (f'<div class="copy"><p>Copyright © {year} {html.escape(author or "the author")}. All rights reserved.</p>'
          "<p>This is a work of fiction. Names, characters, places and incidents are the products of the author's "
          "imagination or are used fictitiously.</p></div>")
    files.append(("copyright", "copyright.xhtml", "application/xhtml+xml", _xhtml("Copyright", cp), True))
    nav_items = []
    for i, ch in enumerate(state["chapters"]):
        parts = []
        if numbered_chapters:
            parts.append(f'<p class="num">CHAPTER {number_words(i + 1).upper()}</p>')
        parts.append(f"<h1>{html.escape(smart_quotes(ch['title']))}</h1>")
        first = True
        for p in paragraphs(ch["text"]):
            if set(p) <= set("*#~ •.-") and len(p) >= 3:
                parts.append('<p class="brk">*&#160;&#160;*&#160;&#160;*</p>')
                first = True
                continue
            cls = ' class="first"' if first else ""
            parts.append(f"<p{cls}>{html.escape(smart_quotes(p))}</p>")
            first = False
        href = f"chapter{i + 1:03d}.xhtml"
        files.append((f"ch{i + 1}", href, "application/xhtml+xml", _xhtml(ch["title"], "\n".join(parts)), True))
        nav_items.append((href, ch["title"]))
    nav = ('<nav epub:type="toc" id="toc"><h1>Contents</h1><ol>' +
           "".join(f'<li><a href="{h}">{html.escape(t)}</a></li>' for h, t in nav_items) + "</ol></nav>")
    files.append(("nav", "nav.xhtml", "application/xhtml+xml", _xhtml("Contents", nav), False))
    ncx_points = "".join(
        f'<navPoint id="np{i}" playOrder="{i}"><navLabel><text>{html.escape(t)}</text></navLabel>'
        f'<content src="{h}"/></navPoint>' for i, (h, t) in enumerate(nav_items, 1))
    ncx = f"""<?xml version="1.0" encoding="UTF-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head><meta name="dtb:uid" content="{uid}"/></head>
<docTitle><text>{html.escape(title)}</text></docTitle><navMap>{ncx_points}</navMap></ncx>"""
    files.append(("ncx", "toc.ncx", "application/x-dtbncx+xml", ncx, False))
    files.append(("css", "style.css", "text/css", CSS, False))

    manifest = []
    for fid, href, media, _, _ in files:
        props = ""
        if fid == "nav":
            props = ' properties="nav"'
        if fid == "cover-image":
            props = ' properties="cover-image"'
        manifest.append(f'<item id="{fid}" href="{href}" media-type="{media}"{props}/>')
    spine = "".join(f'<itemref idref="{fid}"/>' for fid, _, _, _, s in files if s)
    opf = f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="{language}">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="bookid">{uid}</dc:identifier>
<dc:title>{html.escape(title)}</dc:title>
<dc:creator>{html.escape(author or "Unknown")}</dc:creator>
<dc:language>{language}</dc:language>
<meta property="dcterms:modified">{now}</meta>
{'<meta name="cover" content="cover-image"/>' if cover_jpg else ''}
</metadata>
<manifest>{''.join(manifest)}</manifest>
<spine toc="ncx">{spine}</spine>
</package>"""
    container = """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", container, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
        for _, href, _, content, _ in files:
            z.writestr("OEBPS/" + href, content, compress_type=zipfile.ZIP_DEFLATED)
    return path
