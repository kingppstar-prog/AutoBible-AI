import re
from spoken_numbers import normalize_number_sequence

BOOKS = [
    "Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy",
    "Joshua", "Judges", "Ruth", "1 Samuel", "2 Samuel",
    "1 Kings", "2 Kings", "1 Chronicles", "2 Chronicles",
    "Ezra", "Nehemiah", "Esther", "Job", "Psalms", "Proverbs",
    "Ecclesiastes", "Song of Solomon", "Isaiah", "Jeremiah",
    "Lamentations", "Ezekiel", "Daniel", "Hosea", "Joel", "Amos",
    "Obadiah", "Jonah", "Micah", "Nahum", "Habakkuk",
    "Zephaniah", "Haggai", "Zechariah", "Malachi",
    "Matthew", "Mark", "Luke", "John", "Acts", "Romans",
    "1 Corinthians", "2 Corinthians", "Galatians", "Ephesians",
    "Philippians", "Colossians", "1 Thessalonians",
    "2 Thessalonians", "1 Timothy", "2 Timothy", "Titus",
    "Philemon", "Hebrews", "James", "1 Peter", "2 Peter",
    "1 John", "2 John", "3 John", "Jude", "Revelation"
]

ALIASES = {
    "ps": "Psalms", "psalm": "Psalms",
    "song": "Song of Solomon", "songs": "Song of Solomon",
    "canticles": "Song of Solomon",
    "rev": "Revelation", "revelations": "Revelation",
    "jn": "John", "jhn": "John",
    "mt": "Matthew", "matt": "Matthew",
    "mk": "Mark", "lk": "Luke",
    "rom": "Romans", "rm": "Romans",
    "1 cor": "1 Corinthians", "first cor": "1 Corinthians",
    "first corinthians": "1 Corinthians",
    "2 cor": "2 Corinthians", "second cor": "2 Corinthians",
    "second corinthians": "2 Corinthians",
    "3 john": "3 John",
    "1 thess": "1 Thessalonians",
    "first thess": "1 Thessalonians",
    "2 thess": "2 Thessalonians",
    "second thess": "2 Thessalonians",
    "1 tim": "1 Timothy", "first tim": "1 Timothy",
    "2 tim": "2 Timothy", "second tim": "2 Timothy",
    "1 pet": "1 Peter", "first peter": "1 Peter",
    "2 pet": "2 Peter", "second peter": "2 Peter",
    "first samuel": "1 Samuel",
    "second samuel": "2 Samuel",
    "first kings": "1 Kings",
    "second kings": "2 Kings",
    "first chronicles": "1 Chronicles",
    "second chronicles": "2 Chronicles",
    "first john": "1 John",
    "second john": "2 John",
    "third john": "3 John",
}

# Automatically recognize spoken ordinal names for numbered Bible books.
_ORDINALS = {
    "1": "first",
    "2": "second",
    "3": "third",
}

for _book in BOOKS:
    _parts = _book.split(" ", 1)
    if len(_parts) == 2 and _parts[0] in _ORDINALS:
        ALIASES.setdefault(
            f"{_ORDINALS[_parts[0]]} {_parts[1].lower()}",
            _book
        )

BOOK_LOOKUP = {book.lower(): i + 1 for i, book in enumerate(BOOKS)}

# Match full Bible book names and their recognized aliases.
_BOOK_NAMES = set(BOOKS) | set(ALIASES)
BOOK_PATTERN = "|".join(
    re.escape(name)
    for name in sorted(_BOOK_NAMES, key=len, reverse=True)
)


def normalize_book(name):
    key = re.sub(r"\s+", " ", name.strip().lower())
    if key in ALIASES:
        return ALIASES[key]
    for book in BOOKS:
        if book.lower() == key:
            return book
    return None

def _number(value):
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_numeric_tail(tail, book=None):
    from spoken_numbers import parse_number_words

    tail = tail.lower().strip()

    def number(part):
        part = part.strip().strip(" ,.")
        if part.isdigit():
            return int(part)
        return parse_number_words(part)

    # Explicit chapter and verse wording.
    explicit = re.search(
        r"\bchapter\s+(.+?)\s+verses?\s+(.+)$", tail
    )
    if explicit:
        chapter = number(explicit.group(1))
        verse_part = explicit.group(2).strip()
        range_match = re.fullmatch(r"(.+?)\s*-\s*(.+)", verse_part)
        if range_match:
            verse = number(range_match.group(1))
            end_verse = number(range_match.group(2))
        else:
            verse = number(verse_part)
            end_verse = None
        if chapter is not None and verse is not None:
            return chapter, verse, None, end_verse
        return None

    tail = re.sub(r"\bchapter\b", " ", tail)
    tail = re.sub(r"\bverses?\b", " ", tail)
    tail = re.sub(r"\s+", " ", tail).strip(" ,.")

    # Written references: 3:16, 3:16-18, 3:16-4:2.
    match = re.fullmatch(
        r"(\d+)\s*:\s*(\d+)"
        r"(?:\s*-\s*(?:(\d+)\s*:\s*)?(\d+))?",
        tail
    )
    if match:
        chapter, verse, end_chapter, end_verse = match.groups()
        return (
            int(chapter), int(verse),
            int(end_chapter) if end_chapter else None,
            int(end_verse) if end_verse else None
        )

    # AUTOBIBLE_PSALMS_COMPOUND_NUMBER_FIX
    # "Psalm twenty three" means Psalm chapter 23.
    # Explicit colon references such as Psalm 20:3 remain unchanged.
    # Other books retain their existing chapter/verse interpretation.
    if book == "Psalms":
        combined = parse_number_words(tail)
        if combined is not None and 1 <= combined <= 150:
            return combined, None, None, None

    # Spoken or numeric chapter followed by verse:
    # "three sixteen", "eight twenty-eight", "3 16".
    parts = tail.split()
    if len(parts) == 2:
        chapter = number(parts[0])
        verse = number(parts[1])
        if chapter is not None and verse is not None:
            return chapter, verse, None, None

    # A single number means a chapter reference:
    # "Psalm twenty-three".
    value = number(tail)
    if value is not None:
        return value, None, None, None

    return None

def parse_reference(text):
    if not text:
        return None

    original = text.strip()
    text = re.sub(r"\bchapter\s+", " ", original, flags=re.I)
    match = re.fullmatch(
        rf"\s*({BOOK_PATTERN})\s+(.+?)\s*",
        text,
        flags=re.I
    )
    if not match:
        return None

    raw_book, tail = match.groups()
    book = normalize_book(raw_book)
    if not book:
        return None

    numbers = _parse_numeric_tail(tail, book)
    if not numbers:
        return None

    chapter, verse, end_chapter, end_verse = numbers
    if chapter < 1 or chapter > 200:
        return None
    if verse is not None and not 1 <= verse <= 200:
        return None
    if end_verse is not None and not 1 <= end_verse <= 200:
        return None

    return {
        "book": book,
        "book_number": BOOK_LOOKUP[book.lower()],
        "chapter": chapter,
        "verse": verse,
        "end_chapter": end_chapter,
        "end_verse": end_verse,
        "original": original
    }


def extract_references(text):
    if not text:
        return []

    results = []

    book_pattern = re.compile(
        rf"(?<!\w)({BOOK_PATTERN})\b",
        re.I
    )

    for book_match in book_pattern.finditer(text):
        start = book_match.start()
        tail_start = book_match.end()

        # Stop at likely sentence boundaries.
        tail = text[tail_start:]
        boundary = re.search(r"[,;.!?\n]", tail)
        if boundary:
            tail = tail[:boundary.start()]

        words = list(re.finditer(r"\S+", tail))
        best = None

        # Try progressively longer phrases, retaining the longest valid reference.
        for count in range(1, min(len(words), 8) + 1):
            candidate_end = words[count - 1].end()
            candidate = text[start:tail_start + candidate_end].strip()

            parsed = parse_reference(candidate)
            if parsed:
                best = (parsed, tail_start + candidate_end)

        if best:
            parsed, end = best
            parsed["start"] = start
            parsed["end"] = end
            results.append(parsed)

    unique = []
    seen = set()

    for item in results:
        key = (
            item["book_number"],
            item["chapter"],
            item["verse"],
            item["end_chapter"],
            item["end_verse"]
        )
        if key not in seen:
            seen.add(key)
            unique.append(item)

    return unique

