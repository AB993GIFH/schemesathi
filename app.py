import json
import os
from pathlib import Path

import time
from urllib.parse import urlsplit

from flask import Flask, jsonify, render_template, request
from werkzeug.middleware.proxy_fix import ProxyFix

import assistant
import scheme_catalog
from ratelimit import DailyCap, SlidingWindowLimiter
from eligibility import (
    DISCLAIMER,
    STATUS_ELIGIBLE,
    STATUS_NEEDS_INFO,
    ProfileError,
    evaluate_all,
    parse_profile,
)

app = Flask(__name__)
# Reject oversized request bodies (64 KB is plenty for this app).
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

# On Render, set TRUST_PROXY=1 so the visitor's address (not the proxy's) is
# used for rate limiting. Leave it off elsewhere: the header can be forged.
if os.environ.get("TRUST_PROXY") == "1":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)


def _int_env(name, default):
    try:
        return max(1, int(os.environ.get(name, default)))
    except ValueError:
        return default


chat_limiter = SlidingWindowLimiter([
    (_int_env("CHAT_RATE_PER_MINUTE", 8), 60),
    (_int_env("CHAT_RATE_PER_HOUR", 60), 3600),
])
ai_daily_cap = DailyCap(_int_env("AI_DAILY_LIMIT", 300))

BASE_DIR = Path(__file__).resolve().parent

with open(BASE_DIR / "schemes.json", encoding="utf-8") as f:
    _raw_schemes = json.load(f)
if not isinstance(_raw_schemes, list):
    raise RuntimeError("schemes.json must contain a list of schemes")

# Drop unusable and duplicate records; log (without personal data) what was found.
SCHEMES, _problems = scheme_catalog.dedupe(_raw_schemes)
for _problem in _problems:
    app.logger.warning("schemes.json: %s", _problem)
_incomplete = sum(1 for _s in SCHEMES if scheme_catalog.check_scheme(_s)["warnings"])
if _incomplete:
    app.logger.warning("schemes.json: %d record(s) have incomplete or invalid optional fields", _incomplete)


def check(age=None, income=None, occupation=None, gender=None):
    """Legacy helper, kept for compatibility with the original app.

    Returns the original scheme records that are potentially or possibly
    eligible. Blank inputs are unknown, not zero, so they never create a
    match. Raises ProfileError on invalid input.
    """
    profile = parse_profile(
        {"age": age, "income": income, "occupation": occupation, "gender": gender}
    )
    by_id = {s.get("id"): s for s in SCHEMES if isinstance(s, dict)}
    found = []
    for result in evaluate_all(SCHEMES, profile):
        if result["status"] in (STATUS_ELIGIBLE, STATUS_NEEDS_INFO) and result["id"] in by_id:
            found.append(dict(by_id[result["id"]],
                              status=result["status"],
                              status_label=result["status_label"]))
    return found


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/check")
def check_route():
    """Original endpoint: returns a JSON list. Now validated, blank-safe."""
    try:
        return jsonify(check(
            request.args.get("age"),
            request.args.get("income"),
            request.args.get("occupation"),
            request.args.get("gender"),
        ))
    except ProfileError as exc:
        return jsonify({"error": str(exc), "fields": exc.errors}), 400


@app.route("/api/check", methods=["GET", "POST"])
def api_check():
    """Full result: status, criteria met / unknown / not met, per scheme."""
    raw = request.args
    if request.method == "POST":
        raw = request.get_json(silent=True)
        if not isinstance(raw, dict):
            return jsonify({"error": "Send a JSON object."}), 400
    try:
        profile = parse_profile(raw)
    except ProfileError as exc:
        return jsonify({"error": str(exc), "fields": exc.errors}), 400
    by_id = {s["id"]: s for s in SCHEMES}
    results = evaluate_all(SCHEMES, profile)
    for result in results:
        # Department, links and verification come from the checked catalog.
        result.update(scheme_catalog.verification_info(by_id[result["id"]]))
    return jsonify({
        "disclaimer": DISCLAIMER,
        "provided": sorted(profile),
        "results": results,
    })


def _filter_arg(name, limit=100):
    value = request.args.get(name, "").strip()
    return value[:limit]


@app.route("/api/schemes")
def api_schemes():
    """Browse the catalog. Filters: category, state, occupation, group, q."""
    q = request.args.get("q", "")
    if len(q) > 100:
        return jsonify({"error": "Search text is too long."}), 400
    matches = scheme_catalog.filter_schemes(
        SCHEMES,
        category=_filter_arg("category"),
        state=_filter_arg("state"),
        occupation=_filter_arg("occupation"),
        group=_filter_arg("group"),
        district=_filter_arg("district"),
        q=q,
        include_central=request.args.get("include_central", "1") != "0",
    )
    return jsonify({
        "count": len(matches),
        "schemes": [scheme_catalog.public_view(s) for s in matches],
        "filters": {
            "categories": sorted({s["category"] for s in SCHEMES if s.get("category")}),
            "states": sorted({s["state"] for s in SCHEMES if s.get("state")}),
        },
    })


@app.route("/api/map")
def api_map():
    """Scheme counts per state and union territory, for the map screen."""
    return jsonify(scheme_catalog.map_summary(SCHEMES))


@app.route("/api/schemes/<scheme_id>")
def api_scheme_detail(scheme_id):
    for s in SCHEMES:
        if s["id"] == scheme_id:
            return jsonify(scheme_catalog.public_view(s))
    return jsonify({"error": "Scheme not found."}), 404


@app.errorhandler(413)
def too_large(_error):
    return jsonify({"error": "Request is too large."}), 413


def _same_origin():
    """Reject browser requests that come from another website."""
    origin = request.headers.get("Origin")
    if not origin:
        return True          # not a browser cross-site request (e.g. curl)
    allowed = {o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip()}
    if origin in allowed:
        return True
    try:
        return urlsplit(origin).netloc == request.host
    except ValueError:
        return False


@app.route("/api/chat/status")
def api_chat_status():
    return jsonify(assistant.public_status())


@app.route("/api/chat", methods=["POST"])
def api_chat():
    """SchemeSathi AI. Reply says whether it is live AI, demo or fallback."""
    if not _same_origin():
        return jsonify({"error": "Request not allowed."}), 403
    if not request.is_json:
        return jsonify({"error": "Send JSON with Content-Type: application/json."}), 415
    allowed, retry_after = chat_limiter.check(request.remote_addr or "unknown")
    if not allowed:
        response = jsonify({"error": "Too many questions. Please wait a moment.",
                            "retry_after": retry_after})
        response.status_code = 429
        response.headers["Retry-After"] = str(retry_after)
        return response
    try:
        message, history, lang = assistant.parse_chat_request(
            request.get_json(silent=True))
    except assistant.ChatRequestError as exc:
        return jsonify({"error": str(exc)}), 400
    started = time.monotonic()
    result = assistant.answer(message, history, lang, SCHEMES,
                              allow_live=ai_daily_cap.take)
    # Log the outcome only, never the question or the answer.
    app.logger.info("chat mode=%s provider=%s ms=%d", result["mode"],
                    result["provider"], (time.monotonic() - started) * 1000)
    return jsonify(result)


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
