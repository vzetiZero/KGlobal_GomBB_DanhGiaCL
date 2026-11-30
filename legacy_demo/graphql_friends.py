"""Recover friend records from Facebook GraphQL payloads captured in the browser.

DOM scraping only sees rendered cards and misses virtualized rows. Facebook
loads the friend list through /api/graphql, so captured responses are a better
source for pagination. Shapes vary, so this walks any JSON tree instead of
binding to one query name.
"""
from __future__ import annotations

import re

PROFILE_URL = re.compile(r"^https://(?:www|m|web)\.facebook\.com/(?:(?:people/[^/?#]+/)?[^/?#]+|profile\.php\?id=\d+)")
PROFILE_ID = re.compile(r"^[0-9]{5,}$")
NUMERIC_IN_ID = re.compile(r"([0-9]{5,})")
USER_TYPES = {"user", "friendship", "friend", "profile", "person"}
NOISE_URLS = ("/friends", "/photos", "/posts/", "/videos/", "/reels/", "/story", "/watch", "/groups/", "/events/", "/marketplace/", "/hashtag/")


def iter_nodes(payload):
    """Depth-first walk in document order over every node in a decoded payload."""
    stack = [payload]
    seen = 0
    while stack and seen < 200_000:
        node = stack.pop()
        seen += 1
        if isinstance(node, dict):
            yield node
            stack.extend(reversed(list(node.values())))
        elif isinstance(node, list):
            stack.extend(reversed(node))


def node_link(node: dict) -> str:
    for key in ("url", "profile_url", "profileUrl", "wwwURL", "www_url", "link"):
        value = node.get(key)
        if isinstance(value, str) and PROFILE_URL.match(value):
            return value.split("?")[0].split("#")[0].rstrip("/")
    return ""


def node_id(node: dict) -> str:
    value = node.get("id") or node.get("user_id") or node.get("userID")
    if not isinstance(value, str):
        return ""
    value = value.split(":")[-1]
    if PROFILE_ID.match(value):
        return value
    match = NUMERIC_IN_ID.search(value)
    return match.group(1) if match else ""


def extract_friends(payload) -> list[dict]:
    """Return de-duplicated friend candidates found anywhere in a payload.

    Requires a real profile link or a numeric profile id, so unrelated nodes
    that merely carry a "name" field are not reported as friends.
    """
    found: dict[str, dict] = {}
    for node in iter_nodes(payload):
        name = node.get("name")
        if not isinstance(name, str) or not name.strip() or len(name) > 160:
            continue
        link = node_link(node)
        identifier = node_id(node)
        kind = str(node.get("__typename") or "").lower()
        if not link and not identifier:
            continue
        if not link and kind and not any(token in kind for token in USER_TYPES):
            continue
        if link and any(token in link for token in NOISE_URLS):
            continue
        key = link or identifier
        if key in found:
            continue
        image = node.get("profile_picture") or node.get("profile_picture_depth_1") or node.get("profilePhoto")
        if isinstance(image, dict):
            image = image.get("uri") or image.get("url") or ""
        found[key] = {
            "name": name.strip(),
            "link": link,
            "id": identifier,
            "profile_picture": image if isinstance(image, str) and image.startswith("https://") else "",
            "tagline": node.get("tagline") if isinstance(node.get("tagline"), str) else "",
        }
    return list(found.values())
