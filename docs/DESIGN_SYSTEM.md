# Exhibit identity

Use **Exhibit** in title case. The three bars form an E. The isolated square represents one piece of evidence. Use the tagline “Every diagnosis comes with its evidence.” on introductory surfaces. Leave it out of compact navigation.

![Desktop](brand/desktop.jpg)

![Mobile](brand/mobile.jpg)

The [master SVG](../frontend/public/exhibit.svg) uses electric blue #397DFF and ice blue #69B7FF. Keep its square proportions and allow at least a quarter of its width as clear space. Use the rounded obsidian tile for the favicon only. The ICO includes 16, 32, 48 and 256 px versions.

Set the wordmark in Geist Sans at weight 680 with −0.055em tracking. Pair a 32 px symbol with 26 px text on desktop, or 24 px with 20 px on mobile. Give the mark empty alt text when paired with the name. Use Geist Mono for IDs, timestamps and technical values. Use #F3F5F8 on #07090D for primary copy. Reserve blue for emphasis rather than confirmation.

Phase 1.1 checked the production header at 1440 × 900 and 390 × 844. The desktop sidebar hides the drawer close control. Mobile navigation opens and closes.

## Phase 1.2 foundations

Use the Tailwind theme in [globals.css](../frontend/src/app/globals.css) for shared interface styling.

| Role | Usage |
|---|---|
| Surfaces | background for the page, surface for panels, raised for nested summaries, well for inputs and telemetry |
| Hierarchy | foreground for titles, copy for supporting text, muted for metadata and subtle for labels |
| Status | accent for new, warning for in progress, review for pending decisions, positive for confirmed, critical for rejected and high for failed. Always include a text label. |
| Type | 11 px labels, 12 px captions, 14–16 px body and 20–30 px page headings at default font settings |
| Layout | 4 px base step, 16–48 px fluid side gutters and 76 rem maximum workspace width |
| Edges | 8–16 px radii, one pixel panel borders and a two pixel ice focus outline |

Sample production checks at widths 390, 992 and 1440 px covered the inbox, expanded alert form, INC-2026-041 and evaluation. No page-level horizontal overflow observed. Desktop references show the [inbox](brand/inbox-system.jpg) and [evaluation](brand/evaluation-system.jpg).

Specialized chart and evidence colors still include local values. Component accessibility checks remain for 1.3. Address inbox density, diagnosis placement and percentage scales in phases 3, 4 and 9 respectively.

## Phase 1.3 controls

[Controls.js](../frontend/src/components/Controls.js) provides Button, Field (input or native select), Panel, EmptyState, LoadingPanel, Feedback, Overlay, Hint and Confidence. Use explicit labels for fields. Buttons default to non-submitting. Reserve alert announcements for errors. Existing status and severity badges remain in ui.js. Confidence uses blue to keep model estimates distinct from human confirmation.

Mount Overlay only when open, with an accessible label and visible close button. Narrow screens open evidence on explicit selection. Desktop keeps an inline viewer. See [phone evidence](brand/mobile-evidence.jpg) and [report](brand/report-phone.jpg).

Production build and lint passed. At 390 × 844, checked mobile alert form opening and cancellation, empty search recovery, confidence help, MET-3 to TRACE-2 switching and Escape focus return for evidence and report. At 1440 × 900, verified inline evidence. No live submission, clipboard write, assistive technology audit or forced error testing in this pass.

## Phase 1.4 motion

Use CSS in globals.css. Controls respond in 130 ms. Main views fade in over 200 ms. Forms, reports and new log steps rise 6 px over 200 ms. The menu enters from the left and evidence from the right over 260 ms. Dismiss immediately to restore focus. Confidence bars scale from the left over 420 ms with the numeric result always present. Keep reading text steady. Only loading placeholders and activity indicators pulse.

Default styles show the final state. Enable animation only under prefers-reduced-motion: no-preference or Tailwind motion-safe. The reduce override disables remaining transition-colors utilities.

Build and lint passed. Checked computed timings, mobile menu, alert form, evidence and report Escape return at 390 px and evaluation at 1440 px. Verified the reduced-motion guards in compiled CSS. An OS-level reduced-motion session and frame-rate profiling remain untested.
