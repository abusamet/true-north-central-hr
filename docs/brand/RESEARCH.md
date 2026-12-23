# RESEARCH.md — HR-tech brand design + Bangladesh context

**Owner:** Abu Samet Ibna Haque, True North Digital
**Product:** True North Central HR
**All sources accessed:** 2026-12-23
**Status of this document:** R1 and R2 complete. **R3 (product audit) is NOT complete** —
it requires access to the running product and cannot be done from research alone. See
"Gate 3" in the companion prompt.

## How to read the labels

Every claim below carries one of three labels. They are not interchangeable.

- **[FACT]** — stated directly by a primary source (the company itself, a government
  document, a published standard) or computed/measured directly.
- **[VENDOR]** — a marketing or self-promotional claim. May be true. Not independently
  verified. Includes agency case studies and directory listings written to sell.
- **[INFER]** — our reading. Not stated by any source.

## Honest limitation, stated up front

The brief asked how eleven HR brands "survive inside a dense product UI (tables, payroll,
approvals)". **Most of that is not publicly verifiable.** Those screens sit behind paid
logins. What is public is the marketing brand, press announcements, public design-system
documentation, and third-party screenshots of varying age. Where a claim concerns in-product
behaviour and we could not see the product, it is labelled **[INFER]** or **[VENDOR]** — never
[FACT]. Any future revision that gains real account access should re-verify these.

---

# R1. HR-tech brand design

## R1.0 The four starting-point URLs — verified

All four exist and were read. One needs a caveat.

| Source | Status | Caveat |
|---|---|---|
| feelystudio.com/journal/hr-tech-brand-design-2026 | Live | Design studio's own journal. Trend piece, promotional in nature. |
| creative.navy/blog/hr-software-ux-benchmarking-2026/ | Live | UX agency's own publication; promotes its consulting. Self-admits that Grove HR, Pinpoint and Crew lacked documentation to assess, that some statistics are second-hand, and that its review data may skew negative. |
| uiskillbook.com/design-md/rippling | Live | **Community-written. The page itself states it was not written by Rippling or by UI Skillbook.** Treat every hex value on it as [INFER], not [FACT]. |
| adminlte.io/blog/hr-dashboard-design-examples/ | Live | Template vendor's blog. Pattern observations are useful; examples include its own and third-party templates. |

**[INFER]** None of the four is a primary brand source. They are useful for orienting, and
two of them (creative.navy, adminlte.io) make structural arguments worth taking seriously.
None should be cited as authority for a specific competitor's colour or type.

## R1.1 Patterns the brief asked us to confirm

### "People before technology — real people, not AI imagery" — CONFIRMED
**[FACT]** The feelystudio piece identifies a move toward candid photographs of real workers
and named experts instead of AI-generated imagery, and cites a Workday survey finding that
only 42% of employees trust their employer to use AI in ways that benefit them.
**[FACT]** Gusto states it refreshed its photography and illustration specifically to
represent the diversity of its customers and put people at the centre.
→ **ADOPT.** See R2 for why this matters more, not less, in Bangladesh.

### "Warmer, more characterful palettes and type than corporate blue" — CONFIRMED
**[FACT]** feelystudio identifies movement away from corporate blue toward copper, burgundy,
pink and yellow, and toward serif wordmarks and headlines.
**[FACT]** Gusto's 2026 refresh kept the wordmark and changed everything around it: warmer
and brighter reds, more confident blues, an added pink accent, and two custom typefaces
(Gusto Brut and Gusto Matter).
**[FACT]** BambooHR's identity is built on green with a soft rounded serif for headlines.
**[FACT]** Teamtailor's palette is led by a strong pink against a near-black ink.
**[FACT]** Employment Hero/Humi stated explicitly that its old palette was typical tech-blue,
which made the brand rational but cold.
→ **ADAPT, do not adopt.** True North's navy is already locked and is squarely "corporate
blue". The warmth has to come from somewhere other than the identity colour: from the gold
accent, from type with character, from real photography, and from generous spacing on
candidate-facing screens. **Changing the navy is out of scope and off the table.**

### "Modular marks that scale from billboard to app icon" — CONFIRMED
**[FACT]** feelystudio identifies modular identity systems built from repeatable units, with
logos that scale from billboards to app icons so new products fit without a new look.
**[FACT]** Teamtailor's 2026 redesign is described by its creative director as a coordinated
system of typography, colour, imagery and graphics rather than a wordmark alone, with the
explicit rule that no single character should dominate the wordmark.
→ **ADOPT.** This is exactly the compass-motif-kit approach already in the brief.

### "One system serving two or three audiences" — CONFIRMED, and it is the strongest finding
**[FACT]** The adminlte.io analysis argues HR dashboards fail by not deciding whose screen
they are, and recommends choosing the audience first and building separate views for
employee, manager and HR team.
**[FACT]** It observes HiBob leading with an employee-facing home screen of tasks rather than
admin analytics; Rippling presenting onboarding as a sequence of steps with status rather
than as a record; Deel opening with an intent selector that asks what the user came to do;
and Lattice making goals the central object with people attached as owners.
**[FACT]** Deel's stated goal for its 2025 rebrand was a global identity that would resonate
with enterprise customers while building trust with companies of every size — one identity
across very different buyer sizes.
→ **ADOPT WITHOUT RESERVATION.** This maps directly onto the brief's "one brand, three
densities". The Deel intent-selector pattern is worth copying structurally (not visually)
for the candidate/employee landing.

### "AI as trusted assistant with human approval, never autonomy theatre" — CONFIRMED
**[FACT]** creative.navy argues AI layers are being added on top of broken navigation and
bypass structural problems rather than solving them.
**[FACT]** feelystudio notes companies giving their AI capabilities separate names, and lists
explainable decisions and accurate pay among the foundations of trustworthy HR tech.
→ **ADOPT.** Reinforces the brief's existing trust rules. **REJECT** the sub-naming pattern:
the brief already forbids inventing sub-brand names per module, and that rule is right for a
product this size.

## R1.2 Patterns we REJECT for True North Central HR

- **Custom commissioned typefaces** (Gusto Brut/Matter, Figma Sans). **[FACT]** Gusto and
  Figma both commissioned bespoke faces. **REJECT** — cost, and no Bangla cut would exist.
  A custom face that cannot render Bangla would split the identity across two scripts, which
  is worse than using a well-made open face for both.
- **Mascot-led warmth.** **[FACT]** BambooHR has a panda; Gusto's 2026 refresh added a mascot
  named Penny with its own animation. **REJECT** for product surfaces. A mascot on a payslip
  or an exam screen undermines the calm the brief demands. Permissible at most on marketing
  empty states — and the compass motif already does that job.
- **Pink/warm-led palettes** (Teamtailor). **REJECT** — conflicts with locked navy/gold.
- **Name shortening for the AI era.** **[FACT]** feelystudio identifies companies shortening
  names and adopting platform names. **REJECT** — name architecture is already fixed.

## R1.3 Design-system architecture — the one thing to copy exactly

**[FACT]** Workday's Canvas design system uses a three-layer token structure: **base tokens**
(raw values like hex codes, maintained centrally and rarely used by product teams), **system
tokens** (what product teams actually consume when customising or building components), and
**brand tokens**. Workday states this structure lets the system team change base values
without breaking the intended use of system and brand tokens.
**[FACT]** Canvas ships tokens as a separate installable package consumed via CSS variables.
**[FACT]** Gusto's engineering team has publicly described its rebrand as requiring
substantial engineering work, and its design-system role descriptions name semantic and
functional token architecture as an owned responsibility.
**[FACT]** Robin Rendle's account of the Gusto web-app rebrand reports that rebranding
required far more than colour and font swaps: a consolidated design system, refactoring of
almost every component, and fixing hundreds of accessibility problems.

→ **ADOPT the three-layer split.** `tokens.css` as delivered implements exactly this:
a raw palette layer (`--tn-navy-500`), then a semantic layer (`--tn-text-primary`,
`--tn-action-bg`, `--tn-focus-ring`) that components consume. **Components must never
reference the palette layer directly.** This is what makes the admin logo/theme replacement
in the brief possible without touching component code.

→ **[INFER] Budget warning drawn from the Gusto account:** a brand refresh across a live
product is mostly component refactoring and accessibility repair, not visual design. Expect
the same here. Plan the phases accordingly.

## R1.4 What the benchmarking says about the product itself

**[VENDOR/INFER — agency's own review data, self-admittedly possibly skewed negative]**
creative.navy reports: ADP Workforce Now retains navigation problems despite a redesign;
BambooHR's redesign improved navigation but time-off balances omit pending requests;
Greenhouse has excessive click depth and a rigid scheduling model; Workable reviews most
positively; Rippling reviews describe a cluttered interface. It names the core failure
"sense decay" — the interface drifting from the work users are actually doing.

→ **ADOPT as a test, not as a fact.** The actionable part is its recommendation to check
whether displayed data is accurate at the moment of decision. For this product that becomes
a concrete rule: **a leave balance, an exam seat count or a payroll total must show its
pending/unsettled component, or it is lying at the moment it matters most.** That is a
product-correctness rule the brand system should make visible (a pending state that is
styled as first-class, not as a muted afterthought).

---

# R2. Bangladesh context

## R2.1 The local market

**[FACT]** PiHR was founded in 2018, is based in Bangladesh, and publishes price tiers by
headcount band — resellers list ৳2,500/month (1–25 employees), ৳4,000 (26–50), ৳6,000
(51–100), and a larger tier above, excluding VAT and tax.
**[VENDOR]** PiHR describes itself as the largest HR software company in Bangladesh with
400+ companies and 40+ features.
**[VENDOR]** A software directory states PiHR's interface primary language is English,
calling that standard for business software.
**[VENDOR]** PeopleDesk is built by iBOS (AKIJ iBOS) and is positioned as covering
recruitment through retirement with Bangladesh labour-law compliance, multi-branch
hierarchy, bank and mobile-banking salary disbursement, and biometric integration; industries
named are manufacturing, retail chains, garments and logistics.
**[FACT]** Shomvob was founded in 2022, is Dhaka-based, focuses on blue- and silver-collar
workers (drivers, restaurant staff, data-entry operators, electricians, technicians, delivery
riders, storekeepers), raised a $1M pre-seed led by Cocoon Capital, and was named to the
Forbes Asia "100 to Watch" list for 2025.
**[VENDOR]** Shomvob reports 1.8 million registered job seekers, 2M+ Play Store downloads,
6M+ job applications processed and 300,000 monthly active job seekers.
**[FACT]** Shomvob's own account of the market: Bangladeshi workers have historically
depended on middlemen (*dalals*) to find jobs, and most existing online job portals were
built for white-collar, degree-holding professionals.
**[FACT]** Bdjobs, the largest local jobs platform, launched a blue-collar and special-skills
segment in 2015.

### What this means for True North Central HR

**[INFER]** Three things follow, and they are the most commercially useful findings in this
document.

1. **The local category convention is English-language, English-digit, desktop-first HR
   admin software.** PiHR and PeopleDesk are sold to HR managers and factory owners.
   A genuinely bilingual, mobile-first candidate experience is a real differentiator — but
   only if the Bangla is good. Bad Bangla is worse than English-only, because it signals
   the product was translated rather than built here.
2. **The buyer and the user are not the same person and do not want the same thing.** The HR
   manager buying this compares it to PiHR and PeopleDesk and wants density, compliance
   language, biometric/attendance credibility and printable records. The candidate comes
   from the Shomvob/Bdjobs world on a mid-range Android phone. The brief's "one brand, three
   densities" is not a nice-to-have here; it is the whole positioning.
3. **Trust signals in this market are concrete, not aesthetic.** Labour Act compliance,
   correct overtime and provident-fund handling, biometric device integration, bank and
   mobile-banking disbursement, and a printable record you can file. Design should make
   these legible, not decorate around them. **This is also why the brief's "no fake stats,
   no fake client logos, no fake testimonials" rule is a competitive position and not just
   an ethical one** — the category is full of self-declared "best in Bangladesh" claims.

## R2.2 Bangla typography — the brief's recommendation is WRONG for this product

The brief lists "Hind Siliguri / Noto Sans Bengali class" as if interchangeable. **They are
not, and the difference is decisive for a payroll product.**

**[FACT]** Measured Bangla digit widths at 13px: Hind Siliguri's Bangla digits range from
6.29px to 9.15px and are all different; Noto Sans Bengali's are uniform at 7.76px. The same
source measures Noto Sans Bengali's Bangla digits as sharing a single width of 0.592em, and
reports that in Hind Siliguri, Anek Bangla, Baloo Da 2 and Tiro Bangla the digit widths vary
and **remained uneven even with `font-variant-numeric: tabular-nums` applied.**
**[FACT]** The practical consequence, reported from a real audit of a Bangla payment portal:
with Hind Siliguri, Bangla currency amounts could not line up digit-under-digit in tables
even though the tables already requested tabular figures. That project switched its portals,
sign-in and error pages to Noto Sans Bengali and kept Hind Siliguri only as an unused
fallback name.
**[FACT]** The same measurement set reports Noto Sans Bengali's Bengali WOFF2 at 44KB with a
variable weight and width axis, and gives its x-height as 0.62em at a given size — between
Inter's x-height (0.55em) and cap height (0.73em).
**[FACT]** Independent summaries converge: Noto Sans Bengali for data-heavy products, Hind
Siliguri for lighter marketing sites, Noto Serif Bengali or Tiro Bangla for reading, Baloo
Da 2 for brand headings only; Nikosh is the convention for Bangladeshi *government* documents.
**[FACT]** Bangla needs a line-height of roughly 1.6–1.8, and tracking should never be added
to Bangla.
**[FACT]** Bangla glyphs extend well above and below the Latin baseline; a font whose ascent
and descent are set for Latin can clip Bangla inside a tight line-height.
**[FACT]** Fonts must be loaded before text is measured or drawn, or the fallback gets
measured instead (`await document.fonts.load('16px "Noto Sans Bengali"')`).

→ **DECISION: Noto Sans Bengali is the Bangla face. Hind Siliguri is demoted to fallback
name only and is never downloaded.** This product's core screens are payslips, salary
tables, attendance registers and admit-card serials. Digits that will not align in a column
is a disqualifying defect, not a refinement. `tokens.css` sets `--tn-font-bn` accordingly.

→ **[INFER] Consider Nikosh for the appointment letter specifically**, if that document is
ever meant to read as quasi-official alongside government paperwork. Verify its licence
before shipping; this has not been checked.

→ **Testing requirement (not optional):** conjunct rendering (ক্ষ, ঞ্জ, স্ত্র), both EN and BN
digit sets, mixed EN/BN lines, and clipping at the tightest line-height used anywhere in the
product. Line-height floor of 1.65 for Bangla body is set in the tokens.

## R2.3 Print realities — admit cards follow a real local convention

**[FACT]** Bangladeshi public-sector admit cards (National Board of Revenue, Bangladesh
Atomic Energy Commission, Bangladesh Bank / Bankers' Selection Committee Secretariat) share a
consistent structure: issuing authority and "Government of the People's Republic of
Bangladesh" at the top, then Post applied for, Roll No., Tracking ID, Job ID, candidate Name,
Mother's Name and Father's Name, exam centre/date/time (often literally "To Be Announced
Later"), a numbered list of candidate instructions, and a candidate signature block.
**[FACT]** Instructions on these cards are operational and restrictive — one states the card
serves for written, viva voce and practical examination; another states that bags, ladies'
bags and purses are not allowed in the hall.
**[FACT]** Candidates are instructed to print the card, preserve it, and carry it.
**[FACT]** A research dataset of 4,407 Bangladeshi academic admit card images exists,
standardised at 800×460px — **[INFER]** evidence that these documents are routinely scanned
and OCR'd, which argues for high-contrast, machine-readable field labels.

**[FACT — important correction]** The brief specifies "admit card print-perfect A4 with
compass header + QR". We found **no Bangladeshi admit card using a QR code**. The only QR
precedent located is Pakistan's BISE Lahore adding QR codes to matric roll-number slips.
→ **ADAPT:** a QR is a reasonable addition, but it is **not** the local convention and
invigilators will not be looking for it. **Roll No. and Tracking ID must remain the primary,
largest, most legible identifiers.** The QR supplements them; it never replaces them.
Print the card to behave correctly in pure black-and-white on A4 — the `@media print` block
in `tokens.css` forces black text, black borders, no shadows and no backgrounds.

## R2.4 Mid-range Android reality

**[FACT]** Bangla readers browse heavily on Android phones, where Latin-font fallback
rendering degrades Bangla spacing and line-height.
**[INFER]** Combined with the brief's own performance targets (Lighthouse mobile ≥90,
LCP <2.5s, CLS <0.1, 60fps on mid-range Android), the optional WebGL gold-particle layer in
the brief is the first thing that should be cut if any budget is tight. It carries real risk
and no functional benefit. **Recommendation: ship the CSS-3D compass orbit; defer WebGL
indefinitely.** Self-host and subset both fonts; a 44KB Bangla WOFF2 is affordable, a
full-weight-range download is not.

---

# R3. Product brand audit — NOT DONE

This cannot be completed from research. It requires the running product. The audit must
screenshot and list inconsistencies across: career portal, candidate/guest dashboard, exam
waiting room, exam screen, admit card, HR admin, attendance, payroll/payslip, emails and
notifications, PWA icon, and print/PDF output. See the companion prompt, Gate 3.

---

# Sources

Accessed 2026-12-23.

**Starting points given in the brief**
- https://www.feelystudio.com/journal/hr-tech-brand-design-2026
- https://creative.navy/blog/hr-software-ux-benchmarking-2026/
- https://www.uiskillbook.com/design-md/rippling (community-written; not official)
- https://adminlte.io/blog/hr-dashboard-design-examples/

**HR-tech brands — primary**
- https://design.workday.com/tokens and https://canvas.workday.com/styles/tokens/overview
- https://canvas.workday.com/whats-new/announcements/
- https://canvas.workday.com/help/glossary
- https://gusto.com/company-news/gusto-brand-refresh-2026
- https://gusto.com/company-news/gusto-brand-refresh
- https://engineering.gusto.com/engineering-a-brand-refresh/
- https://robinrendle.com/projects/gusto-rebrand/
- https://www.figma.com/blog/gusto/
- https://www.deel.com/blog/weve-got-a-new-look/
- https://www.deel.com/blog/meet-deel-jola-aerts
- https://www.bamboohr.com/resources/ebooks/behind-the-scenes-ui-2024
- https://brand.greenhouse.com/ and https://brand.greenhouse.com/trademark-guidelines
- https://teamtailor.com/en/productnews/app-redesign
- https://www.teamtailor.com/en/productnews/update-design-improvements-for-your-career-site/
- https://employmenthero.com/en-ca/blog/our-new-visual-identity/
- https://www.figma.com/blog/the-story-of-creating-figma-sans/

**HR-tech brands — secondary**
- https://vectorseek.com/rebranding/gusto-logo-rebrand-2026/
- https://vectorseek.com/rebranding/teamtailor-logo-rebrand-2026/
- https://madegooddesigns.com/bamboohr-brand-guidelines/
- https://madegooddesigns.com/teamtailor-brand-guidelines/
- https://madegooddesigns.com/deel-brand-guidelines/

**Bangladesh market**
- https://shomvob.com/blog/shomvob-job-market and https://shomvob.com/about
- https://en.prothomalo.com/bangladesh/lieb9fbcfk
- https://futurestartup.com/2024/05/24/shomvobs-opportunity/
- https://futurestartup.com/2024/11/05/bdjobs-aims-to-disrupt-informal-sector-and-blue-collar-job-markets/
- https://www.techlandbd.com/shop-software/pihr-software (PiHR price tiers)
- https://www.softwaresuggest.com/pihr and https://softwarefinder.com/hr/pihr
- https://bouncewatch.com/company/pihr
- https://ibos.io/best-hr-and-payroll-software-for-small-and-medium-businesses-in-bangladesh-2026-guide
- https://www.g2.com/products/peopledesk/reviews

**Bangla typography**
- https://maniruzzamanjubayer.com/blog/bangla-interface-typography (digit-width measurements)
- https://github.com/techtemlead-lab/Business-Payment-System-Management/pull/52 (audited switch)
- https://dev.to/metanoz/bangla-text-in-web-design-tools-shaping-conjuncts-and-fonts-2oi1
- https://artbit.studio/resources/bangla-fonts
- https://github.com/mominbot999/bangla-font-skill
- https://github.com/google/fonts/tree/main/ofl/notosansbengali

**Print conventions**
- https://file-mymensingh.portal.gov.bd/files/bbs.phulpur.mymensingh.gov.bd/news/f7343ec1_49aa_40e9_b9f9_4923919b8c5b/27c8fe52427d49a5a8a1119a8d1bec49.pdf (NBR admit card)
- https://file-rangpur.portal.gov.bd/files/customs.kurigram.gov.bd/notices/d494c95a_9d91_4720_ad0a_4c8bacfb5919/ee07af87170b0693c0c926ace19131cd.pdf (BAEC admit card)
- https://data.mendeley.com/datasets/mvzdksjzvb (admit card OCR dataset)
- https://www.dawn.com/news/amp/1895268 (QR on roll slips — Pakistan, not Bangladesh)
