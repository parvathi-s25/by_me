"""medical2 URL Configuration

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/2.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path
from AgenticAIRiskGovernance import views as mainView
from admins import views as admins
from users import views as usr
from django.contrib.staticfiles.urls import static
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.conf import settings

urlpatterns = [
    path('admin/', admin.site.urls),
    path("", mainView.index, name="index"),
    path("index/", mainView.index, name="index"),
    path("Adminlogin/",mainView.AdminLogin,name="AdminLogin"),
    path("UserLogin/", mainView.UserLogin, name="UserLogin"),
    path("UserRegister/", mainView.UserRegister, name="UserRegister"),

    #adminviews
    path("AdminLoginCheck/", admins.AdminLoginCheck, name="AdminLoginCheck"),
    path("AdminHome/", admins.AdminHome, name="AdminHome"),
    path('RegisterUsersView/', admins.RegisterUsersView, name='RegisterUsersView'),
    path('ActivaUsers/', admins.ActivaUsers, name='ActivaUsers'),
    path('AdminGovernanceReports/', admins.AdminGovernanceReports, name='AdminGovernanceReports'),
    path('AdminGovernanceReports/<int:pk>/', admins.AdminGovernanceReportDetail, name='AdminGovernanceReportDetail'),


    #User Views
    path("UserRegisterActions/", usr.UserRegisterActions, name="UserRegisterActions"),
    path("UserLoginCheck/", usr.UserLoginCheck, name="UserLoginCheck"),
    path("UserHome/", usr.UserHome, name="UserHome"),
    path("AgenticRiskAssessment/", usr.AgenticRiskAssessmentView, name="AgenticRiskAssessment"),
    path("ComplianceRules/", usr.ComplianceRulesView, name="ComplianceRules"),
    path("GovernanceReports/", usr.GovernanceReportsView, name="GovernanceReports"),
    path("GovernanceReports/<int:pk>/", usr.GovernanceReportDetailView, name="GovernanceReportDetail"),
    path("GovernanceReports/<int:pk>/pdf/", usr.GovernanceReportPdfView, name="GovernanceReportPdf"),
    path("GovernanceReports/<int:pk>/trace/", usr.GovernanceReportTraceView, name="GovernanceReportTrace"),
    path("GovernanceReports/<int:pk>/refine/", usr.GovernanceReportRefineView, name="GovernanceReportRefine"),
    path("AssessmentPreview/", usr.AssessmentPreviewView, name="AssessmentPreview"),
    path("AssessmentBatch/<str:batch_id>/", usr.AssessmentBatchView, name="AssessmentBatch"),
    path("Logout/", usr.Logout, name="Logout"),
    

]
urlpatterns += staticfiles_urlpatterns()
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

