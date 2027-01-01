"""Make real files: text, markdown, JSON, JSONL, CSV, HTML, Word, PDF and ZIP."""
import csv
import io
import json
import os
import textwrap
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from ..packbase import safe_path

NAME = "documents"
TOOLSET = "files"
DESCRIPTION = ('Create a real file. args: {"type": "txt|md|html|json|jsonl|csv|docx|pdf|zip", "name": "file '
               'name", "title": "optional", "content": "text; for csv/jsonl a list of rows", "files": '
               '["paths, only for zip"]}. Returns the saved path. Use docx for Bangla documents; pdf is '
               "English only.")
TYPES = ("txt", "md", "html", "json", "jsonl", "csv", "docx", "pdf", "zip")


def folder():
    for base in ("/sdcard/Download", os.path.expanduser("~/storage/downloads")):
        if os.path.isdir(base) and os.access(base, os.W_OK):
            return Path(base) / "AVA"
    return Path.home() / "ava_files"


def target(args):
    kind = str(args.get("type", "")).lower().strip(".")
    if kind not in TYPES:
        raise ValueError("type must be one of " + ", ".join(TYPES))
    name = os.path.basename(str(args.get("name") or "document")).strip(". ") or "document"
    if not name.lower().endswith("." + kind):
        name += "." + kind
    return kind, folder() / name


def docx_bytes(title, content):
    def para(text, size=None):
        props = '<w:rPr><w:b/><w:sz w:val="%d"/></w:rPr>' % size if size else ""
        return '<w:p><w:r>%s<w:t xml:space="preserve">%s</w:t></w:r></w:p>' % (props, escape(text))

    body = (para(title, 32) if title else "") + "".join(para(line) for line in content.split("\n"))
    parts = {
        "[Content_Types].xml": '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/></Relationships>',
        "word/document.xml": '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>%s</w:body></w:document>" % body,
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():
            z.writestr(name, text)
    return out.getvalue()


def pdf_bytes(title, content):
    text = (title + "\n\n" if title else "") + content
    try:
        text.encode("latin-1")
    except UnicodeEncodeError:
        raise ValueError("pdf supports English only here; make a docx for Bangla")
    lines = []
    for line in text.split("\n"):
        lines += textwrap.wrap(line, 90) or [""]
    pages = [lines[i:i + 50] for i in range(0, len(lines), 50)] or [[""]]
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for page in pages:
        rows = ["(%s) Tj T*" % s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for s in page]
        stream = "BT /F1 11 Tf 14 TL 50 790 Td\n%s\nET" % "\n".join(rows)
        number = len(objects) + 1
        kids.append("%d 0 R" % number)
        objects.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                       "/Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>" % (number + 1))
        objects.append("<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
    objects[1] = "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(kids), len(kids))
    out, places = "%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        places.append(len(out))
        out += "%d 0 obj\n%s\nendobj\n" % (number, body)
    start = len(out)
    out += "xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += "".join("%010d 00000 n \n" % p for p in places)
    out += "trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, start)
    return out.encode("latin-1")


def build(kind, args, cwd):
    title, content = str(args.get("title") or ""), args.get("content", "")
    if kind == "zip":
        files = args.get("files") or []
        if isinstance(files, str):
            files = [files]
        if not files:
            raise ValueError("give the file paths in 'files'")
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for item in files:
                path = safe_path(item, cwd)
                if not path.is_file():
                    raise ValueError("no such file: %s" % item)
                z.write(str(path), path.name)
        return out.getvalue()
    if content in ("", None, []):
        raise ValueError("missing 'content'")
    if kind == "jsonl":
        rows = content if isinstance(content, list) else str(content).strip().split("\n")
        lines = [json.dumps(json.loads(r) if isinstance(r, str) else r, ensure_ascii=False) for r in rows]
        return ("\n".join(lines) + "\n").encode("utf-8")
    if kind == "json":
        value = json.loads(content) if isinstance(content, str) else content
        return json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")
    if kind == "csv" and isinstance(content, list):
        out = io.StringIO()
        writer = csv.writer(out)
        for row in content:
            writer.writerow(row if isinstance(row, list) else [row])
        return out.getvalue().encode("utf-8-sig")
    if not isinstance(content, str):
        content = json.dumps(content, ensure_ascii=False, indent=2)
    if kind == "docx":
        return docx_bytes(title, content)
    if kind == "pdf":
        return pdf_bytes(title, content)
    if kind == "html" and "<html" not in content.lower():
        content = ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                   "<title>%s</title><body><h1>%s</h1><pre style='white-space:pre-wrap'>%s</pre>"
                   % (escape(title), escape(title), escape(content)))
    return content.encode("utf-8")


def check(args):
    try:
        _, path = target(args)
    except ValueError as e:
        return "deny", str(e)
    if path.exists():
        return "ask", "replaces an existing file"
    return "safe", "makes a new file in the AVA folder"


def summarize(args):
    return "%s %s" % (args.get("type"), args.get("name"))


def run(args, cwd=None):
    try:
        kind, path = target(args)
        data = build(kind, args, cwd)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    except (ValueError, OSError, TypeError) as e:
        return "ERROR: %s" % e
    return "saved: %s (%d bytes)" % (path, path.stat().st_size)
