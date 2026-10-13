"""StoryForge -- Flask backend (STUB).

Story -> ordered shots with a consistent cast and setting, rendered through PromptForge.

This is a scaffold in the house style (compare adforge/scriptforge/characterforge): a thin Flask app that
serves the static web UI in web/, a health route, a config route describing the planned contract, and the
backlog from Docs/BACKLOG.md. The planned /api/* routes return 501 until they are built. Binds 127.0.0.1 only
and is embedded as an <iframe> in the agent-manager dashboard (Forges group).
"""

import os
import re

from flask import Flask, jsonify, send_from_directory

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
WEB_DIR = os.path.join(ROOT, "web")
BACKLOG = os.path.join(ROOT, "Docs", "BACKLOG.md")
PORT = int(os.environ.get("STORYFORGE_PORT", "7437"))

INFO = {
    "tagline": "Story -> ordered shots with a consistent cast and setting, rendered through PromptForge",
    "role": "Owns the story / shot / sequence concept that PromptForge deliberately does not. Breaks a story into ordered shots, holds the cast and setting consistent across them, calls PromptForge `/api/generate` once per shot, and writes results into the SecondBrain vault.",
    "phase": "Phase 4 (AdForge roadmap)",
    "port": 7437,
    "consumes": "PromptForge `/api/generate`; character definitions in `SECOND_BRAIN_DIR/Characters/*.md` (read-only, CharacterForge is the store)",
    "consumed_by": "AdForge and ScriptForge (instead of a lite inline sequencer); may call VideoForge to animate a shot or sequence",
    "deps": [
        "PromptForge reachable on :7430",
        "SECOND_BRAIN_DIR with Characters/ and a writable StoryImages/"
    ],
    "risks": [
        "Cast consistency across shots is the hard part; PromptForge regional prompting does not carry to video.",
        "Writes into the user's SecondBrain vault; must only write under StoryImages/."
    ],
    "routes": [
        {
            "method": "POST",
            "path": "/api/story",
            "desc": "story outline + cast -> shot sequence"
        },
        {
            "method": "POST",
            "path": "/api/story/<id>/render",
            "desc": "render every shot through PromptForge"
        },
        {
            "method": "GET",
            "path": "/api/stories",
            "desc": "story selector data"
        }
    ]
}

app = Flask(__name__, static_folder=None)


@app.after_request
def _no_frame_block(resp):
    # embedded as an <iframe> in the agent-manager dashboard
    resp.headers.pop("X-Frame-Options", None)
    resp.headers["Cache-Control"] = "no-store"
    return resp


def read_backlog():
    out, section = [], None
    if not os.path.exists(BACKLOG):
        return out
    with open(BACKLOG, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("## "):
                section = {"section": line[3:].strip(), "items": []}
                out.append(section)
            m = re.match(r"\s*- \[( |x)\] (.*)", line)
            if m and section is not None:
                section["items"].append({"done": m.group(1) == "x", "text": m.group(2).strip()})
    return out


@app.route("/")
def index():
    return send_from_directory(WEB_DIR, "index.html")


@app.route("/<path:path>")
def static_files(path):
    if path.startswith("api/"):
        return jsonify({"error": "not found"}), 404
    if os.path.isfile(os.path.join(WEB_DIR, path)):
        return send_from_directory(WEB_DIR, path)
    return send_from_directory(WEB_DIR, "index.html")


@app.route("/api/health")
def health():
    return jsonify({"ok": True, "app": "storyforge", "stub": True})


@app.route("/api/storyforge/config")
def config():
    return jsonify({**INFO, "url": os.environ.get("STORYFORGE_URL", "http://localhost:%d" % PORT), "stub": True})


@app.route("/api/backlog")
def backlog():
    return jsonify(read_backlog())


def _not_built(*_a, **_k):
    return jsonify({"error": "not built yet", "app": "storyforge", "see": "Docs/PRODUCT_SPEC.md"}), 501


app.add_url_rule("/api/story", endpoint="r0", view_func=_not_built, methods=["POST"])
app.add_url_rule("/api/story/<job_id>/render", endpoint="r1", view_func=_not_built, methods=["POST"])
app.add_url_rule("/api/stories", endpoint="r2", view_func=_not_built, methods=["GET"])

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=PORT, threaded=True)
