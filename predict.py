"""
predict.py
Spam prediction module:
- Loads trained model & vectorizer
- Preprocesses incoming email text
- Returns spam/ham classification with confidence score
- BONUS: Phishing link detection
"""

import os
import re
import pickle
import logging
from functools import lru_cache

from utils import preprocess_text

logger = logging.getLogger(__name__)

MODEL_PATH = "model/spam_model.pkl"
VECTORIZER_PATH = "model/vectorizer.pkl"

# ─── Phishing Detection Patterns ─────────────────────────────────────────────
PHISHING_PATTERNS = [
    r"verify\s+your\s+(account|identity|email|password)",
    r"click\s+here\s+to\s+(confirm|verify|update|activate)",
    r"your\s+account\s+(has\s+been|will\s+be)\s+(suspended|locked|disabled)",
    r"update\s+your\s+(billing|payment|credit\s+card)\s+information",
    r"you\s+have\s+(won|been\s+selected|been\s+chosen)",
    r"(prize|lottery|jackpot|winner|reward)",
    r"(urgent|immediate)\s+action\s+required",
    r"confirm\s+your\s+identity",
    r"(bank|paypal|amazon|apple|google|microsoft)\s+security\s+alert",
    r"password\s+(expired|reset\s+required)",
    r"unusual\s+(activity|sign.in)\s+detected",
    r"limited\s+time\s+offer",
    r"claim\s+your\s+(reward|prize|gift)",
    r"bit\.ly|tinyurl|t\.co|goo\.gl|ow\.ly",   # URL shorteners (phishing red flag)
]

SUSPICIOUS_DOMAINS = [
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly",
    "cutt.ly", "rb.gy", "is.gd", "buff.ly",
]


# ─── Lazy Model Loader ────────────────────────────────────────────────────────
_model = None
_vectorizer = None


def _load_model():
    """Load model and vectorizer from disk (once, cached)."""
    global _model, _vectorizer

    if _model is not None and _vectorizer is not None:
        return True

    if not os.path.exists(MODEL_PATH) or not os.path.exists(VECTORIZER_PATH):
        logger.error(
            "Model files not found. Run: python train_model.py"
        )
        return False

    try:
        with open(MODEL_PATH, "rb") as f:
            _model = pickle.load(f)
        with open(VECTORIZER_PATH, "rb") as f:
            _vectorizer = pickle.load(f)
        logger.info("✅ ML model loaded successfully.")
        return True
    except Exception as e:
        logger.error(f"Failed to load model: {e}")
        return False


# ─── Phishing Link Scanner ────────────────────────────────────────────────────
def detect_phishing_links(text: str) -> list[str]:
    """
    Scan email body for suspicious URLs and phishing patterns.
    Returns list of detected threat descriptions.
    """
    threats = []
    text_lower = text.lower()

    # Check phishing text patterns
    for pattern in PHISHING_PATTERNS:
        if re.search(pattern, text_lower, re.IGNORECASE):
            threats.append(f"Pattern: {pattern[:40]}...")

    # Extract and check URLs
    urls = re.findall(r"https?://[^\s<>\"']+", text, re.IGNORECASE)
    for url in urls:
        for domain in SUSPICIOUS_DOMAINS:
            if domain in url.lower():
                threats.append(f"Suspicious URL shortener: {url[:60]}")
                break

    # Deduplicate
    return list(dict.fromkeys(threats))[:5]  # Cap at 5 threats


# ─── Main Prediction Function ─────────────────────────────────────────────────
def predict_spam(subject: str, body: str) -> dict:
    """
    Classify an email as Spam or Not Spam.

    Args:
        subject: Email subject line
        body:    Email body text

    Returns:
        dict with keys:
          - label:      "Spam" | "Not Spam"
          - confidence: float 0.0–1.0
          - phishing_links: list of detected phishing indicators
    """
    # Combine subject + body (subject carries strong signal)
    combined_text = f"{subject} {subject} {body}"  # Weight subject 2x

    # Phishing detection (runs regardless of model)
    phishing_links = detect_phishing_links(combined_text)

    # Load ML model
    if not _load_model():
        # Fallback: rule-based if model not available
        spam_keywords = [
            "free", "win", "won", "prize", "claim", "offer", "click here",
            "urgent", "act now", "limited time", "congratulations", "selected",
            "discount", "100%", "guaranteed", "cash", "money", "lottery",
        ]
        text_lower = combined_text.lower()
        keyword_hits = sum(1 for kw in spam_keywords if kw in text_lower)
        if keyword_hits >= 3 or phishing_links:
            return {"label": "Spam", "confidence": 0.65, "phishing_links": phishing_links}
        return {"label": "Not Spam", "confidence": 0.70, "phishing_links": phishing_links}

    # Preprocess
    clean = preprocess_text(combined_text)

    # Vectorize
    try:
        features = _vectorizer.transform([clean])
    except Exception as e:
        logger.error(f"Vectorization error: {e}")
        return {"label": "Not Spam", "confidence": 0.5, "phishing_links": phishing_links}

    # Predict
    prediction = _model.predict(features)[0]
    probabilities = _model.predict_proba(features)[0]

    label = "Spam" if prediction == 1 else "Not Spam"
    confidence = float(probabilities[prediction])

    # Boost confidence to Spam if phishing links detected
    if phishing_links and label == "Not Spam" and confidence < 0.80:
        label = "Spam"
        confidence = max(confidence, 0.72)

    return {
        "label": label,
        "confidence": confidence,
        "phishing_links": phishing_links,
    }


# ─── CLI Test ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    test_cases = [
        (
            "Congratulations! You've won a FREE iPhone 15!",
            "Click here to claim your prize now. Limited time offer! Act immediately!"
        ),
        (
            "Team meeting rescheduled to Thursday",
            "Hi, just a heads up that our weekly sync has been moved to Thursday at 2pm."
        ),
        (
            "URGENT: Your account will be suspended",
            "Verify your identity immediately to avoid suspension. Click here: bit.ly/abc123"
        ),
        (
            "Invoice attached for your records",
            "Please find attached the invoice for last month's services. Let me know if you have questions."
        ),
    ]

    print("\n🔍 Spam Prediction Test\n" + "="*50)
    for subject, body in test_cases:
        result = predict_spam(subject, body)
        icon = "🔴" if result["label"] == "Spam" else "🟢"
        print(f"\n{icon} [{result['label']:8s}] ({result['confidence']*100:.1f}%)")
        print(f"   Subject: {subject[:60]}")
        if result["phishing_links"]:
            print(f"   ⚠️  Phishing: {result['phishing_links'][0][:60]}")
