"""Draws the first page of a PDF as a small picture. Runs as its own small program (see previews.py):

    python -m app.services.pdf_page <the pdf> <the picture to write>

The PDF comes from a user, so it can be broken or made to be slow. Here it can only stop this program, not the server.
"""
import sys

import pypdfium2 as pdfium

WIDTH, HEIGHT = 480, 680  # the biggest picture; a page keeps its shape


def draw(source: str, target: str) -> None:
    pdf = pdfium.PdfDocument(source)
    page = pdf[0]
    width, height = page.get_size()
    picture = page.render(scale=min(WIDTH / width, HEIGHT / height)).to_pil().convert("RGB")
    picture.save(target, "JPEG", quality=80, comment=str(len(pdf)).encode())  # the number of pages travels in the picture


if __name__ == "__main__":
    draw(sys.argv[1], sys.argv[2])
