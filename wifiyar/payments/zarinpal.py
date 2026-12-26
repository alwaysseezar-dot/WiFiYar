"""Zarinpal v4 gateway adapter. Amounts: app currency IRT (Toman) -> sent as Rial (x10)."""
import requests
from .base import PaymentGateway, InitResult, VerifyResult, GatewayUnavailable, GatewayRejected

class Zarinpal(PaymentGateway):
    name = "zarinpal"
    def __init__(self, merchant_id, api_base, startpay_base, currency="IRT", timeout=12):
        """Keep the merchant id and endpoints; refuses to start without a merchant id."""
        if not merchant_id:
            raise ValueError("ZARINPAL_MERCHANT_ID is required")
        self.mid, self.api, self.start, self.currency, self.timeout = merchant_id, api_base.rstrip(
            "/"
        ), startpay_base.rstrip("/"), currency, timeout
        self.http = requests.Session()
    def to_gateway_amount(self, amount):
        """Toman to Rial (x10) when the app currency is IRT, otherwise unchanged."""
        return amount * 10 if self.currency == "IRT" else amount

    def _post(self, path, body):
        """POST a JSON body; network errors, HTTP 5xx and non-JSON replies raise GatewayUnavailable
        (outcome unknown)."""
        try:
            r = self.http.post(
                self.api + path, json=body, headers={"Accept": "application/json"}, timeout=self.timeout
            )
        except requests.RequestException as e:
            raise GatewayUnavailable(f"network error: {type(e).__name__}") from e
        if r.status_code >= 500:
            raise GatewayUnavailable(f"gateway HTTP {r.status_code}")
        try:
            return r.json()
        except ValueError:
            raise GatewayUnavailable("gateway returned non-JSON")

    def request(self, order_public_id, amount, description, callback_url, mobile=None):
        """Create a payment request; returns InitResult on code 100, raises GatewayRejected when the
        gateway refuses."""
        body = {
            "merchant_id": self.mid,
            "amount": self.to_gateway_amount(amount),
            "callback_url": callback_url,
            "description": description[:200]
        }
        if mobile:
            body["metadata"] = {"mobile": mobile}
        j = self._post("/pg/v4/payment/request.json", body)
        d = j.get("data") or {}
        if isinstance(d, dict) and d.get("code") == 100 and d.get("authority"):
            return InitResult(d["authority"], self.redirect_url(d["authority"]), {"fee": d.get("fee")})
        err = j.get("errors")
        raise GatewayRejected(f"request refused: {err if err else d}")

    def verify(self, authority, amount):
        """Verify a payment; codes 100 and 101 (already verified) mean paid, anything else comes back as a
        not-ok VerifyResult."""
        j = self._post(
            "/pg/v4/payment/verify.json",
            {"merchant_id": self.mid, "amount": self.to_gateway_amount(amount), "authority": authority}
        )
        d = j.get("data") or {}
        if isinstance(d, dict) and d.get("code") in (100, 101):
            return VerifyResult(
                True,
                str(d.get("ref_id")),
                d.get("card_pan"),
                d.get("code") == 101,
                d["code"],
                d.get("message", "")
            )
        err = j.get("errors") or {}
        code = err.get("code") if isinstance(err, dict) else None
        return VerifyResult(
            False,
            code=code,
            message=(err.get("message") if isinstance(err, dict) else str(err)) or "verify failed"
        )

    def unverified(self):
        """Paid-but-not-verified payments of this merchant (Zarinpal unVerified.json). Used to find a payment
        whose start answer was lost; raises GatewayUnavailable when the list cannot be read."""
        j = self._post("/pg/v4/payment/unVerified.json", {"merchant_id": self.mid})
        d, err = j.get("data"), j.get("errors")
        # The official docs sample shows "code": "100" (a string) here, the other endpoints an integer.
        if not (isinstance(d, dict) and str(d.get("code")).strip() == "100"):
            if not err and not d:
                return []                      # nothing unverified: an empty data block without an error
            raise GatewayUnavailable(f"unVerified answered {err or d}")
        out = []
        for a in d.get("authorities") or []:
            if isinstance(a, dict) and a.get("authority"):
                try:
                    amount = int(a.get("amount"))
                except (TypeError, ValueError):
                    amount = None
                out.append(
                    {
                        "authority": str(a["authority"]),
                        "amount": amount,
                        "callback_url": a.get("callback_url")
                    }
                )
        return out

    def redirect_url(self, authority):
        """The StartPay page the customer is sent to for `authority`."""
        return f"{self.start}/pg/StartPay/{authority}"

    def parse_callback(self, args):
        """Return (Authority, Status == 'OK') from the callback query; the status is a hint, verify
        decides."""
        return args.get("Authority", ""), args.get("Status", "") == "OK"
