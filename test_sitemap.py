import unittest
from urllib.error import HTTPError

from sitemap import LIMIT, compare, parse, scan

SITE = "https://example.org/"
INDEX = SITE + "index.xml"
POSTS = SITE + "posts.xml"
PAGES = SITE + "pages.xml"


def xml(*urls, index=False):
    root, item = ("sitemapindex", "sitemap") if index else ("urlset", "url")
    entries = "".join(f"<{item}><loc>{url}</loc></{item}>" for url in urls)
    return f'<{root} xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</{root}>'.encode()


def sample():
    return {
        INDEX: xml(POSTS, PAGES, index=True),
        POSTS: xml(SITE, SITE + "fall"),
        PAGES: xml(SITE, SITE + "about"),
        SITE + "robots.txt": f"Sitemap: {INDEX}\n".encode(),
    }


def snapshot(files):
    return scan(INDEX, files.__getitem__, delay=0)


class SitemapTests(unittest.TestCase):
    def setUp(self):
        self.files = sample()
        self.before = snapshot(self.files)

    def test_equal_counts_can_hide_a_swap(self):
        self.files[POSTS] = xml(SITE, SITE + "winter")
        diff = compare(self.before, snapshot(self.files))
        self.assertEqual(diff["added"], [SITE + "winter"])
        self.assertEqual(diff["missing"], [SITE + "fall"])
        self.assertEqual(diff["duplicates"], {SITE: [POSTS, PAGES]})

    def test_broken_child_never_implies_removal(self):
        self.files[PAGES] = b"<urlset>"
        broken = snapshot(self.files)
        for pair in [(self.before, broken), (broken, self.before)]:
            diff = compare(*pair)
            self.assertEqual(diff["status"], "incomplete")
            self.assertNotIn("missing", diff)

    def test_moving_a_page_is_not_a_removal(self):
        self.files[INDEX] = xml(POSTS, index=True)
        self.files[POSTS] = xml(SITE, SITE + "fall", SITE + "about")
        diff = compare(self.before, snapshot(self.files))
        self.assertEqual(diff["maps_missing"], [PAGES])
        self.assertEqual(diff["missing"], [])

    def test_repeated_child(self):
        self.files[INDEX] = xml(PAGES, PAGES, index=True)
        self.assertIn(INDEX, snapshot(self.files)["errors"])

    def test_foreign_child_is_never_fetched(self):
        foreign = "https://other.example.org/posts.xml"
        self.files[INDEX] = xml(foreign, index=True)
        self.assertIn(foreign, snapshot(self.files)["errors"])

    def test_stop_on_rate_limit(self):
        def read(url):
            if url == INDEX:
                return self.files[url]
            self.assertEqual(url, POSTS)
            raise HTTPError(url, 429, "Too many requests", {}, None)

        self.assertIn(POSTS, scan(INDEX, read, 0)["errors"])

    def test_index_path_is_case_sensitive(self):
        self.assertTrue(self.before["listed"])
        self.files[SITE + "robots.txt"] = b"Sitemap: https://example.org/INDEX.xml"
        self.assertFalse(snapshot(self.files)["listed"])

    def test_ignore_image_locations_in_page_count(self):
        image = b'<image xmlns="http://www.google.com/schemas/sitemap-image/1.1"><loc>cover.jpg</loc></image>'
        data = xml(SITE).replace(b"</url>", image + b"</url>")
        self.assertEqual(parse(data), [(SITE, 1)])

    def test_reject_unsafe_or_ambiguous_documents(self):
        for data in (b"x" * (LIMIT + 1), b"<!DOCTYPE urlset>" + xml(SITE),
                     xml(""), xml(SITE).replace(b"</url>", b"<loc>extra</loc></url>")):
            with self.assertRaises(ValueError):
                parse(data)


if __name__ == "__main__":
    unittest.main()
