"""Always-on crawler: every link it meets goes into a queue, so it can reach any public website."""
import shutil
import sys
import time

from .. import localsearch
from . import crawl, parser, rank, sources

FLAG = localsearch.HOME / "spider_on"
MIN_FREE = 1_500_000_000
MAX_DB = 2_000_000_000
PER_HOST = 300
WORLD = ("https://curlie.org/", "https://en.wikipedia.org/wiki/Main_Page",
         "https://bn.wikipedia.org/wiki/%E0%A6%AA%E0%A7%8D%E0%A6%B0%E0%A6%A7%E0%A6%BE%E0%A6%A8_%E0%A6%AA%E0%A6%BE%E0%A6%A4%E0%A6%BE")


def ensure(c):
    c.execute("create table if not exists frontier (url text primary key, host text, anchor text, "
              "depth integer, done integer default 0)")
    c.execute("create index if not exists frontier_next on frontier(done, depth)")
    c.execute("create index if not exists frontier_host on frontier(host)")


def add(c, url, anchor, depth):
    low = url.lower()
    if len(url) > 300 or low.split("?")[0].endswith(crawl.NOT_PAGES) or any(a in low for a in crawl.AVOID):
        return
    site = rank.host(url)
    if c.execute("select count(*) from frontier where host=?", (site,)).fetchone()[0] >= PER_HOST:
        return
    c.execute("insert or ignore into frontier(url,host,anchor,depth) values(?,?,?,?)",
              (url, site, anchor[:120], depth))


def matching(words, limit=12):
    """Known but unread links whose text mentions the question."""
    c = localsearch._db()
    ensure(c)
    rows = []
    for w in words[:4]:
        rows += [r[0] for r in c.execute(
            "select url from frontier where done=0 and (lower(anchor) like ? or lower(url) like ?) limit ?",
            ("%" + w + "%", "%" + w + "%", limit))]
    c.close()
    return list(dict.fromkeys(rows))[:limit]


def next_url(c, last):
    """The shallowest unread link on a site that was not visited in the last few seconds."""
    for url, site, depth in c.execute("select url,host,depth from frontier where done=0 "
                                      "order by depth, rowid limit 200"):
        if time.time() - last.get(site, 0) >= 3:
            return url, site, depth
    return None


def step(last):
    """Read one page. -> True if there was something to do."""
    c = localsearch._db()
    ensure(c)
    if not c.execute("select 1 from frontier limit 1").fetchone():
        for priority_url in list(WORLD) + [u for u, _ in sources.mine()] + [u for t in sources.TOPICS for u in t[1:]]:
            add(c, priority_url, "", 0)
        c.commit()
    item = next_url(c, last)
    if not item:
        c.close()
        return False
    url, site, depth = item
    c.execute("update frontier set done=1 where url=?", (url,))
    c.commit()
    c.close()
    last[site] = time.time()
    got = crawl._get(url)
    if not got:
        return True
    body, final = got
    title, content, links = parser.read(body, final)
    if len(content) >= 200:
        localsearch.add_page(final, title, content)
    c = localsearch._db()
    ensure(c)
    rank.ensure(c)
    for anchor, link in links[:200]:
        if rank.host(link) != rank.host(final):
            c.execute("insert or ignore into links(src_host,dst) values(?,?)", (rank.host(final), link))
        add(c, link, anchor, depth + 1)
    c.commit()
    c.close()
    return True


def full():
    size = localsearch.DB.stat().st_size if localsearch.DB.exists() else 0
    return size > MAX_DB or shutil.disk_usage(str(localsearch.HOME)).free < MIN_FREE


def switch(on):
    localsearch.HOME.mkdir(parents=True, exist_ok=True)
    if on:
        FLAG.write_text("1")
    elif FLAG.exists():
        FLAG.unlink()
    print("spider: %s" % ("on (starts with ava-run)" if on else "off"))


def main():
    from . import sync
    print("AVA spider running.", flush=True)
    last, count = {}, 0
    try:
        while FLAG.exists():
            try:
                if full():
                    time.sleep(600)
                    continue
                busy = step(last)
                count += busy
                if count and count % 100 == 0:
                    sync.auto()
                time.sleep(1.0 if busy else 5.0)
            except Exception as e:  # keep running whatever one page does
                print("spider skipped: %s" % type(e).__name__, flush=True)
                time.sleep(5)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
