# True North Central HR — Brand Build Prompt v2 (phased)

> **Replaces** the single-paste brand prompt. Same goals, sequenced so each phase is a
> reviewable PR instead of one unreviewable change.
> **Owner:** Abu Samet Ibna Haque, True North Digital.
> **Run in:** Claude Code, inside `abusamet/true-north-central-hr`.
>
> **Commit these three files BEFORE starting, then work from them:**
> - `docs/brand/RESEARCH.md` — R1/R2 complete, cited, labelled fact/vendor/inference
> - `docs/brand/CONTRAST.md` — 36 pairs machine-verified, 0 failures
> - `tokens.css` — generated, three-layer token architecture
>
> R1 and R2 are **done**. Do not redo them. Read RESEARCH.md first — it overrides the
> original brief in four places, listed below.

---

## Corrections to the original brief — these are settled, do not re-litigate

1. **Bangla face is Noto Sans Bengali, not Hind Siliguri.** The original listed them as
   interchangeable. They are not. Hind Siliguri's Bangla digits have varying widths that stay
   uneven even with `tabular-nums`; Noto Sans Bengali's are uniform. For a product whose core
   output is payslips and salary tables, misaligned digit columns are disqualifying. Hind
   Siliguri stays as a fallback name only and is never downloaded. Evidence: RESEARCH.md R2.2.
2. **The gold focus ring must be gold-700 on light surfaces, not gold-500.** Gold-500 on white
   is 2.42:1 and fails WCAG 2.2 SC 1.4.11 (needs 3:1). Gold-700 on white is 4.97:1. On navy
   surfaces, gold-400 (9.42:1) is correct. Evidence: CONTRAST.md.
3. **Gold IS permitted as text on navy surfaces.** Gold-500 on navy-900 is 6.72:1 and passes
   AA for normal text. The original brief's blanket ban on gold-as-text was too broad — it
   holds on light surfaces only. Key numbers in gold on the navy sidebar are allowed.
4. **A QR code on the admit card is not a Bangladeshi convention.** No Bangladeshi admit card
   we found uses one. Roll No. and Tracking ID stay primary and largest. The QR supplements;
   it never replaces them. Evidence: RESEARCH.md R2.3.

Additionally: **the optional WebGL gold-particle layer is deferred indefinitely.** Ship the
CSS-3D compass orbit only. It carries real performance risk on mid-range Android and no
functional benefit.

---

## Rules that apply to every phase

- **Backup branch first**, before the first commit: `git checkout -b brand/backup-pre-v2 && git push -u origin brand/backup-pre-v2`
- **One phase = one PR.** Never combine phases. If a phase's diff exceeds roughly 600 lines,
  split it further and say so.
- **Nothing is deleted.** Superseded CSS is commented with a pointer to its replacement, or
  moved, never dropped.
- **The one-command zero-install run must work at the end of every phase.** If a phase breaks
  it, the phase is not done.
- **Verify in a real browser before claiming a phase complete.** Report what you actually
  loaded and looked at, and what you did not. Never report a surface as verified because the
  code looks right.
- **Report honestly.** At the end of each phase, state: verified / changed but unverified /
  not attempted. If something is broken and you could not fix it, say so rather than
  narrowing the claim.
- **No real candidate or employee data** in any screenshot, fixture or demo. Generate
  synthetic Bangladeshi names and IDs.
- **Exam integrity and blind-marking behaviour must not change.** If a brand change would
  touch either, stop and ask.
- **Components consume semantic tokens only** (`--tn-text-primary`, `--tn-action-bg`,
  `--tn-focus-ring`). Never the palette layer (`--tn-navy-500`) directly. No hard-coded hex
  anywhere outside `tokens.css`.

---

## GATE 0 — Backup and inventory (no visual change)

**Goal:** know what exists before changing anything.

1. Create the backup branch.
2. Inventory, as a committed file `docs/brand/INVENTORY.md`:
   - Every template/page/partial and which surface it belongs to.
   - Every CSS file, and every hard-coded colour value found, with file and line.
   - Every font currently loaded, from where, and whether self-hosted.
   - Every place a logo or icon asset is referenced.
   - Every print/PDF path (admit card, payslip, appointment letter).
3. **Do not change a single visual.** This PR adds documentation only.

**Gate:** inventory committed and the hard-coded-colour list is complete. The rest of the
work is sized against this list.

---

## GATE 1 — Audit (R3) — still no visual change

**Goal:** the gap list the design system has to close. RESEARCH.md explicitly leaves this
undone because it needs the running product.

1. Run the product. Screenshot every surface, at 320px / 768px / 1440px, in EN and BN:
   career portal, candidate/guest dashboard, exam waiting room, exam screen, admit card,
   HR admin, attendance, payroll/payslip, emails/notifications, PWA icon, print/PDF.
2. Commit to `docs/brand/AUDIT.md`, one row per inconsistency: surface, what is wrong
   (colour / font / logo version / spacing / button style / Bangla rendering), and severity.
3. Flag separately any surface where **Bangla currently renders badly** — clipped conjuncts,
   cramped line-height, mismatched digits. These are correctness bugs, not styling.
4. Flag separately any place a **balance or total is shown without its pending component**
   (leave balance, payroll total, exam seat count). RESEARCH.md R1.4 explains why this is the
   highest-value finding in the benchmarking literature.

**Gate:** audit committed. Phases 2+ must close rows in this file and reference them by row.

---

## GATE 2 — Tokens wired in

**Goal:** `tokens.css` is the single source of colour, space, type, radius, motion.

1. Commit `tokens.css` and `scripts/emit.py` (the generator) and `docs/brand/CONTRAST.md`.
2. Load `tokens.css` before all other stylesheets, on every surface including print and email
   where possible.
3. Replace hard-coded hex values from the GATE 0 list with semantic tokens. Work file by file.
4. Implement the light/dark switch: `prefers-color-scheme` respected, manual toggle
   persisted per user, `[data-theme]` on the root element.
5. Add a CI check or a script that **fails if a hex colour appears outside `tokens.css`.**

**Gate:** zero hard-coded hex outside `tokens.css`; both themes render on every surface from
GATE 0's list; the contrast table regenerates unchanged.

---

## GATE 3 — Typography and Bangla

**Goal:** text is correct in both scripts before anything decorative is added.

1. Self-host and subset: Public Sans (or Inter) for EN, **Noto Sans Bengali** for BN,
   JetBrains Mono (or similar) for IDs, serials and codes. `font-display: swap`. No layout
   shift — set explicit metrics overrides or size-adjust.
2. Apply `--tn-font-bn` to all Bangla text; Bangla body line-height floor 1.65; **never add
   letter-spacing to Bangla.**
3. Tabular numerals on every payroll figure, salary table, attendance count and balance.
4. EN / BN digit toggle, persisted with the language choice.
5. **Test, and commit the evidence as screenshots:**
   - conjuncts: ক্ষ, ঞ্জ, স্ত্র, ক্ত, দ্ধ rendered without clipping at the tightest
     line-height used anywhere in the product
   - mixed EN/BN on one line
   - both digit sets in a right-aligned currency column — digits must align
     digit-under-digit
   - a long Bangla job description at 320px
6. Where text is measured or drawn in JS, await font load first
   (`await document.fonts.load('16px "Noto Sans Bengali"')`).

**Gate:** the currency-column alignment screenshot in Bangla digits is the pass/fail test. If
digits do not align, the phase is not done.

---

## GATE 4 — Logo system — **BLOCKED, do not start without the file**

**Hard dependency:** the original True North Digital navy/gold compass logo file from the
owner. It is the only approved source.

**If the file is not in the repo, stop this phase and say so.** Do not substitute a generic
compass, do not draw an "N", do not generate a replacement, do not trace from a screenshot.

Once the file exists:
1. Never redraw, recolour, stretch, rotate the needle, or add effects. If a vector is needed,
   trace it faithfully and **get owner approval before shipping**; keep the raster original
   as fallback.
2. Lockups: mark alone; mark + "True North Central HR" horizontal; stacked; mark +
   "Central HR" compact for sidebar/app bar; monochrome navy; monochrome white; true black
   for print.
3. Clear space = height of the compass needle's north point, all sides. Minimums: mark ≥20px
   screen / 6mm print; lockup ≥120px.
4. Placement: top-left in product chrome; centred on auth and exam waiting screens;
   top-centre on admit card and payslip headers.
5. Generate by script, so they never drift: favicon and PWA icons (16/32/180/192/512 +
   maskable), OG image template (1200×630), email header, admit-card header, payslip header.
   Commit the script.
6. Misuse page in the style guide: stretched, recoloured, low-contrast, on a busy photo,
   drop shadow/bevel, rotated needle — shown as don'ts.
7. Admin logo manager: owner uploads/replaces the mark once, every surface updates. Ship with
   the original compass as default. This only works if GATE 2 is complete.

**Gate:** every generated asset traces back to the one source file, by script.

---

## GATE 5 — Components, all states

**Goal:** the component layer, brand-applied, before any surface work.

Buttons, inputs/selects/date-pickers, tables (dense + comfortable), cards, KPI tiles with
deltas, pipeline/kanban, step-sequences, tabs, sidebar/topbar, command palette, toasts,
modals/drawers, empty/loading/error states, badges/chips, charts, calendar, org chart.

Every component, every state: default / hover / focus / active / disabled / loading / error,
EN + BN, light + dark, 320px → ultrawide.

Non-negotiable in this phase:
- **Focus is always visible**, using `--tn-focus-ring` (gold-700 light, gold-400 dark).
  Never `outline: none` without a replacement that meets 3:1.
- **Status is never colour-alone.** Measured under simulated deuteranopia, the warning and
  danger text colours sit at an OKLab distance of 2.6 — effectively identical. Every status
  carries an icon and a text label, and status icons are **distinct by shape**, not only
  colour. This is a hard requirement with evidence behind it, not a preference.
- Inputs use `--tn-border-component`, not `--tn-border-subtle`. The subtle hairline is
  decorative only and is intentionally below 3:1.
- Gold fills take navy text only.

**Gate:** a state matrix rendered in the style guide (GATE 8), every cell visually checked.

---

## GATE 6 — Surfaces, one PR each

In this order, because it runs from highest trust-risk to lowest:

1. **Payroll / payslip** — maximum clarity, no decorative noise, tabular figures, pending
   components shown.
2. **Exam mode + waiting room** — distraction-free, high contrast, timer and integrity cues
   calm and clear, never threatening. Do not alter integrity behaviour.
3. **Admit card (print)** — follow the Bangladeshi convention documented in RESEARCH.md R2.3:
   issuing authority top-centre, then Post, Roll No., Tracking ID, Job ID, Name, Mother's
   Name, Father's Name, centre/date/time, numbered instructions, signature block. Roll No.
   and Tracking ID largest. QR supplements only. Must be correct in pure black-and-white A4.
4. **HR admin** — dense tables, filters, bulk actions, KPI strip with deltas. Brand present
   but quiet.
5. **Attendance / leave** — colourblind-safe states, icon + label always.
6. **Candidate / employee** — warm, spacious, "what needs me today" task home, big touch
   targets, progress always visible. Consider Deel's intent-selector pattern structurally.
7. **Manager** — approvals queue, team calendar, step-sequences with status.
8. **Career portal** — the most expressive surface; compass motif permitted here.
9. **Emails / notifications** — EN, BN and Banglish; inline-safe CSS.
10. **PWA / app icon.**

Each PR: close named rows from `AUDIT.md`, and attach before/after screenshots (desktop +
mobile, EN + BN, light + dark).

**Gate:** no unbranded surface remains from the GATE 0 list.

---

## GATE 7 — Motion and 3D (last, and cuttable)

1. Motion tokens only: 120/200/320ms, transform and opacity only. List stagger capped.
   Skeleton loaders with the compass-needle micro-animation. `prefers-reduced-motion` fully
   honoured — verify by actually enabling it.
2. CSS-3D compass orbit on auth/careers landing. Card tilt ≤8°, pointer-fine only.
3. **No WebGL.** Deferred, per the correction above.
4. The page must be complete and fast with all of this removed. Prove it: measure with motion
   disabled.

**Gate:** Lighthouse mobile ≥90 performance / ≥95 accessibility, LCP <2.5s, CLS <0.1,
measured on a throttled mid-range Android profile — not on desktop. Report the actual numbers.
If they are not met, the 3D comes out, not the budget.

---

## GATE 8 — Style guide and brand docs

1. `/brand` route (admin-only) rendering every token, component and state live, in both
   themes and both scripts. This is the regression surface for everything above.
2. `docs/brand/BRAND.md` — the strategy layer that was not part of this build:
   name architecture (master brand True North Digital; product True North Central HR; short
   form "Central HR"; descriptive module names only — Careers, Exams, Attendance, Leave,
   Payroll, People; **never invent sub-brand names**); three positioning lines in EN and BN
   with one recommended, Bangla natural rather than machine-literal; the compass brand idea
   and its motif derivations; audience tone for candidates / employees / HR admins / owners
   with do-and-don't copy examples in EN, BN and Banglish; and the trust rules.
3. `docs/brand/DESIGN-SYSTEM.md` — how to use the tokens, with the component rules from
   GATE 5 and a pointer to CONTRAST.md.

**Trust rules, restated because they are the brand position and not boilerplate:** never fake
testimonials, client logos, statistics or AI capability. The Bangladeshi HR category is full
of self-declared "best in Bangladesh" claims (RESEARCH.md R2.1) — not making them is a
differentiator. Honest states such as "Google sign-in not configured" are styled as
first-class UI, never as errors.

---

## Definition of done

- Every row in `AUDIT.md` closed or explicitly deferred with a reason.
- Zero hard-coded hex outside `tokens.css`; CI enforces it.
- `CONTRAST.md` regenerates with zero failures.
- Bangla currency columns align, with a screenshot proving it.
- Every asset traces to the one approved logo file, by script.
- One-command zero-install run works.
- Lighthouse targets met and reported as real numbers.
- A written statement of what is verified versus pending.
