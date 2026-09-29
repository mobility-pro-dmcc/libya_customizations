import frappe

FIELDNAMES = [
    "customer_balance",
    "customer_actual_overdues",
    "customer_potential_overdues",
    "customer_credit_limit",
    "unbilled_sales_orders",
]

def execute():
    for fieldname in FIELDNAMES:
        custom_field = frappe.db.get_value("Custom Field", {"dt": "Sales Order", "fieldname": fieldname})
        if not custom_field:
            print(f"[PATCH] Sales Order.{fieldname} not found – skipping")
            continue

        frappe.db.set_value("Custom Field", custom_field, "is_virtual", 1, update_modified=False)
        print(f"[PATCH] Sales Order.{fieldname} set to virtual")

    frappe.clear_cache(doctype="Sales Order")
    print("[PATCH] Sales Order customer metrics fields converted to virtual")
