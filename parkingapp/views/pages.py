from django.shortcuts import redirect, render
from django.contrib.auth.decorators import login_required


def root(request):
    return redirect("/entry/")


@login_required
def entry_page(request):
    return render(request, "entry.html", {"active": "entry"})


@login_required
def exit_page(request):
    return render(request, "exit.html", {"active": "exit"})


@login_required
def records_page(request):
    return render(request, "records.html", {"active": "records"})


@login_required
def vehicles_page(request):
    return render(request, "vehicles.html", {"active": "vehicles"})


@login_required
def monthly_page(request):
    return render(request, "monthly.html", {"active": "monthly"})


@login_required
def dashboard_page(request):
    return render(request, "dashboard.html", {"active": "dashboard"})


@login_required
def anomalies_page(request):
    return render(request, "anomalies.html", {"active": "anomalies"})


@login_required
def logs_page(request):
    return render(request, "logs.html", {"active": "logs"})
