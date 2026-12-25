"""Gateway-neutral payment types and the PaymentGateway interface that every provider adapter implements."""
from dataclasses import dataclass, field

class GatewayUnavailable(Exception):
    """Network/timeout/5xx: outcome UNKNOWN -> caller must keep the payment pending and retry (verify is idempotent)."""
class GatewayRejected(Exception):
    """The gateway definitively refused the request."""

@dataclass
class InitResult:
    authority: str
    redirect_url: str
    raw: dict = field(default_factory=dict)
@dataclass
class VerifyResult:
    ok: bool
    ref_id: str = None
    card_pan: str = None
    already_verified: bool = False
    code: int = None
    message: str = ""

class PaymentGateway:
    name = "base"
    def to_gateway_amount(self, amount):
        """Convert an amount in the app currency to the unit the gateway expects (unchanged by default)."""
        return amount
    def request(self, order_public_id, amount, description, callback_url, mobile=None) -> InitResult:
        """Start a payment at the gateway; returns an InitResult (authority + redirect URL). Adapters
        implement this."""
        raise NotImplementedError
    def verify(self, authority, amount) -> VerifyResult:
        """Ask the gateway whether `authority` was paid for `amount`; must be safe to repeat. Adapters
        implement this."""
        raise NotImplementedError
    def redirect_url(self, authority):
        """Build the bank page URL the customer is sent to for `authority`. Adapters implement this."""
        raise NotImplementedError
    def unverified(self):
        """Payments the customer PAID but nobody verified yet, as a list of dicts with `authority`, `amount` (gateway
        unit) and `callback_url` where the gateway reports it. Returns None when the gateway has no such list; raises
        GatewayUnavailable when it cannot be asked right now."""
        return None
    # -> (authority, success_flag)
    def parse_callback(self, args):
        """Read the callback query args into (authority, gateway_said_ok); the flag is only a hint.
        Adapters implement this."""
        raise NotImplementedError
