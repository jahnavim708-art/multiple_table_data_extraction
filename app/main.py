
from fastapi import FastAPI, HTTPException
import base64
import tempfile
import os
import numpy as np
import uvicorn
import json
import fitz

from models import PDFRequest
from utils.hybrid_pdf_processor import process_hybrid_pdf
from utils.pdf_processor import process_pdf
from utils.hdfc_extractor import extract_transactions

app = FastAPI()


@app.post("/extract-table")
async def pdf_to_csv(request: PDFRequest):

    pdf_path = None

    try:
        pdf_bytes = base64.b64decode(
            request.pdf_base64,
            validate=True
        )

        # ============================
        # CREATE TEMPORARY PDF
        # ============================
        with tempfile.NamedTemporaryFile(
            delete=False, suffix=".pdf"
        ) as temp_pdf:
            pdf_path = temp_pdf.name

        # ============================
        # PASSWORD PROTECTED PDF SUPPORT
        # ============================
        doc = fitz.open(
            stream=pdf_bytes,
            filetype="pdf"
        )

        if doc.needs_pass:

            if not request.password:
                doc.close()
                raise HTTPException(
                    status_code=401,
                    detail="PDF password is required"
                )

            if not doc.authenticate(request.password):
                doc.close()
                raise HTTPException(
                    status_code=401,
                    detail="Incorrect PDF password"
                )

            doc.save(
                pdf_path,
                encryption=fitz.PDF_ENCRYPT_NONE
            )

        else:
            with open(pdf_path, "wb") as f:
                f.write(pdf_bytes)

        doc.close()

        # ============================
        # EXISTING HYBRID EXTRACTION
        # ============================
        table_data, outside_data = process_hybrid_pdf(pdf_path)

        # ============================
        # HDFC TRANSACTION EXTRACTION
        # ============================
        transaction_data = extract_transactions(pdf_path)

        # ============================
        # VALIDATION
        # ============================
        if not table_data and not transaction_data:
            raise HTTPException(
                status_code=404,
                detail="No data found in PDF"
            )

        # ============================
        # TABLE → JSON
        # ============================
        json_data = []

        if table_data:

            rows = [
                r for r in table_data
                if isinstance(r, list)
            ]

            if rows:

                headers = rows[0]
                data_rows = rows[1:]

                for row in data_rows:

                    obj = {}

                    for i, col in enumerate(headers):
                        obj[col] = (
                            row[i] if i < len(row) else ""
                        )

                    json_data.append(obj)

                # Clean NaN values
                for r in json_data:
                    for k, v in r.items():
                        if v is None or (
                            isinstance(v, float)
                            and np.isnan(v)
                        ):
                            r[k] = ""

        result = {
            "status": "success",
            "file_name": request.file_name,
            "outside_data": outside_data,
            "table_data": json_data,
            "transaction_data": transaction_data
        }

        # ============================
        # SAVE OUTPUT TO JSON FILE
        # ============================
        output_dir = "BOB"
        os.makedirs(output_dir, exist_ok=True)

        output_file = os.path.join(
            output_dir,
            f"{request.file_name or 'output'}.json"
        )

        with open(
            output_file,
            "w",
            encoding="utf-8"
        ) as f:
            json.dump(
                result,
                f,
                indent=4,
                ensure_ascii=False
            )

        return result

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:
        if pdf_path and os.path.exists(pdf_path):
            os.remove(pdf_path)


# ============================
# UVICORN ENTRY POINT
# ============================
if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8008,
        reload=True
    )
