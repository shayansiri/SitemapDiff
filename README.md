# SitemapDiff

A page count can stay flat even when half the URLs change

SitemapDiff shows which URLs came and went between deploys and which sitemaps list the same page

## Try it offline

Use a recent version of Python 3 with just the standard library

```sh
python demo.py
```

```text
Before 3
After 3
Added https://example.org/winter
Missing https://example.org/fall
Duplicates https://example.org/
Broken sitemap detected
Skipping the comparison
```

The demo swaps out the fall post for the winter post and then breaks one of the XML files

That last bit matters because a bad download can make a whole section of a site look like it disappeared

## Check your own site

Replace the example address with your sitemap index and take a snapshot on either side of a deploy

```sh
python sitemap.py scan https://example.org/index.xml before.json
python sitemap.py scan https://example.org/index.xml after.json
python sitemap.py diff before.json after.json
```

Each scan writes a new file and leaves existing snapshots alone

Open a snapshot to see image counts and check whether the robots file points to the index

The scanner reads up to 30 plain XML sitemaps on the same HTTPS origin with a 5 MiB limit per file

It skips redirects and exits with code 2 if a scan fails

A missing URL means it dropped out of the sitemap

You still need Search Console to check whether Google indexed it

## Run the tests

```sh
python test_sitemap.py
```
