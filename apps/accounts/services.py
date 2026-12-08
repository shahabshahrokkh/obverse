"""
Business services for accounts domain:
- Wholesale application review (Approve/Reject with row-level locking select_for_update)
- Audit logging for customer group changes
"""

import logging

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import CustomerGroup, User, WholesaleApplication

logger = logging.getLogger(__name__)


class WholesaleService:
    """Service for handling B2B wholesale applications."""

    @classmethod
    @transaction.atomic
    def approve_application(
        cls,
        application: WholesaleApplication,
        target_group: str,
        reviewer: User,
    ) -> WholesaleApplication:
        """
        Approve wholesale application (D8).
        Locks row with select_for_update() and status=pending to prevent race conditions.
        Manager must explicitly choose target group (wholesale_1, wholesale_2, vip).
        Updates user's customer_group and logs the transition.
        """
        try:
            locked_app = (
                WholesaleApplication.objects.select_for_update()
                .select_related("user")
                .get(pk=application.pk, status=WholesaleApplication.Status.PENDING)
            )
        except WholesaleApplication.DoesNotExist as err:
            raise ValidationError(
                "فقط درخواست‌های در انتظار بررسی قابل تأیید هستند.",
                code="invalid_application_status",
            ) from err

        valid_groups = [
            CustomerGroup.WHOLESALE_1,
            CustomerGroup.WHOLESALE_2,
            CustomerGroup.VIP,
        ]
        if target_group not in valid_groups:
            raise ValidationError(
                "سطح عمده انتخاب‌شده نامعتبر است.",
                code="invalid_target_group",
            )

        user = locked_app.user
        old_group = user.customer_group

        locked_app.status = WholesaleApplication.Status.APPROVED
        locked_app.target_group = target_group
        locked_app.reviewed_by = reviewer
        locked_app.reviewed_at = timezone.now()
        locked_app.rejection_reason = ""
        locked_app.save()

        # Update user customer group
        user.customer_group = target_group
        user.save(update_fields=["customer_group"])

        logger.info(
            "Wholesale application #%s approved by %s for user %s. "
            "Customer group changed from %s to %s.",
            locked_app.pk,
            reviewer.phone_number,
            user.phone_number,
            old_group,
            target_group,
        )

        return locked_app

    @classmethod
    @transaction.atomic
    def reject_application(
        cls,
        application: WholesaleApplication,
        reason: str,
        reviewer: User,
    ) -> WholesaleApplication:
        """
        Reject wholesale application with explicit reason.
        Locks row with select_for_update() and status=pending.
        """
        try:
            locked_app = WholesaleApplication.objects.select_for_update().get(
                pk=application.pk, status=WholesaleApplication.Status.PENDING
            )
        except WholesaleApplication.DoesNotExist as err:
            raise ValidationError(
                "فقط درخواست‌های در انتظار بررسی قابل رد هستند.",
                code="invalid_application_status",
            ) from err

        reason = reason.strip()
        if not reason:
            raise ValidationError(
                "ثبت دلیل رد درخواست الزامی است.",
                code="missing_rejection_reason",
            )

        locked_app.status = WholesaleApplication.Status.REJECTED
        locked_app.rejection_reason = reason
        locked_app.reviewed_by = reviewer
        locked_app.reviewed_at = timezone.now()
        locked_app.save()

        logger.info(
            "Wholesale application #%s rejected by %s for user %s. Reason: %s",
            locked_app.pk,
            reviewer.phone_number,
            locked_app.user.phone_number,
            reason,
        )

        return locked_app
