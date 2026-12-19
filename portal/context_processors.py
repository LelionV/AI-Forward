def portal_counts(request):
    """Badge counts for the management sidebar (only computed inside /manage/)."""
    if not (request.path.startswith("/manage/") and request.user.is_authenticated and request.user.is_staff):
        return {}
    from accounts.models import StudentProfile
    from core.models import ContactMessage, CorporateInquiry
    from learning.models import Enrollment
    from organisations.models import Organisation
    from payments.models import MpesaTransaction

    return {
        "nav_counts": {
            "students": StudentProfile.objects.filter(status=StudentProfile.Status.PENDING).count(),
            "enrollments": Enrollment.objects.filter(status=Enrollment.Status.PENDING).count(),
            "payments": Enrollment.objects.filter(payment_status=Enrollment.PaymentStatus.SUBMITTED).count(),
            "organisations": Organisation.objects.filter(status=Organisation.Status.PENDING).count(),
            "mpesa": MpesaTransaction.objects.filter(status__in=MpesaTransaction.NEEDS_REVIEW).count(),
            "inbox": ContactMessage.objects.filter(is_read=False).count()
            + CorporateInquiry.objects.filter(status=CorporateInquiry.Status.NEW).count(),
        }
    }
