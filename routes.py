from flask import Blueprint, render_template, request, session, redirect, url_for, jsonify
from .gpt import ask_gpt, conversation_history
from datetime import datetime
from urllib.parse import quote, unquote

bp = Blueprint("main", __name__)

def _ensure_knowledge():
    if "knowledge" not in session:
        session["knowledge"] = {}
    return session["knowledge"]

def _zero_stats():
    return {"totally": 0, "partial": 0, "confirm": 0, "understand": 0}

def _compute_stars(stats):
    # 規則：Totally>=2→4★；Totally=1→3★；有Partial/Confirm→2★；Understand→1★；預設2★
    if stats.get("totally", 0) >= 2:
        return 4
    if stats.get("totally", 0) == 1:
        return 3
    if stats.get("partial", 0) > 0 or stats.get("confirm", 0) > 0:
        return 2
    if stats.get("understand", 0) > 0:
        return 1
    return 2

@bp.route("/", methods=["GET", "POST"])
def index():
    if request.method == "GET" and "conversation" not in session:
        session["conversation"] = []

    prefill = request.args.get("q", "")

    if request.method == "POST":
        user_input = request.form["user_input"]
        response = ask_gpt(user_input)
        session["conversation"].append({"question": user_input, "answer": response})

        # 話題名使用「第一個問題」
        if not session.get("current_topic"):
            session["current_topic"] = user_input
        session["last_question"] = user_input

    return render_template(
        "index.html",
        conversation=session.get("conversation", []),
        prefill=prefill,
    )

@bp.route("/reset", methods=["POST"])
def reset_conversation():
    topic = session.get("current_topic") or session.get("last_question") or "Untitled"
    knowledge = session.get("knowledge", {})
    entry = knowledge.get(topic)

    if entry:
        # 1) 保存完整問答快照（還原當時所有問答）
        entry["conversation"] = session.get("conversation", [])
        # 2) 依規則計算最終星級
        entry["stars"] = _compute_stars(entry.get("stats", {}))
        # 3) 標記已定稿
        entry["finalized"] = True
        knowledge[topic] = entry
        session["knowledge"] = knowledge

    # 重新開啟新話題
    conversation_history.clear()
    conversation_history.append({"role": "system", "content": "You are a helpful teaching assistant."})
    session["conversation"] = []
    session.pop("last_question", None)
    session.pop("current_topic", None)
    session.modified = True

    return redirect(url_for("main.index"))

@bp.route("/feedback", methods=["POST"])
def feedback():
    data = request.get_json(force=True)
    ftype = data.get("type")  # totally | partial | confirm | understand
    question = data.get("question", "")
    answer = data.get("answer", "")

    # 以第一題為話題名；若尚未設定，立刻設定
    topic = session.get("current_topic") or session.get("last_question") or question or "Untitled"
    if not session.get("current_topic"):
        session["current_topic"] = topic

    knowledge = _ensure_knowledge()
    entry = knowledge.get(topic) or {
        "stats": {"totally": 0, "partial": 0, "confirm": 0, "understand": 0},
        "history": [],          # 動作時間線（每次按鈕皆記錄）
        "conversation": [],     # 清題時再填入完整問答
        "stars": None,          # 未評分
        "finalized": False,     # 尚未結題
        "topic": topic,
    }

    # 累積統計
    entry["stats"][ftype] = entry["stats"].get(ftype, 0) + 1
    # 紀錄這一步的動作（允許同一題多次點擊，作為時間線）
    entry["history"].append({
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "question": question,
        "answer": (answer[:800] + "…") if len(answer) > 800 else answer,
        "action": ftype,
    })
    entry["finalized"] = False
    entry["stars"] = None

    knowledge[topic] = entry
    session["knowledge"] = knowledge
    session.modified = True

    return jsonify({"ok": True})

@bp.route("/review", methods=["GET"])
def review():
    knowledge = session.get("knowledge", {})
    grouped = {4: [], 3: [], 2: [], 1: []}
    for topic, entry in knowledge.items():
        if not entry.get("finalized"):
            continue  # 只列出已按 Clear 結題的話題
        s = entry.get("stars", 2)
        grouped[s].append({
            "topic": topic,  # 這就是第一題
            "url": url_for("main.review_item") + "?topic=" + quote(topic, safe=""),
            "stars": s
        })
    groups = [{"star": s, "label": "⭐" * s, "items": sorted(grouped[s], key=lambda x: x["topic"].lower())}
              for s in [4, 3, 2, 1]]
    return render_template("review.html", groups=groups)

@bp.route("/review/item", methods=["GET"])
def review_item():
    topic = unquote(request.args.get("topic", ""))
    entry = session.get("knowledge", {}).get(topic)
    if not entry:
        return redirect(url_for("main.review"))
    back_url = url_for("main.index") + "?q=" + quote(topic, safe="")
    return render_template("review_detail.html", topic=topic, entry=entry, back_url=back_url)