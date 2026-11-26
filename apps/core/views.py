"""Public pages for the LUANAR RDMS."""

from django.shortcuts import render


def home(request):
    """Landing page. Available to everyone, signed in or not."""
    return render(request, "home.html")
