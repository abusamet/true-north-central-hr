# Research, gap analysis and roadmap

Written before any improvement code. All sources were accessed on **2026-12-22** (UTC).

**Evidence labels**

| Label | Meaning |
|---|---|
| **[V]** | Verified: read directly in an official document, the vendor's own price page, a licence file, or by running this repo |
| **[C]** | Vendor or publisher claim, not independently verified |
| **[S]** | Secondary source or search-result summary; the original was not read |
| **[I]** | Our inference |

---

## 1. Baseline audit of True North Central HR v0.6.0

`python3 -m unittest discover -s tests`: **220 tests, all passing** [V]. The suite passes while real
flows are broken, because it mostly checks that endpoints answer. A live run on a fresh database found
the following. Every item marked *live* was reproduced over HTTP.

### 1.1 Security and exam integrity
| # | Finding | How confirmed |
|---|---|---|
| S1 | Anyone, signed out, can read all employees with salary, bank and date of birth (`GET /api/employees`), every payslip, all leave and attendance, and can post attendance or leave for others | live |
| S2 | `/api/exams/{id}/start` opens a paper before its window, with no Hall PIN and unlimited attempts; `/submit` returns marks although results are "selection only" | live |
| S3 | A Dept Head can become Super Admin through the generic CRUD endpoint | live |
| S4 | An employee can create a loan or expense that is already `Approved` | live |
| S5 | An offer can be "accepted" when none was issued, which marks the candidate Hired | live |
| S6 | TOTP 2FA can be enabled but sign-in never asks for the code | live |
| S7 | Deleted jobs stay public; deleted users and employees still sign in and still get paid | live |
| S8 | Sessions never expire; deactivated users keep working; no rate limit on guest, panel, examiner or Hall PIN sign-in | code |
| S9 | Stored XSS in printed documents and notice/job pages; employees can print another employee's HR letters | code |

### 1.2 Broken or incorrect behaviour
| # | Finding | How confirmed |
|---|---|---|
| B1 | A guest exam taker cannot submit the paper (401) | live |
| B2 | Applicant match score is always 0 (arguments swapped) | live |
| B3 | Exam-window monitor never fires; onboarding-token job looks for a value that is never stored | live |
| B4 | Payroll: loan EMI is deducted forever, a re-run overwrites Paid rows, joining month is not prorated | code |
| B5 | Auto-absent ignores holidays and its cut-off; leave accrual repeats on every manual run | code |
| B6 | API keys never authenticate, webhooks never fire, and the outbox says "Sent" when nothing was sent | code |
| B7 | Staff screens for leave, payroll, pipeline, exams, viva, onboarding, notices, reports, settings and month-end pack show raw JSON; the approval inbox has no buttons | code |
| B8 | Shortlist and CV print pages pass title/body in the wrong order | code |
| B9 | Homepage advertises things that do not exist (23 letter templates, AI question bank, labour-law advisor, digitally signed orders, tamper-evident audit) | code |
| B10 | Most strings have no Bangla translation; form labels are unreadable in dark mode | code |

The compass logo file is **not in the repository**; only the wordmark is. It has to come from the owner.

### 1.3 Differentiators to protect
Online exam with waiting room, Hall PIN and proctoring; sequential admit cards; viva panel and blind
external marking; locked CV snapshots; guest access by application code; EN/BN; zero-install.
None of the vendor pages we read describes this exam chain [I, from the sources in section 2].

---

## 2. Competitor matrix

### 2.1 Global
Prices are shown only where published. USD, per employee per month (PEPM) unless stated.

| Product | Aimed at | Core strength | Mobile / self-service | AI | Published price | Weakness we can use [I] |
|---|---|---|---|---|---|---|
| BambooHR | SMB | Records, onboarding, e-sign, reports | Clean app [S] | "Ask" assistant [C] | Core $10, Pro $17, Elite $25; up to 25 staff flat $250/$425/$650 a month [V] [1] | No Bangladesh payroll; USD price |
| Rippling | SMB to mid | One employee record drives HR, payroll and IT; workflow builder | Rated strong [S] [5] | Workflow and analytics AI [C] | From $8 plus a base fee; quote [V] [2] | Heavy and US-centred |
| Workday | Enterprise | Skills, planning, analytics | "Functional, not intuitive" [S] [5] | Agents [C] | Not published | Cost and rollout time |
| Gusto | US small business | Payroll and tax filing | App [C] | Assistant [C] | $49+$6, $80+$12, $180+$22 [S; page refused us] [3] | US only |
| HiBob | Mid-market | Employee experience; home is a task list | App [C] | Assistant [C] | Not published | No local compliance |
| Lattice | Performance | Goals, 360, reviews | Web/app [C] | Drafting [C] | About $11 base plus add-ons [S] | Not core HR or payroll |
| Deel | Global hiring | EOR, contractors | App [C] | Assistant [C] | EOR from $599 a month [S] | Cost for local staff |
| UKG | Frontline | Rosters, time, wage access | Leads for frontline [S] [5] | Scheduling [C] | Not published | Enterprise sales |
| Paylocity | US mid-market | Payroll, community, on-demand pay | Rated strong [S] [5] | Assistant [C] | Not published | US only |

### 2.2 Bangladesh
Rankings where a vendor lists itself first (for example Unnish [9]) are treated as marketing.

| Product | Modules | Attendance devices | Bank / wallet files | Bangla | Price | Notes |
|---|---|---|---|---|---|---|
| PiHR | HR, payroll, leave | ZKTeco through local sync [S] | Not confirmed | Not confirmed | ৳2,500–6,000 a month by size [S] | Best-known local name [S] |
| PeopleDesk (iBOS) | HR, payroll, self-service | Biometric, GPS [S] | Not confirmed | Not confirmed | Quote | Conglomerate heritage |
| Jibika Plexus | HR, payroll, app | Device and GPS [C] [10] | Not confirmed | Not confirmed | Not published | ID-card OCR onboarding [C] |
| greenHR | HR, multi-company payroll | GPS [S] | Not confirmed | Not confirmed | Quote | – |
| Smart HRM | HR, payroll | [S] | Not confirmed | Not confirmed | Conflicting listings, so not quoted | – |
| LinesPay | RMG and enterprise HR | Devices, location [S] | Not confirmed | Not confirmed | Quote | Strong in factories |
| Shomvob | Hiring to payroll | Biometric [C] [11] | One-click bank file [C] | Not confirmed | Quote; 30-day trial [V] | Blue-collar hiring network |
| ManobHR | HR, payroll, ATS | ZKTeco ADMS cloud push [C] [8] | bKash, Nagad, Rocket and bank advice CSV [C] | Not confirmed | From ৳2,499 shown on site [V] | Closest feature match |
| Unnish | HR, payroll, field force | ZKTeco, Tipshoi, CCTV face [C] [9] | Not confirmed | Not confirmed | ৳100 per employee per month [C] | Also advertises an MCP server |

**Reading [I]:** the local table stakes are device push attendance, bank/wallet export, tax deduction and
a phone-first employee view. True North has none of these at v0.6.0. Its lead is recruitment and exams.

### 2.3 Open source (patterns only; no code copied)
| Project | Licence | Depth | Pattern worth learning |
|---|---|---|---|
| Frappe HR | GPL-3.0 [V] [12] | 13+ modules, payroll, tax slabs, PWA | Effective-dated salary structures and tax slabs as **data**, not code |
| OrangeHRM Starter | GPL-3.0 [V] [13] | HR, leave, recruitment; no payroll | Strict role/data-group permissions |
| Horilla | `LICENSE` file is LGPL-**2.1**; its README badge says 3.0 [V] [14] | Broad, incl. payroll and assets | Generic approval conditions |
| Odoo (Community) | LGPL-3.0 [V] [15] | HR apps | Typed activities with due dates |
| IceHrm | Dual-licence text; needs review before any reuse [V, partly read] [16] | Core HR | Extension folders |

---

## 3. Bangladesh compliance

Rules marked **CONFIRM** ship as editable settings, off or clearly labelled, until the owner's lawyer or
accountant approves them.

### 3.1 Labour law
The Bangladesh Labour (Amendment) Act 2026 is **Act No. 43 of 2026, gazetted 10 April 2026** [V] [20].

| Rule | Value | Source | In the product |
|---|---|---|---|
| Daily / weekly hours | 8 a day (10 with OT); 48 a week; 60 max with OT; 56 average over a year | ss.100, 102 [V] [19] | Warn above 60 |
| Overtime rate | 2 × ordinary rate of basic + dearness + ad hoc wage | s.108 [V] [19] | Setting, default 2.0 |
| Overtime hour | monthly wage ÷ 208 | Labour Rules 2015, r.102 [V] [21] | Setting, default 208 |
| Casual leave | 10 days, no carry-over | s.115 [V] | Already 10 |
| Sick leave | 14 days, no carry-over | s.116 [V] | Already 14 |
| Annual leave | Adults: 1 day per 18 worked after one year | s.117(1) [V] | Setting. Company default is 15 – **CONFIRM** |
| Festival holidays | **13** (was 11) | s.118 as amended [V] [20 p.15798] | Setting |
| Maternity | **120 days**, 60 before and 60 after; average wage = last gross ÷ 26 | ss.46–48, 117(8) as amended [V] [20 pp.15794, 15797] | Leave type – **CONFIRM** eligibility |
| Festival bonus | Two a year after one year's service, each no more than monthly basic | Rules 2015, r.111(5) [V] [21] | Setting, off until **CONFIRM** |
| Wage payment | Before the end of the 7th working day after the wage period | s.123 [V] [19] | Deadline shown on payroll run |
| Gratuity | 30 days' wages per year; 45 days per year above 10 years | s.2(10) [V] [19] | Estimate only – **CONFIRM** company policy |
| Resignation benefit | Up to 3 years 7 days, 3–10 years 15 days, 10+ years 30 days per year (or gratuity if higher) | s.27(4) as amended [V] [20 p.15793] | **CONFIRM** before use |
| Provident fund | With 100+ permanent workers, required when two-thirds ask in writing; exempt if the 50/50 *Progoti* pension scheme is used | s.264(10) as amended [V] [20 p.15806] | Percent setting, default 0 |
| WPPF | Yearly fund money is shared **equally** among beneficiaries | s.242(1) as amended [V] [20 p.15806] | Not built; needs audited profit |
| Harassment complaints committee | 5 members, majority women, chaired by a woman | s.332A [V] [20 p.15814] | Confidential ticket type (Later) |

**Two secondary sources are wrong or outdated, which is why we read the gazette:**
- One law-firm guide says factory workers now earn 1 day's leave per 14 worked [22]. The gazette puts that
  change in s.117(**2**), which covers *adolescent* workers. The adult rate is unchanged.
- Another guide still gives the old two-thirds/one-third WPPF split [23]. The gazette says equal shares.

### 3.2 Income tax
**Finance Act 2026 (Act No. 96 of 2026, gazetted 30 June 2026), Schedule 2** [V] [18 pp.20424–20426].

| Tax years 2026-27 and 2027-28 | Rate |
|---|---|
| First ৳400,000 | 0% |
| Next ৳300,000 | 10% |
| Next ৳400,000 | 15% |
| Next ৳500,000 | 20% |
| Next ৳2,000,000 | 25% |
| Balance | 30% |

- Tax-free limit: women and age 65+ ৳450,000; third gender and persons with disability ৳525,000;
  gazetted war-wounded freedom fighters and July 2024 injured ৳550,000. Parent/guardian of a disabled
  child: ৳50,000 more per child.
- Minimum tax ৳5,000 (৳1,000 for a new taxpayer) once income passes the limit.
- 2028-29 and 2029-30 start at ৳450,000 and 2030-31 at ৳500,000, with a new 35% top rate. So the slabs
  must be effective-dated data.
- Employment-income exemption of one-third up to ৳500,000: [S] only – **CONFIRM**.
- The product ships a **tax estimate** that HR can switch on. Off by default: TDS method, investment
  rebate and exemptions need the company's accountant.

### 3.3 Salary structure, bank and wallet files
- Unpaid leave is deducted as monthly basic ÷ 30 per day. We found no official divisor for this case [I] – **CONFIRM**.
- There is no legal split of gross into basic/house/medical/conveyance in the sources we read [I]. The
  product keeps the components as entered.
- BEFTN needs account name and number, bank, branch, 9-digit routing number and amount [S]. Each bank has
  its own upload template, and wallet bulk files differ too. We export a clearly labelled **generic CSV**;
  the owner must get the exact template from the bank, bKash or Nagad.

### 3.4 Privacy and AI
- Bangladesh's Personal Data Protection Ordinance was gazetted in November 2025 and treats biometrics as
  sensitive data needing consent [S]. **CONFIRM** the date it takes effect. So selfie, GPS and face features
  stay opt-in, with a stored consent record.
- EU AI Act: AI used in employment is high-risk; its obligations appear to have been deferred to December
  2027 [S]. We adopt the discipline: notice, log, human decision.

---

## 4. Trends: adopt, adapt or reject

| Trend | Decision | Why |
|---|---|---|
| Phone-first self-service | **Adopt now** | Clock-in, payslip and leave are the most-used mobile actions [C] [5]; local need is the same |
| Device push attendance (ZKTeco ADMS) | **Adopt now, as an adapter** | Table stakes locally. The public PDF describes push over HTTP(S) but not the field layout [17], so it needs a test with a real device |
| Bank and wallet export | **Adopt now** as generic CSV | Table stakes locally |
| Explainable match score | **Adopt now** | Current one is broken; show matched and missing skills, never auto-reject |
| People analytics with lineage | **Adopt now, descriptive** | Show the fields and formula behind each number |
| Attrition "risk score" | **Reject for now** | No history to validate a model; an unproven score about a person is unfair |
| Agentic AI | **Adapt** | Existing assistant proposes, a human confirms, everything is logged. Gartner expects over 40% of agentic projects to be cancelled by 2027 [S] |
| MCP server | **Next** | Read-only, scoped API keys. A local rival already advertises one [C] [9] |
| OKR, 360, pulse, recognition | **Next** | Useful after payroll and attendance are right |
| Skills taxonomy, internal jobs | **Next** | Needs skills data on employees first |
| Shift rotation, offline punch | **Next** | Needs a sync and conflict policy |
| E-signature | **Next, as "acknowledged electronically"** | Legal signature status needs a certified authority – **CONFIRM** |
| Earned-wage access | **Later** | Touches lending rules – **CONFIRM**. Advances already fit the loan ledger |
| Face or CCTV attendance | **Reject** as default | Sensitive data; only ever optional and with consent |
| CV parsing | **Later** | Reliable PDF parsing needs an optional dependency |

---

## 5. UX and technology decisions

### 5.1 UX patterns to use
1. **Three different homes** [6]: employee = task list, manager = approvals, HR = analytics.
2. **A visible step sequence** for joining and exit [6].
3. **Every KPI has its trend or context** [6].
4. **Two taps** to clock in, open a payslip or apply for leave.
5. Tables become cards on phones; designed empty, loading and error states.
6. WCAG 2.2 AA: visible focus, 24 px minimum targets (we use 44), no memory test at sign-in.

### 5.2 Technology
| Choice | Licence | Decision |
|---|---|---|
| Python standard library + SQLite (WAL, indexes) | PSF / public domain | **Keep.** Core still runs with `python3 app.py` |
| Vanilla JS ES modules, CSS layers, container queries | – | **Adopt.** No build step |
| View Transitions, scroll-driven animation | Web standards | **Adopt** as progressive enhancement |
| 3D: CSS transforms plus a small hand-written WebGL layer | – | **CSS only since v0.8.0;** WebGL retired by the brand prompt. Three.js (MIT, npm 0.188.0 [V]) is a large download for a few hundred particles |
| Server-sent events | Web standard | **Next.** Polling is enough today |
| TypeScript | Apache-2.0 | **Not now.** It would add a build step. JSDoc types where useful |
| WebAssembly | – | **Reject for now.** Match scoring takes microseconds; no measured need |
| Rust or Go service | – | **Reject for now.** No load that needs it |
| PostgreSQL adapter | – | **Later**, if SQLite's single writer becomes a limit |

The brief asks for more languages "only where it clearly wins". On that test TypeScript, WebAssembly and
Rust/Go do not qualify yet. We would rather say so than add them for show.

---

## 6. Gap analysis

| Module | State at v0.6.0 | Status |
|---|---|---|
| Careers and apply | Works; deleted jobs leak | Have, fix |
| Applicant ranking | Always 0 | Broken |
| Exam chain | Strong design; one open back door, guest submit broken | **Differentiator**, fix |
| Viva and blind marking | Works; ignores assignments | **Differentiator**, fix |
| Locked CV snapshots | Works | **Differentiator** |
| Offer and joining | Works; accept before offer | Have, fix |
| Attendance | QR, geofence, CSV; no device push | Partial |
| Leave | No balance or overlap check | Partial |
| Payroll | Basic; no OT, tax, bonus, proration | Partial |
| Bank / wallet file | None | Missing |
| HRMS records | 12 kinds; no real screens for several | Partial |
| Approvals | List without actions | Broken UI |
| Analytics | Raw JSON | Missing UI |
| Employee mobile home | None | Missing |
| Notification centre, calendar, command palette | None | Missing |
| OKR, 360, pulse, recognition | None | Missing |
| Security | See S1–S9 | Broken |
| Webhooks and API keys | Stored only | Broken |
| EN/BN | Navigation only | Partial |
| PWA | Manifest without icons or offline page | Partial |

---

## 7. Roadmap

Effort: S under a day, M a few days, L a week or more (for a human team).

### Now
| # | Item | Value | Effort | Risk | Depends on | Acceptance test |
|---|---|---|---|---|---|---|
| N1 | Close S1–S9 | Protects pay and personal data | M | Clients using open endpoints must sign in | – | Signed-out calls get 401; role escalation gets 403; test for each |
| N2 | Exam integrity: one guarded path, guest submit, no marks leak | Exam trust | M | Live exam flow | N1 | Early, second or PIN-less start refused; guest completes the paper |
| N3 | Payroll accuracy: EMI ends, Paid rows locked, proration, OT, optional tax/PF/bonus | Correct pay | M | Money | Owner confirmation for optional rules | Worked examples in tests; tax matches the gazette |
| N4 | Attendance: holidays, right shift, own records, device push adapter | Reliable attendance | M | Device unverified | N1 | Holiday is never Absent; duplicate punch ignored |
| N5 | Hiring: match score fixed and explained, legal status moves, deleted jobs hidden | Faster hiring | S | – | – | Match over 0 with reasons |
| N6 | Bank / wallet generic CSV | Less manual work | S | Template differs by bank | N3 | Totals equal the run; missing accounts listed |
| N7 | Real screens for every staff module; approvals with buttons | Product is usable | L | Large UI change | N1 | No raw JSON; each action clicked in a browser |
| N8 | Employee phone home | Self-service | M | – | N4 | Clock-in, payslip and leave in two taps at 360 px |
| N9 | Design system, 3D, motion, dark mode, EN/BN, accessibility | Quality | L | Slow phones | N7 | No overflow 320–1440 px; reduced-motion respected; contrast passes |
| N10 | Performance: WAL, indexes, compression, caching | Speed | S | – | – | Lighthouse targets, reported as measured |
| N11 | Honest copy; webhooks and API keys that work | Trust | S | – | N1 | No claim without a feature; signed webhook received |

**Status, 2026-12-22 (v0.7.0): N1–N11 are built.** Still open: N4 needs a real device, N6 needs your bank's
template, and N3's optional rules need confirmation. Lighthouse on the phone profile, local server: performance 99–100,
accessibility 100, best practices 100, LCP 1.5–2.0 s, CLS 0.005. A real mid-range phone was not available.

**Status, 2026-12-22 (v0.8.0): built from Next** – goals, 360°, pulse, recognition, skills, internal jobs, rotation,
offline punch, interview clash check, confirmed policies, checklists and the MCP server. **Not built:** push notifications
(need HTTPS and server keys) and server-sent events (polling is enough today). Brand research is in `docs/brand/RESEARCH.md`;
it replaces the earlier font choice and the WebGL decision in this file.

### Next
| Item | Value | Effort | Risk | Depends on | Acceptance test |
|---|---|---|---|---|---|
| OKR, 360, pulse, recognition | Performance | L | Anonymity in small teams | N7 | Pulse hidden below a minimum group size |
| MCP server, read-only | AI access | M | Data exposure | N1, N11 | Out-of-scope key refused; every call logged |
| Shift rotation, offline punch | Field staff | M | Clock tampering | N4 | Offline punch syncs once and is marked |
| Skills taxonomy, internal jobs | Mobility | M | Data entry | N5 | Employee sees match and gaps |
| Interview scheduling | Hiring speed | M | – | N7 | Clash detected |
| Acknowledged documents, IT checklist | Joining | M | Legal status | Owner | Time-stamped record with document hash |
| Push notifications, server-sent events | Speed | M | Key management | HTTPS hosting | Falls back to polling |

### Later
| Item | Value | Effort | Risk | Depends on | Acceptance test |
|---|---|---|---|---|---|
| CV file parsing | Less typing | M | Accuracy | Optional package | Candidate confirms every field |
| Gratuity, WPPF, final settlement | Compliance | L | Legal | Lawyer/accountant | Signed-off examples |
| Earned-wage access | Benefit | L | Regulation | Legal advice | – |
| PostgreSQL adapter | Scale | L | Two databases to test | Measured need | Same suite on both |

---

## 8. What the owner needs to provide
1. The original compass logo (SVG preferred).
2. Lawyer/accountant confirmation of every **CONFIRM** rule.
3. Upload templates from your bank and from bKash/Nagad.
4. One ZKTeco device model and serial for a real push test.
5. Google OAuth client, hosting, domain and HTTPS.

---

## 9. Sources
All accessed 2026-12-22.

1. BambooHR pricing – https://www.bamboohr.com/pricing/
2. Rippling pricing – https://www.rippling.com/pricing
3. Gusto pricing – https://gusto.com/product/pricing (refused automated access; figures from search summary)
4. HR Tools Nav, trends 2026 – https://hrtoolsnav.net/blog/hr-tech-trends-2026
5. OutSail, mobile experience – https://www.outsail.co/post/the-2026-hris-mobile-experience
6. AdminLTE, HR dashboards – https://adminlte.io/blog/hr-dashboard-design-examples/
7. All Next Ver, HRM in Bangladesh – https://allnextver.com/hrm-software-in-bangladesh/
8. ManobHR – https://manobhr.com/
9. Unnish – https://hrms.unnish.com/best-hr-software-bangladesh
10. Jibika Plexus – https://jibikaplexus.com/
11. Shomvob – https://shomvob.com/hris
12. Frappe HR licence – https://raw.githubusercontent.com/frappe/hrms/develop/license.txt
13. OrangeHRM licence – https://github.com/orangehrm/orangehrm
14. Horilla licence – https://raw.githubusercontent.com/horilla-opensource/horilla/master/LICENSE
15. Odoo licence – https://raw.githubusercontent.com/odoo/odoo/18.0/LICENSE
16. IceHrm licence – https://raw.githubusercontent.com/gamonoid/icehrm/master/LICENSE
17. ZKTeco Push SDK, general introduction, 2012 – https://cdn.tvc.mx/media/92189/General-Introduction-of-PUSH-SDK-Protocol.pdf
18. **Finance Act 2026**, National Board of Revenue – https://nbr.gov.bd/uploads/acts/Finance_Act_2026.pdf
19. **Bangladesh Labour Act 2006**, official English gazette text, 28 September 2015 (https://faolex.fao.org/docs/pdf/BGD215456.pdf). It
    predates the 2018 and 2026 amendments, so amended sections are cited from [20]. Current Bangla text:
    https://bdlaws.minlaw.gov.bd/act-952.html
20. **Bangladesh Labour (Amendment) Act 2026**, gazette copy – https://trw.co/wp-content/uploads/2026/12/bangladesh-labour-amendment-act-2026-bangladesh-gazette-61202.pdf
21. **Bangladesh Labour Rules 2015**, gazette copy – https://trw.co/wp-content/uploads/2026/12/bangladesh-labour-rules-2015-bangladesh-gazette-14079.pdf
22. TRW Law Firm guide – https://trw.co/bangladesh-labour-amendment-act-2026/
23. BD Advocacy – https://bdadvocacy.com/guides/gratuity-provident-fund-wppf-bangladesh/ and https://bdadvocacy.com/guides/income-tax-rates-tax-free-limit-bangladesh/
24. The Business Standard, 9 April 2026 – https://www.tbsnews.net/bangladesh/parliament-passes-labour-bill-layoff-compensation-trade-union-rights-among-key-reforms

**Not checked:** changes made by the 2018 amendment to sections we cite from [19], the 2026 amendment to the
Labour Rules, and NBR's salary-TDS circular. These are part of the legal confirmation above.
