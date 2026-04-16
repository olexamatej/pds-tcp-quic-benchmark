from flask import Flask, jsonify

app = Flask(__name__)


@app.get("/")
def index():
    return "PDS dashboard placeholder"


@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})
