# Cloud-Based Predictive Server Failure Detection and Monitoring System using Machine Learning

## 1. Abstract

This project extends an existing Flask dashboard that monitors the computer running the application and applies a supplied, already-trained Random Forest model to CPU, RAM, disk, and normalized network activity. It reports the model's class and class-1 probability, a separate threshold analysis, a transparent resource health score, and practical recommendations. A separate HTTP checker monitors public service availability, status, and response time. Prediction and service histories remain separate CSV files.

## 2. Introduction

Server resource pressure can be useful to observe when assessing system condition. A dashboard can make metrics and model output easier to interpret by presenting them alongside explicit monitoring rules and recorded trends. This prototype demonstrates those ideas locally and does not claim production or cloud deployment.

## 3. Problem Statement

Raw resource values or a model label alone provide limited context. The project presents actual local measurements, model output, resource thresholds, trends, and recommendations together while maintaining a distinct workflow for external website availability.

## 4. Objectives

- Preserve and load the supplied Random Forest model without retraining it.
- Collect CPU, RAM, disk, network activity, uptime, hostname, and OS from the Flask host.
- Display actual model prediction and failure probability.
- Provide independent threshold detection, health scoring, trend charts, and recommendations.
- Monitor public HTTP/HTTPS availability in a separate history and chart.
- Support demo inference, CSV export, and a clear cloud-oriented project explanation.

## 5. Proposed System

The existing Flask application collects local metrics through `psutil`, validates or arranges the model inputs, then calls the fitted classifier's `predict()` and `predict_proba()` methods. Resource threshold rules and a health calculation provide additional monitoring context; they do not replace the ML prediction. The browser renders results and charts from actual stored records. External service checks use a separate HTTP request path and CSV.

## 6. System Architecture

```text
Local host metrics (psutil) → Flask → Existing Random Forest → classification + probability
                                      ├→ threshold analysis
                                      ├→ health score + recommendations
                                      └→ prediction CSV → dashboard/history/charts

Public website URL → HTTP/HTTPS request → availability/status/latency
                                      └→ service CSV → dashboard/history/chart
```

The browser performs bounded polling while monitoring is active. Flask does not run an infinite monitoring loop. External website response time is not supplied to the ML model.

## 7. Dataset

The training dataset is described by the project brief as synthetic and is not stored as a documented training dataset in the current workspace. The supplied model's provenance and training process therefore cannot be independently examined here. The CSV files in `data/` are monitoring histories, not model training data.

## 8. Machine Learning Method

The inference feature order is `CPU_Usage`, `RAM_Usage`, `Disk_Usage`, `Network_Usage`, with each input validated in the 0–100 range. The backend maps model class 0 to Healthy and class 1 to Failure Risk. It uses the model's probability for class 1 as failure probability. No accuracy, precision, recall, or F1 value is presented because verified evaluation results were not supplied.

## 9. Random Forest

A Random Forest combines decision-tree outputs for classification. This app loads `server_failure_model.pkl` using joblib and reuses its fitted estimator. It neither replaces nor automatically retrains the supplied model. Serialized model compatibility depends on the scikit-learn version; requirements pin 1.6.1.

## 10. Server Monitoring

`psutil` collects CPU percentage, virtual memory percentage, root-volume disk percentage, and network byte-counter changes. The network value is normalized against a demonstrative scale to fit the model's percentage-style input and is labeled Network Activity. It is not a measurement of interface capacity utilization. The server metrics endpoint also reports hostname, OS, and uptime.

## 11. Threshold Detection

CPU, RAM, disk, and network each use configurable-in-code prototype thresholds: below 70% is Normal; from 70% through 85% is Warning; above 85% is Critical. The overall status is the highest severity across resources. These are project monitoring assumptions, not universal industry standards, and remain separate from the model classification.

## 12. Server Health Score

The project-defined score is `clamp(100 - average(CPU, RAM, disk, normalized network activity), 0, 100)`. The displayed interpretations are Excellent (90–100), Good (75–89), Warning (50–74), and Critical (0–49). This transparent monitoring score is neither an ML probability nor a standard industry metric.

## 13. Failure Trend Analysis

Resource, class-1 probability, and health score charts use recorded prediction rows. The service response-time chart uses recorded service check rows. The dashboard does not manufacture historical values. Health scores for existing records are calculated from their saved four resource metrics. A short recent-history comparison describes probability as increasing, decreasing, or stable; this is a descriptive trend, not a guarantee of future failure.

## 14. Recommendation System

Recommendations are generated from the current threshold levels and actual classifier label. They suggest workload reduction, resource scaling, memory cleanup, storage expansion, traffic review, or preventive investigation as applicable. The app recommends actions but does not automatically modify the monitored system.

## 15. External Service Monitoring

The separate Website Health module accepts public HTTP/HTTPS URLs, follows redirects subject to public-address validation, and uses a bounded timeout. It records URL, status, HTTP code, response time, timestamp, and error in `data/service_monitoring_results.csv`. Invalid schemes and non-public/private addresses are rejected. Availability is computed from the latest 20 real checks for that URL; the response-time trend compares up to the latest five real checks. A Website Health Score combines availability (50%), HTTP result (25%), and response-time score (25%). HTTP scoring is 100 for 2xx, 90 for 3xx, 50 for 4xx, 25 for 5xx, and 0 when no response is received. Response-time score is `clamp(100 − response_time_ms / 25, 0, 100)`. Score labels follow Excellent (90–100), Good (75–89), Warning (50–74), and Critical (0–49); website risk is Low (75–100), Medium (50–74), or High (0–49). These are project-defined indicators rather than industry standards. The checker does not access private CPU, RAM, or disk measurements for public websites and has no connection to the Random Forest inputs.

## 16. Cloud Workflow

Google Colab represents cloud-based ML development and training; Google Drive represents storage for a dataset, model, and results; Flask provides the dashboard and inference interface. In this workspace Flask is a local prototype, not a site deployed on AWS, Azure, or Google Cloud. Future cloud-server metrics require authorized agents or provider monitoring APIs.

## 17. Dashboard

The dark responsive interface includes live resource cards, server prediction, failure probability, health score, threshold alerts, recommendations, demo inputs, prediction and service histories, website health score/risk/availability, resource/probability/server-health trends plus actual website response-time history, model metadata, system details, and the Colab/Drive/Flask workflow. Chart.js and display fonts are loaded from CDNs.

## 18. Results

When run with compatible dependencies and the supplied model, the application displays live local metrics and inference outputs generated by that model. The demo buttons provide illustrative input values but do not force labels or probabilities. No model-performance figure is asserted without evaluation evidence.

## 19. Limitations

- The current dataset is synthetic, as described by the project brief; model provenance and evaluation metrics are not independently provided in the workspace.
- Flask is currently a local prototype and is not deployed to cloud infrastructure.
- Public website monitoring checks availability, HTTP status, and response time only; it does not provide private CPU/RAM/disk measurements.
- Actual cloud server monitoring requires authorized access, an agent, or provider monitoring APIs.
- Network normalization is prototype-level and uses an assumed scale.
- Threshold values are monitoring assumptions, not universal standards.
- The health score is a project-defined formula, not a standard industry metric.
- Production deployment would require stronger security, authentication, durable storage, and operational controls.

## 20. Future Scope

Document the synthetic dataset and model evaluation, calibrate probability estimates, configure threshold values and retention, improve interface-specific network normalization, and connect authorized cloud telemetry in a secured deployment.

## 21. Conclusion

The project preserves its existing Random Forest and Flask application while adding explainable resource analysis, historical trends, recommendations, and independent external-service checks. It demonstrates a monitor → predict → assess → recommend workflow without claiming private cloud access or deployment that is not present.
