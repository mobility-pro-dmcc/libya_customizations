# Copyright (c) 2024, Ahmed Zaytoon and contributors
# For license information, please see license.txt

import frappe
from frappe import _

from libya_customizations.controllers.voucher_controller import VoucherController


class DebtVoucher(VoucherController):
	linked_doctypes = ("Journal Entry",)

	def make_linked_entries(self):
		party_row = {
			"account": self.from_or_to_account,
			"party_type": self.party_type,
			"party": self.party,
			"exchange_rate": self.exchange_rate,
		}

		if self.type == "Add":
			debt_account = self.get_company_account("write_up_account", _("Write Up Account"))
			accounts = [
				{"account": debt_account, "exchange_rate": 1, "credit_in_account_currency": abs(self.amount)},
				{**party_row, "debit_in_account_currency": abs(self.amount)},
			]
		elif self.type == "Deduct":
			debt_account = self.get_company_account("write_off_account", _("Write Off Account"))
			accounts = [
				{**party_row, "credit_in_account_currency": abs(self.amount)},
				{"account": debt_account, "exchange_rate": 1, "debit_in_account_currency": abs(self.base_amount)},
			]
		else:
			return

		self.make_journal_entry(accounts, voucher_type="Write Off Entry")

	def get_company_account(self, fieldname, label):
		account = frappe.db.get_value("Company", self.company, fieldname)
		if not account:
			frappe.throw(_("{0} is not set in Company Master").format(label))
		return account

	def get_customer_accounts(self):
		if self.party_type == "Customer":
			return [(self.from_or_to_account, self.party)]
		return []
