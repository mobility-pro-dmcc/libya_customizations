# Copyright (c) 2024, Ahmed Zaytoon and contributors
# For license information, please see license.txt

"""Base controller for the Libya accounting vouchers.

Receipt Voucher, Payment Voucher, Debt Voucher, Clearing Voucher and Transfer
Voucher all follow the same life cycle: on submit they create one or more
Payment Entries / Journal Entries tagged with ``custom_voucher_type`` and
``custom_voucher_no``; on cancel those entries must be cancelled; on delete
they must be deleted; and when the remark is edited after submit it must be
pushed to the entries and their GL Entries.

That shared behaviour lives here, the same way ERPNext keeps the shared
behaviour of Sales Invoice, Purchase Invoice, etc. in ``AccountsController``.
Each voucher only implements ``make_linked_entries`` and, when needed,
overrides one of the small hooks below.
"""

import json

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from libya_customizations.utils import build_unreconcile_selection_map
from libya_customizations.utils import reconcile_payments as reconcile_payments_entries

# Prefix written on the remark of the banking-charges Journal Entry.
CHARGES_REMARK_PREFIX = "عمولة:"

# Field that holds the remark on each linked doctype.
REMARK_FIELD = {
	"Payment Entry": "remarks",
	"Journal Entry": "remark",
}


class VoucherController(Document):
	# Doctypes this voucher may create on submit. Cancel / delete look in all of them.
	linked_doctypes = ("Payment Entry", "Journal Entry")

	# Pair of company-currency fields that must be equal, e.g.
	# ("base_paid_amount", "base_received_amount"). None disables the check.
	balance_fields = None

	# ------------------------------------------------------------------
	# Document events
	# ------------------------------------------------------------------
	def validate(self):
		self.update_status("Draft")
		self.validate_balance()

	def before_submit(self):
		self.update_status("Submitted")

	def on_submit(self):
		self.make_linked_entries()
		self.update_linked_remarks()
		self.update_status("Submitted")
		self.reconcile_everything()

	def on_update_after_submit(self):
		self.update_linked_remarks()

	def before_cancel(self):
		self.unreconcile_linked_payments()
		self.cancel_linked_documents()
		self.update_status("Cancelled")

	def on_cancel(self):
		self.update_status("Cancelled")

	def on_trash(self):
		self.delete_linked_documents()

	# ------------------------------------------------------------------
	# Hooks for child classes
	# ------------------------------------------------------------------
	def make_linked_entries(self):
		"""Create and submit the Payment / Journal Entries of this voucher."""
		raise NotImplementedError(f"{self.doctype} must implement make_linked_entries")

	def get_customer_accounts(self):
		"""Return [(account, customer), ...] to reconcile after submit."""
		return []

	# ------------------------------------------------------------------
	# Status and validation
	# ------------------------------------------------------------------
	def update_status(self, status):
		self.set("status", status)

	def validate_balance(self):
		if not self.balance_fields:
			return

		first, second = self.balance_fields
		if flt(self.get(first), self.precision(first)) != flt(self.get(second), self.precision(second)):
			frappe.throw(
				_("{0} not equal to {1}").format(
					_(self.meta.get_label(first)), _(self.meta.get_label(second))
				),
				title=_("Mismatch"),
			)

	# ------------------------------------------------------------------
	# Creating linked entries
	# ------------------------------------------------------------------
	def get_voucher_reference(self):
		return {"custom_voucher_type": self.doctype, "custom_voucher_no": self.name}

	def make_payment_entry(self, payment_type, **fields):
		"""Insert and submit a Payment Entry linked to this voucher.

		Common fields are filled here; pass the rest (party, accounts, amounts…)
		as keyword arguments. Keyword arguments win over the defaults.
		"""
		values = {
			"doctype": "Payment Entry",
			"payment_type": payment_type,
			"company": self.company,
			"posting_date": self.posting_date,
			"reference_no": self.name,
			"reference_date": self.posting_date,
			"custom_remarks": 1,
			"remarks": self.remark,
			**self.get_voucher_reference(),
		}
		values.update(fields)

		payment_entry = frappe.get_doc(values)
		payment_entry.insert(ignore_permissions=True)
		payment_entry.submit()
		return payment_entry

	def make_journal_entry(self, accounts, voucher_type="Journal Entry", is_charges=False, ignore_credit_limit=False, **fields):
		"""Insert and submit a Journal Entry linked to this voucher.

		``is_charges`` marks the banking-charges entry: its remark is prefixed
		with ``CHARGES_REMARK_PREFIX`` and keeps that prefix when the voucher
		remark is updated later.
		"""
		values = {
			"doctype": "Journal Entry",
			"company": self.company,
			"posting_date": self.posting_date,
			"accounts": accounts,
			"voucher_type": voucher_type,
			"cheque_no": self.name,
			"cheque_date": self.posting_date,
			"user_remark": self.remark,
			"multi_currency": 1,
			**self.get_voucher_reference(),
		}
		values.update(fields)

		journal_entry = frappe.get_doc(values)
		journal_entry.insert(ignore_permissions=True)
		journal_entry.flags.ignore_credit_limit = ignore_credit_limit
		journal_entry.submit()

		if is_charges:
			self.set_linked_remark("Journal Entry", journal_entry.name, self.get_charges_remark())
		return journal_entry

	def get_charges_remark(self):
		return f" {CHARGES_REMARK_PREFIX} {self.remark or ''}"

	# ------------------------------------------------------------------
	# Linked documents
	# ------------------------------------------------------------------
	def get_linked_documents(self, docstatus=None):
		"""Return [(doctype, name), ...] created by this voucher, newest first."""
		filters = self.get_voucher_reference()
		if docstatus is not None:
			filters["docstatus"] = docstatus

		linked = []
		for doctype in self.linked_doctypes:
			for name in frappe.get_all(doctype, filters=filters, order_by="creation desc", pluck="name"):
				linked.append((doctype, name))
		return linked

	def cancel_linked_documents(self):
		"""Cancel every submitted Payment / Journal Entry created by this voucher."""
		for doctype, name in self.get_linked_documents(docstatus=1):
			doc = frappe.get_doc(doctype, name)
			doc.flags.ignore_permissions = True
			doc.cancel()

	def delete_linked_documents(self):
		"""Delete every Payment / Journal Entry created by this voucher."""
		for doctype, name in self.get_linked_documents():
			frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)

	def unreconcile_linked_payments(self):
		"""Remove allocations of the linked Payment Entries before cancelling them.

		ERPNext makes one Unreconcile Payment per allocated invoice and each one
		prints "Payment Entries ... are un-linked", so identical messages are
		merged into one.
		"""
		if "Payment Entry" not in self.linked_doctypes:
			return

		from erpnext.accounts.doctype.unreconcile_payment.unreconcile_payment import (
			create_unreconcile_doc_for_selection,
			get_linked_payments_for_doc,
		)

		first_message = len(frappe.message_log)
		for doctype, name in self.get_linked_documents(docstatus=1):
			if doctype != "Payment Entry":
				continue

			linked_payments = get_linked_payments_for_doc(self.company, doctype, name)
			selection_map = build_unreconcile_selection_map(linked_payments, doctype, name)
			if selection_map:
				create_unreconcile_doc_for_selection(json.dumps(selection_map))

		remove_duplicate_messages(first_message)

	def update_linked_remarks(self):
		"""Push the voucher remark to the linked entries and their GL Entries."""
		for doctype, name in self.get_linked_documents(docstatus=1):
			remark = self.remark
			if doctype == "Journal Entry" and self.is_charges_entry(name):
				remark = self.get_charges_remark()
			self.set_linked_remark(doctype, name, remark)

	def is_charges_entry(self, journal_entry):
		remark = frappe.db.get_value("Journal Entry", journal_entry, "remark") or ""
		return remark.strip().startswith(CHARGES_REMARK_PREFIX)

	def set_linked_remark(self, doctype, name, remark):
		frappe.db.set_value("GL Entry", {"voucher_type": doctype, "voucher_no": name}, "remarks", remark)
		frappe.db.set_value(doctype, name, REMARK_FIELD[doctype], remark)

	# ------------------------------------------------------------------
	# Reconciliation
	# ------------------------------------------------------------------
	def reconcile_payments(self):
		for account, customer in self.get_customer_accounts():
			reconcile_payments_entries(company=self.company, account=account, customer=customer)

	def reconcile_everything(self):
		if not self.get_customer_accounts():
			return

		from erpnext.accounts.doctype.process_payment_reconciliation.process_payment_reconciliation import (
			trigger_reconciliation_for_queued_docs,
		)

		self.reconcile_payments()
		trigger_reconciliation_for_queued_docs()


def remove_duplicate_messages(start=0):
	"""Drop repeated msgprint messages added after index ``start``."""
	seen = set()
	for index in range(len(frappe.message_log) - 1, start - 1, -1):
		message = frappe.message_log[index]
		key = str(message.get("message") if isinstance(message, dict) else message)
		if key in seen:
			del frappe.message_log[index]
		seen.add(key)
