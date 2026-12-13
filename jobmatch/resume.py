"""Read an uploaded resume into text. The file and text are never stored."""
import io
import zipfile

from docx import Document
from pypdf import PdfReader


def read_resume(filename, data):
    name = (filename or "").lower()
    try:
        if name.endswith(".pdf"):
            pages = PdfReader(io.BytesIO(data)).pages[:6]
            return "\n".join(p.extract_text() or "" for p in pages)[:100_000]
        if name.endswith(".docx"):
            # refuse zip bombs before unpacking
            if sum(i.file_size for i in zipfile.ZipFile(io.BytesIO(data)).infolist()) > 20_000_000:
                raise ValueError("That file is too large.")
            doc = Document(io.BytesIO(data))
            lines = [p.text for p in doc.paragraphs]
            lines += [c.text for t in doc.tables for row in t.rows for c in row.cells]
            return "\n".join(lines)[:100_000]
        if name.endswith(".txt"):
            return data.decode("utf-8", "ignore")[:100_000]
    except ValueError:
        raise
    except Exception:
        raise ValueError("Could not read that file. Try another PDF, DOCX or TXT.")
    raise ValueError("Please upload a PDF, DOCX or TXT file.")
