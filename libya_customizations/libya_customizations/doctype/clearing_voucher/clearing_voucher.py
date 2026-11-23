# Copyright (c) 2024, Ahmed Zaytoon and contributors
# For license information, please see license.txt

from libya_customizations.controllers.voucher_controller import VoucherController


class ClearingVoucher(VoucherController):
	linked_doctypes = ("Journal Entry",)
	balance_fields = ("base_deducted_amount", "base_added_amount")

	def make_linked_entries(self):
		self.make_journal_entry(
			[
				{
					"account": self.from_account,
					"party_type": self.from_party_type,
					"party": self.from_party,
					"exchange_rate": self.source_exchange_rate,
					"credit_in_account_currency": abs(self.deducted_amount),
				},
				{
					"account": self.to_account,
					"party_type": self.to_party_type,
					"party": self.to_party,
					"exchange_rate": self.target_exchange_rate,
					"debit_in_account_currency": abs(self.added_amount),
				},
			],
			voucher_type="Journal Entry",
		)

	def get_customer_accounts(self):
		accounts = []
		if self.from_party_type == "Customer":
			accounts.append((self.from_account, self.from_party))
		if self.to_party_type == "Customer":
			accounts.append((self.to_account, self.to_party))
		return accounts
