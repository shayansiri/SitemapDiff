import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree as ET

NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
IMAGE = "{http://www.google.com/schemas/sitemap-image/1.1}"
LIMIT = 5 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(url):
    request = Request(url, headers={"User-Agent": "SitemapDiff/1", "Accept-Encoding": "identity"})
    with build_opener(NoRedirect()).open(request, timeout=15) as response:
        if response.status != 200:
            raise ValueError(f"Unexpected response {response.status}")
        return response.read(LIMIT + 1)


def origin(url):
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname or parts.username is not None
            or parts.fragment or any(c.isspace() for c in url)):
        raise ValueError("Expected an absolute HTTPS URL")
    return parts.hostname, parts.port if parts.port is not None else 443


def parse(data, index=False):
    if len(data) > LIMIT:
        raise ValueError("File exceeds 5 MiB")
    upper = data.upper()
    if any(token in upper for token in (b"<!DOCTYPE", b"<!ENTITY", b"\x00")):
        raise ValueError("Unsupported XML")
    root = ET.fromstring(data)
    parent, child = ("sitemapindex", "sitemap") if index else ("urlset", "url")
    if root.tag != NS + parent or not len(root):
        raise ValueError(f"Expected a nonempty {parent}")
    rows = []
    for node in root:
        locs = node.findall(NS + "loc")
        if node.tag != NS + child or len(locs) != 1 or len(locs[0]):
            raise ValueError(f"Expected one location per {child}")
        url = (locs[0].text or "").strip()
        if not url:
            raise ValueError("Empty location")
        images = node.findall(IMAGE + "image/" + IMAGE + "loc")
        rows.append((url, len(images)))
    return rows


def scan(index, read=fetch, delay=0.5):
    host = origin(index)
    maps = {}
    pages = defaultdict(list)
    errors = {}
    report = dict(index=index, maps=maps, errors=errors)
    try:
        children = [url for url, _ in parse(read(index), index=True)]
        if len(children) > 30 or len(children) != len(set(children)):
            raise ValueError("Expected up to 30 distinct sitemaps")
    except (OSError, ValueError, ET.ParseError) as error:
        errors[index] = str(error)
        return report

    for url in children:
        try:
            if origin(url) != host or url == index:
                raise ValueError("Expected a child on the same origin")
            time.sleep(delay)
            rows = parse(read(url))
            maps[url] = dict(rows=len(rows), images=sum(count for _, count in rows))
            for page, _ in rows:
                pages[page].append(url)
        except (OSError, ValueError, ET.ParseError) as error:
            errors[url] = str(error)
            if isinstance(error, HTTPError) and error.code in (401, 403, 429, 503):
                break

    report["pages"] = sorted(pages)
    report["duplicates"] = {p: files for p, files in pages.items() if len(files) > 1}
    report["review"] = sorted(p for p in pages if len(p) > 2048 or
                              not p.startswith(f"https://{urlsplit(index).netloc}/")
                              or any(c.isspace() for c in p))
    if not errors:
        robots = f"https://{urlsplit(index).netloc}/robots.txt"
        try:
            time.sleep(delay)
            data = read(robots)
            if len(data) > LIMIT:
                raise ValueError("File exceeds 5 MiB")
            directives = [line.partition("#")[0].partition(":")
                          for line in data.decode("utf-8-sig").splitlines()]
            report["listed"] = any(key.strip().lower() == "sitemap" and value.strip() == index
                                   for key, _, value in directives)
        except (OSError, ValueError) as error:
            report["robots_error"] = str(error)
    return report


def compare(before, after):
    if before["index"] != after["index"]:
        raise ValueError("Choose snapshots from the same index")
    if before["errors"] or after["errors"]:
        return {"status": "incomplete", "before": before["errors"], "after": after["errors"]}
    old, new = set(before["pages"]), set(after["pages"])
    return {
        "added": sorted(new - old),
        "missing": sorted(old - new),
        "maps_added": sorted(after["maps"].keys() - before["maps"].keys()),
        "maps_missing": sorted(before["maps"].keys() - after["maps"].keys()),
        "duplicates": after["duplicates"],
    }


def main():
    parser = argparse.ArgumentParser(description="Compare two sitemap snapshots")
    actions = parser.add_subparsers(dest="action", required=True)
    capture = actions.add_parser("scan")
    capture.add_argument("index")
    capture.add_argument("output", type=Path)
    diff = actions.add_parser("diff")
    diff.add_argument("snapshots", nargs=2, type=Path)
    args = parser.parse_args()
    try:
        if args.action == "scan":
            result = scan(args.index)
            with args.output.open("x", encoding="utf8") as file:
                json.dump(result, file, indent=2)
            print(json.dumps({k: v for k, v in result.items() if k != "pages"}, indent=2))
            return 2 if result["errors"] or "robots_error" in result else 0
        result = compare(*(json.loads(path.read_text(encoding="utf8")) for path in args.snapshots))
        print(json.dumps(result, indent=2))
        return 2 if "status" in result else 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
