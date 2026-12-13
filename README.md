# Cloud-Based Predictive Server Failure Detection and Monitoring System

This existing local Flask prototype combines real measurements from the computer running Flask with an existing trained Random Forest classifier. It also provides a separate public website availability check. The supplied model file is reused; the application does not retrain it.

## Features

- Real CPU, RAM, root disk, normalized network activity, hostname, OS, and uptime via `psutil`.
- Random Forest class prediction through `predict()` and class 1 failure probability through `predict_proba()`.
- Separate resource warning/critical thresholds and a transparent server health score.
- Recommendations based on resource thresholds and the actual model result.
- Resource, failure probability, health score, and external response-time charts built from saved records.
- What-if demo inputs, prediction history, independent external service history, and CSV export.
- Cloud workflow explanation: Colab for model development, Drive for cloud storage, and Flask as the current local dashboard prototype.

## Run

From the project directory in PowerShell:

```powershell
.\.venv\Scripts\python.exe app.py
```

Open <http://127.0.0.1:5000>. The server binds to localhost; this project is not currently deployed to a cloud provider.

Install dependencies in a new environment with `python -m pip install -r requirements.txt`. The model was serialized with scikit-learn 1.6.1, which is pinned in the requirements because pickle compatibility depends on library versions.

## College demo flow

1. Start Flask with the command above and open the dashboard URL.
2. Review local CPU, RAM, disk and network activity, the model status, and the Colab → Drive → Flask workflow.
3. In **Website Health**, enter a public URL such as `https://www.google.com` and click **Check Website**. Review reachability, HTTP status, response time, availability, health score, risk, recommendation, and service history.
4. In **Live Server Resource Monitoring**, click **Check Server** or **Start Monitoring** to collect actual local metrics and record Random Forest output, failure probability, health score, threshold alerts, and recommendations.
5. In **Demo Prediction**, click **Healthy Test** and **Failure Risk Test**. These set illustrative inputs and invoke the existing model; neither outcome nor probability is forced.
6. Review resource, probability, health, and service response-time charts, plus prediction and service histories.
7. Export either CSV and use **Clear History** only when you want to reset prediction records.

## Analysis definitions

Thresholds are project monitoring assumptions, not universal standards: below 70% is Normal, 70% through 85% is Warning, and above 85% is Critical. Each resource is assessed independently from the ML classification.

The health score is `clamp(100 - average(CPU, RAM, disk, normalized network activity), 0, 100)`. Its labels are Excellent (90–100), Good (75–89), Warning (50–74), and Critical (0–49). It is a project-defined resource score, not model probability or model accuracy.

Network Activity is derived from byte-counter changes and normalized against a demonstrative scale. It is an estimate, not link utilization. Charts use collected prediction or service records; no historical data is generated artificially. Health values in older records are derived from their saved resource columns.

## APIs

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Dashboard |
| GET | `/api/health` | Application/model health |
| GET | `/api/system-metrics`, `/api/server-metrics` | Current local system measurements |
| POST | `/api/check-server`, `/api/server-prediction` | Collect and analyze live local metrics |
| POST | `/api/predict` | Analyze supplied demo metrics |
| POST | `/api/check-service` | Check one public HTTP/HTTPS URL |
| GET | `/api/history`, `/api/service-history` | Separate prediction and service records |
| GET | `/api/summary`, `/api/model-info` | Latest summary and model metadata |
| GET | `/api/export-history`, `/api/export-service-history` | Download the separate CSV histories |
| POST | `/api/clear-history` | Clear prediction history only |

Website Health checks support HTTP/HTTPS, redirects, and a six-second timeout. Local/private IP addresses and embedded credentials are rejected. Website response time and HTTP status are never passed to the Random Forest. A public site check reports reachability and HTTP behavior only; it does not access that site's private CPU/RAM/disk telemetry.

Availability is the percentage of successful online checks among the latest 20 checks for the same URL. Response-time trend compares the earliest and latest measurements in the most recent five checks; fewer than two checks are labeled **Insufficient data**. Website Health Score is `50% availability + 25% HTTP result + 25% response-time score`, clamped to 0–100. A 2xx response scores 100 for HTTP, a 3xx scores 90, a 4xx scores 50, a 5xx scores 25, and no HTTP response scores 0. Response-time score is `clamp(100 − response_time_ms / 25, 0, 100)`. These are transparent project rules, not industry standards. Website risk is Low (75–100), Medium (50–74.99), or High (0–49.99).

## Data and limitations

- `data/monitoring_results.csv` retains the existing prediction history schema and records.
- `data/service_monitoring_results.csv` stores separate service check history.
- The provided model and its training data/evaluation evidence were supplied as project assets; model accuracy is not asserted here.
- This is a local prototype. Authorized cloud monitoring can be integrated later through approved telemetry APIs or agents.
- The system has no authentication and is not intended for public or production exposure. Production use needs access control, deployment hardening, and appropriate cloud telemetry authorization.
- Chart.js and fonts use CDNs; charts/fonts may be unavailable offline, while the application and API continue to work.
