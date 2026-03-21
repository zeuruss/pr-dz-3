import os

import pandas as pd

status_map = {"planned_installation": "planned_installation", "ok": "operational",
              "op": "operational", "operational": "operational", "faulty": "faulty",
              "maintenance_scheduled": "maintenance_scheduled", "broken": "faulty"}


def load_data(file_path: str) -> pd.DataFrame:
    """Загрузить и подготовить данные."""
    df = pd.read_excel(file_path)

    date_cols = ("install_date", "warranty_until",
                 "last_calibration_date", "last_service_date")
    for col in date_cols:
        df[col] = pd.to_datetime(df[col], errors="coerce", format="mixed")

    numeric_cols = ("issues_reported_12mo", "failure_count_12mo", "uptime_pct")
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    normalized = df["status"].astype(str).str.strip().str.lower()
    df["status_normalized"] = normalized.map(status_map)
    return df


def build_reports(df: pd.DataFrame, today: pd.Timestamp) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Собрать все таблицы отчета."""
    expired = df[df["warranty_until"] < today].copy()
    active = df[df["warranty_until"] >= today].copy()
    unknown = df[df["warranty_until"].isna()].copy()

    for part in (expired, active, unknown):
        part.sort_values(["clinic_name", "warranty_until", "device_id"],
                         inplace=True)

    clinics = (
        df.groupby(["clinic_id", "clinic_name", "city"], dropna=False)
        .agg(
            devices_count=("device_id", "nunique"),
            issues_total_12mo=("issues_reported_12mo", "sum"),
            failures_total_12mo=("failure_count_12mo", "sum"),
            avg_uptime_pct=("uptime_pct", "mean"),
        )
        .reset_index()
    )
    clinics[["issues_total_12mo", "failures_total_12mo", "avg_uptime_pct"]] = clinics[["issues_total_12mo", "failures_total_12mo", "avg_uptime_pct"]].fillna(0)
    clinics = clinics.sort_values(
        ["issues_total_12mo", "failures_total_12mo"],
        ascending=False,
    )

    base_date = df["last_calibration_date"].fillna(df["install_date"])
    calibration = df[
        [
            "device_id",
            "clinic_id",
            "clinic_name",
            "city",
            "model",
            "install_date",
            "last_calibration_date",
            "status_normalized",
        ]
    ].copy()
    calibration["next_calibration_due"] = base_date + pd.DateOffset(months=12)
    calibration["days_to_due"] = (calibration["next_calibration_due"] - today).dt.days
    calibration["calibration_status"] = "ok"
    calibration.loc[
        calibration["next_calibration_due"].notna()
        & (calibration["days_to_due"] < 0),
        "calibration_status",
    ] = "overdue"
    calibration.loc[
        calibration["next_calibration_due"].notna()
        & calibration["days_to_due"].between(0, 30),
        "calibration_status",
    ] = "due_30_days"
    calibration = calibration.sort_values(["calibration_status", "days_to_due", "clinic_name"])

    summary = (
        df.groupby(["clinic_id", "clinic_name", "city", "model"], dropna=False)
        .agg(
            devices_count=("device_id", "nunique"),
            avg_uptime_pct=("uptime_pct", "mean"),
            issues_total_12mo=("issues_reported_12mo", "sum"),
            failures_total_12mo=("failure_count_12mo", "sum"),
        )
        .reset_index()
        .sort_values(["clinic_name", "model"])
    )

    return expired, active, unknown, clinics, calibration, summary


def save_report(
    reports_dir: str,
    expired: pd.DataFrame,
    active: pd.DataFrame,
    unknown: pd.DataFrame,
    clinics: pd.DataFrame,
    calibration: pd.DataFrame,
    summary: pd.DataFrame,
) -> None:
    """Сохранить все таблицы в отдельные excel файлы."""
    os.makedirs(reports_dir, exist_ok=True)

    expired.to_excel(os.path.join(reports_dir, "warranty_expired.xlsx"), index=False)
    active.to_excel(os.path.join(reports_dir, "warranty_active.xlsx"), index=False)
    unknown.to_excel(os.path.join(reports_dir, "warranty_unknown.xlsx"), index=False)
    clinics.to_excel(os.path.join(reports_dir, "clinics_problems.xlsx"), index=False)
    calibration.to_excel(os.path.join(reports_dir, "calibration.xlsx"), index=False)
    summary.to_excel(os.path.join(reports_dir, "clinic_equipment_summary.xlsx"), index=False)


def main() -> None:
    """Точка входа."""
    base_dir = os.path.dirname(__file__)
    input_file = os.path.join(base_dir, "medical_diagnostic_devices_10000.xlsx")
    reports_dir = os.path.join(base_dir, "reports")

    df = load_data(input_file)
    today = pd.Timestamp.today().normalize()
    expired, active, unknown, clinics, calibration, summary = build_reports(df, today)
    save_report(reports_dir, expired, active, unknown, clinics, calibration, summary)

main()
