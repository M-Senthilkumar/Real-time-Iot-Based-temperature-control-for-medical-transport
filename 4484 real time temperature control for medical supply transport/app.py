from flask import Flask, render_template, request, redirect, url_for, session
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import joblib
import pandas as pd
import requests

app = Flask(__name__)
app.secret_key = 'secret123'

# 🔷 DATABASE CONFIG
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///logs.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# 🔷 TRY LOAD ML MODEL (OPTIONAL)
try:
    rf_model = joblib.load('rf_model.pkl')
    scaler = joblib.load('scaler.pkl')
    label_encoder = joblib.load('label_encoder.pkl')
    ML_ENABLED = True
    print("✅ ML Model Loaded")
except:
    ML_ENABLED = False
    print("⚠️ ML Model Not Found → Using Rule-Based Logic")

# 🔐 LOGIN
USERNAME = "admin"
PASSWORD = "admin123"

# 🔷 BLYNK CONFIG
BLYNK_TOKEN = "4OYP1Rp9RkhCU9cRmACHX9h-Dh3I7Y4j"
BASE_URL = "https://blynk.cloud/external/api"

# 🔷 DATABASE MODEL
class Log(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    temperature = db.Column(db.Float)
    status = db.Column(db.String(30))
    time = db.Column(db.DateTime, default=datetime.utcnow)

# CREATE DB
with app.app_context():
    db.create_all()


# 🔷 GET TEMPERATURE FROM BLYNK (V0)
def get_temperature():
    url = f"{BASE_URL}/get?token={BLYNK_TOKEN}&V0"
    try:
        res = requests.get(url, timeout=5)
        value = res.text.strip().replace('[', '').replace(']', '').replace('"', '')
        return float(value)
    except:
        return None


# 🔷 RULE-BASED (FROM YOUR DATASET)
def rule_based_status(temp):
    if temp < 2:
        return "Too Cold"
    elif 2 <= temp <= 8:
        return "Safe (Medical Range)"
    elif 8 < temp <= 25:
        return "Warning"
    else:
        return "Critical"


# 🔷 ML PREDICTION (IF AVAILABLE)
def predict_status(temp):
    if ML_ENABLED:
        try:
            df = pd.DataFrame({'Temperature': [temp]})
            scaled = scaler.transform(df)
            pred = rf_model.predict(scaled)
            return label_encoder.inverse_transform(pred)[0]
        except:
            return rule_based_status(temp)
    else:
        return rule_based_status(temp)


# 🔷 SEND TO BLYNK (V3)
def send_to_blynk(status):
    try:
        requests.get(f"{BASE_URL}/update?token={BLYNK_TOKEN}&V3={status}")
    except:
        pass


# 🔷 CONTROL SYSTEM (V4)
def control_system(status):
    try:
        if status == "Critical":
            requests.get(f"{BASE_URL}/update?token={BLYNK_TOKEN}&V4=1")
        else:
            requests.get(f"{BASE_URL}/update?token={BLYNK_TOKEN}&V4=0")
    except:
        pass


# 🔷 FETCH DATA
def fetch_data():
    containers = []

    temp = get_temperature()
    if temp is None:
        return []

    status = predict_status(temp)

    # Save log
    log = Log(temperature=temp, status=status)
    db.session.add(log)
    db.session.commit()

    # Send + Control
    send_to_blynk(status)
    control_system(status)

    # Simulate 6 containers
    for i in range(1, 7):
        containers.append({
            "id": f"CNT-10{i}",
            "temperature": temp,
            "status": status
        })

    return containers


# 🔷 COUNT STATUS
def count_status(containers):
    safe = sum(1 for c in containers if c["status"] == "Safe (Medical Range)")
    warning = sum(1 for c in containers if c["status"] == "Warning")
    critical = sum(1 for c in containers if c["status"] == "Critical")

    return safe, warning, critical


# 🔐 LOGIN
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if request.form["username"] == USERNAME and request.form["password"] == PASSWORD:
            session["user"] = USERNAME
            return redirect(url_for("dashboard"))
        else:
            return render_template("login.html", error="Invalid Credentials")

    return render_template("login.html")


# 🔷 DASHBOARD
@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect(url_for("login"))

    containers = fetch_data()

    # ✅ FIXED VARIABLES
    safe, warning, critical = count_status(containers)

    logs = Log.query.order_by(Log.time.desc()).limit(10).all()

    return render_template(
        "dashboard.html",
        containers=containers,
        safe=safe,        # ✅ FIXED
        warning=warning,
        critical=critical,
        logs=logs
    )

# 🔷 LOGOUT
@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("login"))


# 🔷 RUN
if __name__ == "__main__":
    app.run(debug=True)