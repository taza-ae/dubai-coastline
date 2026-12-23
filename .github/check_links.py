#!/usr/bin/env python3
"""Check the links in this repository's text files. Standard library only.

    python3 .github/check_links.py                    links to files and headings inside the repository (no network)
    python3 .github/check_links.py --web              also open every web address
    python3 .github/check_links.py --web --report out.md   write the dead web links as Markdown (for the monthly issue)

Files read: every tracked Markdown file, llms.txt and CITATION.cff. Text inside code is skipped, and so are
addresses with a placeholder in them. The dataset cards under .github/editions/ are read for web addresses only:
their relative links point into the Hugging Face and Kaggle editions.

Inside the repository a link is broken when the file is missing or the heading it points to does not exist; the
script then exits with 1. On the web only a clear "gone" counts as dead: 404, 410, or a host name that no longer
exists. A site that refuses scripts, asks to slow down, times out or has a server error is listed as "not checked"
and is never reported as dead: many official sites answer only to browsers or only inside their own country.
With --web the exit code is still about the links inside the repository; dead web links go to the report.
An address that is an example or a pattern and not a page can be listed in .github/links-ignore.txt.
No site is asked for more than 40 addresses in one run, and a site that gives no answer twice is left alone.
"""
import concurrent.futures
import html
import os
import re
import socket
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "Mozilla/5.0 (compatible; link check; +https://github.com/taza-ae)"
GONE = {404, 410}
SKIP_HOSTS = ("localhost", "127.0.0.1", "example.com", "example.org")
CARDS = (".github/editions/", "hf/")     # dataset cards: their relative links belong to the edition, not to this tree
SILENT = {}                              # host -> times it gave no answer; after two the rest of its links are skipped
ASKED = {}                               # host -> addresses opened so far
PER_HOST = 40                            # a catalogue can link one site a thousand times: open this many, skip the rest


def ignored():
    """Address beginnings listed in .github/links-ignore.txt, one a line (# starts a comment)."""
    try:
        with open(os.path.join(ROOT, ".github", "links-ignore.txt"), encoding="utf-8") as f:
            return tuple(line.split("#")[0].strip() for line in f if line.split("#")[0].strip())
    except OSError:
        return ()


IGNORE = ignored()


def tracked_files():
    try:
        out = subprocess.run(["git", "-C", ROOT, "ls-files"], capture_output=True, text=True, check=True).stdout
        names = out.splitlines()
    except Exception:
        names = [os.path.relpath(os.path.join(d, f), ROOT) for d, _, fs in os.walk(ROOT) for f in fs
                 if ".git" + os.sep not in d + os.sep]
    keep = [n for n in names if n.lower().endswith(".md") or os.path.basename(n) in ("llms.txt", "CITATION.cff")]
    return sorted(n for n in keep if os.path.isfile(os.path.join(ROOT, n)))


def without_code(text):
    text = re.sub(r"(?ms)^(```|~~~).*?^\1[^\n]*$", "", text)       # fenced blocks
    text = re.sub(r"(?s)<pre\b.*?</pre>|<code\b.*?</code>", "", text)
    return re.sub(r"`[^`\n]*`", "", text)                         # inline code


def slug(heading):
    """The id GitHub gives a Markdown heading."""
    t = re.sub(r"<[^>]+>", "", heading)
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", t)              # keep the text of links and images
    t = html.unescape(t).strip().lower()
    t = re.sub(r"[^\w\- ]", "", t.replace("`", "").replace("*", ""))
    return t.replace(" ", "-")


def anchors(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        raw = f.read()
    ids = set(re.findall(r"""<[^>]+\b(?:id|name)=["']([^"']+)["']""", raw))
    seen = {}
    for line in re.sub(r"(?ms)^(```|~~~).*?^\1[^\n]*$", "", raw).splitlines():
        m = re.match(r"\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$", line)
        if not m:
            continue
        s = slug(m.group(1))
        n = seen.get(s, 0)
        seen[s] = n + 1
        ids.add(s if n == 0 else "%s-%d" % (s, n))
    return ids


def links_in(name):
    """(local links, web links) found in one file."""
    with open(os.path.join(ROOT, name), encoding="utf-8", errors="replace") as f:
        text = f.read()
    local, web = [], []
    if name.lower().endswith(".md"):
        body = without_code(text)
        found = re.findall(r"\]\(\s*<([^>]+)>", body)
        found += [m[0] for m in re.findall(r"\]\(\s*((?:[^\s()<>]|\([^\s()]*\))+)(\s+\"[^\"]*\")?\s*\)", body)]
        found += re.findall(r"""(?:src|href|srcset)=["']([^"'\s]+)""", body)
        found += re.findall(r"^\s{0,3}\[[^\]]+\]:\s*(\S+)", body, flags=re.M)
        found += re.findall(r"<(https?://[^>\s]+)>", body)
        found += re.findall(r"(?<![\"'(<=\w/])https?://(?:[^\s<>\"'`)\]}|(]|\([^\s<>\"'`()]*\))+", body)
    else:
        found = re.findall(r"https?://(?:[^\s<>\"'`)\]}|(]|\([^\s<>\"'`()]*\))+", text)
    for link in found:
        link = html.unescape(link).strip()
        if not link or any(c in link for c in "{}$") or "<" in link:
            continue
        if re.match(r"https?://", link):
            web.append(link.rstrip(".,;:*"))
        elif not re.match(r"[a-z][a-z0-9+.-]*:", link, flags=re.I):
            local.append(link)
    return local, web


def check_local(files):
    broken = []
    cache = {}
    for name in files:
        if not name.lower().endswith(".md") or name.startswith(CARDS):
            continue
        here = os.path.dirname(os.path.join(ROOT, name))
        for link in links_in(name)[0]:
            target, _, fragment = link.partition("#")
            target = urllib.parse.unquote(target.split("?")[0])
            path = os.path.join(ROOT, name) if not target else os.path.normpath(
                os.path.join(ROOT, target.lstrip("/")) if target.startswith("/") else os.path.join(here, target))
            if not os.path.exists(path):
                broken.append((name, link, "no such file"))
            elif fragment and path.lower().endswith(".md"):
                if path not in cache:
                    cache[path] = anchors(path)
                if urllib.parse.unquote(fragment).lower() not in cache[path] and fragment not in cache[path]:
                    broken.append((name, link, "no such heading"))
    return broken


def fetch(url):
    """'ok', 'gone: reason' or 'not checked: reason' for one address."""
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    if host in SKIP_HOSTS or host.endswith(".local") or any(url.startswith(p) for p in IGNORE):
        return "ok"
    if SILENT.get(host, 0) >= 2:
        return "not checked: the site does not answer from here"
    ASKED[host] = ASKED.get(host, 0) + 1
    if ASKED[host] > PER_HOST:
        return "not checked: more than %d addresses on this site" % PER_HOST
    address = urllib.parse.urlunsplit((parts.scheme, parts.netloc, urllib.parse.quote(parts.path, safe="/%:@()+,;=~!*'&$"),
                                       urllib.parse.quote(parts.query, safe="=&%:@/+,;~!*'()?$"), ""))
    last = "not checked: no answer"
    for method in ("HEAD", "GET", "GET"):
        try:
            req = urllib.request.Request(address, method=method, headers={
                "User-Agent": UA, "Accept": "*/*", "Accept-Language": "en,ar;q=0.8"})
            with urllib.request.urlopen(req, timeout=20) as r:
                r.read(512)
            return "ok"
        except urllib.error.HTTPError as e:
            if e.code in GONE and method == "GET":
                last = "gone: HTTP %d" % e.code
            elif e.code in GONE or e.code in (405, 501):
                last = "not checked: HTTP %d" % e.code      # some servers answer HEAD wrongly: ask again with GET
            else:
                return "not checked: HTTP %d" % e.code
        except urllib.error.URLError as e:
            reason = e.reason
            if isinstance(reason, socket.gaierror) and reason.errno in (socket.EAI_NONAME, getattr(socket, "EAI_NODATA", -5)):
                last = "gone: host name not found"
            else:                                           # refused, reset, timed out, bad TLS: do not wait twice
                SILENT[host] = SILENT.get(host, 0) + 1
                return "not checked: %s" % str(reason)[:80]
        except Exception as e:
            SILENT[host] = SILENT.get(host, 0) + 1
            return "not checked: %s" % (str(e)[:80] or type(e).__name__)
    return last


def main():
    args = sys.argv[1:]
    files = tracked_files()
    broken = check_local(files)
    for name, link, why in broken:
        print("BROKEN  %s: %s (%s)" % (name, link, why))
    print("%d files, links inside the repository: %s" % (len(files), "%d broken" % len(broken) if broken else "all found"))

    if "--web" in args:
        where = {}
        for name in files:
            for url in links_in(name)[1]:
                where.setdefault(url.split("#")[0], set()).add(name)
        urls = sorted(where)
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            result = dict(zip(urls, pool.map(fetch, urls)))
        dead = [(u, r) for u, r in result.items() if r.startswith("gone")]
        unsure = [(u, r) for u, r in result.items() if r.startswith("not checked")]
        for u, r in dead:
            print("DEAD    %s (%s) in %s" % (u, r[6:], ", ".join(sorted(where[u]))))
        for u, r in unsure:
            print("skipped %s (%s)" % (u, r[13:]))
        print("%d web addresses: %d answered, %d dead, %d not checked" % (
            len(urls), len(urls) - len(dead) - len(unsure), len(dead), len(unsure)))
        if "--report" in args:
            out = args[args.index("--report") + 1]
            if dead or broken:
                lines = ["The monthly link check found links that no longer answer. Each needs a person: find where the "
                         "page moved, or point to an archived copy, then close this issue.", ""]
                if dead:
                    lines += ["### Web addresses that are gone", ""]
                    lines += ["- [ ] %s (%s), in %s" % (u, r[6:], ", ".join("`%s`" % n for n in sorted(where[u])))
                              for u, r in dead]
                if broken:
                    lines += ["", "### Links inside the repository", ""]
                    lines += ["- [ ] `%s`: `%s` (%s)" % b for b in broken]
                lines += ["", "%d other addresses could not be checked from here (sites that refuse scripts or answer "
                          "only inside their country); they are not listed." % len(unsure)]
                with open(out, "w", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")
            elif os.path.exists(out):
                os.remove(out)
    sys.exit(1 if broken else 0)


if __name__ == "__main__":
    main()
