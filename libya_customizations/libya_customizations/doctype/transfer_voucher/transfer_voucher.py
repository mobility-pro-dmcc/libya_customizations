# Copyright (c) 2024, Ahmed Zaytoon and contributors
# For license information, please see license.txt

from libya_customizations.controllers.voucher_controller import VoucherController


class TransferVoucher(VoucherController):
	balance_fields = ("base_paid_amount", "base_received_amount")

	def make_linked_entries(self):
		self.make_payment_entry(
			"Internal Transfer",
			paid_amount=abs(self.paid_amount),
			received_amount=abs(self.received_amount),
			paid_from=self.paid_from,
			paid_to=self.paid_to,
			source_exchange_rate=self.source_exchange_rate,
			target_exchange_rate=self.target_exchange_rate,
			paid_from_account_currency=self.paid_from_account_currency,
			paid_to_account_currency=self.paid_to_account_currency,
		)

		if self.banking_charges:
			self.make_banking_charges_entry()

	def make_banking_charges_entry(self):
		if self.sender:
			paid_account, exchange_rate = self.paid_from, self.source_exchange_rate
		else:
			paid_account, exchange_rate = self.paid_to, self.target_exchange_rate

		self.make_journal_entry(
			[
				{
					"account": paid_account,
					"exchange_rate": exchange_rate,
					"credit_in_account_currency": abs(self.banking_charges),
					"branch": "Main",
				},
				{
					"account": self.charge_account,
					"exchange_rate": 1,
					"debit_in_account_currency": abs(self.banking_charges),
					"branch": "Main",
				},
			],
			voucher_type=self.paid_to_account_type + " Entry",
			remark=self.remark,
			cannot_be_cancelled=1,
			is_charges=True,
		)
