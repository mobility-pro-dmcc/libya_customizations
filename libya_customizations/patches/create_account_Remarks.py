import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

def execute():
    custom_fields = {
        "Account": [
            {
                "fieldname": "user_remarks",
                "label": "User Remarks",
                "fieldtype": "Text",
                "insert_after": "balance_must_be"
            }
        ]
    }
    for doctype, fields in custom_fields.items():
        for field in fields:
            if frappe.db.exists("Custom Field", {"dt": doctype, "fieldname": field["fieldname"]}):
                print(f"[PATCH] {doctype}.{field['fieldname']} already exists – skipping")
            else:
                create_custom_fields({doctype: [field]})
                print(f"[PATCH] {doctype}.{field['fieldname']} created")

    print("[PATCH] Custom fields for Account added")
