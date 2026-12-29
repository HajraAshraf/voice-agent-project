"""Small PDFs made on the fly for the tests."""

from fpdf import FPDF


def make_pdf(*pages: str, title: str | None = None) -> bytes:
    """A PDF with one page per argument. An empty string makes a page with no text."""
    pdf = FPDF()
    if title:
        pdf.set_title(title)
    pdf.set_font("Helvetica", size=11)
    for text in pages:
        pdf.add_page()
        if text:
            pdf.multi_cell(0, 6, text)
    return bytes(pdf.output())
