import os
import random
import uuid
from datetime import datetime
import requests
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

RAW_API_URL = os.getenv("PAYMENT_API_URL", "").strip()
PAYMENT_API_URL = (RAW_API_URL or "http://localhost:8088").rstrip("/")
DEMO_MODE = bool(os.getenv("VERCEL") and not RAW_API_URL)
REQUEST_TIMEOUT = 10

# In-memory demo store used only on Vercel when no external PAYMENT_API_URL is configured
_DEMO_CARDS = {
    "4567456745674567": {
        "cardNumber": "4567456745674567",
        "cardHolder": "Krish Malhotra",
        "cardType": "Visa",
        "cvv": "999",
        "expiryDate": "2028-12-31",
        "balance": 25000.0,
    }
}
_DEMO_TXS = {}
_DEMO_OTPS = {}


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
    label = "Vercel Cloud Demo Mode" if DEMO_MODE else PAYMENT_API_URL
    return render_template("index.html", api_url=label)


@app.route("/api/status", methods=["GET"])
def status():
    if DEMO_MODE:
        return jsonify({"ok": True, "status_code": 200, "data": {"message": "Payment Service is up and running! (Vercel Cloud Demo)"}}), 200
    return forward_request("GET", "/payment/status")


@app.route("/api/cards", methods=["GET"])
def get_cards():
    if DEMO_MODE:
        return jsonify({"ok": True, "status_code": 200, "data": list(_DEMO_CARDS.values())}), 200
    return forward_request("GET", "/payment/allcards")


@app.route("/api/cards", methods=["POST"])
def add_card():
    if DEMO_MODE:
        data = request.get_json(silent=True) or {}
        cn = str(data.get("cardNumber", "")).strip()
        if not cn:
            return jsonify({"ok": False, "status_code": 400, "data": {"error": "cardNumber is required"}}), 400
        card = {
            "cardNumber": cn,
            "cardHolder": data.get("cardHolder", "User"),
            "cardType": data.get("cardType", "Visa"),
            "cvv": data.get("cvv", "999"),
            "expiryDate": data.get("expiryDate", "2028-12-31"),
            "balance": float(data.get("balance", 0)),
        }
        _DEMO_CARDS[cn] = card
        return jsonify({"ok": True, "status_code": 201, "data": card}), 201
    return forward_request("POST", "/payment/addcard", json=request.get_json(silent=True) or {})


@app.route("/api/cards/topup", methods=["PUT"])
def topup_card():
    if DEMO_MODE:
        data = request.get_json(silent=True) or {}
        cn = str(data.get("cardNumber", "")).strip()
        amt = float(data.get("amount", 0))
        if cn not in _DEMO_CARDS:
            return jsonify({"ok": False, "status_code": 404, "data": {"error": "Card not found"}}), 404
        _DEMO_CARDS[cn]["balance"] += amt
        return jsonify({"ok": True, "status_code": 200, "data": _DEMO_CARDS[cn]}), 200
    return forward_request("PUT", "/payment/topupcard", json=request.get_json(silent=True) or {})


@app.route("/api/cards/<card_number>", methods=["DELETE"])
def delete_card(card_number):
    if DEMO_MODE:
        removed = _DEMO_CARDS.pop(card_number, None)
        if not removed:
            return jsonify({"ok": False, "status_code": 404, "data": {"error": "Card not found"}}), 404
        return jsonify({"ok": True, "status_code": 200, "data": {"message": f"Deleted card {card_number}"}}), 200
    return forward_request("DELETE", f"/payment/deletecard/{card_number}")


@app.route("/api/payment/initiate", methods=["POST"])
def initiate_payment():
    if DEMO_MODE:
        data = request.get_json(silent=True) or {}
        cn = str(data.get("cardNumber", "")).strip()
        amt = float(data.get("amount", 0))
        card = _DEMO_CARDS.get(cn)
        if not card:
            return jsonify({"ok": False, "status_code": 404, "data": {"error": "Card not found"}}), 404
        if card["balance"] < amt:
            return jsonify({"ok": False, "status_code": 400, "data": {"error": "Insufficient balance"}}), 400
        tx_id = f"TXN-{uuid.uuid4().hex[:8].upper()}"
        otp = str(random.randint(100000, 999999))
        _DEMO_TXS[tx_id] = {
            "transactionId": tx_id,
            "cardNumber": cn,
            "amount": amt,
            "status": "PENDING",
            "fraudFlag": amt > 50000,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        }
        _DEMO_OTPS[tx_id] = otp
        return jsonify({"ok": True, "status_code": 200, "data": {"transactionId": tx_id, "otp": otp, "status": "PENDING"}}), 200
    return forward_request("POST", "/payment/initiate", json=request.get_json(silent=True) or {})


@app.route("/api/payment/verify", methods=["POST"])
def verify_payment():
    if DEMO_MODE:
        data = request.get_json(silent=True) or {}
        tx_id = str(data.get("transactionId", "")).strip()
        otp = str(data.get("otp", "")).strip()
        tx = _DEMO_TXS.get(tx_id)
        if not tx:
            return jsonify({"ok": False, "status_code": 404, "data": {"error": "Transaction not found"}}), 404
        if _DEMO_OTPS.get(tx_id) != otp:
            return jsonify({"ok": False, "status_code": 400, "data": {"error": "Invalid OTP"}}), 400
        card = _DEMO_CARDS.get(tx["cardNumber"])
        card["balance"] -= tx["amount"]
        tx["status"] = "SUCCESS"
        return jsonify({"ok": True, "status_code": 200, "data": {**tx, "remainingBalance": card["balance"]}}), 200
    return forward_request("POST", "/payment/verify", json=request.get_json(silent=True) or {})


@app.route("/api/payment/refund", methods=["POST"])
def refund_payment():
    payload = request.get_json(silent=True) or {}
    tx_id = payload.get("transactionId", "")
    if DEMO_MODE:
        tx = _DEMO_TXS.get(tx_id)
        if not tx or tx["status"] != "SUCCESS":
            return jsonify({"ok": False, "status_code": 400, "data": {"error": "Eligible transaction not found"}}), 400
        _DEMO_CARDS[tx["cardNumber"]]["balance"] += tx["amount"]
        tx["status"] = "REFUNDED"
        return jsonify({"ok": True, "status_code": 200, "data": tx}), 200
    return forward_request("POST", "/payment/refund", data=tx_id, headers={"Content-Type": "text/plain"})


@app.route("/api/payment/history/<card_number>", methods=["GET"])
def payment_history(card_number):
    if DEMO_MODE:
        hist = [tx for tx in _DEMO_TXS.values() if tx["cardNumber"] == card_number]
        return jsonify({"ok": True, "status_code": 200, "data": hist}), 200
    return forward_request("GET", f"/payment/history/{card_number}")


@app.route("/api/payment/fraud-check/<transaction_id>", methods=["GET"])
def fraud_check(transaction_id):
    if DEMO_MODE:
        tx = _DEMO_TXS.get(transaction_id)
        if not tx:
            return jsonify({"ok": False, "status_code": 404, "data": {"error": "Transaction not found"}}), 404
        risk = "HIGH" if tx["amount"] > 50000 else "LOW"
        return jsonify({"ok": True, "status_code": 200, "data": {"transactionId": transaction_id, "fraudFlag": tx["fraudFlag"], "riskLevel": risk}}), 200
    return forward_request("GET", f"/payment/fraud-check/{transaction_id}")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
