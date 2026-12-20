"""Public URL identifiers for listings.

A listing's public URL is ``<slug>-<public_id>``, e.g.
``3-oroo-bair-zaisan-k7qx2m9a``. Only the trailing ``public_id`` is used
for lookup; the slug part is cosmetic (transliterated title) so old links keep
working after a title edit.
"""

import re
import secrets
import string

from django.utils.text import slugify

PUBLIC_ID_LENGTH = 8
# Lowercase letters + digits, without look-alikes (0/o, 1/l/i).
PUBLIC_ID_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
PUBLIC_ID_RE = re.compile(rf"^[{PUBLIC_ID_ALPHABET}]{{{PUBLIC_ID_LENGTH}}}$")

SLUG_MAX_WORDS_LENGTH = 60

_CYRILLIC_TO_LATIN = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo",
    "ж": "j", "з": "z", "и": "i", "й": "i", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "ө": "o", "п": "p", "р": "r", "с": "s", "т": "t",
    "у": "u", "ү": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh",
    "щ": "sh", "ъ": "", "ы": "y", "ь": "i", "э": "e", "ю": "yu", "я": "ya",
}


def generate_public_id() -> str:
    """Random 8-char id; always contains a letter so it never looks like a pk."""
    while True:
        value = "".join(secrets.choice(PUBLIC_ID_ALPHABET) for _ in range(PUBLIC_ID_LENGTH))
        if any(ch in string.ascii_lowercase for ch in value):
            return value


def transliterate(text: str) -> str:
    return "".join(_CYRILLIC_TO_LATIN.get(ch, ch) for ch in (text or "").lower())


def title_slug(title: str) -> str:
    slug = slugify(transliterate(title))
    if len(slug) > SLUG_MAX_WORDS_LENGTH:
        slug = slug[:SLUG_MAX_WORDS_LENGTH].rsplit("-", 1)[0]
    return slug.strip("-")


def build_slug(title: str, public_id: str) -> str:
    base = title_slug(title)
    return f"{base}-{public_id}" if base else public_id


def parse_ref(ref: str):
    """Return ("public_id", value), ("pk", int) or (None, None)."""
    ref = (ref or "").strip().lower()
    if ref.isdigit():
        return "pk", int(ref)
    candidate = ref.rsplit("-", 1)[-1]
    if PUBLIC_ID_RE.match(candidate):
        return "public_id", candidate
    return None, None
