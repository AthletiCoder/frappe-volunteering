"""Validate private supporting documents submitted through Home."""

import base64
from io import BytesIO
from pathlib import PurePath
from zipfile import BadZipFile, ZipFile

import frappe
from frappe import _
from frappe.utils import cstr

MAX_PROOF_FILES = 3
MAX_PROOF_BYTES = 5 * 1024 * 1024
PROOF_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "docx", "xlsx", "csv"}


def parse_proof_documents(raw, *, max_files=MAX_PROOF_FILES):
	if raw is None:
		return []
	if not isinstance(raw, list):
		frappe.throw(_("Invalid proof documents."))
	if max_files is not None and len(raw) > max_files:
		frappe.throw(_("Attach no more than three proof documents.") if max_files == MAX_PROOF_FILES else _("Attach no more than {0} documents.").format(max_files))
	documents = []
	for item in raw:
		if not isinstance(item, dict) or set(item) != {"file_name", "content"}:
			frappe.throw(_("Invalid proof document."))
		name = PurePath(cstr(item["file_name"]).replace("\\", "/")).name
		extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
		encoded = item["content"]
		if not name or len(name) > 140 or extension not in PROOF_EXTENSIONS or not isinstance(encoded, str):
			frappe.throw(_("Attach a PDF, PNG, JPEG, DOCX, XLSX or CSV document."))
		if len(encoded) > ((MAX_PROOF_BYTES + 2) // 3) * 4:
			frappe.throw(_("Each proof document must be 5 MB or smaller."))
		try:
			content = base64.b64decode(encoded, validate=True)
		except ValueError:
			frappe.throw(_("A proof document could not be read."))
		if not content or len(content) > MAX_PROOF_BYTES:
			frappe.throw(_("Each proof document must be 5 MB or smaller."))
		valid = (
			(extension == "pdf" and content.startswith(b"%PDF-"))
			or (extension == "png" and content.startswith(b"\x89PNG\r\n\x1a\n"))
			or (extension in {"jpg", "jpeg"} and content.startswith(b"\xff\xd8\xff"))
		)
		if extension in {"docx", "xlsx"}:
			try:
				with ZipFile(BytesIO(content)) as archive:
					names = set(archive.namelist())
					valid = "[Content_Types].xml" in names and (
						"word/document.xml" in names if extension == "docx" else "xl/workbook.xml" in names
					)
			except BadZipFile:
				valid = False
		if extension == "csv":
			try:
				content.decode("utf-8-sig")
				valid = b"\x00" not in content
			except UnicodeDecodeError:
				valid = False
		if not valid:
			frappe.throw(_("The proof document does not match its file type."))
		documents.append((name, content))
	return documents
