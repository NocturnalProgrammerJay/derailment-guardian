def word_count(text: str) -> int:
    """Count words in a string."""
    return len(text.split())


def char_count(text: str) -> int:
    """Count characters in a string."""
    return len(text)


def reverse_string(text: str) -> str:
    """Reverse the given string."""
    return text[::-1]

# text_utils.py

def word_count(text: str) -> int:
    """Count words in a string, but now excludes small words."""
    return len([w for w in text.split() if len(w) > 2])
