// Saves a file the server sent as base64: { filename, content_type, content_base64 }.
export function saveFile(file) {
	const bytes = Uint8Array.from(atob(file.content_base64), (char) => char.charCodeAt(0));
	const url = URL.createObjectURL(new Blob([bytes], { type: file.content_type }));
	const link = document.createElement("a");
	link.href = url;
	link.download = file.filename;
	document.body.appendChild(link);
	link.click();
	link.remove();
	setTimeout(() => URL.revokeObjectURL(url), 1000);
}
