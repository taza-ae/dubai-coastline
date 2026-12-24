#!/usr/bin/env python3
"""Build and publish the Hugging Face and Kaggle editions of a taza-ae GitHub dataset.

    sync.py NAME                      build from the latest GitHub release (no upload)
    sync.py NAME --ref v1.0.2         build from a given tag or branch
    sync.py NAME --src DIR            build from a checked-out copy (GitHub Actions)
    sync.py NAME --upload hf,kaggle,notebook
    sync.py NAME --upload texts       only the cards and the Kaggle metadata, no new data version: the texts come
                                      from ../editions as it is now, the release name and row counts from the
                                      latest GitHub release (--src and --ref are not used)
    sync.py NAME --check              compare what is live with the build

NAME is a folder in ../editions holding edition.json, columns.json, card.md and notebook.py.
Tokens are read from the environment or from the files named in EDITIONS_ENV, separated by ":"
(HF_TOKEN; KAGGLE_USERNAME + KAGGLE_KEY or KAGGLE_API_TOKEN). They are never printed.
"""
import argparse
import csv
import fnmatch
import glob
import gzip
import io
import json
import os
import re
import shutil
import sys
import tarfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EDITIONS = os.environ.get("EDITIONS_DIR") or os.path.join(ROOT, "editions")
BUILD = os.environ.get("BUILD_DIR") or os.path.join(ROOT, "build")
ENV_FILES = [f for f in os.environ.get("EDITIONS_ENV", "").split(":") if f]
UA = {"User-Agent": "taza-dataset-sync"}


def log(*a):
    print(*a, flush=True)


def load_env():
    for path in ENV_FILES:
        if not os.path.exists(path):
            continue
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if v and "paste" not in v and k not in os.environ:
                os.environ[k] = v


def http_json(url):
    req = urllib.request.Request(url, headers=dict(UA, Accept="application/vnd.github+json"))
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def latest_release(repo):
    return http_json(f"https://api.github.com/repos/{repo}/releases/latest")["tag_name"]


def fetch_source(repo, ref, dest):
    url = f"https://codeload.github.com/{repo}/tar.gz/{ref}"
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    if os.path.exists(dest):
        shutil.rmtree(dest)
    os.makedirs(dest)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for m in tar.getmembers():
            parts = m.name.split("/", 1)
            if len(parts) < 2 or not parts[1]:
                continue
            rel = os.path.normpath(parts[1])
            if rel.startswith("..") or os.path.isabs(rel) or not (m.isfile() or m.isdir()):
                continue
            out = os.path.join(dest, rel)
            if m.isdir():
                os.makedirs(out, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with tar.extractfile(m) as f, open(out, "wb") as o:
                o.write(f.read())
    return dest


# ---------- card templating ----------

def read_csv(src, rel):
    with open(os.path.join(src, rel), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def render(text, target, src, ctx, campaign=None):
    other = "kaggle" if target == "hf" else "hf"
    text = re.sub(rf"^<!--{other}-->\n.*?^<!--/{other}-->\n", "", text, flags=re.S | re.M)
    text = re.sub(rf"<!--{other}-->.*?<!--/{other}-->", "", text, flags=re.S)
    text = re.sub(rf"^<!--/?{target}-->\n", "", text, flags=re.M)
    text = re.sub(rf"<!--/?{target}-->", "", text)

    def table(m):
        rel, spec = m.group(1), m.group(2)
        cols = [c.split("=", 1) for c in spec.split(",")]
        rows = read_csv(src, rel)
        out = ["| " + " | ".join(h for _, h in cols) + " |", "|" + "---|" * len(cols)]
        for r in rows:
            out.append("| " + " | ".join(r.get(c, "") if is_year(c) else fmt(r.get(c, "")) for c, _ in cols) + " |")
        return "\n".join(out)

    text = re.sub(r"\{\{TABLE:([^:}]+):([^}]+)\}\}", table, text)
    text = re.sub(r"\{\{ROWS:([^}]+)\}\}", lambda m: f"{len(read_csv(src, m.group(1))):,}", text)
    text = re.sub(r"\{\{FIRST:([^:}]+):([^}]+)\}\}", lambda m: read_csv(src, m.group(1))[0][m.group(2)], text)
    for k, v in ctx.items():
        text = text.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{[A-Z_]+(?::[^}]*)?\}\}", text)
    if left:
        sys.exit(f"unfilled placeholders: {sorted(set(left))}")
    if target == "kaggle":  # Kaggle does not read markdown inside an HTML block and drops its dir="rtl" anyway
        # It also turns every wrapped line into a line break, so the Arabic paragraphs are joined
        text = re.sub(r"^<div dir=\"rtl\"[^>]*>\n(.*?)^</div>\n",
                      lambda m: re.sub(r"(?<=\S)\n(?!\n|- |\* |> |\||#|\d+\. |$)", " ", m[1]).rstrip("\n") + "\n",
                      text, flags=re.S | re.M)
    if target == "kaggle":  # Kaggle reads `<year>.geojson` as a tag and drops the rest of the text
        text = re.sub(r"`[^`\n]+`", lambda m: re.sub(r"<([\w-]+)>", r"{\1}", m.group(0)), text)
    out = link_urls(re.sub(r"\n{3,}", "\n\n", text).strip() + "\n")
    if campaign:
        source = "huggingface" if target == "hf" else "kaggle"
        out = add_utm(out, source, campaign, "card")
    return out


UTM_SKIP_LINE = re.compile(r"(?i)^\s*>|source:|to cite|howpublished|please link to|link to\b|credit\b|bibtex|©|creativecommons")


def append_utm(url, source, campaign, content):
    if "utm_" in url or not re.match(r"^https://taza\.ae(?:/|$|#)", url):
        return url
    base, hash_part = (url.split("#", 1) + [""])[:2]
    if base == "https://taza.ae":
        base = "https://taza.ae/"
    sep = "&" if "?" in base else "?"
    tagged = f"{base}{sep}utm_source={source}&utm_medium=referral&utm_campaign={campaign}&utm_content={content}"
    return f"{tagged}#{hash_part}" if hash_part else tagged


def add_utm(text, source, campaign, content):
    lines, out, in_fence = text.splitlines(keepends=True), [], False
    for line in lines:
        if re.match(r"^\s*(```|~~~)", line):
            in_fence = not in_fence
            out.append(line)
            continue
        if in_fence or UTM_SKIP_LINE.search(line):
            out.append(line)
            continue
        line = re.sub(
            r'(<a\s+href=")(https://taza\.ae[^"]*)(")',
            lambda m: m.group(1) + append_utm(m.group(2), source, campaign, content + "-cover") + m.group(3),
            line,
        )
        line = re.sub(
            r'(\[([^\]]+)\]\()(https://taza\.ae[^)\s]*)(\))',
            lambda m: m.group(0) if m.group(2).strip().lower().startswith("http") else m.group(1) + append_utm(m.group(3), source, campaign, content) + m.group(4),
            line,
        )
        out.append(line)
    return "".join(out)


SKIP_OR_URL = re.compile(
    r"(?P<skip>^(?P<f>```+|~~~+).*?^(?P=f)[ \t]*$"      # code block
    r"|`[^`\n]+`"                                      # code in a line
    r"|\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)"             # picture with a link
    r"|!?\[[^\]]*\]\([^)]*\)"                         # link or picture
    r"|^\[[^\]]+\]:.*?$"                              # link reference
    r"|<[^>\n]+>)"                                    # <https://...> and HTML tags
    r"|(?P<url>https?://[^\s<>\"'`|*\]]+)", re.S | re.M)


def link_urls(text):
    """Bare addresses as markdown links with the same words: Kaggle takes the bracket, comma or colon
    after a bare address into the link ("(https://taza.ae)" went to https://taza.ae)/)."""
    def one(m):
        if m.group("skip"):
            return m.group(0)
        url = m.group("url")
        while url[-1] in ".,;:!?\u060c\u061b" or (url[-1] == ")" and url.count(")") > url.count("(")):
            url = url[:-1]
        to = url + "/" if re.fullmatch(r"https?://[^/]+", url) else url
        return f"[{url}]({to})" + m.group("url")[len(url):]
    return SKIP_OR_URL.sub(one, text)


def is_year(column):
    """Years are printed as they are: 2017, not 2,017."""
    return re.search(r"(^|_)years?(_|$)", column.lower()) is not None


def fmt(v):
    if re.fullmatch(r"\d{4,}", v or ""):
        return f"{int(v):,}"
    return v


def hf_header(ed, src):
    lines = ["---"]
    for k, v in ed["licence"]["hf"].items():
        lines.append(f"{k}: {v}")
    lines += ["language:", "- en", "- ar", f"pretty_name: {ed['pretty_name']}", "size_categories:", f"- {ed['hf_size']}"]
    if ed.get("hf_task_categories"):
        lines += ["task_categories:"] + [f"- {t}" for t in ed["hf_task_categories"]]
    lines.append("tags:")
    lines += [f"- {t}" for t in ed["hf_tags"]]
    lines.append("configs:")
    for c in ed["hf_configs"]:
        if "glob" in c:
            for i, f in enumerate(sorted(glob.glob(os.path.join(src, c["glob"])))):
                rel = os.path.relpath(f, src)
                lines.append(f"- config_name: {os.path.splitext(os.path.basename(rel))[0]}")
                lines.append(f"  data_files: {rel}")
                if os.path.basename(rel) == c.get("default"):
                    lines.append("  default: true")
            continue
        lines.append(f"- config_name: {c['config_name']}")
        lines.append(f"  data_files: {c['data_files']}")
        if c.get("default"):
            lines.append("  default: true")
    lines.append("---")
    return "\n".join(lines) + "\n\n"


def notice(ed, ref, src=None):
    own = os.path.join(src, "NOTICE") if src else None
    if own and os.path.exists(own):
        text = open(own, encoding="utf-8").read().rstrip("\n")
        return text + f"\n\nEdition synced from {ed_github_url(ed)}, release {ref}.\n"
    return (
        f"{ed['pretty_name']}\n"
        f"{ed['credit_line']}\n\n"
        f"Edition synced from {ed_github_url(ed)}, release {ref}.\n"
        "Licence and the terms of the source records: see LICENSE.md.\n"
        "Apps, websites and AI products that use this data: please link to https://taza.ae\n"
    )


def ed_github_url(ed):
    return f"https://github.com/{ed['github']}"


# ---------- file and column descriptions (Kaggle) ----------

def column_type(values):
    seen = [v for v in values if v != ""]
    if seen and all(re.fullmatch(r"-?\d+(\.\d+)?", v) for v in seen):
        return "numeric"
    if seen and all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) for v in seen):
        return "datetime"
    return "string"


def kaggle_name(base):
    """Kaggle unpacks a gzip CSV on upload and keeps it under the name without .gz."""
    return base[:-3] if base.endswith(".csv.gz") else base


FREQUENCIES = ["never", "annually", "quarterly", "monthly", "weekly", "daily", "hourly"]


def resources(name, folder):
    """Every file of the Kaggle folder with its description; tables with every column in file order,
    where columns.json tells about the columns of that table."""
    path = os.path.join(EDITIONS, name, "columns.json")
    if not os.path.exists(path):
        sys.exit(f"{name}: no columns.json, so no file descriptions")
    told, out = json.load(open(path, encoding="utf-8")), []
    for base in sorted(os.listdir(folder)):
        if not told.get(base, {}).get("description"):
            sys.exit(f"{name}: columns.json has no description of {base}")
        item = {"path": kaggle_name(base), "description": told[base]["description"]}
        if base.endswith((".csv", ".csv.gz")) and told[base].get("columns"):
            opener = gzip.open if base.endswith(".gz") else open
            with opener(os.path.join(folder, base), "rt", encoding="utf-8-sig", newline="") as f:
                head, *rows = list(csv.reader(f))
            lost = [c for c in head if c not in told[base]["columns"]]
            if lost:
                sys.exit(f"{name}: columns.json has no description of {base} {lost}")
            item["schema"] = {"fields": [
                {"name": c, "description": told[base]["columns"][c], "type": column_type([r[i] for r in rows])}
                for i, c in enumerate(head)
            ]}
        out.append(item)
    return out


# ---------- notebook ----------

def notebook_slug(ed):
    return re.sub(r"[^a-z0-9]+", "-", ed["notebook_title"].lower()).strip("-")


def py_to_ipynb(path):
    import nbformat
    from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

    cells, kind, buf = [], None, []

    def flush():
        body = "\n".join(buf).strip("\n")
        if kind == "md":
            body = "\n".join(l[2:] if l.startswith("# ") else l.lstrip("#") for l in body.splitlines())
            cells.append(new_markdown_cell(link_urls(body)))
        elif kind == "code" and body:
            cells.append(new_code_cell(body))

    for line in open(path, encoding="utf-8").read().splitlines():
        if line.startswith("# %%"):
            if kind:
                flush()
            kind, buf = ("md" if "[markdown]" in line else "code"), []
        else:
            buf.append(line)
    if kind:
        flush()
    nb = new_notebook(cells=cells)
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    nb.metadata["language_info"] = {"name": "python"}
    return nb


# ---------- build ----------

def build(name, ref=None, src=None, hf_user="taza-ae", kaggle_user="tazaae"):
    ed = json.load(open(os.path.join(EDITIONS, name, "edition.json"), encoding="utf-8"))
    card = open(os.path.join(EDITIONS, name, "card.md"), encoding="utf-8").read()
    for key, low, high in (("title", 6, 50), ("subtitle", 20, 80), ("notebook_title", 5, 50)):  # Kaggle's limits
        if key in ed and not low <= len(ed[key]) <= high:
            sys.exit(f"{name}: {key} has {len(ed[key])} characters, Kaggle takes {low} to {high}")
    if not ed.get("sources"):  # Kaggle's "Sources" under Provenance; an empty field could wipe the text there
        sys.exit(f"{name}: edition.json has no sources")
    if src is None:
        ref = ref or latest_release(ed["github"])
        src = fetch_source(ed["github"], ref, os.path.join(BUILD, name, "src"))
    ref = ref or "main"
    log(f"{name}: source {ed['github']} @ {ref}")
    ctx = {
        "HF_ID": hf_user,
        "KAGGLE_ID": kaggle_user,
        "REF": ref,
        "GITHUB_URL": ed_github_url(ed),
        "RELEASE_URL": f"{ed_github_url(ed)}/releases/tag/{ref}" if ref != "main" else ed_github_url(ed),
        "CREDIT": ed["credit_line"],
        "DOI": ed.get("doi") or "",
    }
    if "{{DOI}}" in card and not ed.get("doi"):
        sys.exit(f"{name}: card.md names a DOI, edition.json has none")
    if ed.get("update_frequency") and ed["update_frequency"] not in FREQUENCIES:
        sys.exit(f"{name}: update_frequency {ed['update_frequency']!r} is not one of {FREQUENCIES}")

    files = []
    for pat in ed["files"]:
        hits = sorted(glob.glob(os.path.join(src, pat)))
        if not hits:
            sys.exit(f"no file for {pat} in {ref}")
        files += [os.path.relpath(h, src) for h in hits]

    # Hugging Face
    hf = os.path.join(BUILD, name, "hf")
    shutil.rmtree(hf, ignore_errors=True)
    for rel in files + ed.get("hf_images", []):
        os.makedirs(os.path.dirname(os.path.join(hf, rel)), exist_ok=True)
        shutil.copy2(os.path.join(src, rel), os.path.join(hf, rel))
    wanted = ed["cover"] if isinstance(ed["cover"], list) else [ed["cover"]]
    found = [os.path.join(src, c) for c in wanted if os.path.exists(os.path.join(src, c))]
    if not found:
        sys.exit(f"no cover picture {wanted} at {ref}: add it to the GitHub repo first")
    cover = os.path.join(BUILD, name, "cover.png")
    os.makedirs(os.path.dirname(cover), exist_ok=True)
    if found[0].lower().endswith(".png"):
        shutil.copy2(found[0], cover)
    else:
        from PIL import Image
        Image.open(found[0]).convert("RGB").save(cover, "PNG", optimize=True)
    os.makedirs(os.path.join(hf, "img"), exist_ok=True)
    shutil.copy2(cover, os.path.join(hf, "img", "cover.png"))
    open(os.path.join(hf, "README.md"), "w", encoding="utf-8").write(hf_header(ed, src) + render(card, "hf", src, ctx, name))
    open(os.path.join(hf, "NOTICE"), "w", encoding="utf-8").write(notice(ed, ref, src))

    # Kaggle dataset: flat folder
    kg = os.path.join(BUILD, name, "kaggle")
    shutil.rmtree(kg, ignore_errors=True)
    os.makedirs(kg)
    seen = {}
    for rel in files:
        if rel in ed.get("kaggle_exclude", []):
            continue
        base = os.path.basename(rel)
        if base in seen:
            sys.exit(f"two files named {base}: {seen[base]} and {rel}")
        seen[base] = rel
        if base.endswith(".csv.gz"):
            # Kaggle unpacks gzip CSVs on upload; send them unpacked so names and descriptions agree
            with gzip.open(os.path.join(src, rel), "rb") as fi, open(os.path.join(kg, base[:-3]), "wb") as fo:
                shutil.copyfileobj(fi, fo)
            continue
        shutil.copy2(os.path.join(src, rel), os.path.join(kg, base))
    open(os.path.join(kg, "NOTICE"), "w", encoding="utf-8").write(notice(ed, ref, src))
    desc = render(card, "kaggle", src, ctx, name)
    meta = {
        "title": ed["title"],
        "subtitle": ed["subtitle"],
        "id": f"{kaggle_user}/{name}",
        "licenses": [{"name": ed["licence"]["kaggle"]}],
        "keywords": ed["kaggle_keywords"],
        "description": desc,
        "isPrivate": False,
        "resources": resources(name, kg),
        "expectedUpdateFrequency": ed.get("update_frequency", ""),  # empty: what is set on Kaggle stays
        "userSpecifiedSources": ed.get("sources", ""),
    }
    json.dump(meta, open(os.path.join(kg, "dataset-metadata.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # Kaggle notebook
    nbsrc = os.path.join(EDITIONS, name, "notebook.py")
    if os.path.exists(nbsrc):
        import nbformat

        kn = os.path.join(BUILD, name, "notebook")
        shutil.rmtree(kn, ignore_errors=True)
        os.makedirs(kn)
        nb = py_to_ipynb(nbsrc)
        fname = f"{name}-starter.ipynb"
        nbformat.write(nb, os.path.join(kn, fname))
        kmeta = {
            "id": f"{kaggle_user}/{notebook_slug(ed)}",  # Kaggle wants the address to match the title
            "title": ed["notebook_title"],
            "code_file": fname,
            "language": "python",
            "kernel_type": "notebook",
            "is_private": False,
            "enable_gpu": False,
            "enable_internet": False,
            "dataset_sources": [f"{kaggle_user}/{name}"],
            "competition_sources": [],
            "kernel_sources": [],
            "keywords": ed.get("notebook_tags") or ed["kaggle_keywords"][:5],
        }
        json.dump(kmeta, open(os.path.join(kn, "kernel-metadata.json"), "w", encoding="utf-8"), indent=2)
    log(f"built {os.path.relpath(os.path.join(BUILD, name), ROOT)}: hf {len(os.listdir(hf))} entries, kaggle {len(os.listdir(kg))} files")
    return ed, ref


# ---------- upload ----------

def hf_api():
    from huggingface_hub import HfApi

    tok = os.environ.get("HF_TOKEN")
    if not tok:
        sys.exit("HF_TOKEN missing")
    api = HfApi(token=tok)
    return api, api.whoami()["name"]


def kaggle_api():
    if not (os.environ.get("KAGGLE_API_TOKEN") or (os.environ.get("KAGGLE_USERNAME") and os.environ.get("KAGGLE_KEY"))):
        sys.exit("Kaggle token missing")
    if os.environ.get("KAGGLE_API_TOKEN"):
        # kaggle<1.8 insists on username+key in authenticate(); its HTTP client then prefers KAGGLE_API_TOKEN
        os.environ.setdefault("KAGGLE_USERNAME", "tazaae")
        os.environ.setdefault("KAGGLE_KEY", "unused-token-auth")
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    return api


def upload_hf(name, ed, ref, hf_user):
    api, _ = hf_api()
    repo_id = f"{hf_user}/{name}"
    api.create_repo(repo_id, repo_type="dataset", exist_ok=True, private=False)
    api.upload_folder(
        repo_id=repo_id,
        repo_type="dataset",
        folder_path=os.path.join(BUILD, name, "hf"),
        commit_message=f"Sync from GitHub release {ref}",
        commit_description=f"Same files as {ed_github_url(ed)} at {ref}.",
        delete_patterns=["data/**", "img/**", "*.md", "*.cff", "NOTICE"],
    )
    log(f"hf: https://huggingface.co/datasets/{repo_id}")


KAGGLE_UPDATE_LICENCE = {"CC-BY-4.0": "CC BY 4.0", "CC0-1.0": "CC0: Public Domain"}


def kaggle_metadata_update(api, ref_id, meta_path):
    """kaggle 1.7.x dataset_metadata_update double-decodes the file and the update call wants
    display licence names ("CC BY 4.0"), unlike create ("CC-BY-4.0"); call the SDK directly."""
    from kagglesdk.datasets.types.dataset_api_service import ApiGetDatasetMetadataRequest, ApiUpdateDatasetMetadataRequest
    from kagglesdk.datasets.types.dataset_types import DatasetInfo, DatasetSettings, DatasetSettingsFile
    from kagglesdk.kaggle_object import FieldMetadata, PredefinedSerializer

    # two fields that the API takes and this version of the SDK does not list yet
    for wire, attr in (("expectedUpdateFrequency", "expected_update_frequency"), ("userSpecifiedSources", "user_specified_sources")):
        for cls in (DatasetSettings, DatasetInfo):
            if not hasattr(cls, attr):
                setattr(cls, attr, None)
                cls._fields.append(FieldMetadata(wire, attr, attr, str, None, PredefinedSerializer(), optional=True))

    meta = json.load(open(meta_path, encoding="utf-8"))
    st = DatasetSettings()
    st.title, st.subtitle, st.description, st.is_private = meta["title"], meta["subtitle"], meta["description"], False
    st.licenses = [api._new_license(KAGGLE_UPDATE_LICENCE.get(l["name"], l["name"])) for l in meta["licenses"]]
    st.keywords = meta.get("keywords") or []
    st.data = [DatasetSettingsFile.from_dict({
        "name": r["path"], "description": r["description"], "columns": r.get("schema", {}).get("fields", []),
    }) for r in meta.get("resources", [])]
    st.expected_update_frequency = meta.get("expectedUpdateFrequency") or None
    st.user_specified_sources = meta.get("userSpecifiedSources") or None
    req = ApiUpdateDatasetMetadataRequest()
    req.owner_slug, req.dataset_slug = ref_id.split("/")
    req.settings = st
    with api.build_kaggle_client() as k:
        if not (st.expected_update_frequency and st.user_specified_sources):  # never an empty value over a set one
            ask = ApiGetDatasetMetadataRequest()
            ask.owner_slug, ask.dataset_slug = req.owner_slug, req.dataset_slug
            live = k.datasets.dataset_api_client.get_dataset_metadata(ask).info
            st.expected_update_frequency = st.expected_update_frequency or live.expected_update_frequency
            st.user_specified_sources = st.user_specified_sources or live.user_specified_sources
        errors = k.datasets.dataset_api_client.update_dataset_metadata(req).errors
    if errors:
        sys.exit(f"kaggle metadata update refused: {errors}")


def kaggle_wait_ready(api, ref_id, first=45, limit=600):
    """Kaggle drops file descriptions sent while a new version is still being processed."""
    time.sleep(first)
    end = time.time() + limit
    while time.time() < end:
        try:
            if "ready" in str(api.dataset_status(ref_id)).lower():
                return
        except Exception:
            pass  # a new dataset is not visible at once
        time.sleep(15)
    sys.exit(f"kaggle: {ref_id} not ready after {limit} s, descriptions not sent")


def upload_kaggle(name, ed, ref, kaggle_user):
    api = kaggle_api()
    folder = os.path.join(BUILD, name, "kaggle")
    ref_id = f"{kaggle_user}/{name}"
    exists = True
    try:
        api.dataset_status(ref_id)
    except Exception:
        exists = False
    if exists:
        api.dataset_create_version(folder, version_notes=f"Sync from GitHub release {ref}", dir_mode="skip")
    else:
        try:
            api.dataset_create_new(folder, public=True, dir_mode="skip")
        except Exception as e:
            if "licen" not in str(e).lower():
                raise
            meta_p = os.path.join(folder, "dataset-metadata.json")
            meta = json.load(open(meta_p, encoding="utf-8"))
            meta["licenses"] = [{"name": ed["licence"]["kaggle_fallback"]}]
            json.dump(meta, open(meta_p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            log("kaggle: licence name refused, used fallback", ed["licence"]["kaggle_fallback"])
            api.dataset_create_new(folder, public=True, dir_mode="skip")
    kaggle_wait_ready(api, ref_id)
    kaggle_metadata_update(api, ref_id, os.path.join(folder, "dataset-metadata.json"))
    log(f"kaggle: https://www.kaggle.com/datasets/{ref_id}")


def upload_texts(name, hf_user, kaggle_user):
    """Only the card and the Kaggle metadata: no files, no new data version."""
    api, _ = hf_api()
    api.upload_file(path_or_fileobj=os.path.join(BUILD, name, "hf", "README.md"), path_in_repo="README.md",
                    repo_id=f"{hf_user}/{name}", repo_type="dataset", commit_message="Update the dataset card")
    log(f"hf card: https://huggingface.co/datasets/{hf_user}/{name}")
    kaggle_metadata_update(kaggle_api(), f"{kaggle_user}/{name}", os.path.join(BUILD, name, "kaggle", "dataset-metadata.json"))
    log(f"kaggle texts: https://www.kaggle.com/datasets/{kaggle_user}/{name}")


def upload_notebook(name, kaggle_user):
    if not os.path.isdir(os.path.join(BUILD, name, "notebook")):
        log("kaggle notebook: this edition has none")
        return
    api = kaggle_api()
    r = api.kernels_push(os.path.join(BUILD, name, "notebook"))
    if getattr(r, "error", ""):
        sys.exit(f"kaggle notebook: {r.error}")
    if getattr(r, "invalidTags", None) or getattr(r, "invalid_tags", None):
        log(f"kaggle notebook: tags refused: {getattr(r, 'invalidTags', None) or r.invalid_tags}")
    log(f"kaggle notebook: {r.url}")


# ---------- check ----------

def check(name, hf_user, kaggle_user):
    ok = True
    hf_dir = os.path.join(BUILD, name, "hf")
    want = sorted(
        os.path.relpath(os.path.join(d, f), hf_dir) for d, _, fs in os.walk(hf_dir) for f in fs
    )
    try:
        from huggingface_hub import HfApi

        info = HfApi(token=os.environ.get("HF_TOKEN")).dataset_info(f"{hf_user}/{name}", files_metadata=False)
        have = sorted(s.rfilename for s in info.siblings if s.rfilename != ".gitattributes")
        missing = set(want) - set(have)
        extra = set(have) - set(want)
        log(f"hf: {len(have)} files, card licence {info.card_data.get('license') if info.card_data else None}"
            + (f", missing {sorted(missing)}" if missing else "") + (f", extra {sorted(extra)}" if extra else ""))
        ok &= not missing
    except Exception as e:
        log("hf: not live:", type(e).__name__, str(e)[:200])
        ok = False
    try:
        api = kaggle_api()
        names, token = [], None
        while True:  # 200 names a page at most
            page = api.dataset_list_files(f"{kaggle_user}/{name}", page_token=token, page_size=200)
            names += [f.name for f in page.files]
            token = getattr(page, "next_page_token", None) or getattr(page, "nextPageToken", None)
            if not token:
                break
        names.sort()
        want_k = sorted(kaggle_name(f) for f in os.listdir(os.path.join(BUILD, name, "kaggle")) if f != "dataset-metadata.json")
        missing = set(want_k) - set(names)
        log(f"kaggle: {len(names)} files" + (f", missing {sorted(missing)}" if missing else ""))
        ok &= not missing
    except SystemExit as e:
        log("kaggle:", e)
        ok = False
    except Exception as e:
        log("kaggle: not live:", type(e).__name__, str(e)[:200])
        ok = False
    return ok


def main():
    p = argparse.ArgumentParser()
    p.add_argument("name")
    p.add_argument("--ref")
    p.add_argument("--src")
    p.add_argument("--upload", default="")
    p.add_argument("--check", action="store_true")
    p.add_argument("--hf-user")
    p.add_argument("--kaggle-user")
    a = p.parse_args()
    load_env()
    hf_user = a.hf_user or os.environ.get("HF_USER") or "taza-ae"
    kaggle_user = a.kaggle_user or os.environ.get("KAGGLE_USERNAME") or "tazaae"
    targets = [t for t in a.upload.split(",") if t]
    if "hf" in targets or a.check:
        if os.environ.get("HF_TOKEN") and not a.hf_user:
            hf_user = hf_api()[1]
    if targets == ["texts"] and (a.src or a.ref):
        log("texts: --src and --ref are not used, the latest release gives the release name and the row counts")
        a.src = a.ref = None
    ed, ref = build(a.name, a.ref, a.src, hf_user, kaggle_user)
    if "hf" in targets:
        upload_hf(a.name, ed, ref, hf_user)
    if "kaggle" in targets:
        upload_kaggle(a.name, ed, ref, kaggle_user)
    if "texts" in targets:
        upload_texts(a.name, hf_user, kaggle_user)
    if "notebook" in targets:
        upload_notebook(a.name, kaggle_user)
    if a.check:
        sys.exit(0 if check(a.name, hf_user, kaggle_user) else 1)


if __name__ == "__main__":
    main()
