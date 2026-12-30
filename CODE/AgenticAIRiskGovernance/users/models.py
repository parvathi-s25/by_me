from django.db import models

# Create your models here.
class UserRegistrationModel(models.Model):
    name = models.CharField(max_length=100)
    loginid = models.CharField(unique=True, max_length=100)
    password = models.CharField(max_length=100)
    mobile = models.CharField(unique=True, max_length=100)
    email = models.CharField(unique=True, max_length=100)
    locality = models.CharField(max_length=100)
    address = models.CharField(max_length=1000)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    status = models.CharField(max_length=100)

    def __str__(self):
        return self.loginid

    class Meta:
        db_table = 'UserRegistrations'


class AgenticRiskAssessment(models.Model):
    DOMAIN_CHOICES = (
        ('healthcare', 'Healthcare'),
        ('finance', 'Finance'),
        ('autonomous', 'Autonomous Systems'),
    )

    RISK_CHOICES = (
        ('minimal', 'Minimal'),
        ('limited', 'Limited'),
        ('high', 'High'),
        ('unacceptable', 'Unacceptable'),
    )

    loginid = models.CharField(max_length=100)
    user_name = models.CharField(max_length=100, blank=True)
    system_name = models.CharField(max_length=150)
    domain = models.CharField(max_length=30, choices=DOMAIN_CHOICES)
    use_case = models.TextField()
    autonomy_level = models.IntegerField()
    human_oversight = models.IntegerField()
    data_sensitivity = models.IntegerField()
    transparency_level = models.IntegerField()
    temporal_adaptivity = models.IntegerField()
    bias_exposure = models.IntegerField()
    safety_impact = models.IntegerField()
    policy_context = models.TextField(blank=True)
    risk_tier = models.CharField(max_length=30, choices=RISK_CHOICES)
    risk_score = models.FloatField()
    violation_probability = models.FloatField()
    compliance_status = models.CharField(max_length=80)
    triggered_rules = models.TextField(blank=True)
    shap_explanation = models.TextField(blank=True)
    agent_summary = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # EU AI Act upgrade: optional, empty for assessments made with the 7 original sliders
    logging_traceability = models.IntegerField(null=True, blank=True)
    robustness_security = models.IntegerField(null=True, blank=True)
    documentation_completeness = models.IntegerField(null=True, blank=True)
    impact_assessment_coverage = models.IntegerField(null=True, blank=True)
    eu_ai_act_class = models.CharField(max_length=60, blank=True, default='')
    ml_risk_tier = models.CharField(max_length=30, blank=True, default='')
    ml_probabilities = models.JSONField(null=True, blank=True)
    agent_trace = models.JSONField(null=True, blank=True)
    needs_input = models.JSONField(null=True, blank=True)
    baseline_formula_tier = models.CharField(max_length=30, blank=True, default='')
    # Log uploads: summary values only, the uploaded file is never kept
    source_file_name = models.CharField(max_length=255, null=True, blank=True)
    source_sha256 = models.CharField(max_length=64, null=True, blank=True)
    source_line_count = models.IntegerField(null=True, blank=True)
    data_quality = models.JSONField(null=True, blank=True)
    slider_basis = models.JSONField(null=True, blank=True)
    eu_legal_basis = models.CharField(max_length=80, null=True, blank=True)
    eu_applies_from = models.CharField(max_length=60, null=True, blank=True)
    batch_id = models.CharField(max_length=32, null=True, blank=True, db_index=True)
    # Upload-only runs: profile answers with their basis, and the register values a refinement starts from
    profile_values = models.JSONField(null=True, blank=True)
    register_values = models.JSONField(null=True, blank=True)
    refined_from = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.SET_NULL, related_name='refinements')

    def __str__(self):
        return '%s - %s' % (self.system_name, self.risk_tier)

    class Meta:
        db_table = 'AgenticRiskAssessments'
        ordering = ['-created_at']



