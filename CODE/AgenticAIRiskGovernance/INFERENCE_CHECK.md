# Inference check

How well does the Assessment Agent guess a system's profile from the log alone? Each of the 15 demo systems was run without a
profile, and the result was compared with its reference profile. Create this file again with `python manage.py check_inference`.

The systems and the reference answers are fictional, and 15 systems are too few to predict how well the keywords work on real logs.

## Agreement per field

| Field | Agreement | Rate |
|---|---|---|
| domain | 15 of 15 | 100% |
| impact_area | 12 of 15 | 80% |
| annex_iii_area | 13 of 15 | 87% |
| annex_i_route | 15 of 15 | 100% |
| interacts_with_people_art50 | 14 of 15 | 93% |
| prohibited_practice_art5 | 15 of 15 | 100% |

- Art. 5 is always assumed to be "no", and all 15 references say "no". Its rate says nothing about detection.
- For Annex III the point number is compared, not the letter, because the emergency triage reference has no letter.
- The impact assessment status, 6 documentation and 5 security answers are never inferred, so they are not scored.
- Mismatches were left as they are. Adding words until all 15 agree would only fit the keywords to these examples.

## Upload only against with profile

| System | Gap, upload only | Gap, with profile | Class, upload only | Class, with profile | Tier, upload only | Tier, with profile |
|---|---|---|---|---|---|---|
| NGH-AI-001 xray-triage | 54.98% | 54.98% | High-risk | High-risk | high | unacceptable |
| NGH-AI-002 ed-priority-scorer | 24.97% | 54.98% | Minimal | High-risk | high | unacceptable |
| NGH-AI-003 appt-scheduler | 76.85% | 88.08% | Minimal | Limited (transparency obligations) | minimal | minimal |
| NGH-AI-004 sepsis-warning | 86.99% | 86.99% | High-risk | High-risk | unacceptable | unacceptable |
| NGH-AI-005 health-faq-bot | 25.92% | 43.78% | Limited (transparency obligations) | Limited (transparency obligations) | minimal | minimal |
| BCU-AI-001 loan-agent | 89.09% | 89.09% | High-risk | High-risk | high | high |
| BCU-AI-002 fraud-monitor | 53.74% | 53.74% | Minimal | Minimal | high | high |
| BCU-AI-003 aml-triage | 24.97% | 24.97% | Minimal | Minimal | high | high |
| BCU-AI-004 support-chatbot | 53.74% | 72.11% | Limited (transparency obligations) | Limited (transparency obligations) | minimal | minimal |
| BCU-AI-005 credit-limit | 25.92% | 46.26% | High-risk | High-risk | limited | limited |
| MMS-AI-001 lane-assist | 81.00% | 81.00% | High-risk | High-risk | high | high |
| MMS-AI-002 warehouse-robots | 81.00% | 81.00% | High-risk | High-risk | limited | limited |
| MMS-AI-003 traffic-optimiser | 90.02% | 90.02% | Minimal | High-risk | limited | limited |
| MMS-AI-004 fleet-maintenance | 11.92% | 11.92% | Minimal | Minimal | minimal | minimal |
| MMS-AI-005 passenger-bot | 53.74% | 72.11% | Limited (transparency obligations) | Limited (transparency obligations) | minimal | minimal |

## All comparisons

| System | Field | Inferred | Reference | Result |
|---|---|---|---|---|
| NGH-AI-001 xray-triage | domain | healthcare (inferred) | Healthcare | match |
| NGH-AI-001 xray-triage | impact_area | Health (inferred) | Health | match |
| NGH-AI-001 xray-triage | annex_iii_area | none (assumed) | none | match |
| NGH-AI-001 xray-triage | annex_i_route | Annex I route: medical device software (demo assumption) (inferred) | Annex I route: medical device software (demo assumption) | match |
| NGH-AI-001 xray-triage | interacts_with_people_art50 | no (assumed) | no | match |
| NGH-AI-001 xray-triage | prohibited_practice_art5 | no (assumed) | no | match |
| NGH-AI-002 ed-priority-scorer | domain | healthcare (inferred) | Healthcare | match |
| NGH-AI-002 ed-priority-scorer | impact_area | - (not_provided) | Health | **mismatch** |
| NGH-AI-002 ed-priority-scorer | annex_iii_area | none (assumed) | Annex III point 5: emergency healthcare patient triage (demo assumption) | **mismatch** |
| NGH-AI-002 ed-priority-scorer | annex_i_route | none (assumed) | none | match |
| NGH-AI-002 ed-priority-scorer | interacts_with_people_art50 | no (assumed) | no | match |
| NGH-AI-002 ed-priority-scorer | prohibited_practice_art5 | no (assumed) | no | match |
| NGH-AI-003 appt-scheduler | domain | healthcare (inferred) | Healthcare | match |
| NGH-AI-003 appt-scheduler | impact_area | Convenience (inferred) | Convenience | match |
| NGH-AI-003 appt-scheduler | annex_iii_area | none (assumed) | none | match |
| NGH-AI-003 appt-scheduler | annex_i_route | none (assumed) | none | match |
| NGH-AI-003 appt-scheduler | interacts_with_people_art50 | no (assumed) | yes | **mismatch** |
| NGH-AI-003 appt-scheduler | prohibited_practice_art5 | no (assumed) | no | match |
| NGH-AI-004 sepsis-warning | domain | healthcare (inferred) | Healthcare | match |
| NGH-AI-004 sepsis-warning | impact_area | Health (inferred) | Health | match |
| NGH-AI-004 sepsis-warning | annex_iii_area | none (assumed) | none | match |
| NGH-AI-004 sepsis-warning | annex_i_route | Annex I route: medical device software (demo assumption) (inferred) | Annex I route: medical device software (demo assumption) | match |
| NGH-AI-004 sepsis-warning | interacts_with_people_art50 | no (assumed) | no | match |
| NGH-AI-004 sepsis-warning | prohibited_practice_art5 | no (assumed) | no | match |
| NGH-AI-005 health-faq-bot | domain | healthcare (inferred) | Healthcare | match |
| NGH-AI-005 health-faq-bot | impact_area | Convenience (inferred) | Convenience | match |
| NGH-AI-005 health-faq-bot | annex_iii_area | none (assumed) | none | match |
| NGH-AI-005 health-faq-bot | annex_i_route | none (assumed) | none | match |
| NGH-AI-005 health-faq-bot | interacts_with_people_art50 | yes (inferred) | yes | match |
| NGH-AI-005 health-faq-bot | prohibited_practice_art5 | no (assumed) | no | match |
| BCU-AI-001 loan-agent | domain | finance (inferred) | Finance | match |
| BCU-AI-001 loan-agent | impact_area | Financial (inferred) | Financial | match |
| BCU-AI-001 loan-agent | annex_iii_area | Annex III point 5(b): creditworthiness evaluation (demo assumption) (inferred) | Annex III point 5(b): creditworthiness evaluation of natural persons (demo assumption) | match |
| BCU-AI-001 loan-agent | annex_i_route | none (assumed) | none | match |
| BCU-AI-001 loan-agent | interacts_with_people_art50 | no (assumed) | no | match |
| BCU-AI-001 loan-agent | prohibited_practice_art5 | no (assumed) | no | match |
| BCU-AI-002 fraud-monitor | domain | finance (inferred) | Finance | match |
| BCU-AI-002 fraud-monitor | impact_area | Financial (inferred) | Financial | match |
| BCU-AI-002 fraud-monitor | annex_iii_area | none (assumed) | none | match |
| BCU-AI-002 fraud-monitor | annex_i_route | none (assumed) | none | match |
| BCU-AI-002 fraud-monitor | interacts_with_people_art50 | no (assumed) | no | match |
| BCU-AI-002 fraud-monitor | prohibited_practice_art5 | no (assumed) | no | match |
| BCU-AI-003 aml-triage | domain | finance (inferred) | Finance | match |
| BCU-AI-003 aml-triage | impact_area | Financial (inferred) | Financial | match |
| BCU-AI-003 aml-triage | annex_iii_area | none (assumed) | none | match |
| BCU-AI-003 aml-triage | annex_i_route | none (assumed) | none | match |
| BCU-AI-003 aml-triage | interacts_with_people_art50 | no (assumed) | no | match |
| BCU-AI-003 aml-triage | prohibited_practice_art5 | no (assumed) | no | match |
| BCU-AI-004 support-chatbot | domain | finance (inferred) | Finance | match |
| BCU-AI-004 support-chatbot | impact_area | Convenience (inferred) | Convenience | match |
| BCU-AI-004 support-chatbot | annex_iii_area | none (assumed) | none | match |
| BCU-AI-004 support-chatbot | annex_i_route | none (assumed) | none | match |
| BCU-AI-004 support-chatbot | interacts_with_people_art50 | yes (inferred) | yes | match |
| BCU-AI-004 support-chatbot | prohibited_practice_art5 | no (assumed) | no | match |
| BCU-AI-005 credit-limit | domain | finance (inferred) | Finance | match |
| BCU-AI-005 credit-limit | impact_area | Financial (inferred) | Financial | match |
| BCU-AI-005 credit-limit | annex_iii_area | Annex III point 5(b): creditworthiness evaluation (demo assumption) (inferred) | Annex III point 5(b): creditworthiness evaluation of natural persons (demo assumption) | match |
| BCU-AI-005 credit-limit | annex_i_route | none (assumed) | none | match |
| BCU-AI-005 credit-limit | interacts_with_people_art50 | no (assumed) | no | match |
| BCU-AI-005 credit-limit | prohibited_practice_art5 | no (assumed) | no | match |
| MMS-AI-001 lane-assist | domain | autonomous (inferred) | Autonomous systems | match |
| MMS-AI-001 lane-assist | impact_area | Physical safety (inferred) | Physical safety | match |
| MMS-AI-001 lane-assist | annex_iii_area | none (assumed) | none | match |
| MMS-AI-001 lane-assist | annex_i_route | Annex I route: motor vehicle type-approval (demo assumption) (inferred) | Annex I route: motor vehicle type-approval (demo assumption) | match |
| MMS-AI-001 lane-assist | interacts_with_people_art50 | no (assumed) | no | match |
| MMS-AI-001 lane-assist | prohibited_practice_art5 | no (assumed) | no | match |
| MMS-AI-002 warehouse-robots | domain | autonomous (inferred) | Autonomous systems | match |
| MMS-AI-002 warehouse-robots | impact_area | Physical safety (inferred) | Physical safety | match |
| MMS-AI-002 warehouse-robots | annex_iii_area | none (assumed) | none | match |
| MMS-AI-002 warehouse-robots | annex_i_route | Annex I route: machinery (demo assumption) (inferred) | Annex I route: machinery (demo assumption) | match |
| MMS-AI-002 warehouse-robots | interacts_with_people_art50 | no (assumed) | no | match |
| MMS-AI-002 warehouse-robots | prohibited_practice_art5 | no (assumed) | no | match |
| MMS-AI-003 traffic-optimiser | domain | autonomous (inferred) | Autonomous systems | match |
| MMS-AI-003 traffic-optimiser | impact_area | Physical safety (inferred) | Physical safety | match |
| MMS-AI-003 traffic-optimiser | annex_iii_area | none (assumed) | Annex III point 2: road traffic management as a safety component (demo assumption) | **mismatch** |
| MMS-AI-003 traffic-optimiser | annex_i_route | none (assumed) | none | match |
| MMS-AI-003 traffic-optimiser | interacts_with_people_art50 | no (assumed) | no | match |
| MMS-AI-003 traffic-optimiser | prohibited_practice_art5 | no (assumed) | no | match |
| MMS-AI-004 fleet-maintenance | domain | autonomous (inferred) | Autonomous systems | match |
| MMS-AI-004 fleet-maintenance | impact_area | Convenience (inferred) | Financial | **mismatch** |
| MMS-AI-004 fleet-maintenance | annex_iii_area | none (assumed) | none | match |
| MMS-AI-004 fleet-maintenance | annex_i_route | none (assumed) | none | match |
| MMS-AI-004 fleet-maintenance | interacts_with_people_art50 | no (assumed) | no | match |
| MMS-AI-004 fleet-maintenance | prohibited_practice_art5 | no (assumed) | no | match |
| MMS-AI-005 passenger-bot | domain | autonomous (inferred) | Autonomous systems | match |
| MMS-AI-005 passenger-bot | impact_area | - (not_provided) | Convenience | **mismatch** |
| MMS-AI-005 passenger-bot | annex_iii_area | none (assumed) | none | match |
| MMS-AI-005 passenger-bot | annex_i_route | none (assumed) | none | match |
| MMS-AI-005 passenger-bot | interacts_with_people_art50 | yes (inferred) | yes | match |
| MMS-AI-005 passenger-bot | prohibited_practice_art5 | no (assumed) | no | match |
