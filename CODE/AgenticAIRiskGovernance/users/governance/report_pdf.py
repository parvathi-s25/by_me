"""PDF version of the report page (reportlab, no network, no external fonts)."""
import io
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

COLOURS = {name: colors.HexColor(code) for name, code in {
    'navy': '#0b1b3f', 'blue': '#2563eb', 'green': '#15803d', 'amber': '#b45309', 'orange': '#c2410c',
    'red': '#dc2626', 'muted': '#64748b', 'line': '#dbe3f0', 'surface': '#f6f8fc'}.items()}
WIDTH = A4[0] - 36 * mm

BODY = ParagraphStyle('body', fontName='Helvetica', fontSize=9, leading=12.5, textColor=colors.HexColor('#0f172a'))
SMALL = ParagraphStyle('small', BODY, fontSize=7.5, leading=10, textColor=COLOURS['muted'])
CENTRE = ParagraphStyle('centre', SMALL, alignment=TA_CENTER)
TITLE = ParagraphStyle('title', BODY, fontName='Helvetica-Bold', fontSize=19, leading=23, textColor=COLOURS['navy'])
HEADING = ParagraphStyle('heading', BODY, fontName='Helvetica-Bold', fontSize=12, leading=15, spaceBefore=12,
                         spaceAfter=5, textColor=COLOURS['navy'], keepWithNext=1)


def _plain(value):
    """The built-in PDF fonts only cover Western characters; anything else becomes '?'."""
    return str(value).encode('cp1252', 'replace').decode('cp1252')


def _text(value, style=BODY):
    return Paragraph(escape(_plain(value)).replace('\n', '<br/>'), style)


def _strong(value, detail='', style=BODY):
    return Paragraph('<b>%s</b>%s' % (escape(_plain(value)), ' ' + escape(_plain(detail)) if detail else ''), style)


def _table(rows, widths, header=True):
    table = Table(rows, colWidths=[WIDTH * w for w in widths], repeatRows=1 if header else 0)
    style = [('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LINEBELOW', (0, 0), (-1, -1), 0.5, COLOURS['line']),
             ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 4)]
    if header:
        style.append(('BACKGROUND', (0, 0), (-1, 0), COLOURS['surface']))
    table.setStyle(TableStyle(style))
    return table


def _cards(report):
    a = report['assessment']
    cards = []
    if a.eu_ai_act_class:
        cards.append(('EU AI Act class', a.eu_ai_act_class, '%s\n%s' % (a.eu_legal_basis or '', a.eu_applies_from or ''),
                      'navy'))
    cards.append(('Risk tier (model)' if a.ml_risk_tier else 'Risk tier (formula)', a.risk_tier.title(), '',
                  report['tier_colour']))
    cards.append(('Conformity gap', '%.1f%%' % a.violation_probability, 'readiness against the rules',
                  report['gap_colour']))
    cards.append(('Rules fired', '%d of %d' % (len(report['fired']), report['rule_total']), '', 'navy'))
    row = []
    for label, value, note, colour in cards:
        size = 14 if len(value) <= 13 else 9.5
        style = ParagraphStyle('value', CENTRE, fontName='Helvetica-Bold', fontSize=size, leading=size + 4,
                               textColor=COLOURS[colour])
        row.append([_text(label, CENTRE), _text(value, style), _text(note.strip(), CENTRE)])
    table = Table([row], colWidths=[WIDTH / len(row)] * len(row))
    table.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.7, COLOURS['line']), ('INNERGRID', (0, 0), (-1, -1), 0.7, COLOURS['line']),
        ('BACKGROUND', (0, 0), (-1, -1), COLOURS['surface']), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 8), ('BOTTOMPADDING', (0, 0), (-1, -1), 8)]))
    return table


def _driver_chart(drivers):
    row, middle, half = 15, WIDTH * 0.66, WIDTH * 0.25
    height = row * len(drivers)
    chart = Drawing(WIDTH, height)
    chart.add(Line(middle, 0, middle, height, strokeColor=COLOURS['line']))
    for number, item in enumerate(drivers):
        y = height - row * (number + 1) + 4
        length = half * item['width'] / 100
        supports = item['supports']
        chart.add(String(0, y, _plain('%s = %s' % (item['feature'], item['value'])), fontName='Helvetica', fontSize=8))
        chart.add(Rect(middle if supports else middle - length, y - 1, length, 8, strokeColor=None,
                       fillColor=COLOURS['blue' if supports else 'amber']))
        x = middle + length + 3 if supports else middle - length - 3
        chart.add(String(x, y, '%+.3f' % item['contribution'], fontName='Helvetica', fontSize=7,
                         textAnchor='start' if supports else 'end'))
    return chart


def _bar(value, colour):
    drawing = Drawing(120, 8)
    drawing.add(Rect(0, 0, 120, 6, strokeColor=None, fillColor=COLOURS['line']))
    drawing.add(Rect(0, 0, 1.2 * value, 6, strokeColor=None, fillColor=COLOURS[colour]))
    return drawing


def build_pdf(report, include_trace=True):
    a = report['assessment']
    parts = [_text(a.system_name, TITLE)]
    facts = [report['domain'], a.created_at.strftime('%d %b %Y %H:%M UTC'), 'Report %s' % a.pk]
    if a.source_file_name:
        facts.append('Log: %s (%s lines)' % (a.source_file_name, a.source_line_count))
    if report['legacy']:
        facts.append('Legacy assessment')
    if report['refined_from']:
        facts.append('Refines report %s' % report['refined_from'])
    status_style = ParagraphStyle('status', BODY, fontName='Helvetica-Bold', fontSize=11, leading=15, borderPadding=7,
                                  textColor=colors.white, backColor=COLOURS[report['status']['colour']],
                                  spaceBefore=12, spaceAfter=14)
    parts += [_text('  |  '.join(facts), SMALL), _text(report['status']['label'], status_style), _cards(report),
              Spacer(1, 5)]
    if report['class_uncertain']:
        parts.append(_text('EU AI Act class assumed: nothing in the log pointed to a high-risk use. Check this yourself.', SMALL))
    if report['estimate_warning']:
        parts += [_strong(report['estimate_warning']), Spacer(1, 4)]
    baseline = a.baseline_formula_tier or a.risk_tier
    parts.append(_text(
        'Baseline formula: %s (score %.1f). The tier is the overall risk level; the conformity gap is the readiness '
        'against the rules. They measure different things.' % (baseline.title(), a.risk_score), SMALL))
    if report['probabilities']:
        parts.append(_text('Tier probabilities: ' + ', '.join(
            '%s %.1f%%' % (p['tier'], p['percent']) for p in report['probabilities']), SMALL))

    parts += [_text('Summary', HEADING), _text(report['summary'])]
    if a.use_case:
        parts += [Spacer(1, 3), _strong('Use case:', a.use_case)]
    if a.policy_context:
        parts.append(_strong('Policy context:', a.policy_context))

    if report['profile']:
        parts += [_text('System profile', HEADING), _table(
            [[_strong('Question'), _strong('Value'), _strong('Basis'), _strong('Evidence')]] + [
                [_text(p['label']), _text(p['value'] or 'Unknown'), _text(p['basis']), _text(p['evidence'], SMALL)]
                for p in report['profile']], (.28, .3, .14, .28))]

    parts.append(_text('Rules fired', HEADING))
    if report['fired']:
        parts.append(_table([[_strong('Article'), _strong('Rule'), _strong('Weight')]] + [
            [_text(r['article_label']), [_strong(r['title']), _text(r['text']), _text(r['code'], SMALL)],
             _text(r['weight'])] for r in report['fired']], (.14, .74, .12)))
    else:
        parts.append(_text('No rule fired.'))
    parts += [Spacer(1, 4), _text('Passed: ' + (', '.join(
        '%s (%s)' % (r['title'], r['article_label']) for r in report['passed']) or 'none'), SMALL)]

    if report['drivers']:
        parts.append(KeepTogether([
            _text('Why this result (SHAP)', HEADING), _driver_chart(report['drivers']),
            _text('Right: supports the predicted tier "%s". Left: speaks against it. Method: %s.' % (
                report['driver_tier'], report['driver_method']), SMALL)]))
    elif report['legacy_drivers']:
        parts += [_text('Drivers: value x weight (legacy)', HEADING), _table(
            [[_strong('Feature'), _strong('Value'), _strong('Impact')]] + [
                [_text(i.get('feature')), _text(i.get('value')), _text(i.get('impact'))]
                for i in report['legacy_drivers']], (.6, .2, .2))]

    parts += [_text('Governance indicators', HEADING), _table(
        [[_strong('Indicator'), _strong('0 - 100'), '', _strong('Basis')]] + [
            [_text(i['label']), _bar(i['value'], 'amber' if i['flagged'] else 'blue'), _text(i['value']),
             _text(i['basis']['label'])] for i in report['indicators']], (.36, .3, .1, .24)),
        _text('Orange bars are read by a rule that fired.', SMALL)]

    if report['quality']:
        q = report['quality']
        parts += [_text('Data quality', HEADING), _text(
            'Lines read: %s. Decisions used: %s. Overrides merged: %s. Model updates: %s.' % (
                q.get('lines_read'), q.get('decisions'), q.get('overrides_merged'), q.get('model_updates'))), _table(
            [[_text(r['label']), _text(r['count'])] for r in report['repairs']], (.8, .2), header=False)]
    if report['warnings']:
        parts.append(_text('Estimated or missing inputs', HEADING))
        parts += [_strong(w['label'] + ':', w['reason']) for w in report['warnings']]
    if report['trace'] and include_trace:
        parts += [_text('Agent activity', HEADING), _table(
            [[_strong('Time (UTC)'), _strong('Agent'), _strong('Decision and reason')]] + [
                [_text(t['time']), [_text(t['agent']), _text(t['step'], SMALL)],
                 [_strong(t['decision']), _text(t['reason'], SMALL)]] for t in report['trace']], (.14, .24, .62))]
    parts += [Spacer(1, 12), _text(
        'The conformity gap describes readiness, not a legal violation: high-risk obligations apply from 2 Dec 2027 '
        '(Annex III) and 2 Aug 2028 (Annex I). Models were trained on synthetic data; thresholds, weights and the class '
        'assignment are assumptions that need expert review.', SMALL)]

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont('Helvetica', 7.5)
        canvas.setFillColor(COLOURS['muted'])
        canvas.drawString(18 * mm, 10 * mm, 'Agentic AI Risk Governance')
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, 'Page %d' % document.page)
        canvas.restoreState()

    buffer = io.BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                      bottomMargin=18 * mm, title=_plain('Governance report: ' + a.system_name),
                      author='Agentic AI Risk Governance').build(parts, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
