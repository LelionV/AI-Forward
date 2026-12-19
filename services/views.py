from django.shortcuts import get_object_or_404, redirect, render

from .models import Service


def programme_list(request):
    first = Service.objects.on_programmes_page().first()
    if first:
        return redirect("services:detail", slug=first.slug)
    return render(request, "services/programmes.html", {"programmes": [], "service": None})


def programme_detail(request, slug):
    programmes = Service.objects.on_programmes_page()
    service = get_object_or_404(Service.objects.active().prefetch_related("units"), slug=slug)

    enrollment = None
    if request.user.is_authenticated:
        enrollment = service.enrollments.filter(student=request.user).first()

    return render(request, "services/programmes.html", {
        "programmes": programmes,
        "service": service,
        "units": service.units.all(),
        "enrollment": enrollment,
    })
