"""Build a full-text Atom feed from the Techpresso web archive."""
import os
import re
import xml.etree.ElementTree as ET
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

ARCHIVE = "https://techpresso.co/archives/"
OUTPUT = "public/feed.xml"
LIMIT = 15  # number of recent issues kept in the feed
KEEP = {"href", "src", "alt", "title"}


def fetch(url):
    r = requests.get(url, timeout=30, headers={"User-Agent": "techpresso-personal-feed/1.0"})
    r.raise_for_status()
    r.encoding = "utf-8"
    return r.text


def issue_urls():
    soup = BeautifulSoup(fetch(ARCHIVE), "html.parser")
    urls = {urljoin(ARCHIVE, a["href"]) for a in soup.select('#arch-grid a[href*="/archives/techpresso-"]')}
    # URLs contain the date (techpresso-YYYYMMDD-N), so sorting puts newest first
    return sorted(urls, reverse=True)[:LIMIT]


def clean(content, url):
    for tag in content.select("script, style, iframe, form"):
        tag.decompose()
    # The site draws heading emoji with CSS, so put them back into the text
    for h in content.select("[data-emoji]"):
        h.insert(0, h["data-emoji"] + " ")
    for tag in content.find_all(True):
        tag.attrs = {k: v for k, v in tag.attrs.items() if k in KEEP}
        for attr in ("href", "src"):
            if attr in tag.attrs:
                tag[attr] = urljoin(url, tag[attr])
    for p in content.find_all("p"):
        if not p.get_text(strip=True) and not p.find("img"):
            p.decompose()
    return content.decode_contents()


def parse_issue(url):
    soup = BeautifulSoup(fetch(url), "html.parser")
    content = soup.select_one(".article-content")
    title = soup.select_one("h1.article-title")
    date = soup.select_one('meta[property="article:published_time"]')
    if not (content and title and date):
        raise RuntimeError(f"Page layout changed: {url}")
    cover = soup.select_one("img.article-cover")
    body = clean(content, url)
    if cover:
        img = soup.new_tag("img", src=urljoin(url, cover["src"]), alt=cover.get("alt", ""))
        body = f"<p>{img}</p>" + body
    return {"url": url, "title": title.get_text(strip=True), "date": date["content"], "body": body}


def build(issues):
    ET.register_namespace("", "http://www.w3.org/2005/Atom")
    ns = "{http://www.w3.org/2005/Atom}"

    def add(parent, name, text=None, **attrs):
        el = ET.SubElement(parent, ns + name, attrs)
        el.text = text
        return el

    feed = ET.Element(ns + "feed")
    add(feed, "title", "Techpresso")
    add(feed, "id", ARCHIVE)
    add(feed, "link", href=ARCHIVE)
    add(feed, "updated", max(i["date"] for i in issues))
    add(add(feed, "author"), "name", "Techpresso")
    for i in issues:
        entry = add(feed, "entry")
        add(entry, "title", i["title"])
        add(entry, "id", i["url"])
        add(entry, "link", href=i["url"])
        add(entry, "published", i["date"])
        add(entry, "updated", i["date"])
        add(entry, "content", i["body"], type="html")
    return ET.ElementTree(feed)


def main():
    urls = issue_urls()
    if not urls:
        raise RuntimeError("No issues found on the archive page")
    tree = build([parse_issue(u) for u in urls])
    os.makedirs("public", exist_ok=True)
    tree.write(OUTPUT, encoding="utf-8", xml_declaration=True)
    print(f"Wrote {len(urls)} issues to {OUTPUT}")


if __name__ == "__main__":
    main()
