"""Minimal read-only web viewer for the project reports.

    python web/app.py           ->  http://127.0.0.1:5000

Lists the three project folders, and renders their Markdown reports, CSV tables and
PNG figures straight from disk, so whatever the pipelines (or the hourly cron job)
write is visible immediately. No database, no build step.
"""
from __future__ import annotations

import re
from pathlib import Path

import markdown
import pandas as pd
from bs4 import BeautifulSoup
from flask import Flask, abort, render_template, send_file

REPO = Path(__file__).resolve().parents[1]
PROJECTS = ["01_job_listings_scraper", "02_news_headlines_analyzer", "03_product_price_tracker"]
BROWSABLE = PROJECTS + ["docs"]
SHOW_EXT = {".md", ".csv", ".png"}
DOWNLOAD_EXT = SHOW_EXT | {".pdf", ".pptx"}
SKIP_DIRS = {"src", "notebooks", "snapshots", "__pycache__", ".ipynb_checkpoints"}
CSV_PREVIEW_ROWS = 200

app = Flask(__name__)


# ----------------------------------------------------------------------------- helpers
def safe_path(relpath: str) -> Path:
    """Resolve a repo-relative path and refuse anything outside the browsable folders."""
    path = (REPO / relpath).resolve()
    if not path.is_file() or not any(path.is_relative_to(REPO / d) for d in BROWSABLE):
        abort(404)
    return path


def rel(path: Path) -> str:
    return path.relative_to(REPO).as_posix()


def project_meta(name: str) -> dict:
    readme = REPO / name / "README.md"
    title, summary = name, ""
    if readme.exists():
        lines = [l.strip() for l in readme.read_text(encoding="utf-8").splitlines()]
        heads = [l for l in lines if l.startswith("# ")]
        title = heads[0][2:] if heads else name
        body = [l for l in lines if l and not l.startswith("#")]
        summary = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", " ".join(body[:3]))
        summary = re.sub(r"[*`]", "", summary)[:220]
    return {"name": name, "title": title, "summary": summary}


def list_files(name: str) -> list[tuple[str, list[Path]]]:
    """Viewable files of one project, grouped by folder (README first)."""
    root = REPO / name
    groups: dict[str, list[Path]] = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix not in SHOW_EXT or SKIP_DIRS & set(p.relative_to(root).parts):
            continue
        groups.setdefault(p.parent.relative_to(root).as_posix(), []).append(p)
    return sorted(groups.items(), key=lambda kv: (kv[0] != ".", kv[0]))


def render_markdown(path: Path) -> str:
    html = markdown.markdown(path.read_text(encoding="utf-8"), extensions=["tables", "fenced_code", "toc"])
    soup = BeautifulSoup(html, "lxml")
    for tag, attr in (("img", "src"), ("a", "href")):
        for el in soup.find_all(tag):
            target = el.get(attr, "")
            if not target or re.match(r"^(https?:|mailto:|#|/)", target):
                continue
            resolved = (path.parent / target.split("#")[0]).resolve()
            if not resolved.is_file() or not resolved.is_relative_to(REPO):
                continue
            el[attr] = ("/raw/" if tag == "img" else "/view/") + rel(resolved)
    return str(soup.body.decode_contents()) if soup.body else html


def render_csv(path: Path) -> tuple[str, int]:
    total = sum(1 for _ in path.open(encoding="utf-8")) - 1
    df = pd.read_csv(path, nrows=CSV_PREVIEW_ROWS)
    return df.to_html(index=False, border=0, classes="table", na_rep=""), total


# ----------------------------------------------------------------------------- routes
@app.route("/")
def index():
    docs = sorted(p for p in (REPO / "docs").glob("*") if p.suffix in DOWNLOAD_EXT)
    return render_template("index.html", projects=[project_meta(n) for n in PROJECTS], docs=docs, rel=rel)


@app.route("/project/<name>")
def project(name: str):
    if name not in PROJECTS:
        abort(404)
    return view(f"{name}/README.md")


@app.route("/view/<path:relpath>")
def view(relpath: str):
    path = safe_path(relpath)
    if path.suffix not in DOWNLOAD_EXT:
        abort(404)
    name = rel(path).split("/")[0]
    ctx = {"path": path, "relpath": rel(path), "kind": path.suffix[1:]}
    if path.suffix == ".md":
        ctx["html"] = render_markdown(path)
    elif path.suffix == ".csv":
        ctx["html"], ctx["total_rows"] = render_csv(path)
        ctx["preview_rows"] = CSV_PREVIEW_ROWS
    elif path.suffix != ".png":
        return send_file(path)
    if name in PROJECTS:
        ctx |= {"project": project_meta(name), "groups": list_files(name), "rel": rel}
    return render_template("view.html", **ctx)


@app.route("/raw/<path:relpath>")
def raw(relpath: str):
    path = safe_path(relpath)
    if path.suffix not in DOWNLOAD_EXT:
        abort(404)
    return send_file(path, as_attachment=path.suffix in {".csv", ".pdf", ".pptx"})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
