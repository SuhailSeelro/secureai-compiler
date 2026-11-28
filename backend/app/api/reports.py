import re
from fastapi import APIRouter
from fastapi.responses import Response
from app.schemas.schemas import ReportRequest
from app.services.reports import build_report

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post("/pdf")
def pdf(body: ReportRequest):
    data = build_report(body.title, body.language, body.code, body.file_name, body.sections)
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", body.title) or "report"
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{safe}.pdf"'})
