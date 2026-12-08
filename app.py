from dotenv import load_dotenv

load_dotenv()

from flask import Flask, render_template, request, redirect, url_for
import os
import time
import requests
from flask import jsonify

# Keep Google reviews in memory so we don't call the (paid) Places API
# on every homepage visit.
REVIEWS_CACHE_SECONDS = 60 * 60  # 1 hour
_reviews_cache = {"data": None, "fetched_at": 0.0}


def get_google_reviews():

    now = time.time()

    if (_reviews_cache["data"] is not None
            and now - _reviews_cache["fetched_at"] < REVIEWS_CACHE_SECONDS):
        return _reviews_cache["data"]

    data = fetch_google_reviews()

    if data is not None:
        _reviews_cache["data"] = data
        _reviews_cache["fetched_at"] = now
        return data

    # If Google is unavailable, keep showing the last reviews we had
    return _reviews_cache["data"]


def fetch_google_reviews():

    api_key = os.getenv("GOOGLE_MAPS_API_KEY")
    place_id = os.getenv("GOOGLE_PLACE_ID")

    if not api_key or not place_id:
        return None

    url = f"https://places.googleapis.com/v1/places/{place_id}"

    headers = {
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": "displayName,rating,userRatingCount,reviews"
    }

    try:
        response = requests.get(
            url,
            headers=headers,
            timeout=10
        )

        response.raise_for_status()

        return response.json()

    except requests.RequestException as error:
        print("Google API error:", error)

        return None

app = Flask(__name__)

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/menu')
def menu():
    return render_template('menu.html')

@app.route("/about")
def about():
    return render_template("about.html")

@app.route("/contact")
def contact():
    return render_template("contact.html")

@app.route("/favicon.ico")
def favicon():
    return redirect(url_for("static", filename="images/logo.png"))

@app.route("/api/reviews")
def reviews():

    data = get_google_reviews()

    if data is None:
        return jsonify({
            "error": "Unable to load reviews"
        }), 500

    return jsonify(data)



@app.route("/newsletter-signup", methods=["POST"])
def newsletter_signup():

    email = request.form.get("email", "").strip().lower()

    consent = request.form.get("consent")

    # Honeypot spam field
    website = request.form.get("website", "")

    # Reject bots
    if website:
        return redirect(url_for("index"))

    # Check email exists
    if not email:
        return redirect(url_for("index") + "?newsletter=invalid#newsletter")

    # Check consent
    if consent != "yes":
        return redirect(url_for("index") + "?newsletter=consent#newsletter")

    script_url = os.getenv("NEWSLETTER_SCRIPT_URL")
    secret = os.getenv("NEWSLETTER_SECRET")

    # Make sure configuration exists
    if not script_url or not secret:
        print("Newsletter configuration missing")
        return redirect(url_for("index") + "?newsletter=error#newsletter")

    # Data to send to Google Sheets
    data = {
        "email": email,
        "consent": True,
        "token": secret,
        "website": website
    }

    try:

        response = requests.post(
            script_url,
            json=data,
            timeout=15
        )

        response.raise_for_status()

        result = response.json()

        if result.get("result") == "Success":
            return redirect(url_for("index") + "?newsletter=success#newsletter")

        elif result.get("result") == "Already subscribed":
            return redirect(url_for("index") + "?newsletter=duplicate#newsletter")

        else:
            print("Newsletter response:", result)

            return redirect(url_for("index") + "?newsletter=error#newsletter")

    except Exception as error:

        print("Newsletter error:", error)

        return redirect(url_for("index") + "?newsletter=error#newsletter")

if __name__ == '__main__':
    # Local testing only. On the live server, start the site with:
    #     gunicorn app:app
    # Debug mode is off unless FLASK_DEBUG=1 is set, so it is never
    # switched on by accident in production.
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")