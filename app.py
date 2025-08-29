from flask import Flask, render_template, request, send_file
from io import BytesIO
from datetime import datetime
from barcode.codex import Gs1_128
from barcode.writer import ImageWriter
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
import re

app = Flask(__name__)

GS = chr(29)  # Separador de grupo (ASCII 29)

def normalize_gtin14(gtin: str) -> str:
    digits = re.sub(r"\D", "", gtin)
    if len(digits) not in (8, 12, 13, 14):
        raise ValueError("GTIN debe tener 8, 12, 13 o 14 dígitos")
    return digits.zfill(14)

def fmt_date_yymmdd(d: str) -> str:
    d = d.strip()
    if re.fullmatch(r"\d{6}", d):
        return d
    try:
        dt = datetime.strptime(d, "%Y-%m-%d")
        return dt.strftime("%y%m%d")
    except ValueError:
        raise ValueError("Fecha debe ser YYYY-MM-DD o YYMMDD")

def build_gs1_element_string(gtin: str, lote: str = "", cad: str = "", qty: str = "") -> tuple[str, str]:
    ai01 = "01" + normalize_gtin14(gtin)
    hr_parts = [f"(01){ai01[2:]}"]
    raw = ai01

    if cad:
        yymmdd = fmt_date_yymmdd(cad)
        raw += "17" + yymmdd
        hr_parts.append(f"(17){yymmdd}")

    next_vars = []
    if lote:
        if len(lote) > 20:
            raise ValueError("Lote máximo 20 caracteres")
        next_vars.append(("10", lote))
    if qty:
        if not re.fullmatch(r"\d{1,8}", qty):
            raise ValueError("Cantidad debe ser 1-8 dígitos")
        next_vars.append(("37", qty))

    for i, (ai, val) in enumerate(next_vars):
        raw += ai + val
        hr_parts.append(f"({ai}){val}")
        if i < len(next_vars) - 1:
            raw += GS

    raw_for_barcode = GS + raw
    return raw_for_barcode, "".join(hr_parts)

@app.route("/", methods=["GET", "POST"])
def index():
    error = None
    if request.method == "POST":
        try:
            gtin = request.form.get("gtin", "").strip()
            lote = request.form.get("lote", "").strip()
            cad = request.form.get("cad", "").strip()
            qty = request.form.get("qty", "").strip()
            copies = int(request.form.get("copies", 1))
            width_mm = float(request.form.get("width_mm", 100))
            height_mm = float(request.form.get("height_mm", 50))

            raw, hr = build_gs1_element_string(gtin, lote, cad, qty)

            bcode = Gs1_128(raw, writer=ImageWriter())
            img = bcode.render(writer_options={
                "module_width": 0.25,
                "module_height": 30.0,
                "quiet_zone": 6.4,
                "font_size": 10,
                "text_distance": 1,
                "write_text": False,
            })
            img_reader = ImageReader(img)

            page_w, page_h = (width_mm * mm, height_mm * mm)
            out = BytesIO()
            pdf = pdfcanvas.Canvas(out, pagesize=(page_w, page_h))

            margin = 5 * mm
            avail_w = page_w - 2 * margin
            avail_h = page_h - 2 * margin
            text_h = 14
            barcode_h = max(avail_h - text_h - 2, 10)
            b_w = avail_w
            b_h = barcode_h
            x = (page_w - b_w) / 2
            y = margin + text_h + 2

            for _ in range(max(1, copies)):
                pdf.drawImage(img_reader, x, y, width=b_w, height=b_h, preserveAspectRatio=True, anchor='s')
                pdf.setFont("Helvetica", 10)
                pdf.drawCentredString(page_w / 2, margin, hr)
                pdf.showPage()

            pdf.save()
            out.seek(0)
            filename = f"etiquetas_gs1_128_{normalize_gtin14(gtin)}.pdf"
            return send_file(out, mimetype="application/pdf", as_attachment=True, download_name=filename)

        except Exception as e:
            error = str(e)

    return render_template("index.html", error=error)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
