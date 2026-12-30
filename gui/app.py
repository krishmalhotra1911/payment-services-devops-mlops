import os
import requests
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

PAYMENT_API_URL = os.getenv("PAYMENT_API_URL", "http://localhost:8088").rstrip("/")
REQUEST_TIMEOUT = 10


def forward_request(method, endpoint, **kwargs):
    """Forward an HTTP request to the Payment Service and return JSON/text safely."""
    url = f"{PAYMENT_API_URL}{endpoint}"
    try:
        resp = requests.request(method, url, timeout=REQUEST_TIMEOUT, **kwargs)
        content_type = resp.headers.get("Content-Type", "")
        if "application/json" in content_type and resp.text:
            body = resp.json()
        else:
            body = {"message": resp.text} if resp.text else {"status": "No Content"}
        return jsonify({"ok": resp.ok, "status_code": resp.status_code, "data": body}), resp.status_code if resp.status_code < 500 else 502
    except requests.exceptions.RequestException as exc:
        return jsonify({"ok": False, "status_code": 503, "error": f"Payment Service unreachable: {exc}"}), 503


@app.route("/")
def index():
    return render_template("index.html", api_url=PAYMENT_API_URL)


@app.route("/api/status", methods=["GET"])
def status():
    return forward_request("GET", "/payment/status")


@app.route("/api/cards", methods=["GET"])
def get_cards():
    return forward_request("GET", "/payment/allcards")


@app.route("/api/cards", methods=["POST"])
def add_card():
    return forward_request("POST", "/payment/addcard", json=request.get_json(silent=True) or {})


@app.route("/api/cards/topup", methods=["PUT"])
def topup_card():
    return forward_request("PUT", "/payment/topupcard", json=request.get_json(silent=True) or {})


@app.route("/api/cards/<card_number>", methods=["DELETE"])
def delete_card(card_number):
    return forward_request("DELETE", f"/payment/deletecard/{card_number}")


@app.route("/api/payment/initiate", methods=["POST"])
def initiate_payment():
    return forward_request("POST", "/payment/initiate", json=request.get_json(silent=True) or {})


@app.route("/api/payment/verify", methods=["POST"])
def verify_payment():
    return forward_request("POST", "/payment/verify", json=request.get_json(silent=True) or {})


@app.route("/api/payment/refund", methods=["POST"])
def refund_payment():
    payload = request.get_json(silent=True) or {}
    tx_id = payload.get("transactionId", "")
    return forward_request("POST", "/payment/refund", data=tx_id, headers={"Content-Type": "text/plain"})


@app.route("/api/payment/history/<card_number>", methods=["GET"])
def payment_history(card_number):
    return forward_request("GET", f"/payment/history/{card_number}")


@app.route("/api/payment/fraud-check/<transaction_id>", methods=["GET"])
def fraud_check(transaction_id):
    return forward_request("GET", f"/payment/fraud-check/{transaction_id}")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
