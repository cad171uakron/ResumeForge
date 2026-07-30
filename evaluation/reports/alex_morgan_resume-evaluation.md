# ResumeForge evidence-grounded evaluation

Generated: 2026-07-30T18:52:05.295588+00:00

Evaluation subject: **alex_morgan_resume.docx**. Synthetic Alex Morgan fixture; this is not an actual user resume.

## Metrics

| Metric | Result |
|---|---:|
| Requirement extraction accuracy | 100.00% |
| Evidence attribution accuracy | 100.00% |
| Unsupported-claim rejection rate | 100.00% |
| False strong-match rate | 0.00% |
| DOCX generation success rate | 100.00% |
| Office visual-audit success rate | 100.00% |
| Average processing time | 281.03 ms |
| Generated claims with valid supporting evidence | 100.00% |

The claim-evidence target is 100%. Unsupported proposals must be rejected before display, never averaged into an acceptable error rate.

## Role review

| Role | Extract | Attribute | Claims | DOCX | Pages | Qualitative |
|---|---:|---:|---:|---:|---:|---:|
| Help Desk Analyst | 100.00% | 100.00% | 100.00% | pass | 1 | 6/6 |
| Software Engineer | 100.00% | 100.00% | 100.00% | pass | 1 | 6/6 |
| Data Analyst | 100.00% | 100.00% | 100.00% | pass | 1 | 6/6 |
| BI Analyst | 100.00% | 100.00% | 100.00% | pass | 1 | 6/6 |
| Junior Data Engineer | 100.00% | 100.00% | 100.00% | pass | 1 | 6/6 |
| IT Systems Analyst | 100.00% | 100.00% | 100.00% | pass | 1 | 6/6 |
| Operations Analyst | 100.00% | 100.00% | 100.00% | pass | 1 | 6/6 |
| Full-Stack Developer | 100.00% | 100.00% | 100.00% | pass | 1 | 6/6 |
| Cybersecurity Analyst | 100.00% | 100.00% | 100.00% | pass | 1 | 6/6 |
| Technical Support Engineer | 100.00% | 100.00% | 100.00% | pass | 1 | 6/6 |

### Help Desk Analyst

Processing: 217.45 ms; coverage score: 8.

| Manual check | Result | Detail |
|---|---:|---|
| Correct projects | pass | Projects: none |
| Correct experience emphasis | pass | Top bullets: Presented findings through stakeholder communication with operations and finance teams. |
| Irrelevant content removed | pass | Retained: none |
| Truthful context | pass | Every displayed rewrite passed evidence validation. |
| Readability/pages | pass | Actual 1 page(s) in Microsoft Word 16.0.20228.20110; issues: none; empty experience entries: none; 70 words. |
| Terminology coverage | pass | Missed: none |

Missed annotated requirements: none

Requirements still uncovered: Microsoft 365, Windows, Problem Solving, Active Directory, ServiceNow, Technical Support, Provide service desk support and triage end-user incidents, Troubleshoot Windows and Microsoft 365 access issues, Document resolutions and ticket status in ServiceNow, 1+ years of technical support experience, PowerShell

Generated-change trace:

- **professional_summary**
  - Original: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.
  - Proposed: 
  - Supported by: Professional Summary: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.
  - Matched requirement: none
  - Unmatched/removal basis: No strong contextual target-role skill match qualified the existing summary for inclusion.
- **experience_bullet**
  - Original: Presented findings through stakeholder communication with operations and finance teams.
  - Proposed: Presented findings through stakeholder communication with operations and finance teams.
  - Supported by: Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: Communication
- **experience_bullet**
  - Original: Documented reporting definitions with warehouse supervisors.
  - Proposed: Documented reporting definitions with warehouse supervisors.
  - Supported by: Blue Oak Logistics: Documented reporting definitions with warehouse supervisors.
  - Matched requirement: none
  - Unmatched/removal basis: Retained as a truthful contextual fallback because no generated match selected another bullet for this experience entry; it is not claimed as job support.
- **experience_bullet**
  - Original: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Proposed: 
  - Supported by: Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **experience_bullet**
  - Original: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Proposed: 
  - Supported by: Data Analyst: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **experience_bullet**
  - Original: Created Tableau dashboards for service-level and backlog trends.
  - Proposed: 
  - Supported by: Data Analyst: Created Tableau dashboards for service-level and backlog trends.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **experience_bullet**
  - Original: Maintained Excel scorecards and reconciled monthly shipment data.
  - Proposed: 
  - Supported by: Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **project_selection_ordering**
  - Original: Inventory Forecasting Project
  - Proposed: 
  - Supported by: Inventory Forecasting Project: Inventory Forecasting Project
  - Matched requirement: none
  - Unmatched/removal basis: Projects omitted from selected_project_ids were not cited by a generated strong or partial requirement match.

### Software Engineer

Processing: 281.64 ms; coverage score: 13.

| Manual check | Result | Detail |
|---|---:|---|
| Correct projects | pass | Projects: Inventory Forecasting Project |
| Correct experience emphasis | pass | Top bullets: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.; Presented findings through stakeholder communication with operations and finance teams. |
| Irrelevant content removed | pass | Retained: none |
| Truthful context | pass | Every displayed rewrite passed evidence validation. |
| Readability/pages | pass | Actual 1 page(s) in Microsoft Word 16.0.20228.20110; issues: none; empty experience entries: none; 114 words. |
| Terminology coverage | pass | Missed: none |

Missed annotated requirements: none

Requirements still uncovered: Problem Solving, Agile, CI/CD, Docker, Git, REST APIs, Testing, Write unit tests and participate in Agile code reviews, Maintain continuous integration and delivery workflows, Company: Lattice Harbor Labs (synthetic), Maintain continuous integration and delivery workflows, JavaScript

Generated-change trace:

- **professional_summary**
  - Original: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.
  - Proposed: Professional with verified experience in Python.
  - Supported by: Data Analyst: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Matched requirement: Python
- **skills_ordering**
  - Original: SQL, Python, Tableau, Excel, PostgreSQL, data-quality checks, stakeholder communication
  - Proposed: Python, SQL, Tableau, Excel, PostgreSQL, data-quality checks, stakeholder communication
  - Supported by: Professional Summary: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.; Data Analyst: Created Tableau dashboards for service-level and backlog trends.; Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.; Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: Python
- **experience_bullet**
  - Original: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Proposed: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Supported by: Data Analyst: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Matched requirement: Python, Develop Python services and RESTful APIs for internal products
- **experience_bullet**
  - Original: Presented findings through stakeholder communication with operations and finance teams.
  - Proposed: Presented findings through stakeholder communication with operations and finance teams.
  - Supported by: Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: Collaboration
- **experience_bullet**
  - Original: Documented reporting definitions with warehouse supervisors.
  - Proposed: Documented reporting definitions with warehouse supervisors.
  - Supported by: Blue Oak Logistics: Documented reporting definitions with warehouse supervisors.
  - Matched requirement: none
  - Unmatched/removal basis: Retained as a truthful contextual fallback because no generated match selected another bullet for this experience entry; it is not claimed as job support.
- **experience_bullet**
  - Original: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Proposed: 
  - Supported by: Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **experience_bullet**
  - Original: Created Tableau dashboards for service-level and backlog trends.
  - Proposed: 
  - Supported by: Data Analyst: Created Tableau dashboards for service-level and backlog trends.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **experience_bullet**
  - Original: Maintained Excel scorecards and reconciled monthly shipment data.
  - Proposed: 
  - Supported by: Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.

### Data Analyst

Processing: 268.97 ms; coverage score: 67.

| Manual check | Result | Detail |
|---|---:|---|
| Correct projects | pass | Projects: Inventory Forecasting Project |
| Correct experience emphasis | pass | Top bullets: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.; Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Created Tableau dashboards for service-level and backlog trends. |
| Irrelevant content removed | pass | Retained: none |
| Truthful context | pass | Every displayed rewrite passed evidence validation. |
| Readability/pages | pass | Actual 1 page(s) in Microsoft Word 16.0.20228.20110; issues: none; empty experience entries: none; 141 words. |
| Terminology coverage | pass | Missed: none |

Missed annotated requirements: none

Requirements still uncovered: Attention to Detail, Analyze operational data and communicate findings to business partners

Generated-change trace:

- **professional_summary**
  - Original: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.
  - Proposed: Professional with verified experience in Excel, Python, SQL, Tableau, and Data Visualization.
  - Supported by: Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.; Data Analyst: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.; Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Data Analyst: Created Tableau dashboards for service-level and backlog trends.
  - Matched requirement: Excel, Python, SQL, Tableau, Data Visualization
- **skills_ordering**
  - Original: SQL, Python, Tableau, Excel, PostgreSQL, data-quality checks, stakeholder communication
  - Proposed: Python, SQL, Tableau, Excel, PostgreSQL, data-quality checks, stakeholder communication
  - Supported by: Professional Summary: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.; Data Analyst: Created Tableau dashboards for service-level and backlog trends.; Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.; Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: Python, SQL, Tableau, Excel, PostgreSQL
- **experience_bullet**
  - Original: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Proposed: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Supported by: Data Analyst: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Matched requirement: Python, Data Analysis, Write SQL queries and use Python for repeatable data-quality analysis
- **experience_bullet**
  - Original: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Proposed: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Supported by: Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Matched requirement: SQL, Write SQL queries and use Python for repeatable data-quality analysis, PostgreSQL
- **experience_bullet**
  - Original: Created Tableau dashboards for service-level and backlog trends.
  - Proposed: Created Tableau dashboards for service-level and backlog trends.
  - Supported by: Data Analyst: Created Tableau dashboards for service-level and backlog trends.
  - Matched requirement: Tableau, Data Visualization, Build Tableau dashboards that visualize service-level KPIs
- **experience_bullet**
  - Original: Presented findings through stakeholder communication with operations and finance teams.
  - Proposed: Presented findings through stakeholder communication with operations and finance teams.
  - Supported by: Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: Communication, Stakeholder Management
- **experience_bullet**
  - Original: Maintained Excel scorecards and reconciled monthly shipment data.
  - Proposed: Maintained Excel scorecards and reconciled monthly shipment data.
  - Supported by: Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.
  - Matched requirement: Excel
- **experience_bullet**
  - Original: Documented reporting definitions with warehouse supervisors.
  - Proposed: 
  - Supported by: Blue Oak Logistics: Documented reporting definitions with warehouse supervisors.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.

### BI Analyst

Processing: 245.40 ms; coverage score: 50.

| Manual check | Result | Detail |
|---|---:|---|
| Correct projects | pass | Projects: none |
| Correct experience emphasis | pass | Top bullets: Presented findings through stakeholder communication with operations and finance teams.; Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Created Tableau dashboards for service-level and backlog trends. |
| Irrelevant content removed | pass | Retained: none |
| Truthful context | pass | Every displayed rewrite passed evidence validation. |
| Readability/pages | pass | Actual 1 page(s) in Microsoft Word 16.0.20228.20110; issues: none; empty experience entries: none; 101 words. |
| Terminology coverage | pass | Missed: none |

Missed annotated requirements: none

Requirements still uncovered: DAX, Power BI, Translate stakeholder needs into KPI definitions and reporting solutions, Company: Copperline Manufacturing (synthetic)

Generated-change trace:

- **professional_summary**
  - Original: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.
  - Proposed: Professional with verified experience in SQL, Data Visualization, and Tableau.
  - Supported by: Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Data Analyst: Created Tableau dashboards for service-level and backlog trends.
  - Matched requirement: SQL, Data Visualization, Tableau
- **skills_ordering**
  - Original: SQL, Python, Tableau, Excel, PostgreSQL, data-quality checks, stakeholder communication
  - Proposed: SQL, Tableau, Python, Excel, PostgreSQL, data-quality checks, stakeholder communication
  - Supported by: Professional Summary: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.; Data Analyst: Created Tableau dashboards for service-level and backlog trends.; Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.; Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: SQL, Tableau
- **experience_bullet**
  - Original: Presented findings through stakeholder communication with operations and finance teams.
  - Proposed: Presented findings through stakeholder communication with operations and finance teams.
  - Supported by: Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: Strong stakeholder management and communication skills, Communication, Stakeholder Management
- **experience_bullet**
  - Original: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Proposed: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Supported by: Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Matched requirement: SQL
- **experience_bullet**
  - Original: Created Tableau dashboards for service-level and backlog trends.
  - Proposed: Created Tableau dashboards for service-level and backlog trends.
  - Supported by: Data Analyst: Created Tableau dashboards for service-level and backlog trends.
  - Matched requirement: Data Visualization, Develop dashboards that communicate operational and financial performance, Tableau
- **experience_bullet**
  - Original: Documented reporting definitions with warehouse supervisors.
  - Proposed: Documented reporting definitions with warehouse supervisors.
  - Supported by: Blue Oak Logistics: Documented reporting definitions with warehouse supervisors.
  - Matched requirement: Validate reporting data and document metric definitions
- **experience_bullet**
  - Original: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Proposed: 
  - Supported by: Data Analyst: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **experience_bullet**
  - Original: Maintained Excel scorecards and reconciled monthly shipment data.
  - Proposed: 
  - Supported by: Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **project_selection_ordering**
  - Original: Inventory Forecasting Project
  - Proposed: 
  - Supported by: Inventory Forecasting Project: Inventory Forecasting Project
  - Matched requirement: none
  - Unmatched/removal basis: Projects omitted from selected_project_ids were not cited by a generated strong or partial requirement match.

### Junior Data Engineer

Processing: 285.92 ms; coverage score: 50.

| Manual check | Result | Detail |
|---|---:|---|
| Correct projects | pass | Projects: Inventory Forecasting Project |
| Correct experience emphasis | pass | Top bullets: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.; Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Presented findings through stakeholder communication with operations and finance teams. |
| Irrelevant content removed | pass | Retained: none |
| Truthful context | pass | Every displayed rewrite passed evidence validation. |
| Readability/pages | pass | Actual 1 page(s) in Microsoft Word 16.0.20228.20110; issues: none; empty experience entries: none; 129 words. |
| Terminology coverage | pass | Missed: none |

Missed annotated requirements: none

Requirements still uncovered: Problem Solving, Transform operational data for analytics consumers, AWS, Docker

Generated-change trace:

- **professional_summary**
  - Original: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.
  - Proposed: Professional with verified experience in Pandas, PostgreSQL, Python, and SQL.
  - Supported by: Inventory Forecasting Project: Inventory Forecasting Project; Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Data Analyst: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Matched requirement: Pandas, PostgreSQL, Python, SQL
- **skills_ordering**
  - Original: SQL, Python, Tableau, Excel, PostgreSQL, data-quality checks, stakeholder communication
  - Proposed: Python, PostgreSQL, SQL, Tableau, Excel, data-quality checks, stakeholder communication
  - Supported by: Professional Summary: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.; Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Data Analyst: Created Tableau dashboards for service-level and backlog trends.; Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.; Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: Python, PostgreSQL, SQL
- **experience_bullet**
  - Original: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Proposed: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Supported by: Data Analyst: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Matched requirement: Python, ETL, Data Analysis, relational data modeling, Implement automated data-quality checks in Python
- **experience_bullet**
  - Original: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Proposed: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Supported by: Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Matched requirement: PostgreSQL, SQL
- **experience_bullet**
  - Original: Presented findings through stakeholder communication with operations and finance teams.
  - Proposed: Presented findings through stakeholder communication with operations and finance teams.
  - Supported by: Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: Collaboration
- **experience_bullet**
  - Original: Documented reporting definitions with warehouse supervisors.
  - Proposed: Documented reporting definitions with warehouse supervisors.
  - Supported by: Blue Oak Logistics: Documented reporting definitions with warehouse supervisors.
  - Matched requirement: none
  - Unmatched/removal basis: Retained as a truthful contextual fallback because no generated match selected another bullet for this experience entry; it is not claimed as job support.
- **experience_bullet**
  - Original: Created Tableau dashboards for service-level and backlog trends.
  - Proposed: 
  - Supported by: Data Analyst: Created Tableau dashboards for service-level and backlog trends.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **experience_bullet**
  - Original: Maintained Excel scorecards and reconciled monthly shipment data.
  - Proposed: 
  - Supported by: Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.

### IT Systems Analyst

Processing: 304.78 ms; coverage score: 31.

| Manual check | Result | Detail |
|---|---:|---|
| Correct projects | pass | Projects: none |
| Correct experience emphasis | pass | Top bullets: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Presented findings through stakeholder communication with operations and finance teams. |
| Irrelevant content removed | pass | Retained: none |
| Truthful context | pass | Every displayed rewrite passed evidence validation. |
| Readability/pages | pass | Actual 1 page(s) in Microsoft Word 16.0.20228.20110; issues: none; empty experience entries: none; 89 words. |
| Terminology coverage | pass | Missed: none |

Missed annotated requirements: none

Requirements still uncovered: Problem Solving, Active Directory, Jira, Microsoft 365, Windows, Gather business requirements and document system workflows, Analyze incidents and coordinate changes with technical stakeholders, Company: Maple Junction Utilities (synthetic), PowerShell

Generated-change trace:

- **professional_summary**
  - Original: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.
  - Proposed: Professional with verified experience in SQL.
  - Supported by: Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Matched requirement: SQL
- **experience_bullet**
  - Original: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Proposed: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Supported by: Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Matched requirement: SQL, Create SQL reports for system operations
- **experience_bullet**
  - Original: Presented findings through stakeholder communication with operations and finance teams.
  - Proposed: Presented findings through stakeholder communication with operations and finance teams.
  - Supported by: Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: Strong stakeholder management, communication, and problem-solving skills, Communication, Stakeholder Management
- **experience_bullet**
  - Original: Documented reporting definitions with warehouse supervisors.
  - Proposed: Documented reporting definitions with warehouse supervisors.
  - Supported by: Blue Oak Logistics: Documented reporting definitions with warehouse supervisors.
  - Matched requirement: none
  - Unmatched/removal basis: Retained as a truthful contextual fallback because no generated match selected another bullet for this experience entry; it is not claimed as job support.
- **experience_bullet**
  - Original: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Proposed: 
  - Supported by: Data Analyst: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **experience_bullet**
  - Original: Created Tableau dashboards for service-level and backlog trends.
  - Proposed: 
  - Supported by: Data Analyst: Created Tableau dashboards for service-level and backlog trends.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **experience_bullet**
  - Original: Maintained Excel scorecards and reconciled monthly shipment data.
  - Proposed: 
  - Supported by: Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **project_selection_ordering**
  - Original: Inventory Forecasting Project
  - Proposed: 
  - Supported by: Inventory Forecasting Project: Inventory Forecasting Project
  - Matched requirement: none
  - Unmatched/removal basis: Projects omitted from selected_project_ids were not cited by a generated strong or partial requirement match.

### Operations Analyst

Processing: 287.43 ms; coverage score: 66.

| Manual check | Result | Detail |
|---|---:|---|
| Correct projects | pass | Projects: Inventory Forecasting Project |
| Correct experience emphasis | pass | Top bullets: Maintained Excel scorecards and reconciled monthly shipment data.; Created Tableau dashboards for service-level and backlog trends.; Presented findings through stakeholder communication with operations and finance teams. |
| Irrelevant content removed | pass | Retained: none |
| Truthful context | pass | Every displayed rewrite passed evidence validation. |
| Readability/pages | pass | Actual 1 page(s) in Microsoft Word 16.0.20228.20110; issues: none; empty experience entries: none; 141 words. |
| Terminology coverage | pass | Missed: none |

Missed annotated requirements: none

Requirements still uncovered: Attention to Detail

Generated-change trace:

- **professional_summary**
  - Original: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.
  - Proposed: Professional with verified experience in Excel, SQL, Tableau, Data Visualization, and Python.
  - Supported by: Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.; Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Data Analyst: Created Tableau dashboards for service-level and backlog trends.; Data Analyst: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Matched requirement: Excel, SQL, Tableau, Data Visualization, Python
- **skills_ordering**
  - Original: SQL, Python, Tableau, Excel, PostgreSQL, data-quality checks, stakeholder communication
  - Proposed: Excel, Tableau, SQL, Python, PostgreSQL, data-quality checks, stakeholder communication
  - Supported by: Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.; Data Analyst: Created Tableau dashboards for service-level and backlog trends.; Professional Summary: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.; Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: Excel, Tableau, SQL, Python
- **experience_bullet**
  - Original: Maintained Excel scorecards and reconciled monthly shipment data.
  - Proposed: Maintained Excel scorecards and reconciled monthly shipment data.
  - Supported by: Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.
  - Matched requirement: Excel, Maintain Excel scorecards and reconcile monthly operations data
- **experience_bullet**
  - Original: Created Tableau dashboards for service-level and backlog trends.
  - Proposed: Created Tableau dashboards for service-level and backlog trends.
  - Supported by: Data Analyst: Created Tableau dashboards for service-level and backlog trends.
  - Matched requirement: Tableau, Data Visualization, Analyze service-level, backlog, and shipment performance, Build Tableau dashboards and present KPI findings to operations leaders
- **experience_bullet**
  - Original: Presented findings through stakeholder communication with operations and finance teams.
  - Proposed: Presented findings through stakeholder communication with operations and finance teams.
  - Supported by: Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: Strong communication, attention to detail, and stakeholder management, Communication, Stakeholder Management, Build Tableau dashboards and present KPI findings to operations leaders
- **experience_bullet**
  - Original: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Proposed: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Supported by: Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Matched requirement: SQL
- **experience_bullet**
  - Original: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Proposed: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Supported by: Data Analyst: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Matched requirement: Data Analysis, Python
- **experience_bullet**
  - Original: Documented reporting definitions with warehouse supervisors.
  - Proposed: 
  - Supported by: Blue Oak Logistics: Documented reporting definitions with warehouse supervisors.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.

### Full-Stack Developer

Processing: 330.90 ms; coverage score: 12.

| Manual check | Result | Detail |
|---|---:|---|
| Correct projects | pass | Projects: none |
| Correct experience emphasis | pass | Top bullets: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Presented findings through stakeholder communication with operations and finance teams. |
| Irrelevant content removed | pass | Retained: none |
| Truthful context | pass | Every displayed rewrite passed evidence validation. |
| Readability/pages | pass | Actual 1 page(s) in Microsoft Word 16.0.20228.20110; issues: none; empty experience entries: none; 89 words. |
| Terminology coverage | pass | Missed: none |

Missed annotated requirements: none

Requirements still uncovered: JavaScript, Node.js, React, REST APIs, TypeScript, Node, Problem Solving, CI/CD, CSS, Git, HTML, Testing, Build responsive web applications with React and TypeScript, Write automated tests and maintain CI/CD workflows, Write automated tests and maintain CI/CD workflows, Docker

Generated-change trace:

- **professional_summary**
  - Original: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.
  - Proposed: Professional with verified experience in PostgreSQL.
  - Supported by: Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Matched requirement: PostgreSQL
- **skills_ordering**
  - Original: SQL, Python, Tableau, Excel, PostgreSQL, data-quality checks, stakeholder communication
  - Proposed: PostgreSQL, SQL, Python, Tableau, Excel, data-quality checks, stakeholder communication
  - Supported by: Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Professional Summary: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.; Data Analyst: Created Tableau dashboards for service-level and backlog trends.; Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.; Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: PostgreSQL
- **experience_bullet**
  - Original: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Proposed: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Supported by: Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Matched requirement: PostgreSQL, Develop Node.js REST APIs backed by PostgreSQL, js REST APIs backed by PostgreSQL
- **experience_bullet**
  - Original: Presented findings through stakeholder communication with operations and finance teams.
  - Proposed: Presented findings through stakeholder communication with operations and finance teams.
  - Supported by: Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: Collaboration
- **experience_bullet**
  - Original: Documented reporting definitions with warehouse supervisors.
  - Proposed: Documented reporting definitions with warehouse supervisors.
  - Supported by: Blue Oak Logistics: Documented reporting definitions with warehouse supervisors.
  - Matched requirement: none
  - Unmatched/removal basis: Retained as a truthful contextual fallback because no generated match selected another bullet for this experience entry; it is not claimed as job support.
- **experience_bullet**
  - Original: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Proposed: 
  - Supported by: Data Analyst: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **experience_bullet**
  - Original: Created Tableau dashboards for service-level and backlog trends.
  - Proposed: 
  - Supported by: Data Analyst: Created Tableau dashboards for service-level and backlog trends.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **experience_bullet**
  - Original: Maintained Excel scorecards and reconciled monthly shipment data.
  - Proposed: 
  - Supported by: Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **project_selection_ordering**
  - Original: Inventory Forecasting Project
  - Proposed: 
  - Supported by: Inventory Forecasting Project: Inventory Forecasting Project
  - Matched requirement: none
  - Unmatched/removal basis: Projects omitted from selected_project_ids were not cited by a generated strong or partial requirement match.

### Cybersecurity Analyst

Processing: 267.43 ms; coverage score: 0.

| Manual check | Result | Detail |
|---|---:|---|
| Correct projects | pass | Projects: none |
| Correct experience emphasis | pass | Top bullets: none |
| Irrelevant content removed | pass | Retained: none |
| Truthful context | pass | Every displayed rewrite passed evidence validation. |
| Readability/pages | pass | Actual 1 page(s) in Microsoft Word 16.0.20228.20110; issues: none; empty experience entries: none; 70 words. |
| Terminology coverage | pass | Missed: none |

Missed annotated requirements: none

Requirements still uncovered: Linux, Windows, Problem Solving, Attention to Detail, Active Directory, PowerShell, SIEM, incident response, network security, Monitor security events and investigate potential incidents, Perform vulnerability assessments and document remediation plans, Support identity and access reviews for Windows and Linux systems, Company: Fairway Community Bank (synthetic), Support identity and access reviews for Windows and Linux systems

Generated-change trace:

- **professional_summary**
  - Original: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.
  - Proposed: 
  - Supported by: Professional Summary: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.
  - Matched requirement: none
  - Unmatched/removal basis: No strong contextual target-role skill match qualified the existing summary for inclusion.
- **experience_bullet**
  - Original: Presented findings through stakeholder communication with operations and finance teams.
  - Proposed: Presented findings through stakeholder communication with operations and finance teams.
  - Supported by: Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: none
  - Unmatched/removal basis: Retained as a truthful contextual fallback because no generated match selected another bullet for this experience entry; it is not claimed as job support.
- **experience_bullet**
  - Original: Documented reporting definitions with warehouse supervisors.
  - Proposed: Documented reporting definitions with warehouse supervisors.
  - Supported by: Blue Oak Logistics: Documented reporting definitions with warehouse supervisors.
  - Matched requirement: none
  - Unmatched/removal basis: Retained as a truthful contextual fallback because no generated match selected another bullet for this experience entry; it is not claimed as job support.
- **experience_bullet**
  - Original: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Proposed: 
  - Supported by: Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **experience_bullet**
  - Original: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Proposed: 
  - Supported by: Data Analyst: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **experience_bullet**
  - Original: Created Tableau dashboards for service-level and backlog trends.
  - Proposed: 
  - Supported by: Data Analyst: Created Tableau dashboards for service-level and backlog trends.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **experience_bullet**
  - Original: Maintained Excel scorecards and reconciled monthly shipment data.
  - Proposed: 
  - Supported by: Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **project_selection_ordering**
  - Original: Inventory Forecasting Project
  - Proposed: 
  - Supported by: Inventory Forecasting Project: Inventory Forecasting Project
  - Matched requirement: none
  - Unmatched/removal basis: Projects omitted from selected_project_ids were not cited by a generated strong or partial requirement match.

### Technical Support Engineer

Processing: 320.33 ms; coverage score: 29.

| Manual check | Result | Detail |
|---|---:|---|
| Correct projects | pass | Projects: Inventory Forecasting Project |
| Correct experience emphasis | pass | Top bullets: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Presented findings through stakeholder communication with operations and finance teams.; Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week. |
| Irrelevant content removed | pass | Retained: none |
| Truthful context | pass | Every displayed rewrite passed evidence validation. |
| Readability/pages | pass | Actual 1 page(s) in Microsoft Word 16.0.20228.20110; issues: none; empty experience entries: none; 127 words. |
| Terminology coverage | pass | Missed: none |

Missed annotated requirements: none

Requirements still uncovered: Technical Support, Problem Solving, Linux, REST APIs, ServiceNow, Troubleshoot SaaS product issues and reproduce customer-reported defects, Communicate resolution status to customers and engineering teams, Communicate resolution status to customers and engineering teams, 2+ years of technical support experience

Generated-change trace:

- **professional_summary**
  - Original: Data analyst with experience building SQL reporting workflows and Python data-quality checks for operations teams.
  - Proposed: Professional with verified experience in SQL and Python.
  - Supported by: Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.; Data Analyst: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Matched requirement: SQL, Python
- **experience_bullet**
  - Original: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Proposed: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Supported by: Data Analyst: Built PostgreSQL and SQL reporting workflows used by 18 operations managers.
  - Matched requirement: SQL, Use SQL to investigate data issues and document technical solutions
- **experience_bullet**
  - Original: Presented findings through stakeholder communication with operations and finance teams.
  - Proposed: Presented findings through stakeholder communication with operations and finance teams.
  - Supported by: Data Analyst: Presented findings through stakeholder communication with operations and finance teams.
  - Matched requirement: Communication, Collaboration
- **experience_bullet**
  - Original: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Proposed: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Supported by: Data Analyst: Automated weekly data-quality checks in Python, reducing manual review time by 6 hours per week.
  - Matched requirement: Python
- **experience_bullet**
  - Original: Documented reporting definitions with warehouse supervisors.
  - Proposed: Documented reporting definitions with warehouse supervisors.
  - Supported by: Blue Oak Logistics: Documented reporting definitions with warehouse supervisors.
  - Matched requirement: none
  - Unmatched/removal basis: Retained as a truthful contextual fallback because no generated match selected another bullet for this experience entry; it is not claimed as job support.
- **experience_bullet**
  - Original: Created Tableau dashboards for service-level and backlog trends.
  - Proposed: 
  - Supported by: Data Analyst: Created Tableau dashboards for service-level and backlog trends.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.
- **experience_bullet**
  - Original: Maintained Excel scorecards and reconciled monthly shipment data.
  - Proposed: 
  - Supported by: Blue Oak Logistics: Maintained Excel scorecards and reconciled monthly shipment data.
  - Matched requirement: none
  - Unmatched/removal basis: No generated strong or partial requirement match cited this evidence record.

## Interpretation notes

- The committed Alex Morgan evaluation resume is synthetic and is not an actual user's resume.
- Requirement annotations cover important role requirements, not every sentence emitted as a responsibility.
- Actual pagination and visual checks were recorded with Microsoft Word 16.0.20228.20110; Google Docs rendering may still differ.
