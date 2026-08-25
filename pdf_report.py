"""Generate a polished, downloadable TripFlow plan PDF."""
from __future__ import annotations

from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY = colors.HexColor("#0B1E3C")
BLUE = colors.HexColor("#2378EC")
CYAN = colors.HexColor("#39BFEF")
PALE = colors.HexColor("#EEF5FF")
INK = colors.HexColor("#172B4D")
MUTED = colors.HexColor("#5E708B")
LINE = colors.HexColor("#D8E3F2")


def _safe(value: Any, fallback: str = "Not specified") -> str:
    if value in (None, "", []):
        return fallback
    if isinstance(value, list):
        return ", ".join(map(str, value))
    return str(value)


def _money(value: Any) -> str:
    try:
        return f"INR {float(value):,.0f}"
    except Exception:
        return "Not available"


def build_trip_pdf(state: dict[str, Any]) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=17 * mm, leftMargin=17 * mm,
        topMargin=23 * mm, bottomMargin=18 * mm,
        title=f"TripFlow Plan - {_safe(state.get('trip_name'), 'Saved Trip')}", author="TripFlow AI",
    )
    base = getSampleStyleSheet()
    title = ParagraphStyle("Title", parent=base["Title"], fontName="Helvetica-Bold", fontSize=25,
                           leading=30, textColor=NAVY, alignment=TA_CENTER, spaceAfter=5)
    subtitle = ParagraphStyle("Subtitle", parent=base["Normal"], fontSize=10, leading=15,
                              textColor=MUTED, alignment=TA_CENTER, spaceAfter=14)
    h1 = ParagraphStyle("Section", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=15,
                        leading=19, textColor=NAVY, spaceBefore=13, spaceAfter=8)
    h2 = ParagraphStyle("Subsection", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=11,
                        leading=14, textColor=BLUE, spaceBefore=8, spaceAfter=5)
    body = ParagraphStyle("Body", parent=base["BodyText"], fontSize=9.2, leading=14, textColor=INK)
    small = ParagraphStyle("Small", parent=body, fontSize=8, leading=11, textColor=MUTED)
    table_header = ParagraphStyle("TableHeader", parent=body, fontName="Helvetica-Bold", textColor=colors.white)
    story = [Paragraph("TRIPFLOW AI", small), Paragraph(escape(_safe(state.get("trip_name"), "Saved Trip Plan")), title),
             Paragraph("Approved multi-agent travel plan", subtitle)]

    def facts(rows: list[tuple[str, Any]], widths=(48 * mm, 125 * mm)):
        data = [[Paragraph(f"<b>{escape(label)}</b>", body), Paragraph(escape(_safe(value)), body)] for label, value in rows]
        table = Table(data, colWidths=list(widths), hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), PALE), ("TEXTCOLOR", (0, 0), (-1, -1), INK),
            ("GRID", (0, 0), (-1, -1), .45, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        return table

    destination = state.get("destination_plan", {})
    travel = state.get("travel_plan", {})
    stay = state.get("stay_plan", {})
    itinerary = state.get("itinerary_plan", {})
    validation = state.get("validation_plan", {})
    story.extend([facts([
        ("Status", _safe(state.get("workflow_status"), "FINALIZED")),
        ("Dates", f"{_safe(state.get('start_date'))} to {_safe(state.get('end_date'))}"),
        ("Travellers", f"{state.get('adults', 1)} adult(s), {state.get('children', 0)} child(ren)"),
        ("Origin", state.get("origin")), ("Budget", _money(state.get("budget"))),
        ("Interests", state.get("interests")),
    ]), Spacer(1, 5 * mm), Paragraph("1. Destination", h1), facts([
        ("Selected destination", destination.get("name") or destination.get("destination")),
        ("State / region", destination.get("state")), ("Climate", destination.get("climate")),
        ("Best for", destination.get("best_for")), ("Duration", f"{destination.get('days', '')} days"),
        ("Destination estimate", _money(destination.get("estimated_destination_cost"))),
    ]), Paragraph("2. Travel", h1), facts([
        ("Route", f"{_safe(travel.get('origin') or state.get('origin'))} to {_safe(travel.get('destination'))}"),
        ("Mode", travel.get("mode")), ("Provider", travel.get("provider")),
        ("Departure / arrival", f"{_safe(travel.get('departure'))} / {_safe(travel.get('arrival'))}"),
        ("Duration", f"{_safe(travel.get('duration_hours'))} hours"),
        ("Refundable", travel.get("refundable")), ("Total travel cost", _money(travel.get("total_cost"))),
    ]), KeepTogether([Paragraph("3. Stay", h1), facts([
        ("Property", stay.get("name")), ("Type", stay.get("type")), ("Area", stay.get("area")),
        ("Rating", f"{_safe(stay.get('rating'))} / 5"), ("Nights", stay.get("nights")),
        ("Nightly price", _money(stay.get("nightly_cost"))), ("Stay total", _money(stay.get("total_cost"))),
        ("Cancellation", stay.get("cancellation")),
    ])]), Paragraph("4. Day-by-day itinerary", h1)])

    for day in itinerary.get("days", []):
        rows = [[Paragraph("Activity", table_header), Paragraph("Duration", table_header), Paragraph("Estimate", table_header)]]
        rows.extend([[Paragraph(escape(_safe(item.get("name"))), body), Paragraph(escape(f"{_safe(item.get('duration_hours'))} h"), body),
                      Paragraph(_money(item.get("cost")), body)] for item in day.get("activities", [])])
        table = Table(rows, colWidths=[105 * mm, 31 * mm, 37 * mm], repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), .4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
            ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(KeepTogether([Paragraph(f"Day {day.get('day')}", h2), table,
                                   Paragraph(f"Day activity estimate: {_money(day.get('daily_cost'))}", small)]))

    story.append(KeepTogether([Paragraph("5. Budget and validation", h1), facts([
        ("Validation status", validation.get("status")), ("Within budget", validation.get("within_budget")),
        ("Plan total", _money(validation.get("total"))), ("Original budget", _money(validation.get("budget"))),
        ("Remaining / over budget", _money(validation.get("remaining"))),
        ("Contingency included", _money(validation.get("contingency"))),
    ])]))
    costs = validation.get("costs", {})
    if costs:
        story.extend([Paragraph("Cost breakdown", h2), facts([
            (key.replace("_", " ").title(), _money(value)) for key, value in costs.items()
        ])])
    story.extend([Paragraph("Preferences and important notes", h1), facts([
        ("Trip type", state.get("trip_type")), ("Pace", state.get("pace")),
        ("Transport preference", state.get("transport_preference")), ("Stay preference", state.get("stay_preference")),
        ("Food preference", state.get("food_preference")), ("Climate preference", state.get("climate_preference")),
        ("Accessibility", state.get("accessibility")), ("Additional request", state.get("additional_request")),
    ]), Spacer(1, 5 * mm), Paragraph(
        "Planning note: TripFlow catalogue values are demonstration estimates. Reconfirm live availability, prices, "
        "weather, accessibility, dietary support and provider terms before booking or payment.", small)])

    def decorate(canvas, document):
        canvas.saveState()
        width, height = A4
        canvas.setFillColor(NAVY)
        canvas.rect(0, height - 13 * mm, width, 13 * mm, fill=1, stroke=0)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 9)
        canvas.drawString(17 * mm, height - 8.3 * mm, "TRIPFLOW AI - APPROVED TRIP PLAN")
        canvas.setStrokeColor(CYAN)
        canvas.line(17 * mm, 12 * mm, width - 17 * mm, 12 * mm)
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(17 * mm, 7.5 * mm, "Generated from the finalized dependent LangGraph workflow")
        canvas.drawRightString(width - 17 * mm, 7.5 * mm, f"Page {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buffer.getvalue()
