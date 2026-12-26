# AI Forward Africa: Django Training Platform

A full Django rebuild of the AI Forward Africa site: public website, student registration with admin approval, a learner dashboard, an Employee Training Portal for organisations, certificate verification and a management portal where administrators run everything, including adding and managing the services offered.

Built with standard Django 5.2 (LTS): server-rendered templates, no JavaScript framework, no build step. Only two dependencies: Django and Pillow.

---

## Quick start

```bash
# 1. Create a virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 2. Install
pip install -r requirements.txt

# 3. Create the database and load the 4 training levels (26 units), FAQs, corporate packages
python manage.py migrate
python manage.py seed_site

# 4. Create your administrator account
python manage.py createsuperuser

# 5. Run
python manage.py runserver
```

Open http://127.0.0.1:8000. Sign in with your admin account and you land in the **Management portal** at `/manage/`.

### Want sample data to click around?

```bash
python manage.py seed_site --demo
```

This adds demo students in every state (pending, active, completed, certified), an organisation with an employee, and payments waiting for confirmation. All demo accounts use the password `DemoPass2026!`:

| Account | Email |
|---|---|
| Administrator | admin@demo.local |
| Student (certified + active) | amina@demo.local |
| Student (payment pending) | brian@demo.local |
| Student (awaiting approval) | wanjiru@demo.local |
| Organisation coordinator | coordinator@demo.local |
| Employee | peter@demo.local |

Delete these accounts before going live.

---

## How it works

### Student journey
1. **Register** at `/accounts/register/`. Picks a training level; gets a Student ID instantly (`AFA-2026-0001`).
2. **Waits for approval.** The dashboard shows a status timeline. Admins get an email alert.
3. **Admin approves** (one click, or in bulk). Their requested enrolment is activated at the same time, and the student is emailed.
4. **Pays via M-PESA** and submits the transaction code on the programme page. The admin confirms it.
5. **Studies**: opens each unit (study notes, outcomes, resource links) and ticks it complete. Progress bars update.
6. **Certificate**: when all units are done and payment is confirmed, the admin issues a serialised certificate (`AFA-CERT-2026-10001`). The student can print it or save it as a PDF.
7. **Anyone verifies it** at `/certificates/` by Certificate ID or Student ID. Revoked certificates show as invalid.

### Organisations (Employee Training Portal)
- A company registers at `/organisation/portal/` and waits for admin approval.
- The coordinator adds employees. Each employee gets an email link to set their own password and is auto-approved as a learner.
- The coordinator enrols employees in any service, watches their progress, and exports a CSV completion report.

### Management portal (`/manage/`)
| Screen | What you can do |
|---|---|
| **Overview** | KPIs (pending approvals, learners, active enrolments, revenue confirmed / outstanding), registrations chart, enrolments per service, one-click payment confirmation and certificate issuing |
| **Students** | Search, filter by status/type, approve / reject / suspend / reinstate, bulk approve or reject, notes to students, CSV export |
| **Services** | Add, edit, hide/show, open/close enrolment, delete (or auto-deactivate if it has learners). Each service has fee, duration, capacity, delivery modes, image, auto-approve option and a full **unit editor** (add/reorder/remove units, outcomes, study notes, resource links) |
| **Categories** | Group services and choose which public page lists them: *Programmes* (student enrolment) or *Corporate* (organisation packages) |
| **Enrolments** | Approve/reject requests, confirm M-PESA codes, reject bad codes, mark cash/bank payments, waive fees, mark complete, issue certificates with an optional grade |
| **Certificates** | Search, revoke with a reason, restore |
| **Organisations** | Approve/reject, see employees and their enrolments |
| **Inbox** | Contact-form messages and corporate training inquiries with status tracking |
| **Announcements / FAQs** | Notices on learner dashboards; the public Help Centre |
| **Leadership** | Add, edit, reorder or remove leaders with any role title, a photo and a bio; choose who appears in the footer and signs certificates |
| **Email notifications** | (Superuser) SMTP server, sender, admin recipients, and who is emailed on registration, approval and rejection |
| **Site settings** | Brand name, tagline, hero text and images, about page, contact details, M-PESA Paybill, registration open/closed, auto-approve students, privacy policy and terms |

The standard Django admin is also available at `/django-admin/` for superusers.

---

## Project layout

```
config/          settings, root URLs
core/            public pages, site settings, FAQs, inbox models, emails, seed command, tests
accounts/        custom User (email login), StudentProfile with auto Student IDs, auth views
services/        ServiceCategory, Service, Unit (the services offered) + public programme pages
learning/        Enrollment, UnitProgress, Certificate + learner dashboard
organisations/   Organisation, EmployeeProfile + Employee Training Portal
portal/          the staff management portal (views, generic CRUD helper)
payments/        Daraja client, C2B callbacks, MpesaTransaction, auto-matching, commands
templates/       all HTML templates
static/          site.css, portal.css, site.js
```

## Tests

```bash
python manage.py test core payments
```

27 tests cover registration, Student ID generation, approval (single and bulk), suspension, enrolment, payments, unit progress, certificate issuing/verification/revocation, service and unit management, organisations and employee invites, spam protection, safe redirects, and a render check of every page for every type of user.

---

## Configuration

Settings come from environment variables (see `.env.example`). With none set, the app runs in development mode: SQLite database, emails printed to the terminal.

**Emails** go out on registration, approval/rejection, enrolment changes, payment confirmation, certificate issue, organisation approval, employee invites and password resets. Set `EMAIL_HOST` etc. to send real mail.

**M-PESA (Daraja C2B)**: payments to your Paybill are confirmed automatically. See the next section.

## M-PESA Daraja C2B (automatic payment confirmation)

When a student pays your Paybill with their **Student ID as the account number**, Safaricom pushes the payment to this site's confirmation URL. The platform records it, finds the student's unpaid enrolment, marks it paid and emails the student, with no admin step.

- Account numbers are forgiving: `AFA-2026-0001`, `afa20260001` and `AFA 2026 0001` all match.
- A student with several unpaid programmes can target one: `AFA-2026-0001-LVL2`.
- Part payments add up; the enrolment shows *Part paid* with the balance until the fee is covered. Overpayments are flagged for a refund.
- Payments whose account number matches nobody land in **Management portal → M-PESA** as *Needs review*, where you assign them to a student in one click. If a student types their M-PESA receipt code on their programme page, a waiting payment is applied automatically.
- Duplicate callbacks for the same receipt are ignored, and the callback always gets a success response so Safaricom stops retrying.

### Setup (all in the web interface)
Sign in as a **superuser** and open **Management portal → M-PESA → M-PESA settings**. The page has a setup checklist:

1. **Save Daraja credentials**: environment (sandbox/production), consumer key and secret from your app on the Daraja developer portal, and your Paybill number. The secret is write-only: it's never shown again, and leaving the box blank keeps the saved one.
2. **Test connection**: checks the credentials with Safaricom.
3. **Register URLs with Safaricom**: the page shows the exact callback URLs and checks them against Daraja's rules first. Enter your public HTTPS address under *Public site address* (or leave it blank to use the address you're browsing on).
4. **Switch automatic confirmation on** and save.

In the sandbox, use **Simulate a payment** on the same page to send a test payment. Other options there: reject unknown account numbers, an IP allow-list, proxy setting, request timeout, and **Regenerate callback token** if the URLs ever leak (then register again).

The callback token is generated automatically. When automatic confirmation is off, payments Safaricom sends are still recorded as *Received* for you to apply by hand, so nothing is lost.

**Environment variables (optional).** Any `MPESA_*` variable from `.env.example` overrides the saved value and locks that field on the settings page, for example to keep the consumer secret out of the database. The command-line tools still work too: `python manage.py mpesa_register_urls` and `python manage.py mpesa_simulate`.

Notes: Daraja refuses callback URLs that contain words like *mpesa*, *safaricom*, *exec*, *cmd*, *sql* or *query*, so the endpoints live at `/payments/c2b/<token>/confirmation/` and `/payments/c2b/<token>/validation/`. Daraja callbacks are not signed: keep the token secret, and optionally restrict callers with `MPESA_ALLOWED_IPS`. In production, register URLs once per shortcode; to change them, delete them under URL Management on the Daraja portal and register again. The validation URL is only called if Safaricom has enabled external validation on your shortcode.

## Deploying

1. Set `DJANGO_DEBUG=False`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` (HTTPS settings switch on automatically).
2. Use PostgreSQL in production (`DB_ENGINE=postgres` + `pip install "psycopg[binary]"`).
3. `python manage.py migrate && python manage.py seed_site && python manage.py collectstatic`
4. Serve with `gunicorn config.wsgi` behind Nginx; have Nginx serve `/static/` from `staticfiles/` and `/media/` from `media/` (uploaded service and hero images).
5. `python manage.py createsuperuser`, then fill in **Site settings** (Paybill, contact details, images).
