"""Build the sample policy PDFs from the Markdown next to them: `uv run python -m
app.knowledge.make_samples`. Only needed after editing a .md file; the PDFs are committed.

The PDFs are what the agent really reads, the same way it reads a PDF uploaded on the admin
page. A line of `===PAGE===` starts a new page, so search results can name the page.
"""

from datetime import UTC, datetime
from pathlib import Path

from fpdf import FPDF

SAMPLES = Path(__file__).parent / "samples"
PAGE_BREAK = "===PAGE==="


def build(source: Path) -> Path:
    text = source.read_text()
    title = next(line[2:] for line in text.splitlines() if line.startswith("# "))
    pdf = FPDF(format="A4")
    pdf.set_title(title)
    pdf.set_author("Meridian Store")
    # A fixed date keeps rebuilt PDFs byte-identical, so their hash (and the database) don't change.
    pdf.set_creation_date(datetime(2026, 12, 1, tzinfo=UTC))
    pdf.set_margins(20, 20, 20)
    for page in text.split(PAGE_BREAK):
        pdf.add_page()
        for line in page.strip().splitlines():
            if line.startswith("# "):
                pdf.set_font("Helvetica", "B", 18)
                pdf.multi_cell(0, 10, line[2:], new_x="LMARGIN", new_y="NEXT")
                pdf.ln(2)
            elif line.startswith("## "):
                pdf.ln(3)
                pdf.set_font("Helvetica", "B", 13)
                pdf.multi_cell(0, 8, line[3:], new_x="LMARGIN", new_y="NEXT")
            elif line.strip():
                pdf.set_font("Helvetica", "", 11)
                pdf.multi_cell(0, 6, line, new_x="LMARGIN", new_y="NEXT")
                pdf.ln(2)
    target = source.with_suffix(".pdf")
    pdf.output(str(target))
    return target


if __name__ == "__main__":
    for source in sorted(SAMPLES.glob("*.md")):
        print(f"built {build(source).name}")
