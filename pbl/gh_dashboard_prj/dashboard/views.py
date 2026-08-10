from django.conf import settings
from django.shortcuts import render


def index(request):
    return render(request, "dashboard/index.html", {"api_base": settings.API_BASE_URL})
