import json
import logging

from django.shortcuts import render, HttpResponse
from django.contrib import messages
from users.models import AgenticRiskAssessment, UserRegistrationModel

logger = logging.getLogger(__name__)

# Create your views here.
def AdminLoginCheck(request):
    if request.method == 'POST':
        usrid = request.POST.get('loginid')
        pswd = request.POST.get('pswd')
        logger.info('Admin login attempt loginid=%s', usrid)
        if usrid == 'admin' and pswd == 'admin':
            logger.info('Admin login successful loginid=%s', usrid)
            request.session['is_admin'] = True
            return render(request, 'admins/AdminHome.html')

        else:
            logger.warning('Admin login failed loginid=%s', usrid)
            messages.success(request, 'Please Check Your Login Details')
    return render(request, 'AdminLogin.html', {})


def AdminHome(request):
    return render(request, 'admins/AdminHome.html')


def RegisterUsersView(request):
    data = UserRegistrationModel.objects.all()
    logger.info('Admin viewed registered users count=%s', data.count())
    return render(request,'admins/viewregisterusers.html',{'data':data})


def ActivaUsers(request):
    if request.method == 'GET':
        id = request.GET.get('uid')
        status = 'activated'
        updated = UserRegistrationModel.objects.filter(id=id).update(status=status)
        logger.info('Admin activated user user_id=%s updated=%s', id, updated)
        data = UserRegistrationModel.objects.all()
        return render(request,'admins/viewregisterusers.html',{'data':data})


def AdminGovernanceReports(request):
    reports = AgenticRiskAssessment.objects.all()
    logger.info('Admin viewed governance reports count=%s', reports.count())
    return render(request, 'admins/AdminGovernanceReports.html', {'reports': reports})


def AdminGovernanceReportDetail(request, pk):
    logger.info('Admin viewed governance report detail report_id=%s', pk)
    assessment = AgenticRiskAssessment.objects.get(id=pk)
    try:
        rules = json.loads(assessment.triggered_rules or '[]')
    except Exception:
        logger.exception('Admin failed to parse triggered rules report_id=%s', pk)
        rules = []
    try:
        explanation = json.loads(assessment.shap_explanation or '[]')
    except Exception:
        logger.exception('Admin failed to parse shap explanation report_id=%s', pk)
        explanation = []
    return render(request, 'admins/AdminGovernanceReportDetail.html', {
        'assessment': assessment,
        'triggered_rules': rules,
        'shap_explanation': explanation,
    })

