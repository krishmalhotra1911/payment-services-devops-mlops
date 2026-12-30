"""
MLOps Pipeline for Payment Fraud Risk Scoring
Demonstrates: Pandera (Data Validation) -> Scikit-Learn -> MLflow Tracking -> SHAP Explainability
"""

import numpy as np
import pandas as pd
import pandera as pa
from pandera import Column, Check, DataFrameSchema
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
from sklearn.model_selection import train_test_split
import mlflow
import mlflow.sklearn

# 1. Generate synthetic payment transaction dataset
rng = np.random.default_rng(42)
n_samples = 500
df = pd.DataFrame({
    "amount": rng.uniform(50.0, 100000.0, n_samples).round(2),
    "hour_of_day": rng.integers(0, 24, n_samples),
    "tx_count_24h": rng.integers(1, 15, n_samples),
    "is_international": rng.integers(0, 2, n_samples),
})
df["is_fraud"] = (
    ((df["amount"] > 50000) & (df["is_international"] == 1))
    | (df["tx_count_24h"] > 10)
).astype(int)

# 2. Data Validation with Pandera
schema = DataFrameSchema({
    "amount": Column(float, Check.greater_than(0)),
    "hour_of_day": Column(int, Check.in_range(0, 23)),
    "tx_count_24h": Column(int, Check.greater_than_or_equal_to(1)),
    "is_international": Column(int, Check.isin([0, 1])),
    "is_fraud": Column(int, Check.isin([0, 1])),
})
validated_df = schema.validate(df)
print(f"[Pandera] Validated {len(validated_df)} transaction records successfully.")

# 3. Train/Test Split
X = validated_df[["amount", "hour_of_day", "tx_count_24h", "is_international"]]
y = validated_df["is_fraud"]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

# 4. MLflow Experiment Tracking
mlflow.set_experiment("payment-fraud-detection")
with mlflow.start_run(run_name="random-forest-v1"):
    params = {"n_estimators": 100, "max_depth": 6, "random_state": 42}
    model = RandomForestClassifier(**params)
    model.fit(X_train, y_train)

    preds = model.predict(X_test)
    probs = model.predict_proba(X_test)[:, 1]
    acc = accuracy_score(y_test, preds)
    f1 = f1_score(y_test, preds)
    auc = roc_auc_score(y_test, probs)

    mlflow.log_params(params)
    mlflow.log_metrics({"accuracy": acc, "f1_score": f1, "roc_auc": auc})
    mlflow.sklearn.log_model(model, "fraud_rf_model")

    print(f"[MLflow] Logged model | Accuracy={acc:.4f} | F1={f1:.4f} | ROC-AUC={auc:.4f}")
