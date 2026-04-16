"""
utils.py
Shared utilities for spam detection pipeline.
Contains the single source of truth for text preprocessing,
used by both train_model.py and predict.py.
"""

import re


# ─── Unified Stopwords Set ────────────────────────────────────────────────────
# Comprehensive English stopwords (no NLTK dependency required)
STOPWORDS = {
    "i", "me", "my", "myself", "we", "our", "ours", "ourselves", "you", "your",
    "yours", "yourself", "yourselves", "he", "him", "his", "himself", "she",
    "her", "hers", "herself", "it", "its", "itself", "they", "them", "their",
    "theirs", "themselves", "what", "which", "who", "whom", "this", "that",
    "these", "those", "am", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "having", "do", "does", "did", "doing", "a", "an",
    "the", "and", "but", "if", "or", "because", "as", "until", "while", "of",
    "at", "by", "for", "with", "about", "against", "between", "into", "through",
    "during", "before", "after", "above", "below", "to", "from", "up", "down",
    "in", "out", "on", "off", "over", "under", "again", "further", "then",
    "once", "here", "there", "when", "where", "why", "how", "all", "both",
    "each", "few", "more", "most", "other", "some", "such", "no", "nor", "not",
    "only", "own", "same", "so", "than", "too", "very", "s", "t", "can", "will",
    "just", "don", "should", "now", "d", "ll", "m", "o", "re", "ve", "y",
    "ain", "aren", "couldn", "didn", "doesn", "hadn", "hasn", "haven",
    "isn", "ma", "mightn", "mustn", "needn", "shan", "shouldn", "wasn",
    "weren", "won", "wouldn",
}


# ─── Shared Text Preprocessing ────────────────────────────────────────────────
def preprocess_text(text: str) -> str:
    """
    Clean and normalize text for the ML model.
    This is the single source of truth — used by both training and prediction.

    Steps:
    1. Lowercase
    2. Remove HTML tags
    3. Replace URLs → 'url'
    4. Replace email addresses → 'email'
    5. Replace phone numbers → 'phone'
    6. Remove punctuation & special characters
    7. Remove stopwords
    8. Collapse whitespace
    """
    if not isinstance(text, str):
        return ""

    # Lowercase
    text = text.lower()

    # Remove HTML tags
    text = re.sub(r"<[^>]+>", " ", text)

    # Remove URLs
    text = re.sub(r"http\S+|www\S+|https\S+", " url ", text, flags=re.MULTILINE)

    # Remove email addresses
    text = re.sub(r"\S+@\S+", " email ", text)

    # Remove phone numbers
    text = re.sub(r"\b\d{10,}\b|\b\d{3}[-.\s]\d{3}[-.\s]\d{4}\b", " phone ", text)

    # Remove punctuation and special characters
    text = re.sub(r"[^a-z0-9\s]", " ", text)

    # Tokenize and remove stopwords
    tokens = text.split()
    tokens = [t for t in tokens if t not in STOPWORDS and len(t) > 1]

    return " ".join(tokens)
