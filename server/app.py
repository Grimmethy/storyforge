"""StoryForge -- Flask backend.

Story -> ordered shots with a consistent cast and setting, rendered through PromptForge.

This is a scaffold in the house style (compare adforge/scriptforge/characterforge): a thin Flask app that
serves the static web UI in web/, a health route, a config route describing the planned contract, and the
backlog from Docs/BACKLOG.md. Binds 127.0.0.1 only
and is embedded as an <iframe> in the agent-manager dashboard (Forges group).
"""

import os
import re

import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, jsonify, request, send_file, send_from_directory  # noqa: E402

from core import render, stories, story as model  # noqa: E402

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
        {"method": "GET", "path": "/api/stories", "desc": "story selector data (POST saves a story, validated)"},
        {"method": "GET", "path": "/api/stories/<id>", "desc": "the story definition (roles, casts, loop, acts)"},
        {"method": "GET", "path": "/api/stories/<id>/shots?cast=", "desc": "the expanded shot list for one cast, with review status"},
        {"method": "POST", "path": "/api/stories/<id>/render", "desc": "render shots through PromptForge, one at a time -> {job_id}"},
        {"method": "GET", "path": "/api/stories/<id>/timeline?cast=&include=", "desc": "CutForge timeline of the rendered shots (default approved+rendered)"},
        {"method": "GET", "path": "/api/jobs/<id>", "desc": "render job progress"},
        {"method": "POST", "path": "/api/stories/<id>/shots/<cast>/<shot>/approve|reject|reset", "desc": "human review gate"},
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
    return jsonify({"ok": True, "app": "storyforge", "stub": False})


@app.route("/api/storyforge/config")
def config():
    return jsonify({**INFO, "url": os.environ.get("STORYFORGE_URL", "http://localhost:%d" % PORT), "stub": False})


@app.route("/api/backlog")
def backlog():
    return jsonify(read_backlog())


def _story_or_404(sid):
    try:
        s = stories.load(sid)
    except model.StoryError as e:
        return None, (jsonify({"error": str(e)}), 400)
    return (s, None) if s else (None, (jsonify({"error": "unknown story"}), 404))


def _shots(story, cast):
    """Expanded shots joined with their review state and image availability."""
    shots = model.expand(story, cast)
    st = render.load_state(story["id"], cast)
    for sh in shots:
        sh["status"] = (st.get(sh["id"]) or {}).get("status") or "pending"
        sh["note"] = (st.get(sh["id"]) or {}).get("note") or ""
        sh["image"] = os.path.isfile(render.image_path(story["id"], cast, sh["id"]))
    return shots


@app.route("/api/stories", methods=["GET", "POST"])
def stories_route():
    if request.method == "GET":
        return jsonify(stories.list_all())
    try:
        return jsonify({"id": stories.save(request.get_json(silent=True) or {})})
    except model.StoryError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/stories/<sid>")
def story_get(sid):
    s, err = _story_or_404(sid)
    return err or jsonify(s)


@app.route("/api/stories/<sid>/shots")
def story_shots(sid):
    s, err = _story_or_404(sid)
    if err:
        return err
    cast = request.args.get("cast") or next(iter(s["casts"]))
    try:
        shots = _shots(s, cast)
    except model.StoryError as e:
        return jsonify({"error": str(e)}), 400
    counts = {}
    for sh in shots:
        counts[sh["status"]] = counts.get(sh["status"], 0) + 1
    return jsonify({"story": sid, "cast": cast, "shots": shots, "total_duration_s": model.total_duration(shots), "counts": counts})


@app.route("/api/stories/<sid>/timeline")
def story_timeline(sid):
    """CutForge timeline of the rendered shots: `include` = comma list of statuses (default
    approved,rendered, so a first cut does not wait for review; rejected shots are always left out)."""
    s, err = _story_or_404(sid)
    if err:
        return err
    cast = request.args.get("cast") or next(iter(s["casts"]))
    include = tuple(x for x in (request.args.get("include") or "approved,rendered").split(",") if x in ("approved", "rendered"))
    try:
        shots = model.expand(s, cast)
    except model.StoryError as e:
        return jsonify({"error": str(e)}), 400
    tl = model.timeline_from(s, shots, render.load_state(sid, cast), lambda x: render.image_path(sid, cast, x), include,
                             preview_base=request.host_url.rstrip("/"))
    if request.args.get("preset"):
        tl["preset"] = request.args["preset"]
    return jsonify(tl)


@app.route("/api/stories/<sid>/render", methods=["POST"])
def story_render(sid):
    """{cast, shots?: [ids], redo?: bool} -> {job_id, queued}. Without `shots`, every shot; without
    `redo`, shots that already have a render are skipped."""
    s, err = _story_or_404(sid)
    if err:
        return err
    b = request.get_json(silent=True) or {}
    try:
        shots = model.expand(s, b.get("cast") or next(iter(s["casts"])))
    except model.StoryError as e:
        return jsonify({"error": str(e)}), 400
    if b.get("shots"):
        unknown = [x for x in b["shots"] if x not in {sh["id"] for sh in shots}]
        if unknown:
            return jsonify({"error": "unknown shot(s): " + ", ".join(unknown)}), 400
        shots = [sh for sh in shots if sh["id"] in b["shots"]]
    if not shots:
        return jsonify({"error": "nothing to render"}), 400
    jid = render.start_render(s, shots, only_missing=not b.get("redo"))
    return jsonify({"job_id": jid, "queued": render.job(jid)["queued"]})


@app.route("/api/jobs/<jid>")
def job_get(jid):
    j = render.job(jid)
    return (jsonify(j), 200) if j else (jsonify({"error": "unknown job"}), 404)


@app.route("/api/stories/<sid>/shots/<cast>/<shot>/image")
def shot_image(sid, cast, shot):
    if not all(model.SLUG_RE.match(x) for x in (sid, cast, shot)):
        return jsonify({"error": "bad path"}), 400
    p = render.image_path(sid, cast, shot)
    if not os.path.isfile(p):
        return jsonify({"error": "not rendered"}), 404
    return send_file(p, mimetype="image/png")


@app.route("/api/stories/<sid>/shots/<cast>/<shot>/<action>", methods=["POST"])
def shot_review(sid, cast, shot, action):
    """approve | reject | reset (back to `rendered`); optional {note}. Only a human calls this."""
    status = {"approve": "approved", "reject": "rejected", "reset": "rendered"}.get(action)
    if not status or not all(model.SLUG_RE.match(x) for x in (sid, cast, shot)):
        return jsonify({"error": "bad request"}), 400
    try:
        return jsonify(render.set_status(sid, cast, shot, status, (request.get_json(silent=True) or {}).get("note")))
    except ValueError as e:
        return jsonify({"error": str(e)}), 409

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=PORT, threaded=True)
