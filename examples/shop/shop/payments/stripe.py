"""Payments through Stripe."""

import stripe

from shop.orders.gateway import PaymentDeclined, PaymentGateway


class StripeGateway(PaymentGateway):
    def __init__(self, api_key: str) -> None:
        self.client = stripe.StripeClient(api_key)

    def charge(self, amount: int, card: str) -> str:
        try:
            intent = self.client.v1.payment_intents.create(
                params={
                    "amount": amount,
                    "currency": "usd",
                    "payment_method": card,
                    "confirm": True,
                    "automatic_payment_methods": {"enabled": True, "allow_redirects": "never"},
                }
            )
        except stripe.CardError as declined:
            raise PaymentDeclined(declined.user_message or "Your card was declined") from declined
        if intent.status != "succeeded":  # such as a card that needs 3-D Secure
            raise PaymentDeclined("The card needs you to confirm the payment")
        return intent.id
