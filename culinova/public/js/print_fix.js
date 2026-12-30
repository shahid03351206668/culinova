// Without this the print page stays blank with "Cannot read properties of undefined (reading 'df')".
//
// The installed print_designer app does not match the installed Frappe version: its setup_sidebar reads
// print_format_field and language_field, which this Frappe print page never sets (it keeps only the inputs of
// those two sidebar fields). Keep the controls as well.
//
// Delete this file and its page_js hook once Frappe and print_designer are on matching versions.
{
	const PrintView = frappe.ui.form.PrintView;
	const add_sidebar_item = PrintView.prototype.add_sidebar_item;

	PrintView.prototype.add_sidebar_item = function (df, is_dynamic) {
		const field = add_sidebar_item.call(this, df, is_dynamic);
		if (!is_dynamic && ["print_format", "language"].includes(df.fieldname)) {
			this[`${df.fieldname}_field`] = field;
		}
		return field;
	};
}
