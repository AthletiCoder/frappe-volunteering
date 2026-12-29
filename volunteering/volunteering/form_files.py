"""Turns a form's data into a PDF or an Excel file. statutory_forms.py says what goes in each form."""

import re
from io import BytesIO

from frappe.utils import escape_html

CSS = """
@page { size: A4 %(orientation)s; margin: 9mm; }
* { box-sizing: border-box; }
body { margin: 0; color: #000; font: 8.5pt/1.3 Arial, "Noto Sans", "Noto Sans Devanagari", sans-serif; }
.form + .form { page-break-before: always; }
.heading { margin-bottom: 3mm; text-align: center; font-weight: bold; }
.heading div:first-child { font-size: 11pt; }
table { width: 100%%; margin-bottom: 3mm; border-collapse: collapse; }
thead { display: table-header-group; }
tr { page-break-inside: avoid; }
.grid th, .grid td { padding: 0.9mm 1mm; border: 0.25mm solid #000; vertical-align: top; }
.grid th { font-weight: bold; text-align: center; }
.grid td { overflow-wrap: anywhere; }
.day { white-space: nowrap; }
.dense { font-size: 7.5pt; }
.num { text-align: right; white-space: nowrap; }
.mark { padding-right: 0 !important; padding-left: 0 !important; text-align: center; }
.details td { padding: 0.8mm 2mm 0.8mm 0; vertical-align: top; }
h2 { margin: 3mm 0 1mm; font-size: 9pt; }
p { margin: 0 0 2mm; }
.notes { font-size: 7.5pt; }
.sign { margin-top: 14mm; }
.sign td { width: 50%%; vertical-align: bottom; }
.sign td:last-child { text-align: right; }
"""


DAY = re.compile(r"\b\d{2}-\d{2}-\d{4}\b")  # A date must not break across two lines.


def col(label, no="", group="", money=False, mark=False, width=None):
	return {"label": label, "no": str(no), "group": group, "money": money, "mark": mark, "width": width}


def _cell(value, column):
	if value is None or value == "":
		return ""
	if column["money"] and isinstance(value, int | float):
		return f"{value:,.2f}"
	return f"{value:g}" if isinstance(value, float) else escape_html(str(value)).replace("\n", "<br>")


def _table_html(columns, rows):
	head, index = "", 0
	if any(column["group"] for column in columns):
		cells = ""
		while index < len(columns):
			group, span = columns[index]["group"], 1
			while group and index + span < len(columns) and columns[index + span]["group"] == group:
				span += 1
			cells += f'<th colspan="{span}">{escape_html(group)}</th>'
			index += span
		head += f"<tr>{cells}</tr>"
	head += "<tr>" + "".join(f"<th>{escape_html(column['label'])}</th>" for column in columns) + "</tr>"
	if any(column["no"] for column in columns):
		head += "<tr>" + "".join(f"<th>{'(' + column['no'] + ')' if column['no'] else ''}</th>" for column in columns) + "</tr>"
	body = ""
	for row in rows or [[""] * len(columns)]:
		body += "<tr>" + "".join(
			f'<td class="{"num" if column["money"] else "mark" if column["mark"] else ""}">{DAY.sub(r'<span class="day">\g<0></span>', _cell(value, column)) or "&nbsp;"}</td>'
			for column, value in zip(columns, row, strict=True)) + "</tr>"
	widths = "".join(f'<col style="width:{column["width"]}">' if column["width"] else "<col>" for column in columns)
	return f'<table class="grid{" dense" if len(columns) > 12 else ""}"><colgroup>{widths}</colgroup><thead>{head}</thead><tbody>{body}</tbody></table>'


def _details_html(details):
	rows = [details[index:index + 2] for index in range(0, len(details), 2)]
	return '<table class="details">' + "".join("<tr>" + "".join(
		f"<td><b>{escape_html(label)}:</b> {escape_html(str(value or ''))}</td>" for label, value in row) + "</tr>" for row in rows) + "</table>"


def _form_html(form):
	html = '<div class="heading">' + "".join(f"<div>{escape_html(line)}</div>" for line in form["heading"]) + "</div>"
	if form.get("details"):
		html += _details_html(form["details"])
	html += "".join(f"<p>{escape_html(line).replace(chr(10), '<br>')}</p>" for line in form.get("text") or [])
	for section in form["sections"]:
		if section.get("title"):
			html += f"<h2>{escape_html(section['title'])}</h2>"
		columns, rows = section["columns"], section["rows"]
		# A wide register is printed in parts, each repeating the columns that say whose row it is.
		for part in section.get("parts") or [range(len(columns))]:
			html += _table_html([columns[at] for at in part], [[row[at] for at in part] for row in rows])
	if form.get("notes"):
		html += '<div class="notes">' + "".join(f"<p>{escape_html(line)}</p>" for line in form["notes"]) + "</div>"
	if any(form.get("signature") or ()):
		html += '<table class="sign"><tr>' + "".join(f"<td>{escape_html(part)}</td>" for part in form["signature"]) + "</tr></table>"
	return f'<div class="form">{html}</div>'


def render_html(forms, landscape=False):
	style = CSS % {"orientation": "landscape" if landscape else "portrait"}
	return f'<!doctype html><html><head><meta charset="utf-8"><style>{style}</style></head><body>{"".join(_form_html(form) for form in forms)}</body></html>'


def to_pdf(forms, landscape=False):
	from frappe.utils.pdf import get_pdf

	html, margin = render_html(forms, landscape), "9mm"
	try:
		return get_pdf(html, options={"page-size": "A4", "orientation": "Landscape" if landscape else "Portrait", "encoding": "UTF-8",
			"margin-top": margin, "margin-right": margin, "margin-bottom": margin, "margin-left": margin})
	except OSError as error:
		if "wkhtmltopdf" not in str(error).lower():
			raise
		from weasyprint import HTML

		return HTML(string=html).write_pdf()


def to_excel(forms):
	"""One sheet per form, with the columns side by side instead of in printed parts."""
	from openpyxl import Workbook
	from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
	from openpyxl.styles import Alignment, Border, Font, Side
	from openpyxl.utils import get_column_letter

	book, names = Workbook(), set()
	book.remove(book.active)
	edge = Side(style="thin")
	border, bold = Border(left=edge, right=edge, top=edge, bottom=edge), Font(bold=True)
	middle, top = Alignment(horizontal="center", vertical="center", wrap_text=True), Alignment(vertical="top", wrap_text=True)
	for form in forms:
		name = base = re.sub(r"[\[\]:*?/\\']", " ", form["name"]).strip()[:31] or "Form"
		number = 1
		while name.casefold() in names:
			number += 1
			name = f"{base[:27]} {number}"
		names.add(name.casefold())
		sheet, at = book.create_sheet(name), 0

		def put(row, column, value, font=None, align=None, boxed=False, money=False):
			cell = sheet.cell(row, column, "" if value is None else ILLEGAL_CHARACTERS_RE.sub("", value) if isinstance(value, str) else value)
			if isinstance(cell.value, str):
				cell.data_type = "s"  # A name or reason that starts with "=" stays text.
			if font:
				cell.font = font
			if align:
				cell.alignment = align
			if boxed:
				cell.border = border
			if money:
				cell.number_format = "#,##0.00"

		for line in form["heading"]:
			at += 1
			put(at, 1, line, bold)
		for label, value in form.get("details") or []:
			at += 1
			put(at, 1, f"{label}: {value or ''}")
		for line in form.get("text") or []:
			at += 1
			put(at, 1, line)
		widths = {}
		for section in form["sections"]:
			at += 1
			if section.get("title"):
				at += 1
				put(at, 1, section["title"], bold)
			columns = section["columns"]
			if any(column["group"] for column in columns):
				at, start = at + 1, 0
				while start < len(columns):
					end = start
					while columns[start]["group"] and end + 1 < len(columns) and columns[end + 1]["group"] == columns[start]["group"]:
						end += 1
					for index in range(start, end + 1):
						put(at, index + 1, columns[start]["group"] if index == start else "", bold, middle, True)
					if end > start:
						sheet.merge_cells(start_row=at, end_row=at, start_column=start + 1, end_column=end + 1)
					start = end + 1
			for key in ("label", "no"):
				if any(column[key] for column in columns):
					at += 1
					for index, column in enumerate(columns, 1):
						put(at, index, column[key], bold, middle, True)
			for row in section["rows"]:
				at += 1
				for index, (column, value) in enumerate(zip(columns, row, strict=True), 1):
					put(at, index, value, None, top, True, column["money"])
			for index, column in enumerate(columns, 1):
				longest = max([len(str(row[index - 1] or "")) for row in section["rows"]] or [0])
				widths[index] = max(widths.get(index, 0), 5 if column["mark"] else min(38, max(12, longest + 2)))
		for index, width in widths.items():
			sheet.column_dimensions[get_column_letter(index)].width = width
		at += 1
		for line in [*(form.get("notes") or []), *(part for part in form.get("signature") or () if part)]:
			at += 1
			put(at, 1, line)
	out = BytesIO()
	book.save(out)
	return out.getvalue()
