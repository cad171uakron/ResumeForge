# Test fixtures

All people, companies, schools, contact details, and accomplishments in this
directory are synthetic. The `.example.test` email domain and reserved `555`
telephone numbers prevent accidental use of real contact information.

Résumé JSON files describe the paragraphs used by `conftest.py` to build DOCX
files at test time. This keeps the repository fixtures reviewable while still
exercising `python-docx` parsing against real Word packages.

The job descriptions deliberately cover:

- direct evidence (`SQL`, `Tableau`, Python automation);
- related-but-incomplete evidence (customer support versus customer success);
- absent evidence (`Go`, Kubernetes, AWS, Salesforce, dbt); and
- repeated/emphasized requirements (`SQL`, Go, Kubernetes, onboarding).
