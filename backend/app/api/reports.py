"""Incident report endpoints: generate a PDF, list/download saved reports, and
email (or re-email) a report to a recipient."""
from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.database import get_db
from app.errors import NotFoundError
from app.services import reports as report_service

router = APIRouter(tags=["reports"])


class GenerateReportIn(BaseModel):
    recipient: str | None = None
    send_email: bool = False


class EmailReportIn(BaseModel):
    recipient: str | None = None


def _ser(r: models.Report) -> dict:
    return {
        "id": r.id, "factory_id": r.factory_id, "incident_id": r.incident_id,
        "title": r.title, "filename": r.filename, "size_bytes": r.size_bytes,
        "created_at": r.created_at, "emailed_to": r.emailed_to, "emailed_at": r.emailed_at,
        "email_status": r.email_status, "email_detail": r.email_detail,
        "download_url": f"/api/reports/{r.id}/download",
    }


@router.post("/incidents/{incident_id}/report")
def generate_report(incident_id: int, payload: GenerateReportIn | None = None,
                    db: Session = Depends(get_db)):
    """Generate & (optionally) email the PDF incident report."""
    payload = payload or GenerateReportIn()
    rep = report_service.generate(db, incident_id)
    email = None
    if payload.send_email:
        ok, detail = report_service.email_report(db, rep.id, payload.recipient)
        email = {"ok": ok, "detail": detail}
    db.commit()
    db.refresh(rep)
    return {"report": _ser(rep), "email": email}


@router.get("/reports")
def list_reports(db: Session = Depends(get_db)):
    rows = db.execute(
        select(models.Report).order_by(models.Report.created_at.desc(),
                                        models.Report.id.desc())).scalars().all()
    return [_ser(r) for r in rows]


@router.get("/reports/{report_id}/download")
def download_report(report_id: int, db: Session = Depends(get_db)):
    r = db.get(models.Report, report_id)
    if r is None:
        raise NotFoundError(f"Unknown report '{report_id}'")
    return FileResponse(r.path, media_type="application/pdf", filename=r.filename)


@router.post("/reports/{report_id}/email")
def email_report(report_id: int, payload: EmailReportIn | None = None,
                 db: Session = Depends(get_db)):
    payload = payload or EmailReportIn()
    ok, detail = report_service.email_report(db, report_id, payload.recipient)
    db.commit()
    return {"ok": ok, "detail": detail}
