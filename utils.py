import os
import re
import urllib.parse
from typing import Mapping, Optional


def sanitize(name: Optional[str]) -> str:
    return re.sub(r'[\\/*?:"<>|]', "_", name) if name else "album"


def extract_filename(cd: Optional[str]) -> Optional[str]:
    if not cd:
        return None

    m = re.search(r"filename\*\s*=\s*[^']*'[^']*'([^;]+)", cd, flags=re.I)
    if m:
        return urllib.parse.unquote(m.group(1)).strip('"')

    m = re.search(r'filename\s*=\s*"([^"]+)"', cd, flags=re.I)
    if m:
        return m.group(1)

    m = re.search(r"filename\s*=\s*([^;]+)", cd, flags=re.I)
    if m:
        return m.group(1).strip('"')

    return None


def dedupe_path(path: str) -> str:
    if not os.path.exists(path):
        return path

    base, ext = os.path.splitext(path)
    i = 1
    while True:
        candidate = f"{base} ({i}){ext}"
        if not os.path.exists(candidate):
            return candidate
        i += 1


def get_filename(
    url: str,
    suggested_name: Optional[str],
    headers: Mapping[str, str],
) -> str:
    fallback = os.path.basename(url)
    ext = os.path.splitext(fallback)[1]

    if suggested_name:
        name = sanitize(suggested_name)
        if not os.path.splitext(name)[1]:
            name += ext
        return name

    cd = headers.get("Content-Disposition") or headers.get("content-disposition")
    pretty = extract_filename(cd)
    name = sanitize(pretty) if pretty else sanitize(fallback)

    if not os.path.splitext(name)[1]:
        name += ext

    return name