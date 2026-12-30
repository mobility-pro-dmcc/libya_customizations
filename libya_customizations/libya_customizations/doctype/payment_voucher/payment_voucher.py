# Copyright (c) 2024, Ahmed Zaytoon and contributors
# For license information, please see license.txt

from libya_customizations.controllers.voucher_controller import VoucherController


class PaymentVoucher(VoucherController):
	balance_fields = ("base_paid_amount", "base_received_amount")

	def make_linked_entries(self):
		if self.payment_to == "Supplier":
			self.make_payment_entry(
				"Pay",
				party_type="Supplier",
				party=self.party,
				paid_amount=abs(self.paid_amount),
				received_amount=abs(self.received_amount),
				paid_from=self.paid_from,
				paid_to=self.paid_to,
				source_exchange_rate=self.source_exchange_rate,
				target_exchange_rate=self.target_exchange_rate,
				paid_from_account_currency=self.paid_from_account_currency,
				paid_to_account_currency=self.paid_to_account_currency,
			)
		else:
			self.make_journal_entry(
				[
					{
						"account": self.paid_from,
						"exchange_rate": self.source_exchange_rate,
						"credit_in_account_currency": abs(self.paid_amount),
					},
					{
						"account": self.paid_to,
						"party_type": self.party_type,
						"party": self.party,
						"exchange_rate": self.target_exchange_rate,
						"debit_in_account_currency": abs(self.received_amount),
					},
				],
				voucher_type=self.paid_from_account_type + " Entry",
				remark=self.remark,
			)

		if self.banking_charges:
			self.make_banking_charges_entry()

	def make_banking_charges_entry(self):
		self.make_journal_entry(
			[
				{
					"account": self.paid_from,
					"exchange_rate": self.source_exchange_rate,
					"credit_in_account_currency": abs(self.banking_charges)
				},
				{
					"account": self.charge_account,
					"exchange_rate": self.source_exchange_rate,
					"debit_in_account_currency": abs(self.banking_charges)
				},
			],
			voucher_type=self.paid_from_account_type + " Entry",
			remark=self.remark,
			cannot_be_cancelled=1,
			ignore_credit_limit=True,
			is_charges=True,
		)

	def get_customer_accounts(self):
		if self.party_type == "Customer":
			return [(self.paid_to, self.party)]
		return []
