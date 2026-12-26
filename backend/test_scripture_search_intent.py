"""Regression tests: live Scripture search needs an explicit Bible cue."""

from retrieval_pipeline import has_scripture_search_intent


def main():
    checks = {
        "faith": False,
        "hope": False,
        "Jesus": False,
        "John three sixteen": True,
        "Turn to 1 Kings 2:5": True,
        "What does Scripture say about forgiveness?": True,
        "David and Goliath": True,
    }
    for phrase, expected in checks.items():
        actual = has_scripture_search_intent(phrase)
        if actual is not expected:
            raise AssertionError(
                f"{phrase!r}: expected {expected}, received {actual}"
            )
        print(f"PASS: {phrase} -> {actual}")
    print("ALL SCRIPTURE SEARCH INTENT TESTS PASSED.")


if __name__ == "__main__":
    main()
