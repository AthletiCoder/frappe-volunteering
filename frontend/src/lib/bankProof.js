// A chosen cancelled cheque or bank letter, ready to send with bank details.
export async function readBankProof(file) {
	if (file.size > 5 * 1024 * 1024 || !/\.(pdf|png|jpe?g)$/i.test(file.name))
		throw new Error("Choose a PDF, PNG or JPEG bank proof smaller than 5 MB.");
	const content = await new Promise((resolve, reject) => {
		const reader = new FileReader();
		reader.onload = () => resolve(String(reader.result).split(",")[1]);
		reader.onerror = () => reject(new Error("Could not read the bank proof. Please choose it again."));
		reader.readAsDataURL(file);
	});
	return { proof_filename: file.name, proof_content: content };
}

export function bankTone(status) {
	if (status === "Approved") return "bg-ok-soft text-ok";
	if (status === "Pending Approval") return "bg-warn-soft text-warn";
	if (status === "Rejected") return "bg-bad-soft text-bad";
	return "";
}

export function bankDate(value) {
	if (!value) return "—";
	return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" }).format(
		new Date(value),
	);
}
