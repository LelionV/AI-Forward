"""
Load the starting content: site settings, the four training levels with all
26 units, corporate packages and FAQs.

    python manage.py seed_site            # content only (safe to re-run)
    python manage.py seed_site --demo     # also demo admin, students, organisation
"""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import FAQ, Announcement, SiteSettings
from services.models import Service, ServiceCategory, Unit

LEVELS = [
    {
        "code": "LVL-1", "title": "LEVEL 1: AI FOUNDATIONS", "weeks": 4, "fee": "3500",
        "subtitle": "Core Concepts, Machine Learning & Responsible AI",
        "short": "Clear conceptual foundations in AI, machine learning, generative AI and ethics.",
        "description": "Designed for secondary school graduates, university students, and beginners across Africa. "
                       "Build a clear conceptual foundation in artificial intelligence, machine learning, generative AI, "
                       "and ethical deployment.",
        "audience": "Secondary school graduates, university students & beginners",
        "units": [
            ("Introduction to Artificial Intelligence", 3,
             "Core definitions of intelligence, automation, and what distinguishes AI systems from standard software.",
             "Define artificial intelligence in plain terms; distinguish narrow AI from general intelligence; recognise everyday AI systems used across Africa."),
            ("History and Development of AI", 2,
             "From early symbolic reasoning and the 1956 Dartmouth workshop to deep learning and foundation models.",
             "Trace key milestones in AI history; understand AI winters and breakthroughs; identify why computing power and data enabled the modern wave."),
            ("Types of AI", 2,
             "Narrow AI vs General AI, reactive machines, limited memory, and real-world system categories.",
             "Classify AI systems by capability and function; evaluate realistic use cases for narrow AI in business and education."),
            ("Understanding Machine Learning", 4,
             "Supervised, unsupervised, and reinforcement learning explained with relatable African business examples.",
             "Explain training data, features, labels, and model evaluation; differentiate classification, regression, and clustering."),
            ("Understanding Generative AI", 3,
             "How large language models and multimodal generators create text, code, images, and structured summaries.",
             "Understand tokens, context windows, hallucinations, and grounding; apply verification habits to generative outputs."),
            ("AI Ethics and Responsible Use", 3,
             "Data privacy, algorithmic bias, academic integrity, copyright, and the Kenya Data Protection Act.",
             "Identify dataset bias affecting African contexts; protect personal and organisational data; apply ethical review checklists."),
        ],
    },
    {
        "code": "LVL-2", "title": "LEVEL 2: AI TOOLS AND PRODUCTIVITY", "weeks": 4, "fee": "5000",
        "subtitle": "Prompt Engineering, Research & Workplace Acceleration",
        "short": "Everyday AI workflows: prompting, research, writing and office productivity.",
        "description": "Master practical everyday AI workflows for students, administrative teams, educators, and "
                       "professionals. Learn structured prompting, research verification, writing, presentations, and "
                       "office productivity.",
        "audience": "Students, educators, administrative staff & working professionals",
        "units": [
            ("Prompt Engineering", 4,
             "Role, context, constraints, few-shot examples, and iterative refinement frameworks for reliable output.",
             "Write structured prompts using Role-Context-Task-Format; reduce vague outputs through constraints and examples."),
            ("ChatGPT and AI Assistants", 3,
             "Comparing modern conversational assistants, workspace integrations, voice workflows, and privacy controls.",
             "Configure assistant instructions safely; manage chat history privacy; choose the right assistant for drafting vs analysis."),
            ("AI Research Tools", 3,
             "Citation-grounded search, literature synthesis, PDF reading assistants, and fact-checking techniques.",
             "Conduct literature reviews rapidly; inspect primary sources behind AI citations; synthesise policy and market reports."),
            ("AI Writing and Presentation Tools", 3,
             "Drafting proposals, CVs, reports, and visual slide decks while retaining authentic human voice.",
             "Structure compelling grant proposals and executive decks; edit AI drafts to eliminate generic phrasing."),
            ("AI Productivity Applications", 4,
             "Spreadsheet formula generation, meeting summaries, email triage, and calendar/task workflows.",
             "Generate Excel/Google Sheets formulas with AI; automate meeting action items; streamline daily office administration."),
            ("AI in Education and Everyday Work", 3,
             "Personalised study companions, lesson planning, flashcards, and ethical workplace adoption policies.",
             "Build personalised tutoring prompts; design classroom rubrics; establish clear personal AI usage boundaries."),
        ],
    },
    {
        "code": "LVL-3", "title": "LEVEL 3: APPLIED ARTIFICIAL INTELLIGENCE", "weeks": 6, "fee": "8500",
        "subtitle": "Departmental AI for Finance, Marketing, Data & Automation",
        "short": "Hands-on AI across finance, management, marketing, data and automation.",
        "description": "Hands-on professional training applying AI across real business functions: accounting and "
                       "finance, management, marketing, education, data analysis, workflow automation, and practical "
                       "industry projects.",
        "audience": "Accountants, managers, marketers, educators & data analysts",
        "units": [
            ("AI in Accounting and Finance", 4,
             "Invoice extraction, expense categorisation, anomaly detection, cash-flow forecasting, and audit readiness.",
             "Automate bookkeeping reconciliation workflows; detect unusual ledger entries; maintain strict financial audit trails."),
            ("AI in Business Management", 4,
             "Operational SOP generation, HR screening ethics, procurement comparison, and executive decision support.",
             "Standardise operational documentation; evaluate vendor proposals objectively; mitigate bias in HR workflows."),
            ("AI in Marketing", 4,
             "Audience research, campaign messaging, local-market localisation, content calendars, and conversion analysis.",
             "Segment customer personas accurately; craft authentic Kenyan/African campaign copy; measure campaign ROI."),
            ("AI in Education", 3,
             "Curriculum mapping, adaptive assessment design, institutional learner analytics, and student support systems.",
             "Design outcome-aligned curricula; track cohort engagement indicators; uphold academic integrity policies."),
            ("AI in Data Analysis", 5,
             "Cleaning messy CSV datasets, exploratory analysis, visual storytelling, and forecasting trends without fear.",
             "Clean and validate tabular data; formulate analytical questions; interpret AI-assisted charts critically."),
            ("AI Automation", 5,
             "Connecting forms, spreadsheets, CRM records, email alerts, and AI classification nodes into automated pipelines.",
             "Map manual bottlenecks; build trigger-action-review automations; implement fallback error handling."),
            ("Practical AI Projects", 6,
             "Guided industry project integrating data preparation, prompt/model workflow, and stakeholder presentation.",
             "Deliver a documented applied AI solution; present measurable business impact and governance controls."),
        ],
    },
    {
        "code": "LVL-4", "title": "LEVEL 4: ADVANCED AI AND INNOVATION", "weeks": 8, "fee": "12500",
        "subtitle": "AI Engineering, Agents, Business Solutions & Venture Creation",
        "short": "AI engineering, agents, enterprise solutions and AI entrepreneurship.",
        "description": "Advanced track for builders, technical leads, and founders. Learn AI application development, "
                       "applied ML pipelines, autonomous AI agents, enterprise solutions, AI entrepreneurship, and "
                       "responsible innovation.",
        "audience": "Developers, technical leads, innovators & startup founders",
        "units": [
            ("Introduction to AI Development", 5,
             "API architecture, structured JSON outputs, retrieval-augmented generation (RAG), and prompt evaluation.",
             "Integrate foundation model APIs securely from server backends; implement RAG over verified knowledge bases."),
            ("Machine Learning Applications", 5,
             "Training, validating, and deploying predictive models for credit, health, agriculture, and operations.",
             "Split train/validation/test sets properly; evaluate precision/recall trade-offs; monitor model drift."),
            ("AI Agents and Automation", 5,
             "Tool-calling architectures, multi-step agent loops, memory management, and human approval checkpoints.",
             "Design deterministic tool schemas for AI agents; prevent infinite loops and unsafe autonomous actions."),
            ("AI Business Solutions", 4,
             "Scoping enterprise ROI, cloud vs self-hosted cost optimisation, security compliance, and SLA design.",
             "Calculate inference unit economics; architect multi-tenant B2B AI deployments; manage data residency."),
            ("AI Entrepreneurship", 4,
             "Identifying defensible African market problems, pricing models, distribution, and sustainable unit economics.",
             "Validate customer willingness to pay before building heavy infrastructure; pitch real value over AI hype."),
            ("AI Project Development", 6,
             "End-to-end engineering sprint: scoping, prototyping, automated testing, deployment, and documentation.",
             "Ship a testable capstone AI prototype with documented architecture and deployment runbook."),
            ("Responsible AI Innovation", 4,
             "Safety red-teaming, security hardening, governance frameworks, and inclusive African AI leadership.",
             "Conduct prompt-injection and privacy audits; establish organisational AI governance charters."),
        ],
    },
]

CORPORATE_PACKAGES = [
    ("CORP-EXEC", "Executive AI Strategy & Governance Briefing", "Half-day or full-day",
     "Half-day or full-day boardroom session covering ROI evaluation, data privacy under the Kenya Data Protection Act, "
     "and policy governance."),
    ("CORP-FIN", "Finance, Accounting & Operations Upskilling", "",
     "Hands-on Level 2 & 3 modules teaching spreadsheet automation, invoice workflows, and data reporting with human "
     "audit safeguards."),
    ("CORP-EDU", "Institutional Educator & University Cohorts", "",
     "Dedicated faculty and student bootcamps with unit progress monitoring, graded projects, and verified certificates."),
]

FAQS = [
    ("Who can enrol in AI Forward Africa programmes?",
     "Our four training levels serve university and college students, secondary school graduates, working "
     "professionals, business teams, and individuals interested in practical AI skills. Level 1 requires no prior "
     "coding experience."),
    ("How do I receive my unique Student ID?",
     "Your Student ID (format AFA-YYYY-XXXX) is generated automatically the moment you complete student registration. "
     "It appears on your dashboard, in your welcome email and on every certificate you earn."),
    ("How are certificates issued and verified?",
     "Once an administrator approves your account and you complete every unit of your level with tuition confirmed, an "
     "instructor reviews your work and issues a serialised certificate (e.g. AFA-CERT-2026-10001). Anyone can verify it "
     "on our Certificates page using the Certificate ID or your Student ID."),
    ("Do you offer both online and physical classes?",
     "Yes. Every level runs online across Africa and as physical cohorts at our Nairobi hub. Choose your preferred mode "
     "at registration; corporate teams can also book on-site workshops."),
    ("How can companies register and train their employees?",
     "Register your organisation in the Employee Training Portal. After approval, your training coordinator can add "
     "employees (they receive an email invite), enrol them into any level, track unit completion and export CSV "
     "completion reports."),
    ("Can tuition be paid via M-PESA?",
     "Yes. Pay via M-PESA using the Paybill details on your dashboard, then enter the transaction code on your "
     "programme page. Our team confirms it and your receipt status updates automatically."),
]

PRIVACY = """We collect only the personal information needed to register you, deliver training and issue certificates: your name, email, phone number, location, background and learning progress.

Your password is stored as a one-way scrypt hash and is never visible to our staff. Payment references you submit are used only to confirm tuition.

Certificate verification shows a certificate holder's name, programme and issue date to anyone who enters a valid Certificate ID or Student ID. No contact details are ever shown publicly.

We process personal data in line with the Kenya Data Protection Act, 2019. You may request a copy of your data, a correction or deletion at any time by contacting us."""

TERMS = """By registering you confirm that the information you provide is accurate and that you will keep your sign-in details private.

Accounts and enrolments are subject to approval by AI Forward Africa. We may decline, suspend or cancel an account that breaches these terms or our academic integrity policy.

Tuition fees are shown in Kenya Shillings. Study materials unlock once an enrolment is approved; certificates are issued only after all units are complete and tuition is confirmed or waived.

Certificates remain the property of AI Forward Africa and may be revoked if obtained through misconduct."""


class Command(BaseCommand):
    help = "Seed site settings, the four training levels with units, corporate packages and FAQs."

    def add_arguments(self, parser):
        parser.add_argument("--demo", action="store_true", help="Also create demo admin, students and an organisation.")

    @transaction.atomic
    def handle(self, *args, **options):
        site = SiteSettings.load()
        if not site.privacy_policy:
            site.privacy_policy = PRIVACY
        if not site.terms_and_conditions:
            site.terms_and_conditions = TERMS
        site.save()

        levels_cat, _ = ServiceCategory.objects.get_or_create(
            slug="training-levels",
            defaults={"name": "Training Levels", "placement": ServiceCategory.Placement.PROGRAMMES, "order": 1,
                      "description": "The four progressive AI training levels open to individual students."},
        )
        corporate_cat, _ = ServiceCategory.objects.get_or_create(
            slug="corporate-packages",
            defaults={"name": "Corporate Packages", "placement": ServiceCategory.Placement.CORPORATE, "order": 2,
                      "description": "Department-focused training packages for organisations."},
        )

        created_units = 0
        for order, level in enumerate(LEVELS, start=1):
            service, created = Service.objects.get_or_create(
                code=level["code"],
                defaults={
                    "category": levels_cat, "title": level["title"], "subtitle": level["subtitle"],
                    "short_description": level["short"], "description": level["description"],
                    "audience": level["audience"], "fee": Decimal(level["fee"]), "duration_weeks": level["weeks"],
                    "order": order, "is_featured": order == 1,
                },
            )
            if created or not service.units.exists():
                for n, (title, hours, summary, outcomes) in enumerate(level["units"], start=1):
                    Unit.objects.create(service=service, order=n, title=title, hours=hours, summary=summary,
                                        learning_outcomes=outcomes)
                    created_units += 1

        for order, (code, title, duration, description) in enumerate(CORPORATE_PACKAGES, start=1):
            Service.objects.get_or_create(
                code=code,
                defaults={"category": corporate_cat, "title": title, "description": description,
                          "short_description": description[:250], "duration_label": duration, "fee": 0,
                          "order": order, "accepts_enrolment": False, "delivery_online": False},
            )

        for order, (question, answer) in enumerate(FAQS, start=1):
            FAQ.objects.get_or_create(question=question, defaults={"answer": answer, "order": order})

        if not Announcement.objects.exists():
            Announcement.objects.create(
                title="Welcome to the new learning portal",
                body="Track your units, submit M-PESA payment codes and download certificates, all from this dashboard.",
            )

        if options["verbosity"]:
            self.stdout.write(self.style.SUCCESS(
            f"Seeded {Service.objects.count()} services, {Unit.objects.count()} units ({created_units} new), "
            f"{FAQ.objects.count()} FAQs."
        ))

        if options["demo"]:
            self._demo()

    def _demo(self):
        from accounts.models import StudentProfile, User
        from learning.models import Certificate, Enrollment, UnitProgress
        from organisations.models import EmployeeProfile, Organisation

        password = "DemoPass2026!"
        admin, created = User.objects.get_or_create(
            email="admin@demo.local", defaults={"full_name": "Demo Administrator", "is_staff": True,
                                                 "is_superuser": True, "role": User.Role.ADMIN})
        if created:
            admin.set_password(password)
            admin.save()

        lvl1, lvl2, lvl3 = (Service.objects.get(code=c) for c in ("LVL-1", "LVL-2", "LVL-3"))
        people = [
            ("Amina Njeri Kamau", "amina@demo.local", "Nairobi", StudentProfile.Status.APPROVED),
            ("Brian Otieno", "brian@demo.local", "Kisumu", StudentProfile.Status.APPROVED),
            ("Wanjiru Mwangi", "wanjiru@demo.local", "Nakuru", StudentProfile.Status.PENDING),
            ("Kwame Mensah", "kwame@demo.local", "Accra", StudentProfile.Status.PENDING),
            ("Fatuma Hassan", "fatuma@demo.local", "Mombasa", StudentProfile.Status.APPROVED),
        ]
        profiles = {}
        for name, email, city, status in people:
            user, created = User.objects.get_or_create(email=email, defaults={"full_name": name, "phone": "+254 700 000 000"})
            if created:
                user.set_password(password)
                user.save()
            profile, _ = StudentProfile.objects.get_or_create(
                user=user, defaults={"city": city, "country": "Ghana" if city == "Accra" else "Kenya", "status": status})
            profiles[email] = profile

        def enrol(email, service, **kw):
            e, _ = Enrollment.objects.get_or_create(student=profiles[email].user, service=service,
                                                    defaults={"amount_due": service.fee, **kw})
            return e

        # Amina: finished Level 1 with a certificate, now active in Level 2
        e = enrol("amina@demo.local", lvl1, status="completed", payment_status="confirmed", payment_reference="SLK4H7XQ2P")
        for unit in lvl1.units.all():
            UnitProgress.objects.get_or_create(enrollment=e, unit=unit)
        Certificate.objects.get_or_create(enrollment=e, defaults={"issued_by": admin, "grade": "Distinction"})
        e = enrol("amina@demo.local", lvl2, status="active", payment_status="confirmed", payment_reference="SLM2B9KD4R")
        for unit in lvl2.units.all()[:3]:
            UnitProgress.objects.get_or_create(enrollment=e, unit=unit)
        # Brian: active, payment code awaiting confirmation
        e = enrol("brian@demo.local", lvl3, status="active", payment_status="submitted", payment_reference="SLP8Z3NC7T")
        UnitProgress.objects.get_or_create(enrollment=e, unit=lvl3.units.first())
        # Fatuma: all units done and paid, waiting for a certificate
        e = enrol("fatuma@demo.local", lvl1, status="completed", payment_status="confirmed", payment_reference="SLQ5W1VA8M")
        for unit in lvl1.units.all():
            UnitProgress.objects.get_or_create(enrollment=e, unit=unit)
        # Pending registrations with requested levels
        enrol("wanjiru@demo.local", lvl1)
        enrol("kwame@demo.local", lvl2)

        coordinator, created = User.objects.get_or_create(
            email="coordinator@demo.local", defaults={"full_name": "Grace Achieng", "role": User.Role.ORG_ADMIN})
        if created:
            coordinator.set_password(password)
            coordinator.save()
        org, _ = Organisation.objects.get_or_create(
            coordinator=coordinator, defaults={"name": "Savannah Logistics Ltd", "industry": "retail", "status": "approved"})
        emp_user, created = User.objects.get_or_create(
            email="peter@demo.local", defaults={"full_name": "Peter Kariuki", "role": User.Role.EMPLOYEE})
        if created:
            emp_user.set_password(password)
            emp_user.save()
        StudentProfile.objects.get_or_create(user=emp_user, defaults={"status": "approved", "background": "professional"})
        EmployeeProfile.objects.get_or_create(user=emp_user, defaults={"organisation": org, "job_title": "Finance Officer"})
        Enrollment.objects.get_or_create(student=emp_user, service=lvl2, defaults={
            "amount_due": lvl2.fee, "organisation": org, "mode": "corporate", "status": "active", "payment_status": "waived"})

        self.stdout.write(self.style.WARNING(
            "Demo data created. Every demo account uses the password: " + password + "\n"
            "  Admin:        admin@demo.local\n  Students:     amina@demo.local, brian@demo.local, wanjiru@demo.local (pending)\n"
            "  Coordinator:  coordinator@demo.local\n  Employee:     peter@demo.local\n"
            "Delete these accounts before going live."
        ))
