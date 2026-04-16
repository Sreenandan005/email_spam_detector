"""
train_model.py
Train a Spam Detection model using:
  - Dataset: SMS Spam Collection (dataset/spam.csv)
  - Pipeline: TF-IDF Vectorizer → Multinomial Naive Bayes
  - Save: model/spam_model.pkl, model/vectorizer.pkl

Usage:
    python train_model.py
"""

import os
import pickle
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
)
from sklearn.pipeline import Pipeline

from utils import preprocess_text

# ─── Constants ────────────────────────────────────────────────────────────────
DATASET_PATH = "dataset/spam.csv"
MODEL_PATH = "model/spam_model.pkl"
VECTORIZER_PATH = "model/vectorizer.pkl"


# ─── Load Dataset ─────────────────────────────────────────────────────────────
def load_dataset(path: str) -> pd.DataFrame:
    """Load the SMS Spam Collection dataset."""
    print(f"\n📂 Loading dataset from: {path}")

    # The Kaggle spam.csv uses latin-1 encoding
    df = pd.read_csv(path, encoding="latin-1")

    # The dataset has 5 columns: v1, v2, Unnamed:2, Unnamed:3, Unnamed:4
    # Keep only v1 (label) and v2 (text)
    df = df[["v1", "v2"]].copy()
    df.columns = ["label", "text"]

    # Drop nulls
    df.dropna(inplace=True)
    df.drop_duplicates(inplace=True)

    print(f"   Total samples: {len(df)}")
    print(f"   Class distribution:\n{df['label'].value_counts().to_string()}")

    return df


# ─── Train Model ──────────────────────────────────────────────────────────────
def train(df: pd.DataFrame):
    """Train TF-IDF + Naive Bayes pipeline."""
    print("\n🔧 Preprocessing text...")
    df["clean_text"] = df["text"].apply(preprocess_text)

    # Convert labels to binary
    df["label_bin"] = df["label"].map({"spam": 1, "ham": 0})

    X = df["clean_text"]
    y = df["label_bin"]

    # Train/test split (80/20)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    print(f"   Train size: {len(X_train)} | Test size: {len(X_test)}")

    # ── Build TF-IDF Vectorizer ──
    print("\n📐 Building TF-IDF Vectorizer...")
    vectorizer = TfidfVectorizer(
        max_features=10000,       # Top 10k features
        ngram_range=(1, 2),       # Unigrams + bigrams
        min_df=2,                 # Ignore very rare terms
        max_df=0.95,              # Ignore very common terms
        sublinear_tf=True,        # Apply log normalization
    )

    X_train_vec = vectorizer.fit_transform(X_train)
    X_test_vec = vectorizer.transform(X_test)

    # ── Train Naive Bayes ──
    print("\n🤖 Training Multinomial Naive Bayes...")
    model = MultinomialNB(alpha=0.1)  # Laplace smoothing
    model.fit(X_train_vec, y_train)

    # ── Evaluate ──
    y_pred = model.predict(X_test_vec)
    accuracy = accuracy_score(y_test, y_pred)

    print(f"\n{'='*50}")
    print(f"   ✅ Accuracy: {accuracy * 100:.2f}%")
    print(f"\n   Classification Report:")
    print(classification_report(y_test, y_pred, target_names=["Ham (Not Spam)", "Spam"]))
    print(f"\n   Confusion Matrix:")
    cm = confusion_matrix(y_test, y_pred)
    print(f"   TN={cm[0,0]:4d}  FP={cm[0,1]:4d}")
    print(f"   FN={cm[1,0]:4d}  TP={cm[1,1]:4d}")
    print(f"{'='*50}")

    return model, vectorizer, accuracy


# ─── Save Model ───────────────────────────────────────────────────────────────
def save_artifacts(model, vectorizer):
    """Persist trained model and vectorizer to disk."""
    os.makedirs("model", exist_ok=True)

    with open(MODEL_PATH, "wb") as f:
        pickle.dump(model, f)

    with open(VECTORIZER_PATH, "wb") as f:
        pickle.dump(vectorizer, f)

    print(f"\n💾 Model saved to:      {MODEL_PATH}")
    print(f"💾 Vectorizer saved to: {VECTORIZER_PATH}")


# ─── Main ─────────────────────────────────────────────────────────────────────
def main():
    print("=" * 50)
    print("  🛡️  AI Gmail Spam Detector — Model Training")
    print("=" * 50)

    # Check dataset
    if not os.path.exists(DATASET_PATH):
        print(f"\n❌ Dataset not found at {DATASET_PATH}")
        print("\n📥 To download the dataset:")
        print("   1. Go to: https://www.kaggle.com/datasets/uciml/sms-spam-collection-dataset")
        print("   2. Download spam.csv")
        print(f"   3. Place it in: {DATASET_PATH}")
        print("\nAlternatively, run: python download_dataset.py")
        return

    df = load_dataset(DATASET_PATH)
    model, vectorizer, accuracy = train(df)
    save_artifacts(model, vectorizer)

    print(f"\n✅ Training complete! Model accuracy: {accuracy * 100:.2f}%")
    print("   Run the Flask app with: python app.py\n")


if __name__ == "__main__":
    main()
