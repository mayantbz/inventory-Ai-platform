from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import Alert, AnalysisResult, Dataset
from app.schemas.api import AnalyzeResponse, ChatRequest, ChatResponse, SimulationRequest, UploadResponse
from app.services.analysis_service import run_analysis, run_substitution_simulation
from app.services.excel_service import import_flexible_workbooks, inspect_workbooks
from app.services.llm_service import chat_with_analysis

router = APIRouter(prefix="/api")


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/datasets/upload", response_model=UploadResponse)
async def upload_dataset(files: list[UploadFile] = File(...), db: Session = Depends(get_db)) -> UploadResponse:
    if not files:
        raise HTTPException(status_code=400, detail="请至少上传一个 Excel 文件")

    settings = get_settings()
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    original_names: list[str] = []
    for file in files:
        if not file.filename or not file.filename.endswith(".xlsx"):
            raise HTTPException(status_code=400, detail="请上传 Excel 文件：.xlsx")
        safe_name = f"{uuid4().hex}_{file.filename}"
        file_path = upload_dir / safe_name
        file_path.write_bytes(await file.read())
        paths.append(file_path)
        original_names.append(file.filename)

    validation = inspect_workbooks(paths)
    dataset = Dataset(name="; ".join(original_names), status="uploaded" if validation["ok"] else "validation_failed", file_path=";".join(str(path) for path in paths))
    db.add(dataset)
    db.commit()
    db.refresh(dataset)

    if validation["ok"]:
        validation = import_flexible_workbooks(db, dataset.id, paths)

    return UploadResponse(dataset_id=dataset.id, status=dataset.status, validation=validation)


@router.post("/datasets/{dataset_id}/analyze", response_model=AnalyzeResponse)
def analyze_dataset(dataset_id: int, db: Session = Depends(get_db)) -> AnalyzeResponse:
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="数据集不存在")
    if dataset.status == "validation_failed":
        raise HTTPException(status_code=400, detail="数据校验未通过：请同时上传整车产量/订单数据、BOM、库存数据。当前最小业务包需要 car.xlsx、bom.xlsx、pc.xlsx、rdc.xlsx。")
    try:
        dataset.status = "analyzing"
        db.commit()
        result = run_analysis(db, dataset_id)
        dataset.status = "analyzed"
        db.commit()
        return AnalyzeResponse(dataset_id=dataset_id, status=dataset.status, result=result)
    except Exception as exc:
        dataset.status = "analysis_failed"
        db.commit()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/datasets/{dataset_id}/analysis")
def get_analysis(dataset_id: int, db: Session = Depends(get_db)) -> dict:
    analysis = db.query(AnalysisResult).filter(AnalysisResult.dataset_id == dataset_id).first()
    if not analysis:
        raise HTTPException(status_code=404, detail="分析结果不存在")
    return analysis.result_json


@router.get("/datasets/{dataset_id}/alerts")
def get_alerts(dataset_id: int, db: Session = Depends(get_db)) -> list[dict]:
    alerts = db.query(Alert).filter(Alert.dataset_id == dataset_id).order_by(Alert.created_at.desc()).all()
    return [
        {
            "alert_id": item.id,
            "alert_type": item.alert_type,
            "risk_level": item.risk_level,
            "target_type": item.target_type,
            "target_code": item.target_code,
            "title": item.title,
            "reason": item.reason,
            "suggestion": item.suggestion,
            "created_at": item.created_at,
        }
        for item in alerts
    ]


@router.post("/ai/chat", response_model=ChatResponse)
def chat(request: ChatRequest, db: Session = Depends(get_db)) -> ChatResponse:
    try:
        session_id, answer = chat_with_analysis(db, request.dataset_id, request.session_id, request.page_context, request.message)
        return ChatResponse(session_id=session_id, answer=answer)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/simulations/run")
def run_simulation(request: SimulationRequest, db: Session = Depends(get_db)) -> dict:
    try:
        return run_substitution_simulation(
            db,
            request.dataset_id,
            request.shortage_material_code,
            request.substitute_material_code,
            request.substitute_qty,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
