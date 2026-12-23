import os
import json
import urllib.request
from flask import Flask, request

app = Flask(__name__)

TOKEN = os.environ.get("BALE_BOT_TOKEN")

def send_message(chat_id, text):
    if not TOKEN:
        return

    url = f"https://tapi.bale.ai/bot{TOKEN}/sendMessage"

    data = json.dumps({
        "chat_id": chat_id,
        "text": text
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    urllib.request.urlopen(req, timeout=15)


@app.route("/", methods=["GET"])
def home():
    return "WORLD WAR: NEW ERA BOT is running!"


@app.route("/webhook", methods=["POST"])
def webhook():
    update = request.get_json(silent=True) or {}
    message = update
