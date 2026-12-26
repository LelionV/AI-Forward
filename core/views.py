from django.contrib import messages
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render

from accounts.models import StudentProfile
from learning.models import Certificate
from services.models import Service, Unit

from . import notifications
from .forms import ContactForm, CorporateInquiryForm
from .models import FAQ, LeadershipMember, SiteSettings


def home(request):
    programmes = Service.objects.on_programmes_page()
    unit_total = Unit.objects.filter(service__in=programmes).count()
    lowest_fee = programmes.order_by("fee").values_list("fee", flat=True).first()
    return render(request, "core/home.html", {
        "programmes": programmes,
        "level_count": programmes.count(),
        "unit_total": unit_total,
        "lowest_fee": lowest_fee,
    })


def about(request):
    return render(request, "core/about.html")


def corporate(request):
    form = CorporateInquiryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        inquiry = form.save()
        notifications.notify_admins(
            "New corporate training inquiry",
            f"{inquiry.full_name} from {inquiry.organisation} ({inquiry.email}, {inquiry.phone}):\n\n{inquiry.scope}",
        )
        messages.success(request, "Thank you! Our team will respond within 1 business day.")
        return redirect("core:corporate")
    return render(request, "core/corporate.html", {
        "form": form,
        "packages": Service.objects.on_corporate_page(),
    })


def contact(request):
    form = ContactForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        msg = form.save()
        notifications.notify_admins(f"Website message: {msg.subject}", f"From {msg.name} <{msg.email}>\n\n{msg.message}")
        messages.success(request, "Your message has been sent. We'll get back to you shortly.")
        return redirect("core:contact")
    return render(request, "core/contact.html", {"form": form})


def faq(request):
    return render(request, "core/faq.html", {"faqs": FAQ.objects.filter(is_active=True)})


def legal(request, page):
    site = SiteSettings.load()
    if page == "privacy":
        title, body = "Privacy Policy", site.privacy_policy
    else:
        title, body = "Terms and Conditions", site.terms_and_conditions
    return render(request, "core/legal.html", {"title": title, "body": body, "page": page})


def certificate_verify(request):
    """Public lookup by Certificate ID or Student ID."""
    query = request.GET.get("q", "").strip().upper()
    certificates, student, searched = [], None, bool(query)
    if query:
        certificates = list(
            Certificate.objects.select_related("enrollment__student__student_profile", "enrollment__service")
            .filter(Q(certificate_id__iexact=query) | Q(enrollment__student__student_profile__student_id__iexact=query))
        )
        student = StudentProfile.objects.select_related("user").filter(student_id__iexact=query).first()
    return render(request, "core/certificate_verify.html", {
        "query": query, "certificates": certificates, "student": student, "searched": searched,
    })


def certificate_detail(request, certificate_id):
    certificate = get_object_or_404(
        Certificate.objects.select_related("enrollment__student__student_profile", "enrollment__service"),
        certificate_id__iexact=certificate_id,
    )
    total_hours = certificate.service.units.aggregate(t=Sum("hours"))["t"] or 0
    signer = LeadershipMember.objects.filter(is_active=True, signs_certificates=True).first()
    return render(request, "core/certificate_detail.html", {
        "certificate": certificate, "total_hours": total_hours, "signer": signer,
    })


def error_404(request, exception):
    return render(request, "core/error.html", {"code": 404, "title": "Page not found",
                                               "text": "The page you were looking for doesn't exist or has moved."},
                  status=404)


def error_500(request):
    return render(request, "core/error.html", {"code": 500, "title": "Something went wrong",
                                               "text": "Please try again in a moment."}, status=500)
