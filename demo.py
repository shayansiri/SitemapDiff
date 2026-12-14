from sitemap import compare
from test_sitemap import PAGES, POSTS, SITE, sample, snapshot, xml

files = sample()
before = snapshot(files)
files[POSTS] = xml(SITE, SITE + "winter")
after = snapshot(files)
changes = compare(before, after)

print("Before", len(before["pages"]))
print("After", len(after["pages"]))
for key in ("added", "missing", "duplicates"):
    for page in changes[key]:
        print(key.title(), page)

files[PAGES] = b"<urlset>"
if compare(before, snapshot(files)).get("status") == "incomplete":
    print("Broken sitemap detected")
    print("Skipping the comparison")
