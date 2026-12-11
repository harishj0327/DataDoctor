import json, uuid, shutil
from pathlib import Path
from datetime import datetime
import pandas as pd
from fastapi import FastAPI, Depends, UploadFile, File, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session
from .database import Base, engine, get_db
from .models import Dataset, AnalysisResult, CleaningHistory
from .config import STORAGE_DIR, MAX_UPLOAD_BYTES
from .schemas import CleanRequest
from .services.analyzer import analyze_frame, json_safe
from .services.cleaner import InvalidNumericCleaningError, apply_invalid_numeric_operation

Base.metadata.create_all(bind=engine)
if "invalid_values_changed" not in {
    column["name"] for column in inspect(engine).get_columns(CleaningHistory.__tablename__)
}:
    with engine.begin() as connection:
        connection.execute(
            text(
                "ALTER TABLE cleaning_history ADD COLUMN "
                "invalid_values_changed INTEGER NOT NULL DEFAULT 0"
            )
        )
for folder in (STORAGE_DIR / "original", STORAGE_DIR / "cleaned"):
    folder.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="DataDoctor API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

def load_frame(path: str):
    try:
        return pd.read_csv(path) if Path(path).suffix.lower() == ".csv" else pd.read_excel(path)
    except Exception as exc:
        raise HTTPException(422, f"Could not read dataset: {exc}")

def get_dataset(dataset_id: str, db: Session):
    item = db.get(Dataset, dataset_id)
    if not item:
        raise HTTPException(404, "Dataset not found")
    return item

@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(__import__("sqlalchemy").text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as exc:
        raise HTTPException(503, f"Database unavailable: {exc}")

@app.post("/api/upload")
async def upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".csv", ".xlsx", ".xls"}:
        raise HTTPException(415, "Upload a CSV, XLSX, or XLS file")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"File exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit")
    dataset_id = str(uuid.uuid4())
    path = STORAGE_DIR / "original" / f"{dataset_id}{suffix}"
    path.write_bytes(data)
    try:
        df = load_frame(str(path))
    except Exception:
        path.unlink(missing_ok=True)
        raise
    item = Dataset(id=dataset_id, filename=Path(file.filename).name, original_file_path=str(path), row_count=len(df), column_count=len(df.columns), file_size=len(data))
    db.add(item)
    db.commit()
    return {"id": dataset_id, "filename": item.filename, "rows": len(df), "columns": len(df.columns), "file_size": len(data)}

@app.post("/api/analyze/{dataset_id}")
def analyze(dataset_id: str, db: Session = Depends(get_db)):
    item = get_dataset(dataset_id, db)
    result = analyze_frame(load_frame(item.original_file_path))
    db.add(AnalysisResult(dataset_id=item.id, quality_score=result["quality_score"], missing_values=result["missing_values"], duplicate_count=result["duplicate_count"], outlier_count=result["outlier_count"], result_json=json_safe(result)))
    db.commit()
    return result

@app.get("/api/dataset/{dataset_id}/analysis")
def latest_analysis(dataset_id: str, db: Session = Depends(get_db)):
    item = get_dataset(dataset_id, db)
    result = db.query(AnalysisResult).filter_by(dataset_id=item.id).order_by(AnalysisResult.analysis_date.desc()).first()
    if result:
        return json.loads(result.result_json)
    return analyze(dataset_id, db)

@app.get("/api/dataset/{dataset_id}/preview")
def preview(dataset_id: str, page: int = 1, page_size: int = 20, search: str = "", db: Session = Depends(get_db)):
    if page < 1 or page_size < 1 or page_size > 100:
        raise HTTPException(422, "Invalid pagination")
    item = get_dataset(dataset_id, db)
    df = load_frame(item.original_file_path)
    if search:
        mask = df.astype("string").apply(lambda col: col.str.contains(search, case=False, na=False, regex=False)).any(axis=1)
        df = df[mask]
    start = (page - 1) * page_size
    return {"columns": [str(c) for c in df.columns], "rows": json.loads(df.iloc[start:start+page_size].to_json(orient="records", date_format="iso")), "total": len(df), "page": page, "page_size": page_size}

@app.get("/api/dataset/{dataset_id}/columns")
def columns(dataset_id: str, db: Session = Depends(get_db)):
    result = latest_analysis(dataset_id, db)
    return result["columns_detail"]

@app.post("/api/clean/{dataset_id}")
def clean(dataset_id: str, request: CleanRequest, preview: bool = Query(False), db: Session = Depends(get_db)):
    item = get_dataset(dataset_id, db)
    df = load_frame(item.original_file_path).copy()
    before_rows, before_missing = len(df), int(df.isna().sum().sum())
    ops = request.operations
    try:
        invalid_values_changed = apply_invalid_numeric_operation(
            df, ops.get("invalid_numeric")
        )
    except InvalidNumericCleaningError as exc:
        raise HTTPException(422, str(exc)) from exc
    if ops.get("drop_missing"): df = df.dropna()
    fill = ops.get("fill_missing")
    if fill == "mean":
        for c in df.select_dtypes(include="number"): df[c] = df[c].fillna(df[c].mean())
    elif fill == "median":
        for c in df.select_dtypes(include="number"): df[c] = df[c].fillna(df[c].median())
    elif fill == "mode":
        for c in df.columns:
            modes = df[c].mode(dropna=True)
            if not modes.empty: df[c] = df[c].fillna(modes.iloc[0])
    elif fill == "custom": df = df.fillna(ops.get("custom_value", ""))
    if ops.get("drop_duplicates"): df = df.drop_duplicates()
    if ops.get("drop_empty_columns"): df = df.dropna(axis=1, how="all")
    if ops.get("trim_whitespace"):
        for c in df.select_dtypes(include=["object", "string"]): df[c] = df[c].map(lambda x: x.strip() if isinstance(x, str) else x)
    if ops.get("standardize_columns"): df.columns = ["_".join(str(c).strip().lower().split()) for c in df.columns]
    outlier_mode = ops.get("outliers")
    if outlier_mode in {"remove", "cap"}:
        num_cols = df.select_dtypes(include="number").columns
        if outlier_mode == "remove":
            mask = pd.Series(True, index=df.index)
            for c in num_cols:
                q1, q3 = df[c].quantile(.25), df[c].quantile(.75); iqr = q3 - q1
                mask &= df[c].between(q1 - 1.5 * iqr, q3 + 1.5 * iqr) | df[c].isna()
            df = df[mask]
        else:
            for c in num_cols:
                q1, q3 = df[c].quantile(.25), df[c].quantile(.75); iqr = q3 - q1
                df[c] = df[c].clip(q1 - 1.5 * iqr, q3 + 1.5 * iqr)
    rows_removed = max(0, before_rows - len(df))
    values_filled = max(0, before_missing - int(df.isna().sum().sum()))
    if not preview:
        dest = STORAGE_DIR / "cleaned" / f"{item.id}.csv"
        df.to_csv(dest, index=False)
        item.cleaned_file_path = str(dest)
        db.add(CleaningHistory(dataset_id=item.id, operations=json.dumps(ops), rows_removed=rows_removed, values_filled=values_filled, invalid_values_changed=invalid_values_changed))
        db.commit()
    return {"rows": len(df), "columns": len(df.columns), "rows_removed": rows_removed, "values_filled": values_filled, "invalid_values_changed": invalid_values_changed, "applied": not preview, "preview": json.loads(df.head(20).to_json(orient="records"))}

def download_path(dataset_id: str, kind: str, db: Session):
    item = get_dataset(dataset_id, db)
    path = item.cleaned_file_path if kind == "cleaned" and item.cleaned_file_path else item.original_file_path
    return FileResponse(path, filename=f"{Path(item.filename).stem}{'-cleaned' if kind == 'cleaned' else ''}{Path(path).suffix}")

@app.get("/api/download/{dataset_id}/csv")
def download_csv(dataset_id: str, db: Session = Depends(get_db)):
    item = get_dataset(dataset_id, db)
    path = item.cleaned_file_path or item.original_file_path
    df = load_frame(path)
    from io import BytesIO
    buffer = BytesIO(); df.to_csv(buffer, index=False); buffer.seek(0)
    return StreamingResponse(buffer, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{Path(item.filename).stem}-cleaned.csv"'})

@app.get("/api/download/{dataset_id}/excel")
def download_excel(dataset_id: str, db: Session = Depends(get_db)):
    item = get_dataset(dataset_id, db)
    path = item.cleaned_file_path or item.original_file_path
    df = load_frame(path)
    from io import BytesIO
    buffer = BytesIO(); df.to_excel(buffer, index=False); buffer.seek(0)
    return StreamingResponse(buffer, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{Path(item.filename).stem}-cleaned.xlsx"'})

@app.get("/api/history")
def history(db: Session = Depends(get_db)):
    items = db.query(Dataset).order_by(Dataset.upload_date.desc()).all()
    return [{"id": d.id, "filename": d.filename, "upload_date": d.upload_date, "rows": d.row_count, "columns": d.column_count, "quality_score": d.analysis[-1].quality_score if d.analysis else None, "issues": (d.analysis[-1].missing_values + d.analysis[-1].duplicate_count + d.analysis[-1].outlier_count) if d.analysis else None} for d in items]

@app.delete("/api/history/{dataset_id}")
def delete_history(dataset_id: str, db: Session = Depends(get_db)):
    item = get_dataset(dataset_id, db)
    for p in (item.original_file_path, item.cleaned_file_path):
        if p: Path(p).unlink(missing_ok=True)
    db.delete(item); db.commit(); return {"deleted": True}

@app.get("/api/dashboard/stats")
def dashboard_stats(db: Session = Depends(get_db)):
    items = db.query(Dataset).order_by(Dataset.upload_date.desc()).all()
    analyses = [d.analysis[-1] for d in items if d.analysis]
    results = [json.loads(d.analysis[-1].result_json) for d in items if d.analysis]
    missing_by_column = {}
    for result in results:
        for column, count in result.get("missing_by_column", {}).items():
            missing_by_column[column] = missing_by_column.get(column, 0) + count
    total_cells = sum(r.get("rows", 0) * r.get("columns", 0) for r in results)
    total_rows = sum(r.get("rows", 0) for r in results)
    trends = []
    for d in reversed(items):
        if d.analysis:
            a = json.loads(d.analysis[-1].result_json)
            trends.append({"date": d.upload_date.strftime("%b %d") if d.upload_date else "—", "missing": a["missing_percent"], "duplicates": a["duplicate_percent"], "outliers": a["outlier_percent"], "name": d.filename})
    recent = [{"id": d.id, "name": d.filename, "date": d.upload_date.isoformat() if d.upload_date else None, "rows": d.row_count, "columns": d.column_count, "quality_score": d.analysis[-1].quality_score if d.analysis else None, "issues": (d.analysis[-1].missing_values + d.analysis[-1].duplicate_count + d.analysis[-1].outlier_count) if d.analysis else None} for d in items[:8]]
    return {"total_datasets": len(items), "average_quality": round(sum(a.quality_score for a in analyses) / len(analyses), 1) if analyses else None, "missing_values": sum(a.missing_values for a in analyses), "missing_percent": round(sum(r.get("missing_values", 0) for r in results) / total_cells * 100, 2) if total_cells else None, "missing_by_column": missing_by_column, "duplicate_records": sum(a.duplicate_count for a in analyses), "duplicate_percent": round(sum(a.duplicate_count for a in analyses) / total_rows * 100, 2) if total_rows else None, "outlier_count": sum(a.outlier_count for a in analyses), "recent_datasets": recent, "trends": trends}

@app.get("/api/reports/{dataset_id}/pdf")
def pdf_report(dataset_id: str, db: Session = Depends(get_db)):
    item = get_dataset(dataset_id, db); data = latest_analysis(dataset_id, db)
    from io import BytesIO
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    stream = BytesIO(); c = canvas.Canvas(stream, pagesize=letter); y = 750
    cleaning = item.cleanings[-1] if item.cleanings else None
    last_ops = json.loads(cleaning.operations) if cleaning else {}
    for line in ["DataDoctor · Dataset quality report", item.filename, f"Generated {datetime.now():%Y-%m-%d %H:%M}", f"Dimensions: {data['rows']} rows × {data['columns']} columns", f"Quality score: {data['quality_score']}/100 ({data['score_category']})", f"Missing values: {data['missing_values']} ({data['missing_percent']}%)", f"Duplicate records: {data['duplicate_count']} ({data['duplicate_percent']}%)", f"Outliers: {data['outlier_count']}", f"Empty columns: {len(data['empty_columns'])}", f"Latest cleaning operations: {', '.join(k for k,v in last_ops.items() if v) or 'None'}", f"Latest cleaning rows removed: {cleaning.rows_removed if cleaning else 0}", "", "Score weights: missing 40%, duplicates 25%, outliers 25%, invalid and empty 10%"]:
        c.drawString(54, y, line); y -= 24
    c.save(); stream.seek(0)
    return StreamingResponse(stream, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{Path(item.filename).stem}-report.pdf"'})
