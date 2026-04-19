"""
AI Gmail Spam Detection System
Main Flask Application Entry Point
"""

import os
import json
import pickle
import logging
from flask import Flask, redirect, url_for, session, request, jsonify, render_template
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
import google.auth.transport.requests
from dotenv import load_dotenv

from gmail_fetch import fetch_emails
from predict import predict_spam

# ─── Load Environment Variables ───────────────────────────────────────────────
load_dotenv()

# ─── App Setup ────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-secret-key-change-in-prod")

# Allow HTTP for local dev (remove in production)
if os.environ.get("FLASK_ENV", "development") == "development":
    os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ─── OAuth2 Config ────────────────────────────────────────────────────────────
# Check Render's secret file path first, then fall back to local path
CLIENT_SECRETS_FILE = (
    "/etc/secrets/credentials.json"
    if os.path.exists("/etc/secrets/credentials.json")
    else "credentials.json"
)
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "openid",
]
REDIRECT_URI = os.environ.get("REDIRECT_URI", "http://localhost:5000/oauth2callback")


# ─── Helper ───────────────────────────────────────────────────────────────────
def credentials_to_dict(creds):
    return {
        "token": creds.token,
        "refresh_token": creds.refresh_token,
        "token_uri": creds.token_uri,
        "client_id": creds.client_id,
        "client_secret": creds.client_secret,
        "scopes": creds.scopes,
    }


def get_credentials():
    if "credentials" not in session:
        return None
    creds = Credentials(**session["credentials"])
    # Auto-refresh if expired
    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(google.auth.transport.requests.Request())
            session["credentials"] = credentials_to_dict(creds)
        except Exception as e:
            logger.error(f"Token refresh failed: {e}")
            return None
    return creds


# ─── Routes ───────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    user = session.get("user_info")
    return render_template("index.html", user=user)


@app.route("/login")
def login():
    """Initiate Google OAuth2 flow."""
    if not os.path.exists(CLIENT_SECRETS_FILE):
        return jsonify({
            "error": "credentials.json not found. Please follow the setup guide to configure Google OAuth."
        }), 500

    flow = Flow.from_client_secrets_file(
        CLIENT_SECRETS_FILE,
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI,
    )
    auth_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
        code_verifier=flow.code_verifier,
    )
    session["state"] = state
    session["code_verifier"] = flow.code_verifier
    return redirect(auth_url)


@app.route("/oauth2callback")
def oauth2callback():
    """Handle OAuth2 callback from Google."""
    state = session.get("state")
    if not state:
        return redirect(url_for("index"))

    flow = Flow.from_client_secrets_file(
        CLIENT_SECRETS_FILE,
        scopes=SCOPES,
        state=state,
        redirect_uri=REDIRECT_URI,
    )
    flow.code_verifier = session.get("code_verifier")
    flow.fetch_token(authorization_response=request.url)
    creds = flow.credentials
    session["credentials"] = credentials_to_dict(creds)

    # Fetch user profile info
    try:
        service = build("oauth2", "v2", credentials=creds)
        user_info = service.userinfo().get().execute()
        session["user_info"] = {
            "name": user_info.get("name", ""),
            "email": user_info.get("email", ""),
            "picture": user_info.get("picture", ""),
        }
    except Exception as e:
        logger.error(f"Failed to fetch user info: {e}")

    return redirect(url_for("index"))


@app.route("/logout")
def logout():
    """Clear session and log out."""
    session.clear()
    return redirect(url_for("index"))


@app.route("/api/status")
def api_status():
    """Check authentication status."""
    creds = get_credentials()
    user = session.get("user_info")
    return jsonify({
        "authenticated": creds is not None,
        "user": user,
    })


@app.route("/api/fetch_emails")
def api_fetch_emails():
    """Fetch emails from Gmail and classify them."""
    creds = get_credentials()
    if not creds:
        return jsonify({"error": "Not authenticated", "redirect": "/login"}), 401

    try:
        # Fetch raw emails from Gmail API
        raw_emails = fetch_emails(creds)

        if not raw_emails:
            return jsonify({"emails": [], "stats": {"total": 0, "spam": 0, "not_spam": 0}})

        # Run spam prediction on each email
        results = []
        for email in raw_emails:
            prediction = predict_spam(email.get("subject", ""), email.get("body", ""))
            results.append({
                **email,
                "prediction": prediction["label"],
                "confidence": round(prediction["confidence"] * 100, 1),
                "phishing_links": prediction.get("phishing_links", []),
            })

        # Build statistics
        spam_count = sum(1 for e in results if e["prediction"] == "Spam")
        stats = {
            "total": len(results),
            "spam": spam_count,
            "not_spam": len(results) - spam_count,
            "spam_percentage": round((spam_count / len(results)) * 100, 1) if results else 0,
        }

        return jsonify({"emails": results, "stats": stats})

    except Exception as e:
        logger.error(f"Error fetching/classifying emails: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/model_info")
def api_model_info():
    """Return info about the loaded ML model."""
    model_path = "model/spam_model.pkl"
    vectorizer_path = "model/vectorizer.pkl"

    if os.path.exists(model_path) and os.path.exists(vectorizer_path):
        return jsonify({
            "model_loaded": True,
            "model_file": model_path,
            "algorithm": "Multinomial Naive Bayes",
            "vectorizer": "TF-IDF",
        })
    return jsonify({"model_loaded": False, "message": "Run train_model.py first"})


# ─── Run ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("\n🚀 AI Gmail Spam Detector running at http://localhost:5000\n")
    app.run(debug=True, port=5000)
