# Product audit (Gate 1)

Looked at in Chromium on 22 December 2026, demo data only, at 320, 768 and 1440 px in English and Bangla:
home, careers, sign-in, exam portal, guest, candidate, staff home, employee home, leave, attendance, payroll,
job applicants, pipeline, analytics, approvals, calendar. Exam waiting room, exam screen and every printed document
were looked at in the same way during the v0.7.0 check. Ten of the pictures are in `shots/before/`.

Severity: **High** = wrong or unusable, **Medium** = off-brand or hard to read, **Low** = polish.
The Status column is updated as the gates close each row.

## Inconsistencies

| # | Surface | What is wrong | Type | Severity | Status |
|---|---|---|---|---|---|
| A1 | All staff pages, 320 px | Header tools wrap: the bell leaves the screen and the name button drops over the page | Layout | High | closed, Gate 6 |
| A2 | All | 171 colour values written by hand in 79 places | Colour | Medium | closed, Gate 2 |
| A3 | All | Focus ring is gold-500: 2.42:1 on white, below the 3:1 rule | Colour | High | closed, Gate 2 |
| A4 | All | Status labels differ by colour only; warning and danger look the same to some colour-blind people | Status | High | closed, Gate 5 |
| A5 | Tabs, selected job card | Selected state marked with gold-500 on white (2.42:1) | Colour | Medium | closed, Gate 2 |
| A6 | Inputs | Border was a mixed colour with no measured contrast | Colour | Medium | closed, Gate 2 |
| A7 | Printed documents | Georgia and Arial, unrelated to the app | Font | Medium | closed, Gate 6 |
| A8 | Admit card | Roll number and application code are the same size as everything else; no Mother's or Father's name; no candidate signature | Print | High | closed, Gate 6 |
| A9 | Admit card, payslip | Navy table heads rely on background printing | Print | Medium | closed, Gate 6 |
| A10 | Email | Plain text without brand | Email | Medium | closed for design. **Deferred:** message text is English only |
| A11 | Career home | WebGL particle layer: cost without function | Motion | Medium | closed, Gate 7 |
| A12 | Career home, job cards | Tilt up to 12°, above the 8° limit | Motion | Low | closed, Gate 7 |
| A13 | Header, documents, icons | No approved compass logo; text and a "TN" lettermark stand in | Logo | High | **blocked:** needs the original file |
| A14 | Codes and IDs | Shown in the text font, so 0/O and 1/l are easy to confuse | Font | Low | closed, Gate 3 |
| A15 | Staff home, 1440 px | "৳" and the payroll amount break onto two lines | Layout | Medium | closed, Gate 6 |
| A16 | Calendar | Event types differ by the colour of a thin edge only | Status | Medium | closed, Gate 5 |
| A17 | Theme | Theme is a class on `body`, not `data-theme` on the root | Code | Low | closed, Gate 2 |

## Bangla rendering (correctness)

| # | Surface | What is wrong | Severity | Status |
|---|---|---|---|---|
| B1 | Payroll, attendance, every table | Hind Siliguri digits have different widths, so amounts do not line up | High | closed, Gate 3 |
| B2 | Big text on the clock-in card | Line height 1.15 with Bangla text: vowel signs nearly touch the next line | High | closed, Gate 3 |
| B3 | Times | Bangla digits with English "AM" and "PM" | Medium | closed, Gate 3 |
| B4 | Stat labels, badges | Bangla under the 1.65 line-height floor | Medium | closed, Gate 3 |
| B5 | All | No way to keep English digits while reading Bangla | Medium | closed, Gate 3 |

## Balances and totals shown without their pending part

| # | Surface | What is missing | Severity | Status |
|---|---|---|---|---|
| C1 | Leave page | Days asked for but not yet approved are not shown beside the balance | High | closed, Gate 6 |
| C2 | Staff home, "My balance" | Same | High | closed, Gate 6 |
| C3 | Employee page, leave balance | Same | High | closed, Gate 6 |
| C4 | Staff home, "Payroll this month" | Does not say how much is still unpaid | High | closed, Gate 6 |
| C5 | Payroll page | Paid and unpaid are both shown. No change needed | – | fine |
| C6 | Payslip | The word "Unpaid" is one small table cell | Medium | closed, Gate 6 |
| C7 | Exam seats | The product has no seat limit or seat count, so nothing is shown wrongly | – | not applicable |

## Found and fixed while checking the new design

- Headings on navy panels took the light-page colour and vanished.
- The danger button turned navy in its hover sample, and disabled inputs looked enabled.
- Amounts with decimals broke in the middle of the number on phones.
- The payslip's last columns were cut off on phones.
- Printing could start before the fonts had arrived.

## Evidence

- `shots/after/bangla-currency-column.png`: right edges of the same digit place differ by at most 0.016 px (pass/fail test of Gate 3).
- `shots/after/bangla-conjuncts.png`: conjuncts at 1.65 and 1.7, clipped to the line box, nothing cut.
- `shots/after/bangla-job-320.png`: long Bangla job description at 320 px, no sideways scroll.
