# Create your views here.
import json
import logging

from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.contrib import messages
from .agentic_governance import run_governance_assessment
from .forms import AgenticRiskAssessmentForm, UserRegistrationForm
from .governance import uploads
from .governance.presentation import (
    class_uncertain, gap_colour, home_context, refine_form, report_context, rules_page_context, status_view,
    stopped_view, tier_colour,
)
from .models import AgenticRiskAssessment, UserRegistrationModel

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
                request.session.pop('is_admin', None)
                logger.info('User login successful loginid=%s user_id=%s', loginid, check.id)
                return render(request, 'users/UserHomePage.html', home_context())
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
    return render(request, 'users/UserHomePage.html', home_context())


def Logout(request):
    request.session.flush()
    return redirect('index')


def AgenticRiskAssessmentView(request):
    """Log upload page. A POST with the 7 original sliders still runs the old manual assessment."""
    if request.method != 'POST':
        return _assessment_page(request)
    if 'autonomy_level' in request.POST:
        return _manual_assessment(request)

    loginid = request.session.get('loginid', 'guest')
    try:
        batch_id, saved, stopped = uploads.run_upload(
            request.POST, request.FILES, loginid, request.session.get('loggeduser', 'Guest User'))
    except uploads.DomainNeeded as error:
        return _assessment_page(request, error=str(error), ask_domain=True)
    except uploads.UploadError as error:
        logger.warning('Log upload rejected loginid=%s reason=%s', loginid, error)
        return _assessment_page(request, error=str(error))
    logger.info('Log upload assessed loginid=%s saved=%s stopped=%s', loginid, len(saved), len(stopped))
    stopped = [stopped_view(result) for result in stopped]
    if not saved:
        return _assessment_page(request, stopped=stopped)
    if len(saved) == 1 and not stopped:
        return redirect('GovernanceReportDetail', pk=saved[0].pk)
    # Stopped systems are not stored in the database, only shown once more on the batch page.
    request.session['stopped_batch'] = {'id': batch_id, 'systems': stopped}
    return redirect('AssessmentBatch', batch_id=batch_id)


def _assessment_page(request, error=None, stopped=None, ask_domain=False):
    return render(request, 'users/AgenticRiskAssessment.html', {
        'error': error,
        'stopped': stopped,
        'ask_domain': ask_domain,
        'samples': uploads.sample_systems(),
        'domains': uploads.DOMAINS.items(),
        'max_systems': uploads.MAX_SYSTEMS,
    })


@require_POST
def AssessmentPreviewView(request):
    """Tells the page whether it must ask for the domain. Receives system and action names only, stores nothing."""
    try:
        needed = uploads.domain_needed(json.loads(request.body)['systems'][:200])
    except (ValueError, KeyError, TypeError):
        return JsonResponse({'error': 'invalid request'}, status=400)
    return JsonResponse({'domain_needed': needed})


def _manual_assessment(request):
    form = AgenticRiskAssessmentForm(request.POST)
    loginid = request.session.get('loginid', 'guest')
    if not form.is_valid():
        logger.warning('Agentic assessment validation failed loginid=%s errors=%s', loginid, form.errors.as_json())
        return _assessment_page(request, error='Please correct the assessment input values.')
    payload = form.cleaned_data.copy()
    logger.info('Agentic assessment requested loginid=%s system=%s domain=%s', loginid, payload.get('system_name'),
                payload.get('domain'))
    state = run_governance_assessment(payload)
    assessment = form.save(commit=False)
    assessment.loginid = loginid
    assessment.user_name = request.session.get('loggeduser', 'Guest User')
    assessment.risk_tier = state['risk_tier']
    assessment.risk_score = state['risk_score']
    assessment.violation_probability = state['violation_probability']
    assessment.compliance_status = state['compliance_status']
    assessment.triggered_rules = json.dumps(state.get('triggered_rules', []))
    assessment.shap_explanation = json.dumps(state.get('shap_explanation', []))
    assessment.agent_summary = state.get('agent_summary', '')
    assessment.save()
    logger.info('Agentic assessment saved id=%s loginid=%s tier=%s score=%s violation_probability=%s status=%s',
                assessment.id, loginid, assessment.risk_tier, assessment.risk_score,
                assessment.violation_probability, assessment.compliance_status)
    return _report_page(request, assessment)


def AssessmentBatchView(request, batch_id):
    assessments = list(AgenticRiskAssessment.objects.filter(
        batch_id=batch_id, loginid=request.session.get('loginid', 'guest')).order_by('id'))
    if not assessments:
        raise Http404('No such batch')
    stopped = request.session.get('stopped_batch') or {}
    return render(request, 'users/BatchSummary.html', {
        'cards': [{'assessment': a, 'status': status_view(a.compliance_status), 'tier_colour': tier_colour(a.risk_tier),
                   'gap_colour': gap_colour(a.violation_probability), 'class_uncertain': class_uncertain(a)} for a in assessments],
        'file_name': assessments[0].source_file_name,
        'stopped': stopped.get('systems') if stopped.get('id') == batch_id else None,
    })


def ComplianceRulesView(request):
    logger.info('Compliance rules viewed loginid=%s', request.session.get('loginid', 'guest'))
    latest = AgenticRiskAssessment.objects.filter(
        loginid=request.session.get('loginid', 'guest')
    ).first()
    return render(request, 'users/ComplianceRules.html', {
        **rules_page_context(), 'latest': report_context(latest) if latest else None})


def GovernanceReportsView(request):
    logger.info('Governance reports list viewed loginid=%s', request.session.get('loginid', 'guest'))
    reports = AgenticRiskAssessment.objects.filter(
        loginid=request.session.get('loginid', 'guest')
    )
    return render(request, 'users/GovernanceReports.html', {'reports': reports})


def _visible_report(request, pk):
    """Users see their own reports, an admin session sees all of them."""
    if request.session.get('is_admin'):
        return get_object_or_404(AgenticRiskAssessment, id=pk)
    return get_object_or_404(AgenticRiskAssessment, id=pk, loginid=request.session.get('loginid', 'guest'))


def _may_see_trace(request):
    return bool(request.session.get('loginid') or request.session.get('is_admin'))


def _report_page(request, assessment, refine_error=None):
    return render(request, 'users/GovernanceReportDetail.html', {
        'report': report_context(assessment),
        'refine_form': refine_form(assessment),
        'refine_error': refine_error,
        'show_trace': _may_see_trace(request),
        'is_admin': bool(request.session.get('is_admin')),
    })


def GovernanceReportDetailView(request, pk):
    logger.info('Governance report detail requested loginid=%s report_id=%s', request.session.get('loginid', 'guest'), pk)
    return _report_page(request, _visible_report(request, pk))


@require_POST
def GovernanceReportRefineView(request, pk):
    """Optional: answer open questions and save the result as a new, linked assessment."""
    assessment = _visible_report(request, pk)
    try:
        refined = uploads.refine(assessment, request.POST)
    except uploads.UploadError as error:
        return _report_page(request, assessment, refine_error=str(error))
    logger.info('Assessment refined loginid=%s from=%s new=%s', request.session.get('loginid', 'guest'), pk, refined.pk)
    return redirect('GovernanceReportDetail', pk=refined.pk)


def GovernanceReportPdfView(request, pk):
    from .governance.report_pdf import build_pdf

    assessment = _visible_report(request, pk)
    response = HttpResponse(build_pdf(report_context(assessment), _may_see_trace(request)),
                            content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="governance-report-%d.pdf"' % pk
    return response


def GovernanceReportTraceView(request, pk):
    """Raw agent trace, for admin sessions only."""
    if not request.session.get('is_admin'):
        raise Http404('Admins only')
    assessment = _visible_report(request, pk)
    response = JsonResponse({'report': pk, 'agent_trace': assessment.agent_trace or []}, json_dumps_params={'indent': 2})
    response['Content-Disposition'] = 'attachment; filename="agent-trace-%d.json"' % pk
    return response
