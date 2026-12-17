import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx
import pytest

from earstuffing import library

BIB = """@ARTICLE{Schaffer2021-xy,
  title   = "Mapping the multiscale structure of biological systems",
  author  = "Schaffer, Leah V and Ideker, Trey",
  journal = "Cell Syst.",
  year    =  2021,
  doi     = "10.1016/j.cels.2021.05.012"
}

@INPROCEEDINGS{Sap2018-ab,
  title     = "{ATOMIC}: An Atlas of Machine Commonsense for {If-Then} Reasoning",
  author    = "Sap, Maarten and Le Bras, Ronan",
  booktitle = "AAAI",
  year      =  2018,
  file      = "All Papers/S/renamed by hand.pdf"
}

@ARTICLE{Nofile2020-zz,
  title  = "A paper with no PDF",
  author = "Nobody, A",
  year   = 2020
}

@MISC{UnknownUnknown-bi,
  title        = "A toolkit for exact quantitative science",
  howpublished = "\\url{https://example.org/toolkit.html}",
  note         = "Accessed: 2026-10-16"
}

@MISC{Escaped2026-ar,
  title        = "A page whose address BibTeX had to escape",
  author       = "{Some Group}",
  year         =  2026,
  howpublished = "\\url{https://example.org/namo/namo\\_ontology\\_manuscript?a=1\\&b=50\\%25}"
}

@MISC{Wrapped2026-zz,
  title        = "A page whose address BibTeX wrapped over two lines",
  howpublished = "\\url{https://example.org/a/very/long/path/that/bibtex/
                  wrapped/onto/a/second/line.html}"
}
"""


@pytest.fixture
def paperpile(tmp_path: Path) -> Path:
    root = tmp_path / "Paperpile"
    s = root / "All Papers" / "S"
    s.mkdir(parents=True)
    for name in [
        "Schaffer and Ideker 2021 - Mapping the multiscale structure of biological systems.pdf",
        "Sap et al. 2018 - ATOMIC - An Atlas of Machine Commonsense for If-Then Reasoning.pdf",
        "renamed by hand.pdf",
    ]:
        (s / name).write_bytes(b"%PDF-1.4")
    (root / "Listen.bib").write_text(BIB)
    return root


def test_read_bib(paperpile):
    entries = {e["key"]: e for e in library.read_bib(paperpile / "Listen.bib")}
    e = entries["Schaffer2021-xy"]
    assert e["slug"] == "schaffer2021-xy"
    assert e["authors"] == ["Leah V Schaffer", "Trey Ideker"]
    assert e["venue"] == "Cell Syst."
    assert e["year"] == "2021"
    assert entries["Sap2018-ab"]["title"] == "ATOMIC: An Atlas of Machine Commonsense for If-Then Reasoning"
    assert entries["Sap2018-ab"]["venue"] == "AAAI"
    assert e["type"] == "article" and not library.is_website(e)
    site = entries["UnknownUnknown-bi"]
    assert site["type"] == "misc" and site["authors"] == []
    assert site["url"] == "https://example.org/toolkit.html"
    assert library.is_website(site)


def test_read_bib_unescapes_urls(paperpile):
    """Paperpile escapes LaTeX specials inside \\url{}, which would otherwise 404."""
    entries = {e["key"]: e for e in library.read_bib(paperpile / "Listen.bib")}
    assert entries["Escaped2026-ar"]["url"] == (
        "https://example.org/namo/namo_ontology_manuscript?a=1&b=50%25"
    )
    assert entries["Wrapped2026-zz"]["url"] == (
        "https://example.org/a/very/long/path/that/bibtex/wrapped/onto/a/second/line.html"
    )


ARTICLE_HTML = """<html><head><title>Toolkit</title></head><body>
<nav><a href="/">Home</a> <a href="/about">About</a></nav>
<article><h1>A toolkit for exact quantitative science</h1>
<p>BootLoops is a pool of programs from mathematics, computer science and physics that an
agentic language model can operate and extend. Each program computes an exact answer.</p>
<p>The second paragraph explains how the programs are checked against known results, so that
the agent cannot claim success without a verified computation behind it.</p></article>
<footer>Copyright notice</footer></body></html>"""


@pytest.fixture
def site():
    """A real local HTTP server: /article.html serves a page, anything else is 404."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/article.html":
                self.send_error(404)
                return
            body = ARTICLE_HTML.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_fetch_page(site, tmp_path):
    text = library.fetch_page(f"{site}/article.html")
    assert text.startswith(f"Source: <{site}/article.html>\nRetrieved: ")
    assert "pool of programs from mathematics" in text and "checked against known results" in text
    assert "Copyright notice" not in text

    meta = {"slug": "site", "title": "Toolkit", "authors": [], "year": "", "venue": "", "doi": "",
            "url": f"{site}/article.html", "pdf": None}
    library.create_episode(tmp_path, meta)
    path = library.save_page(tmp_path, "site", text)
    assert path.name == library.PAGE and path.read_text() == text
    hub = library.write_hub(tmp_path, "site").read_text()
    assert f"[Web page](<{site}/article.html>) · [[episodes/site/page.md|Saved copy]]" in hub


def test_fetch_page_fails_loudly(site):
    with pytest.raises(httpx.HTTPStatusError):
        library.fetch_page(f"{site}/missing.html")


def test_find_pdf_by_title_and_file_field(paperpile):
    entries = {e["key"]: e for e in library.read_bib(paperpile / "Listen.bib")}
    pdfs = library.index_pdfs(paperpile)
    assert library.find_pdf(entries["Schaffer2021-xy"], paperpile, pdfs).name.startswith("Schaffer")
    assert library.find_pdf(entries["Sap2018-ab"], paperpile, pdfs).name == "renamed by hand.pdf"
    assert library.find_pdf(entries["Nofile2020-zz"], paperpile, pdfs) is None


def test_find_pdf_truncated_filename_title(paperpile):
    long_title = "A very long title that Paperpile will truncate when naming the file on disk"
    (paperpile / "All Papers" / "S" / "Smith 2020 - A very long title that Paperpile will.pdf").write_bytes(b"")
    entry = {"title": long_title, "file": ""}
    pdf = library.find_pdf(entry, paperpile, library.index_pdfs(paperpile))
    assert pdf.name == "Smith 2020 - A very long title that Paperpile will.pdf"


def test_find_pdf_middle_elided_filename_title(paperpile):
    title = (
        "A unified framework for rule learning: Integrating commonsense knowledge from "
        "LLMs with structured knowledge from knowledge graphs"
    )
    name = (
        "Hao et al. 2026 - A unified framework for rule learning - Integrating co ... "
        "e knowledge from LLMs with structured knowledge from knowledge graphs.pdf"
    )
    (paperpile / "All Papers" / "S" / name).write_bytes(b"")
    pdfs = library.index_pdfs(paperpile)
    assert library.find_pdf({"title": title, "file": ""}, paperpile, pdfs).name == name
    other = {"title": "A unified framework for something else entirely", "file": ""}
    assert library.find_pdf(other, paperpile, pdfs) is None


def test_episode_lifecycle(tmp_path):
    meta = {"slug": "x2020", "title": "T", "authors": [], "year": "", "venue": "", "doi": "", "url": ""}
    assert library.episode_status(tmp_path, "x2020") == "new"
    d = library.create_episode(tmp_path, meta)
    assert library.read_meta(tmp_path, "x2020")["number"] == 1
    library.create_episode(tmp_path, {**meta, "slug": "y2021"})
    assert library.read_meta(tmp_path, "y2021")["number"] == 2
    assert library.episode_status(tmp_path, "x2020") == "needs_script"
    with pytest.raises(FileExistsError):
        library.create_episode(tmp_path, meta)
    (d / library.SCRIPT).write_text("Hello.")
    (d / library.SUMMARY).write_text("Summary.")
    assert library.episode_status(tmp_path, "x2020") == "needs_audio"
    assert library.rendered_episodes(tmp_path) == []
    library.update_meta(tmp_path, "x2020", rendered_at="2026-10-11T12:00:00+00:00")
    # Rendered is recorded in meta.json; no local audio is kept.
    assert library.episode_status(tmp_path, "x2020") == "rendered"
    assert [m["slug"] for m in library.rendered_episodes(tmp_path)] == ["x2020"]


def test_hub_name_is_obsidian_safe():
    # The name is exactly what [[Paper N]] links resolve to; the title never enters it.
    meta = {"number": 3, "title": "ATOMIC: An Atlas of [If-Then] Reasoning?  " + "word " * 50}
    assert library.hub_name(meta) == "Paper 3"


def test_write_hub(tmp_path):
    meta = {"slug": "x2020", "title": "Old title", "authors": ["A B", "C D"], "year": "2020",
            "venue": "", "doi": "10.1/x", "url": "", "pdf": "/papers/My Paper.pdf"}
    d = library.create_episode(tmp_path, meta)
    legacy = d / "Paper 1 - Old title.md"
    legacy.write_text("hub from before hubs were named Paper N")
    first = library.write_hub(tmp_path, "x2020")
    assert first.name == "Paper 1.md" and not legacy.exists()
    text = first.read_text()
    assert text.startswith("---\nnumber: 1\n")
    assert 'aliases:\n  - "Old title"' in text and "[PDF](<file:///papers/My%20Paper.pdf>)" in text
    assert "Script" not in text and "## Discussion" not in text

    library.update_meta(tmp_path, "x2020", title="New title", summary="It works.")
    (d / library.SCRIPT).write_text("Hello.")
    (d / library.DISCUSSION).write_text("# Discussion\n")
    hub = library.write_hub(tmp_path, "x2020")
    assert hub == first
    text = hub.read_text()
    assert '  - "New title"' in text and "Old title" not in text
    assert "It works." in text
    assert "> ![[episodes/x2020/script.md]]" in text
    assert "![[episodes/x2020/discussion.md]]" in text and "## Voice notes" not in text
