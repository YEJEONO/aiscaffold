from flask import Flask
from .routes import bp
from flask_session import Session
import os

def create_app():
    app = Flask(__name__)
    app.secret_key = os.environ.get("SECRET_KEY") or "any-random-string"

    # 改用伺服器端 session（檔案系統）
    app.config["SESSION_TYPE"] = "filesystem"
    app.config["SESSION_FILE_DIR"] = os.path.join(os.path.dirname(__file__), "..", "logs", "flask_session")
    os.makedirs(app.config["SESSION_FILE_DIR"], exist_ok=True)
    app.config["SESSION_PERMANENT"] = False
    Session(app)

    app.register_blueprint(bp)
    return app