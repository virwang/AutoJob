"""Read an uploaded resume into text. The file and text are never stored."""
import io
import unicodedata

from pypdf import PdfReader


def read_resume(filename, data):
    """PDF only. The extension and the file header must both say PDF."""
    if not (filename or "").lower().endswith(".pdf") or b"%PDF-" not in data[:1024]:
        raise ValueError("Please upload a PDF file.")
    try:
        pages = PdfReader(io.BytesIO(data)).pages[:6]
        text = "\n".join(p.extract_text() or "" for p in pages)[:100_000]
    except Exception:
        raise ValueError("Could not read that PDF. Try saving it as a new PDF.")
    text = unicodedata.normalize("NFKC", text)  # "ﬁ" and similar joined letters become plain ones
    if not text.strip():
        raise ValueError("No text found in that PDF. Scanned images are not supported.")
    return text
