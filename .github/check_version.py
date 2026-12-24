#!/usr/bin/env python3
"""One release number everywhere: python3 .github/check_version.py

CITATION.cff holds the number of the release. The newest entry of the changelog, the packages, the citation in the README,
its install lines and the starter notebook must name the same one. Standard library only, no network.
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NUMBER = r"\d+\.\d+\.\d+"
errors = []


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def same(where, found, want):
    if found != want:
        errors.append("%s names %s, CITATION.cff names %s" % (where, found, want))


def files(pattern):
    paths = glob.glob(os.path.join(ROOT, pattern), recursive=True)
    return sorted(os.path.relpath(p, ROOT) for p in paths if "node_modules" not in p)


citation = read("CITATION.cff")
line = re.search(r'^version: *"?([^"\n]+)"?', citation, re.M)
number = re.search(NUMBER, line.group(1)) if line else None
if not number:
    sys.exit("FAIL  CITATION.cff has no release number")
version = number.group(0)

newest = re.search(r"^#{2,3} .*?(%s)" % NUMBER, read("CHANGELOG.md"), re.M)
same("the newest entry of CHANGELOG.md", newest.group(1) if newest else "no release", version)
for name in files("**/package.json"):
    same(name, json.loads(read(name)).get("version", version), version)
for name in files("**/pyproject.toml"):
    found = re.search(r'^version *= *"([^"]+)"', read(name), re.M)
    if found:
        same(name, found.group(1), version)
for name in files("**/__init__.py"):
    found = re.search(r'^__version__ *= *"([^"]+)"', read(name), re.M)
    if found:
        same(name, found.group(1), version)
readme = read("README.md")
for found in re.findall(r"(?i)\bversion(?: *= *\{[^}]*?v?| v?)(%s)" % NUMBER, readme):
    same("the BibTeX entry in README.md", found, version)
repo = re.search(r'repository-code: *"?https://github\.com/(taza-ae/[\w.-]+)', citation).group(1).rstrip('"')
for name in files("**/README.md"):
    # install lines and downloads of this repository only: ...taza-ae/name.git@v1.0.1, .../archive/refs/tags/v1.0.1.zip
    for found in re.findall(re.escape(repo) + r"(?:\.git)?(?:@|#|/archive/refs/tags/|/releases/download/|/)v(%s)" % NUMBER, read(name)):
        same("an address in " + name, found, version)
for name in files(".github/editions/*/notebook.py"):
    found = re.search(r'^RELEASE *= *".*?v(%s)' % NUMBER, read(name), re.M)
    if found:
        same(name, found.group(1), version)
zenodo = json.loads(read(".zenodo.json"))
if [c.get("name") for c in zenodo.get("creators", [])] != ["Taza"]:
    errors.append(".zenodo.json: the author is not Taza")

for e in errors:
    print("FAIL  " + e)
print("release %s: %s" % (version, "%d problems" % len(errors) if errors else "the same number everywhere"))
sys.exit(1 if errors else 0)
