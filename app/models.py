from pydantic import BaseModel
from typing import Optional


class PDFRequest(BaseModel):
    file_name: str
    password: Optional[str] = None
    pdf_base64: str
    