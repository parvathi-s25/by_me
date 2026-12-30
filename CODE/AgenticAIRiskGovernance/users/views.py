# Create your views here.
import json
import logging

from django.shortcuts import render, HttpResponse
from django.contrib import messages
from .agentic_governance import RULES, run_governance_assessment
from .forms import AgenticRiskAssessmentForm, UserRegistrationForm
from .models import AgenticRiskAssessment, UserRegistrationModel
from django.conf import settings

logger = logging.getLogger(__name__)


# Create your views here.
def UserRegisterActions(request):
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            logger.info('User registration created loginid=%s email=%s status=%s', user.loginid, user.email, user.status)
            messages.success(request, 'You have been successfully registered')
            form = UserRegistrationForm()
            return render(request, 'UserRegistrations.html', {'form': form})
        else:
            messages.success(request, 'Email or Mobile Already Existed')
            logger.warning('User registration validation failed errors=%s', form.errors.as_json())
    else:
        form = UserRegistrationForm()
    return render(request, 'UserRegistrations.html', {'form': form})


def UserLoginCheck(request):
    if request.method == "POST":
        loginid = request.POST.get('loginid')
        pswd = request.POST.get('pswd')
        logger.info('User login attempt loginid=%s', loginid)
        try:
            check = UserRegistrationModel.objects.get(loginid=loginid, password=pswd)
            status = check.status
            if status == "activated":
                request.session['id'] = check.id
                request.session['loggeduser'] = check.name
                request.session['loginid'] = loginid
                request.session['email'] = check.email
                logger.info('User login successful loginid=%s user_id=%s', loginid, check.id)
                return render(request, 'users/UserHomePage.html', {})
            else:
                logger.warning('User login blocked inactive account loginid=%s status=%s', loginid, status)
                messages.success(request, 'Your Account Not at activated')
                return render(request, 'UserLogin.html')
        except UserRegistrationModel.DoesNotExist:
            logger.warning('User login failed invalid credentials loginid=%s', loginid)
        except Exception:
            logger.exception('Unexpected user login error loginid=%s', loginid)
        messages.success(request, 'Invalid Login id and password')
    return render(request, 'UserLogin.html', {})


def UserHome(request):
    return render(request, 'users/UserHomePage.html', {})


def AgenticRiskAssessmentView(request):
    result = None
    if request.method == 'POST':
        form = AgenticRiskAssessmentForm(request.POST)
        if form.is_valid():
            payload = form.cleaned_data.copy()
            logger.info(
                'Agentic assessment requested loginid=%s system=%s domain=%s',
                request.session.get('loginid', 'guest'),
                payload.get('system_name'),
                payload.get('domain'),
            )
            state = run_governance_assessment(payload)
            assessment = form.save(commit=False)
            assessment.loginid = request.session.get('loginid', 'guest')
            assessment.user_name = request.session.get('loggeduser', 'Guest User')
            assessment.risk_tier = state['risk_tier']
            assessment.risk_score = state['risk_score']
            assessment.violation_probability = state['violation_probability']
            assessment.compliance_status = state['compliance_status']
            assessment.triggered_rules = json.dumps(state.get('triggered_rules', []))
            assessment.shap_explanation = json.dumps(state.get('shap_explanation', []))
            assessment.agent_summary = state.get('agent_summary', '')
            assessment.save()
            logger.info(
                'Agentic assessment saved id=%s loginid=%s tier=%s score=%s violation_probability=%s status=%s',
                assessment.id,
                assessment.loginid,
                assessment.risk_tier,
                assessment.risk_score,
                assessment.violation_probability,
                assessment.compliance_status,
            )
            messages.success(request, 'Agentic AI governance assessment completed.')
            result = _assessment_context(assessment)
        else:
            messages.success(request, 'Please correct the assessment input values.')
            logger.warning('Agentic assessment validation failed loginid=%s errors=%s', request.session.get('loginid', 'guest'), form.errors.as_json())
    else:
        form = AgenticRiskAssessmentForm()
    return render(request, 'users/AgenticRiskAssessment.html', {'form': form, 'result': result})


def ComplianceRulesView(request):
    logger.info('Compliance rules viewed loginid=%s', request.session.get('loginid', 'guest'))
    latest = AgenticRiskAssessment.objects.filter(
        loginid=request.session.get('loginid', 'guest')
    ).first()
    latest_context = _assessment_context(latest) if latest else None
    return render(request, 'users/ComplianceRules.html', {
        'rules': RULES,
        'latest': latest_context,
    })


def GovernanceReportsView(request):
    logger.info('Governance reports list viewed loginid=%s', request.session.get('loginid', 'guest'))
    reports = AgenticRiskAssessment.objects.filter(
        loginid=request.session.get('loginid', 'guest')
    )
    return render(request, 'users/GovernanceReports.html', {'reports': reports})


def GovernanceReportDetailView(request, pk):
    logger.info('Governance report detail requested loginid=%s report_id=%s', request.session.get('loginid', 'guest'), pk)
    assessment = AgenticRiskAssessment.objects.get(
        id=pk,
        loginid=request.session.get('loginid', 'guest'),
    )
    return render(request, 'users/GovernanceReportDetail.html', {
        'report': _assessment_context(assessment),
    })


def _load_json_list(value):
    try:
        return json.loads(value or '[]')
    except Exception:
        logger.exception('Failed to parse assessment JSON field')
        return []


def _assessment_context(assessment):
    if not assessment:
        return None
    return {
        'assessment': assessment,
        'triggered_rules': _load_json_list(assessment.triggered_rules),
        'shap_explanation': _load_json_list(assessment.shap_explanation),
    }

