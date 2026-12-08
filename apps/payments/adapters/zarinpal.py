"""
ZarinPal API v4 gateway adapter (Section 8).

Rules:
- Internal currency is Toman; converted to Rial ONLY here before sending to ZarinPal.
- Sandbox and Merchant ID loaded strictly from django settings / environment.
- HTTP timeout <= 10 seconds.
- merchant_id is sanitized/excluded from raw_request/raw_response logs.
- Network errors and timeouts raise ZarinPalNetworkError to distinguish unknown
  outcomes from definitive gateway rejections.
"""

import copy
import logging
from dataclasses import dataclass

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)

# Standard HTTP client timeout in seconds (Section 8-7)
GATEWAY_TIMEOUT = 10.0


class ZarinPalError(Exception):
    """Base exception for ZarinPal errors."""

    def __init__(self, message: str, code: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message


class ZarinPalNetworkError(ZarinPalError):
    """Raised when HTTP request times out or network connection fails."""


@dataclass(frozen=True)
class RequestPaymentResult:
    """Result of requesting a payment token from ZarinPal."""

    success: bool
    authority: str
    payment_url: str
    error_code: int | None = None
    error_message: str = ""
    raw_request: dict | None = None
    raw_response: dict | None = None


@dataclass(frozen=True)
class VerifyPaymentResult:
    """Result of verifying a payment with ZarinPal."""

    success: bool
    code: int  # 100 = verified, 101 = already verified
    ref_id: str = ""
    card_pan: str = ""
    card_hash: str = ""
    fee: int = 0
    error_code: int | None = None
    error_message: str = ""
    raw_request: dict | None = None
    raw_response: dict | None = None


class ZarinPalAdapter:
    """ZarinPal API v4 Gateway Adapter."""

    @classmethod
    def is_sandbox(cls) -> bool:
        return getattr(settings, "ZARINPAL_SANDBOX", True)

    @classmethod
    def get_merchant_id(cls) -> str:
        merchant_id = getattr(settings, "ZARINPAL_MERCHANT_ID", "")
        if not merchant_id and cls.is_sandbox():
            # Standard 36-char test merchant ID for sandbox
            return "00000000-0000-0000-0000-000000000000"
        return merchant_id

    @classmethod
    def get_base_url(cls) -> str:
        if cls.is_sandbox():
            return "https://sandbox.zarinpal.com/pg"
        return "https://payment.zarinpal.com/pg"

    @classmethod
    def get_request_url(cls) -> str:
        return f"{cls.get_base_url()}/v4/payment/request.json"

    @classmethod
    def get_verify_url(cls) -> str:
        return f"{cls.get_base_url()}/v4/payment/verify.json"

    @classmethod
    def get_startpay_url(cls, authority: str) -> str:
        return f"{cls.get_base_url()}/StartPay/{authority}"

    @classmethod
    def toman_to_rial(cls, amount_toman: int) -> int:
        """Convert Toman to Rial (multiply by 10)."""
        return amount_toman * 10

    @classmethod
    def rial_to_toman(cls, amount_rial: int) -> int:
        """Convert Rial to Toman (divide by 10)."""
        return amount_rial // 10

    @classmethod
    def sanitize_payload(cls, data: dict) -> dict:
        """Remove sensitive merchant_id from logged payload."""
        cleaned = copy.deepcopy(data)
        if "merchant_id" in cleaned:
            cleaned["merchant_id"] = "******"
        return cleaned

    @classmethod
    def request_payment(
        cls,
        *,
        amount_toman: int,
        description: str,
        callback_url: str,
        mobile: str = "",
        email: str = "",
    ) -> RequestPaymentResult:
        """
        Request payment authority from ZarinPal.

        Args:
            amount_toman: Order total in Toman.
            description: Payment description.
            callback_url: Absolute callback URL.
            mobile: Customer phone number.
            email: Customer email.

        Returns:
            RequestPaymentResult
        """
        amount_rial = cls.toman_to_rial(amount_toman)
        merchant_id = cls.get_merchant_id()

        payload = {
            "merchant_id": merchant_id,
            "amount": amount_rial,
            "description": description,
            "callback_url": callback_url,
            "metadata": {},
        }
        if mobile:
            payload["metadata"]["mobile"] = mobile
        if email:
            payload["metadata"]["email"] = email

        sanitized_request = cls.sanitize_payload(payload)

        try:
            with httpx.Client(timeout=GATEWAY_TIMEOUT) as client:
                response = client.post(
                    cls.get_request_url(),
                    json=payload,
                    headers={"Content-Type": "application/json", "Accept": "application/json"},
                )
                response_json = response.json()
        except httpx.TimeoutException as err:
            logger.error("ZarinPal request timed out: %s", err)
            raise ZarinPalNetworkError("خطای مهلت زمانی ارتباط با درگاه پرداخت زرین‌پال") from err
        except httpx.RequestError as err:
            logger.error("ZarinPal request network error: %s", err)
            raise ZarinPalNetworkError("خطای شبکه در ارتباط با درگاه پرداخت زرین‌پال") from err
        except ValueError as err:
            logger.error("ZarinPal invalid JSON response: %s", err)
            raise ZarinPalNetworkError("پاسخ نامعتبر از درگاه پرداخت") from err

        data = response_json.get("data", {})
        errors = response_json.get("errors", {})

        if isinstance(data, dict) and data.get("code") == 100:
            authority = data.get("authority", "")
            payment_url = cls.get_startpay_url(authority)
            return RequestPaymentResult(
                success=True,
                authority=authority,
                payment_url=payment_url,
                raw_request=sanitized_request,
                raw_response=response_json,
            )

        # Handle errors
        error_code = None
        error_message = "خطا در اتصال به درگاه پرداخت"
        if isinstance(errors, dict) and errors:
            error_code = errors.get("code")
            error_message = errors.get("message", error_message)
        elif isinstance(data, dict) and "code" in data:
            error_code = data.get("code")
            error_message = data.get("message", error_message)

        return RequestPaymentResult(
            success=False,
            authority="",
            payment_url="",
            error_code=error_code,
            error_message=error_message,
            raw_request=sanitized_request,
            raw_response=response_json,
        )

    @classmethod
    def verify_payment(
        cls,
        *,
        amount_toman: int,
        authority: str,
    ) -> VerifyPaymentResult:
        """
        Verify payment with ZarinPal.

        Args:
            amount_toman: Order total in Toman from database (not from callback!).
            authority: The authority returned from ZarinPal.

        Returns:
            VerifyPaymentResult
        """
        amount_rial = cls.toman_to_rial(amount_toman)
        merchant_id = cls.get_merchant_id()

        payload = {
            "merchant_id": merchant_id,
            "amount": amount_rial,
            "authority": authority,
        }
        sanitized_request = cls.sanitize_payload(payload)

        try:
            with httpx.Client(timeout=GATEWAY_TIMEOUT) as client:
                response = client.post(
                    cls.get_verify_url(),
                    json=payload,
                    headers={"Content-Type": "application/json", "Accept": "application/json"},
                )
                response_json = response.json()
        except httpx.TimeoutException as err:
            logger.error("ZarinPal verify timed out for authority %s: %s", authority, err)
            raise ZarinPalNetworkError("مهلت زمانی در تأیید پرداخت") from err
        except httpx.RequestError as err:
            logger.error("ZarinPal verify network error for authority %s: %s", authority, err)
            raise ZarinPalNetworkError("خطای شبکه در تأیید پرداخت") from err
        except ValueError as err:
            logger.error("ZarinPal invalid JSON on verify for authority %s: %s", authority, err)
            raise ZarinPalNetworkError("پاسخ نامعتبر سرور در تأیید پرداخت") from err

        data = response_json.get("data", {})
        errors = response_json.get("errors", {})

        # Code 100: Success
        # Code 101: Already verified
        if isinstance(data, dict) and data.get("code") in (100, 101):
            code = data.get("code")
            ref_id = str(data.get("ref_id", ""))
            card_pan = data.get("card_pan", "")
            card_hash = data.get("card_hash", "")
            fee = data.get("fee", 0)

            if code == 101:
                logger.warning(
                    "ZarinPal payment with authority %s returned code 101 (already verified).",
                    authority,
                )

            return VerifyPaymentResult(
                success=True,
                code=code,
                ref_id=ref_id,
                card_pan=card_pan,
                card_hash=card_hash,
                fee=fee,
                raw_request=sanitized_request,
                raw_response=response_json,
            )

        # Failure
        error_code = None
        error_message = "تأیید پرداخت ناموفق بود"
        if isinstance(errors, dict) and errors:
            error_code = errors.get("code")
            error_message = errors.get("message", error_message)
        elif isinstance(data, dict) and "code" in data:
            error_code = data.get("code")
            error_message = data.get("message", error_message)

        return VerifyPaymentResult(
            success=False,
            code=error_code or -1,
            error_code=error_code,
            error_message=error_message,
            raw_request=sanitized_request,
            raw_response=response_json,
        )
