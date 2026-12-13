"""Local predictive server monitoring dashboard using the supplied model."""

from datetime import datetime, timezone
from pathlib import Path
import ipaddress
import platform
import socket
import csv
import time
from urllib.parse import urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler

import joblib
import pandas as pd
import psutil
from flask import Flask, jsonify, render_template, request, send_file

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "server_failure_model.pkl"
DATA_DIR = BASE_DIR / "data"
HISTORY_PATH = DATA_DIR / "monitoring_results.csv"
FEATURES = ["CPU_Usage", "RAM_Usage", "Disk_Usage", "Network_Usage"]
HISTORY_COLUMNS = ["timestamp", "mode", *FEATURES, "prediction", "status", "failure_probability"]
SERVICE_HISTORY_PATH = DATA_DIR / "service_monitoring_results.csv"
SERVICE_COLUMNS = ["timestamp", "url", "status", "http_status", "response_time_ms", "error"]
THRESHOLDS = {"cpu": {"warning": 70, "critical": 85}, "ram": {"warning": 70, "critical": 85},
              "disk": {"warning": 70, "critical": 85}, "network": {"warning": 70, "critical": 85}}

app = Flask(__name__)
app.json.sort_keys = False
model = None
model_load_error = None

try:
    model = joblib.load(MODEL_PATH)
except Exception as exc:  # Report a safe diagnostic via health/model info APIs.
    model_load_error = f"Could not load {MODEL_PATH.name}. Install compatible dependencies and verify the model file."
    app.logger.error("Model loading failed: %s", exc)


def ensure_history_file():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not HISTORY_PATH.exists() or HISTORY_PATH.stat().st_size == 0:
        with HISTORY_PATH.open("w", newline="", encoding="utf-8") as csv_file:
            csv.writer(csv_file).writerow(HISTORY_COLUMNS)


def collect_system_metrics():
    """Return current metrics; network is a normalized activity estimate, not bandwidth utilization."""
    cpu = psutil.cpu_percent(interval=0.1)
    memory = psutil.virtual_memory().percent
    try:
        disk = psutil.disk_usage("/").percent
    except (OSError, ValueError):
        disk = psutil.disk_usage(str(BASE_DIR.anchor or BASE_DIR)).percent

    network = 0.0
    try:
        counters = psutil.net_io_counters()
        if counters is not None:
            current_bytes = counters.bytes_sent + counters.bytes_recv
            # Compare activity in a one-second window against a demonstrative 10 MB/s scale.
            previous_bytes = getattr(collect_system_metrics, "previous_network_bytes", None)
            previous_time = getattr(collect_system_metrics, "previous_network_time", None)
            now = time.monotonic()
            if previous_bytes is not None and previous_time is not None:
                elapsed = max(now - previous_time, 0.001)
                activity_bytes_per_second = max(current_bytes - previous_bytes, 0) / elapsed
                network = min(activity_bytes_per_second / 100_000, 100.0)
            collect_system_metrics.previous_network_bytes = current_bytes
            collect_system_metrics.previous_network_time = now
    except (OSError, AttributeError):
        network = 0.0
    return {"CPU_Usage": round(float(cpu), 2), "RAM_Usage": round(float(memory), 2),
            "Disk_Usage": round(float(disk), 2), "Network_Usage": round(float(network), 2)}


def check_resource_thresholds(metrics):
    labels = {"cpu": ("CPU", "CPU_Usage"), "ram": ("RAM", "RAM_Usage"),
              "disk": ("Disk", "Disk_Usage"), "network": ("Network activity", "Network_Usage")}
    result, levels = {}, []
    for key, (label, feature) in labels.items():
        value = float(metrics[feature])
        limits = THRESHOLDS[key]
        level = "Critical" if value > limits["critical"] else "Warning" if value >= limits["warning"] else "Normal"
        message = (f"{label} usage is critically high" if level == "Critical" else
                   f"{label} usage is high" if level == "Warning" else f"{label} usage is within the normal range")
        result[key] = {"value": round(value, 2), "level": level, "message": message}
        levels.append(level)
    result["overall_threshold_status"] = "Critical" if "Critical" in levels else "Warning" if "Warning" in levels else "Normal"
    return result


def calculate_health(metrics):
    score = max(0.0, min(100.0, 100.0 - sum(float(metrics[name]) for name in FEATURES) / len(FEATURES)))
    status = "Excellent" if score >= 90 else "Good" if score >= 75 else "Warning" if score >= 50 else "Critical"
    return round(score, 2), status


def make_recommendations(metrics, prediction, thresholds):
    active = [key for key in ("cpu", "ram", "disk", "network") if thresholds[key]["level"] != "Normal"]
    messages = {"cpu": "CPU usage is very high. Consider reducing workload or scaling CPU resources.",
                "ram": "RAM usage is high. Consider freeing memory or increasing available RAM.",
                "disk": "Disk usage is high. Consider removing unnecessary files or expanding storage.",
                "network": "Network activity is high. Check traffic and consider increasing network capacity."}
    recommendations = []
    if len(active) > 1:
        recommendations.append("Multiple resources are under high load. Consider scaling the server or distributing workload.")
    else:
        recommendations.extend(messages[key] for key in active)
    if int(prediction) == 1:
        recommendations.append("Machine Learning predicts elevated failure risk. Investigate resource usage and consider preventive action.")
    elif active and len(active) > 1 and thresholds["overall_threshold_status"] == "Critical":
        recommendations.append("Multiple resources are critically high. Consider reducing workload and checking capacity promptly.")
    if not recommendations:
        recommendations.append("Server resources are currently within the monitored normal range.")
    return recommendations


def analyze(values, result):
    thresholds = check_resource_thresholds(values)
    score, health_status = calculate_health(values)
    return {**result, "health_score": score, "health_status": health_status,
            "threshold_status": thresholds["overall_threshold_status"], "thresholds": thresholds,
            "recommendations": make_recommendations(values, result["prediction"], thresholds)}


def get_server_details():
    try:
        boot = psutil.boot_time()
        uptime_seconds = max(0, int(time.time() - boot))
        uptime = f"{uptime_seconds // 86400}d {(uptime_seconds % 86400) // 3600}h {(uptime_seconds % 3600) // 60}m"
    except Exception:
        uptime = "Unavailable"
    return {"hostname": socket.gethostname(), "os": platform.platform(), "python_version": platform.python_version(), "uptime": uptime}


def ensure_service_history_file():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not SERVICE_HISTORY_PATH.exists() or SERVICE_HISTORY_PATH.stat().st_size == 0:
        with SERVICE_HISTORY_PATH.open("w", newline="", encoding="utf-8") as file:
            csv.writer(file).writerow(SERVICE_COLUMNS)


def append_service_result(row):
    ensure_service_history_file()
    with SERVICE_HISTORY_PATH.open("a", newline="", encoding="utf-8") as file:
        csv.DictWriter(file, fieldnames=SERVICE_COLUMNS).writerow(row)


def save_service_check(url, status, http_status, elapsed, error, checked_at):
    prior_checks = read_service_history()
    health_result = website_health_for_check({"url": url, "status": status, "http_status": http_status,
                                              "response_time_ms": elapsed}, prior_checks)
    row = {"timestamp": checked_at, "url": url, "status": status, "http_status": http_status,
           "response_time_ms": elapsed, "error": error}
    append_service_result(row)
    return {"url": url, "status": status, "http_status": http_status,
            "response_time_ms": elapsed, "checked_at": checked_at, "error": error, **health_result}


def website_health_for_check(current, prior_checks):
    """Score one public HTTP check using actual recent checks for the same URL."""
    def url_key(value):
        parsed = urlparse(str(value))
        path = parsed.path or "/"
        return (parsed.scheme.lower(), parsed.netloc.lower(), path, parsed.query)
    current_key = url_key(current.get("url", ""))
    same_url = [row for row in prior_checks if url_key(row.get("url", "")) == current_key]
    same_url = (same_url + [current])[-20:]
    online_checks = sum(str(row.get("status", "")).lower() == "online" for row in same_url)
    availability = online_checks / len(same_url) * 100 if same_url else 0.0

    http_status = current.get("http_status")
    try:
        http_status = int(float(http_status)) if http_status not in (None, "") else None
    except (TypeError, ValueError):
        http_status = None
    is_online = str(current.get("status", "")).lower() == "online"
    if is_online and http_status is not None and 200 <= http_status < 300:
        http_score = 100.0
    elif is_online and http_status is not None and 300 <= http_status < 400:
        http_score = 90.0
    elif http_status is not None and 400 <= http_status < 500:
        http_score = 50.0
    elif http_status is not None and http_status >= 500:
        http_score = 25.0
    else:
        http_score = 0.0

    try:
        response_ms = max(0.0, float(current.get("response_time_ms") or 0))
    except (TypeError, ValueError):
        response_ms = 0.0
    response_score = max(0.0, min(100.0, 100.0 - response_ms / 25.0))
    score = round(max(0.0, min(100.0, availability * 0.5 + http_score * 0.25 + response_score * 0.25)), 2)
    health_status = "Excellent" if score >= 90 else "Good" if score >= 75 else "Warning" if score >= 50 else "Critical"
    website_risk = "Low" if score >= 75 else "Medium" if score >= 50 else "High"

    trend_checks = same_url[-5:]
    latencies = []
    for row in trend_checks:
        try:
            latencies.append(float(row.get("response_time_ms")))
        except (TypeError, ValueError):
            continue
    if len(latencies) < 2:
        trend = "Insufficient data"
    else:
        delta = latencies[-1] - latencies[0]
        tolerance = max(50.0, abs(latencies[0]) * 0.05)
        trend = "Worsening" if delta > tolerance else "Improving" if delta < -tolerance else "Stable"

    if http_status is not None and http_status >= 500:
        recommendation = "The website returned a server error. Review the service and retry after the server recovers."
    elif http_status is not None and http_status >= 400:
        recommendation = "The website returned an HTTP client error. Verify the URL and access requirements."
    elif not is_online:
        recommendation = "The website did not respond successfully. Check the URL, DNS, network path, and service availability."
    elif trend == "Worsening" or response_ms >= 2000:
        recommendation = "Website response is slow or worsening. Review service responsiveness and continue monitoring."
    elif availability < 99:
        recommendation = "Recent checks show intermittent availability. Investigate the service and continue monitoring."
    else:
        recommendation = "Website is currently responding normally. Continue monitoring."

    reachability = "Online" if http_status is not None else "Offline"
    return {"reachability": reachability, "health_score": score, "health_status": health_status, "website_risk": website_risk,
            "availability_percentage": round(availability, 2), "response_time_trend": trend,
            "recommended_action": recommendation}


def enrich_service_history(rows):
    enriched = []
    seen = []
    for row in rows:
        enriched.append({**row, **website_health_for_check(row, seen)})
        seen.append(row)
    return enriched


def validate_public_url(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Enter a website URL.")
    parsed = urlparse(value.strip())
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise ValueError("Enter a valid public http:// or https:// URL.")
    if parsed.username or parsed.password:
        raise ValueError("URLs with embedded credentials are not supported.")
    host = parsed.hostname
    try:
        addresses = {entry[4][0] for entry in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)}
    except (socket.gaierror, OSError):
        raise ValueError("The website hostname could not be resolved.") from None
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise ValueError("Only publicly reachable websites can be checked.")
    return value.strip()


class PublicRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def validate_metrics(payload):
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")
    values = {}
    for feature in FEATURES:
        if feature not in payload:
            raise ValueError(f"Missing required value: {feature}.")
        try:
            value = float(payload[feature])
        except (TypeError, ValueError):
            raise ValueError(f"{feature} must be a number from 0 to 100.") from None
        if not 0 <= value <= 100:
            raise ValueError(f"{feature} must be between 0 and 100.")
        values[feature] = value
    return values


def predict_metrics(values):
    if model is None:
        raise RuntimeError("The prediction model is unavailable. Check /api/model-info for details.")
    frame = pd.DataFrame([[values[name] for name in FEATURES]], columns=FEATURES)
    prediction = int(model.predict(frame)[0])
    classes = list(getattr(model, "classes_", [0, 1]))
    probabilities = model.predict_proba(frame)[0]
    failure_probability = float(probabilities[classes.index(1)]) if 1 in classes else 0.0
    status = "Failure Risk" if prediction == 1 else "Healthy"
    return {"prediction": prediction, "status": status,
            "failure_probability": round(failure_probability * 100, 2)}


def record_result(values, result, mode):
    ensure_history_file()
    row = {"timestamp": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
           "mode": mode, **values, "prediction": result["prediction"], "status": result["status"],
           "failure_probability": result["failure_probability"]}
    with HISTORY_PATH.open("a", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=HISTORY_COLUMNS)
        writer.writerow(row)


def read_history():
    ensure_history_file()
    try:
        return pd.read_csv(HISTORY_PATH).fillna("").to_dict(orient="records")
    except pd.errors.EmptyDataError:
        ensure_history_file()
        return []


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/system-metrics")
def system_metrics():
    try:
        return jsonify(collect_system_metrics())
    except Exception:
        app.logger.exception("System metric collection failed")
        return jsonify(error="Unable to collect one or more system metrics."), 503


@app.get("/api/server-metrics")
def server_metrics():
    try:
        metrics = collect_system_metrics()
        return jsonify({**metrics, "cpu": metrics["CPU_Usage"], "ram": metrics["RAM_Usage"],
                        "disk": metrics["Disk_Usage"], "network": metrics["Network_Usage"], **get_server_details()})
    except Exception:
        app.logger.exception("Server metric collection failed")
        return jsonify(error="Unable to collect server metrics."), 503


@app.post("/api/predict")
def predict():
    if not request.is_json:
        return jsonify(error="Send a JSON request body with Content-Type application/json."), 400
    try:
        values = validate_metrics(request.get_json(silent=True))
        result = analyze(values, predict_metrics(values))
        record_result(values, result, "Demo")
        return jsonify({**result, "metrics": values, "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"), "mode": "Demo"})
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except RuntimeError as exc:
        return jsonify(error=str(exc)), 503
    except Exception:
        app.logger.exception("Prediction failed")
        return jsonify(error="Prediction could not be completed."), 500


@app.post("/api/check-server")
@app.post("/api/server-prediction")
def check_server():
    try:
        values = validate_metrics(collect_system_metrics())
        result = analyze(values, predict_metrics(values))
        record_result(values, result, "Live")
        return jsonify({**values, **result, "metrics": values, "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"), "mode": "Live", **get_server_details()})
    except RuntimeError as exc:
        return jsonify(error=str(exc)), 503
    except Exception:
        app.logger.exception("Server check failed")
        return jsonify(error="Server metrics or prediction could not be completed."), 500


@app.get("/api/history")
def history():
    try:
        return jsonify(read_history())
    except OSError:
        return jsonify(error="Prediction history is not available."), 500


@app.get("/api/summary")
def summary():
    rows = read_history()
    latest = rows[-1] if rows else {}
    try:
        latest_values = validate_metrics(latest) if latest else None
        latest_threshold = check_resource_thresholds(latest_values)["overall_threshold_status"] if latest_values else "Unknown"
        latest_score = calculate_health(latest_values)[0] if latest_values else None
    except (ValueError, KeyError, TypeError):
        latest_threshold, latest_score = "Unknown", None
    service_rows = enrich_service_history(read_service_history())
    latest_service = service_rows[-1] if service_rows else {}
    return jsonify({"total_predictions": len(rows),
                    "healthy_predictions": sum(str(row.get("prediction")) == "0" for row in rows),
                    "failure_risk_predictions": sum(str(row.get("prediction")) == "1" for row in rows),
                    "latest_failure_probability": float(latest.get("failure_probability") or 0) if rows else 0,
                    "server_status": latest.get("status", "Awaiting check"),
                    "failure_probability": float(latest.get("failure_probability") or 0) if rows else None,
                    "health_score": latest_score, "threshold_status": latest_threshold,
                    "website_status": latest_service.get("reachability", "Not checked"),
                    "website_url": latest_service.get("url"),
                    "website_http_status": latest_service.get("http_status"),
                    "website_response_time_ms": latest_service.get("response_time_ms"),
                    "website_health_score": latest_service.get("health_score"),
                    "website_health_status": latest_service.get("health_status"),
                    "website_risk": latest_service.get("website_risk"),
                    "website_availability": latest_service.get("availability_percentage"),
                    "website_response_time_trend": latest_service.get("response_time_trend"),
                    "website_recommended_action": latest_service.get("recommended_action"),
                    "website_last_checked": latest_service.get("timestamp"),
                    "last_updated": latest.get("timestamp")})


@app.get("/api/model-info")
def model_info():
    info = {"algorithm": "Random Forest Classifier", "features": FEATURES,
            "classes": ["Healthy", "Failure Risk"], "model_file": MODEL_PATH.name,
            "probability_available": bool(model is not None and hasattr(model, "predict_proba")),
            "available": model is not None}
    if model_load_error:
        info["error"] = model_load_error
    if model is not None:
        info["class_values"] = [int(value) if hasattr(value, "item") else value for value in getattr(model, "classes_", [])]
    return jsonify(info)


@app.get("/api/health")
def health():
    return jsonify(status="ok" if model is not None else "degraded", model_loaded=model is not None,
                   model_available=model is not None)


@app.get("/api/export-history")
def export_history():
    ensure_history_file()
    return send_file(HISTORY_PATH, as_attachment=True, download_name="monitoring_results.csv", mimetype="text/csv")


@app.post("/api/clear-history")
def clear_history():
    ensure_history_file()
    with HISTORY_PATH.open("w", newline="", encoding="utf-8") as csv_file:
        csv.writer(csv_file).writerow(HISTORY_COLUMNS)
    return jsonify(message="Prediction history cleared.")


def read_service_history():
    ensure_service_history_file()
    try:
        return pd.read_csv(SERVICE_HISTORY_PATH).fillna("").to_dict(orient="records")
    except pd.errors.EmptyDataError:
        ensure_service_history_file()
        return []


@app.post("/api/check-service")
def check_service():
    if not request.is_json:
        return jsonify(error="Send a JSON request body containing a URL."), 400
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Request body must be a JSON object containing a URL."), 400
    checked_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    started = time.perf_counter()
    try:
        url = validate_public_url(payload.get("url"))
    except ValueError as exc:
        if str(exc) == "The website hostname could not be resolved." and isinstance(payload.get("url"), str):
            url = payload["url"].strip()
            elapsed = round((time.perf_counter() - started) * 1000, 2)
            return jsonify(save_service_check(url, "Offline", "", elapsed,
                                              "DNS lookup failed; the hostname could not be resolved.", checked_at))
        return jsonify(error=str(exc)), 400
    status, http_status, error = "Offline", "", ""
    try:
        opener = build_opener(PublicRedirectHandler())
        req = Request(url, headers={"User-Agent": "CloudWatchCollegeProject/1.0"}, method="GET")
        try:
            with opener.open(req, timeout=6) as response:
                http_status = response.status
                status = "Online" if 200 <= response.status < 400 else "HTTP Error"
                response.read(1)
        except Exception as exc:
            from urllib.error import HTTPError
            if isinstance(exc, HTTPError):
                http_status, status = exc.code, "HTTP Error"
                error = f"Website returned HTTP {exc.code}."
            else:
                error = "Request timed out." if isinstance(exc, TimeoutError) else "Website could not be reached."
        elapsed = round((time.perf_counter() - started) * 1000, 2)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except Exception:
        app.logger.exception("External service check failed")
        elapsed = round((time.perf_counter() - started) * 1000, 2)
        error = "Website check failed. Verify the URL and try again."
    return jsonify(save_service_check(url, status, http_status, elapsed, error, checked_at))


@app.get("/api/service-history")
def service_history():
    return jsonify(enrich_service_history(read_service_history()))


@app.get("/api/export-service-history")
def export_service_history():
    ensure_service_history_file()
    return send_file(SERVICE_HISTORY_PATH, as_attachment=True, download_name="service_monitoring_results.csv", mimetype="text/csv")


if __name__ == "__main__":
    ensure_history_file()
    ensure_service_history_file()
    app.run(host="127.0.0.1", port=5000, debug=False)
