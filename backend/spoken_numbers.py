import re

ONES = {
    "zero": 0, "one": 1, "two": 2, "three": 3,
    "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19
}

TENS = {
    "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90
}

ORDINALS = {
    "first": 1, "1st": 1,
    "second": 2, "2nd": 2,
    "third": 3, "3rd": 3
}

NUMBER_WORDS = set(ONES) | set(TENS) | {
    "hundred", "and"
}

def parse_number_words(words):
    words = words.lower().replace("-", " ").split()
    total = 0
    current = 0
    found = False

    for word in words:
        if word == "and":
            continue
        if word in ONES:
            current += ONES[word]
            found = True
        elif word in TENS:
            current += TENS[word]
            found = True
        elif word == "hundred":
            current = max(current, 1) * 100
            found = True
        else:
            return None

    if not found:
        return None

    return total + current

def number_token(token):
    token = token.lower().strip(".,!?;:")
    if token.isdigit():
        return int(token)

    if token in ORDINALS:
        return ORDINALS[token]

    if "-" in token:
        return parse_number_words(token)

    return ONES.get(token, TENS.get(token))

def normalize_number_sequence(text):
    """Convert spoken number phrases to numeric tokens."""
    tokens = text.lower().split()
    output = []
    i = 0

    while i < len(tokens):
        token = tokens[i].strip(".,!?;:")
        if token in ONES or token in TENS or token in ORDINALS:
            words = []
            j = i

            while j < len(tokens):
                current = tokens[j].strip(".,!?;:")
                if current in NUMBER_WORDS or current in ORDINALS:
                    words.append(current)
                    j += 1
                else:
                    break

            value = parse_number_words(" ".join(words))
            if value is not None:
                output.append(str(value))
                i = j
                continue

        value = number_token(token)
        output.append(str(value) if value is not None else tokens[i])
        i += 1

    return " ".join(output)
