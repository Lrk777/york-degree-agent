---
name: Degree Navigator
description: Unofficial degree checker and planner for York students, set on the live prerequisite web.
colors:
  electric-orange: "#ff5b14"
  orange-hover: "#ff7a3d"
  orange-ink: "#1a0903"
  orange-wash: "rgba(255,91,20,.14)"
  ground: "#0e0c0b"
  surface-1: "#161311"
  surface-2: "#1e1a17"
  surface-3: "#29231f"
  hairline: "rgba(255,236,222,.09)"
  hairline-strong: "rgba(255,236,222,.17)"
  text: "#f6f1eb"
  text-2: "#cdc2b9"
  text-muted: "#a09489"
  done-green: "#5ee08f"
  done-wash: "rgba(94,224,143,.11)"
  progress-amber: "#fcc548"
  progress-wash: "rgba(252,197,72,.12)"
  missing-rose: "#ff7a92"
  missing-wash: "rgba(255,122,146,.12)"
  advisor-violet: "#b7a1ff"
  advisor-wash: "rgba(183,161,255,.13)"
  info-blue: "#8fd3ff"
typography:
  display:
    fontFamily: "Anton, Impact, \"Arial Narrow\", sans-serif"
    fontSize: "clamp(3.3rem, 8.2vw, 8.6rem)"
    fontWeight: 400
    lineHeight: 0.88
    letterSpacing: "-0.004em"
  headline:
    fontFamily: "Anton, Impact, \"Arial Narrow\", sans-serif"
    fontSize: "clamp(2.6rem, 5.4vw, 4.2rem)"
    fontWeight: 400
    lineHeight: 0.95
    letterSpacing: "0.005em"
  stat:
    fontFamily: "Anton, Impact, \"Arial Narrow\", sans-serif"
    fontSize: "clamp(2.6rem, 4.6vw, 3.8rem)"
    fontWeight: 400
    lineHeight: 1
    letterSpacing: "0.01em"
  title:
    fontFamily: "\"Fira Sans\", system-ui, -apple-system, \"Segoe UI\", sans-serif"
    fontSize: "19px"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "-0.005em"
  title-sm:
    fontFamily: "\"Fira Sans\", system-ui, -apple-system, \"Segoe UI\", sans-serif"
    fontSize: "16px"
    fontWeight: 600
    lineHeight: 1.35
  body:
    fontFamily: "\"Fira Sans\", system-ui, -apple-system, \"Segoe UI\", sans-serif"
    fontSize: "15.5px"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "\"Fira Sans\", system-ui, -apple-system, \"Segoe UI\", sans-serif"
    fontSize: "13px"
    fontWeight: 500
  button:
    fontFamily: "\"Fira Sans\", system-ui, -apple-system, \"Segoe UI\", sans-serif"
    fontSize: "14.5px"
    fontWeight: 600
    lineHeight: 1.2
  code:
    fontFamily: "\"Anonymous Pro\", ui-monospace, Menlo, monospace"
    fontSize: "14px"
    fontWeight: 700
rounded:
  tag: "6px"
  sm: "8px"
  row: "10px"
  md: "12px"
  field-hero: "14px"
  pill: "999px"
spacing:
  xs: "6px"
  sm: "10px"
  md: "16px"
  lg: "22px"
  xl: "32px"
  gutter: "40px"
  section: "88px"
components:
  button-primary:
    backgroundColor: "{colors.electric-orange}"
    textColor: "{colors.orange-ink}"
    typography: "{typography.button}"
    rounded: "{rounded.pill}"
    padding: "10px 16px"
  button-primary-hover:
    backgroundColor: "{colors.orange-hover}"
    textColor: "{colors.orange-ink}"
  button-primary-big:
    backgroundColor: "{colors.electric-orange}"
    textColor: "{colors.orange-ink}"
    rounded: "{rounded.pill}"
    padding: "14px 24px"
  button-secondary:
    backgroundColor: "{colors.surface-2}"
    textColor: "{colors.text}"
    typography: "{typography.button}"
    rounded: "{rounded.pill}"
    padding: "10px 16px"
  button-secondary-hover:
    backgroundColor: "{colors.surface-3}"
    textColor: "{colors.text}"
  button-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.text}"
    rounded: "{rounded.pill}"
    padding: "10px 16px"
  input:
    backgroundColor: "{colors.surface-1}"
    textColor: "{colors.text}"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "10px 12px"
  input-hero:
    textColor: "{colors.text}"
    rounded: "{rounded.field-hero}"
    padding: "16px 18px"
  rail-item:
    textColor: "{colors.text-2}"
    rounded: "{rounded.row}"
    width: "62px"
  rail-item-active:
    backgroundColor: "{colors.orange-wash}"
    textColor: "{colors.electric-orange}"
  chip-done:
    backgroundColor: "{colors.done-wash}"
    textColor: "{colors.done-green}"
    rounded: "{rounded.tag}"
    padding: "3px 9px"
  chip-in-progress:
    backgroundColor: "{colors.progress-wash}"
    textColor: "{colors.progress-amber}"
    rounded: "{rounded.tag}"
    padding: "3px 9px"
  chip-missing:
    backgroundColor: "{colors.missing-wash}"
    textColor: "{colors.missing-rose}"
    rounded: "{rounded.tag}"
    padding: "3px 9px"
  pill-advisor:
    backgroundColor: "{colors.advisor-wash}"
    textColor: "{colors.advisor-violet}"
    rounded: "{rounded.pill}"
    padding: "3px 10px"
  panel:
    backgroundColor: "{colors.surface-1}"
    rounded: "{rounded.md}"
    padding: "22px 24px"
  term-card:
    backgroundColor: "{colors.surface-2}"
    rounded: "9px"
    padding: "9px 10px"
  explorer-row:
    backgroundColor: "{colors.surface-1}"
    rounded: "{rounded.row}"
    padding: "11px 14px"
  tab-selected:
    backgroundColor: "{colors.electric-orange}"
    textColor: "{colors.orange-ink}"
    rounded: "{rounded.pill}"
    padding: "7px 12px"
---

# Design System: Degree Navigator

## Overview

**Creative North Star: "The Course Web After Dark"**

A degree is a graph of courses, so the system is built around that graph. The home opens on York's real prerequisite chains drawn live on a canvas, a warm near-black field of faint nodes and hairline curves, with a giant condensed headline sitting in its lower third. One course at a time lights up in electric orange back to its roots. Everything after the hero is the working app: an icon rail on the left, Anton view titles, and dense Fira Sans data on tonal dark surfaces.

The mood is bold and nocturnal but practical. Display type is loud (Anton, uppercase, up to 8.6rem); the app type is calm and readable (Fira Sans at 15.5px). Depth comes from three warm surface steps and hairline borders in warm white, not from shadows. Colour carries meaning: orange is the one voice for action and selection, and four status hues (green, amber, rose, violet) plus an info blue carry degree state, each always paired with a word.

The rejected default is the form-first "upload your transcript" page with a stepper on white cards. The stepper survives inside the Check view as a quiet segmented control, never as the first thing a visitor sees.

**Key Characteristics:**
- Warm near-black ground with three raised surfaces and warm-white hairlines.
- One electric orange for actions, selection, focus and the lit graph path.
- Anton uppercase for display, view titles, big numbers; outlined Anton as a second voice.
- Fira Sans for all UI and prose; Anonymous Pro for course codes and data.
- Status by hue plus shape plus text: filled, half and hollow dots, and a label word.
- Pill buttons, soft-cornered panels, no shadows at rest.

## Colors

A warm charcoal ground lit by one saturated orange, with a small, strict status palette.

### Primary
- **Electric Orange** (`electric-orange`): the only accent. Primary buttons, the selected rail item and selected tab, focus rings and input focus borders, the text-selection highlight, drag-over targets, stepper numbers once reached, and the lit prerequisite path on the hero graph.
- **Ember** (`orange-hover`): hover state of primary buttons, inline links, and the lit nodes and travelling sparks on the graph.
- **Orange Ink** (`orange-ink`): text on orange fills; never used elsewhere.
- **Orange Wash** (`orange-wash`): the tint behind the active rail item, search-hit hover, picked options, the user's chat bubble and a term column being dropped onto.

### Status
- **Done Green** (`done-green` on `done-wash`): met, passed, taken, prerequisites met.
- **Progress Amber** (`progress-amber` on `progress-wash`): in progress, same-term or pending prerequisite, and flagged rows needing a look.
- **Missing Rose** (`missing-rose` on `missing-wash`): still needed, prerequisite missing, not in this calendar year. Also the hover colour of remove buttons.
- **Advisor Violet** (`advisor-violet` on `advisor-wash`): ask an advisor, not checked.
- **Info Blue** (`info-blue`): needs your grades, check the other conditions.

### Neutral
- **Ground** (`ground`): page background and the `theme-color`.
- **Surface 1** (`surface-1`): rail, panels, inputs, ticker, footer, explorer rows, term columns.
- **Surface 2** (`surface-2`): nested blocks inside panels (requirement sections, option groups, drop zone), secondary buttons, term cards, search-result dropdown.
- **Surface 3** (`surface-3`): hover fill of secondary buttons, neutral chips and pills, tracks of progress bars.
- **Hairline** (`hairline`) and **Hairline Strong** (`hairline-strong`): borders. Hairline separates surfaces and rows; the strong step outlines controls (inputs, buttons, term cards).
- **Text** (`text`), **Text 2** (`text-2`), **Muted** (`text-muted`): headings and values, secondary copy and labels, captions and placeholders.

### Named Rules
**The One Voice Rule.** Electric orange means "act here", "this is selected" or "this is the path". Status never borrows it, and orange never stands in for a status.

**The Status Speaks Rule.** Every status colour ships with its word ("Complete", "In progress", "Still needed", "Ask an advisor", "Not checked", "Needs your grades") or a screen-reader word inside the chip. Course chips also change dot shape: filled for done, half-filled for in progress, hollow for missing.

## Typography

**Display Font:** Anton (with Impact, Arial Narrow)
**Body Font:** Fira Sans 400/500/600 (with system-ui)
**Data Font:** Anonymous Pro 400/700 (with ui-monospace)

**Character:** A poster face shouting over a workhorse sans. Anton is always uppercase and always tight; Fira Sans does every job a student reads closely; Anonymous Pro marks anything that is a course code or raw data. All three are self-hosted under the SIL OFL.

### Hierarchy
- **Display** (Anton 400, clamp(3.3rem, 8.2vw, 8.6rem), 0.88): the hero headline only. The second line is outlined (transparent fill, 2px text stroke in Text; 1.5px on phones).
- **Headline** (Anton 400, clamp(2.6rem, 5.4vw, 4.2rem), 0.95, uppercase): view titles. The home section titles and the outlined feature-index names sit on the same scale (up to 4rem and 4.6rem).
- **Stat** (Anton 400, clamp(2.6rem, 4.6vw, 3.8rem), 1): big numbers in the results summary; also the plan stats (2.6rem), what-if totals (3rem), GPA figure (up to 7rem) and ticker numbers (30px). Units beside them drop to Fira Sans 500 in Muted.
- **Panel display** (Anton 400, 1.45rem to 2.1rem, uppercase): term names, what-if column heads, course detail title, the To do / Done heads, empty-state lines.
- **Title** (Fira Sans 600, 19px, 1.3) and **Title small** (600, 16px): panel headings and section heads inside panels.
- **Body** (Fira Sans 400, 15.5px, 1.55): all prose; view intros at 16px, max 68ch; the hero lede at clamp(16px, 1.5vw, 19px), max 58ch.
- **Label** (Fira Sans 500, 13px): field labels, stats captions, legends; chips at 12.5px, pills and table heads at 12px 600.
- **Code** (Anonymous Pro 700, 14px): course codes in tables, explorer rows, term cards, GPA rows. Anonymous Pro 400 at 11 to 14px for graph labels, term credit counts, the add-course field, tool lines in chat and the paste-your-transcript box.

### Named Rules
**The Codes Are Mono Rule.** Anonymous Pro is reserved for course codes and machine data. Names, titles and sentences are Fira Sans, even inside a course card.

**The Anton Is Uppercase Rule.** Anton is never set in sentence case and never below 1.45rem; it is for titles and numbers, not for reading.

## Layout

A fixed left icon rail (76px wide) with the app column beside it. The home view is full-bleed: the hero fills the viewport (100svh) with the canvas graph behind the copy, and the copy is anchored bottom-left with 40px side padding. Below it run a full-width ticker band and two content sections (feature index, how it decides) capped at 1240px with 88px top padding. Every other view is centred at max 1180px with 36px top and 32px side padding.

Inside views the rhythm is 6 / 10 / 16 / 22 / 32px: 6px between chips and list rows, 10 to 12px between controls and grid cells, 16px between panels, 22px inside panels. Two-column layouts (results, what-if, explorer, GPA) collapse to one column at 1000px or 820px; sticky right-hand detail panes become static at 1000px.

At 760px and below the rail becomes a 64px bottom tab bar (labels at 10.5px, safe-area inset respected), the hero graph becomes its own band (33svh) above the copy, the graph note moves under it, and view padding drops to 16px sides. Inputs go to 16px on phones so iOS does not zoom.

**The Copy Stays Clear Rule.** The graph draws behind the headline but fades there: edges and nodes under the headline drop to 4% and 16% opacity with no labels, and even the lit path dims to 30 to 35% where it crosses the lede, search and buttons.

## Elevation & Depth

Flat by default. Depth is tonal: Ground, then Surface 1, 2 and 3, each a little warmer and lighter, separated by hairlines. Status sections and term cards add a soft wash (a status tint fading into the surface) rather than lift.

### Shadow Vocabulary
- **Floating layer** (`box-shadow: 0 12px 32px rgba(0,0,0,.45)`): the loading toast, fixed bottom-right.
- **Dropdown** (`box-shadow: 0 18px 40px rgba(0,0,0,.5)`): the hero search results list.
- **Focus halo** (`box-shadow: 0 0 0 3px` Orange Wash): focused inputs, with an orange border.

**The Only Floaters Cast Shadows Rule.** A shadow means the element floats over content (toast, dropdown). Panels, cards and rows never carry one.

## Shapes

Soft but not bubbly. Controls are full pills (buttons, tabs, the stepper track, status pills, at 999px). Containers are gently rounded: panels, term columns and the drop zone at 12px; inputs, notices, nested blocks and requirement rows at 8px; explorer rows, rail items and search hits at 10px; term cards at 9px; course chips and tags at 6px; the hero search field and its dropdown at 14px. Empty states and drop zones use a dashed hairline. Borders are always 1px all round (1.5px dashed on the drop zone).

The brand mark is three nodes on a path (a tiny prerequisite graph) in orange at the top of the rail. Icons are 24-unit line icons at 1.75 to 1.8 stroke with round caps and joins, drawn from one inline SVG sprite.

## Components

### Buttons
- **Shape:** full pill (999px), 1px border, Fira Sans 600 14.5px, 8px gap to an inline icon.
- **Primary:** Electric Orange fill and border, Orange Ink text, 10px 16px; big variant 14px 24px at 16px for hero calls to action. Hover moves to Ember.
- **Secondary (default):** Surface 2 fill, Hairline Strong border, Text; hover Surface 3 with a slightly stronger border.
- **Ghost:** transparent fill with the secondary border; used beside a primary ("Try a sample student") and for row actions.
- **Small:** 6px 12px at 13px. **Link:** borderless, underlined, Ember.
- **Press:** scales to 0.97 over 0.12s. **Disabled:** 45% opacity, not-allowed cursor.

### Inputs / Fields
- **Style:** Surface 1 fill, Hairline Strong border, 8px radius, 10px 12px.
- **Hover:** border brightens to warm white at 28%.
- **Focus:** orange border, fill lifts to Surface 2, 3px Orange Wash halo. No outline.
- **Hero search:** 17px text, 16px 18px padding, 14px radius, Surface 1 at 92% over the graph; results drop below as a Surface 2 list whose rows hover to Orange Wash.
- **Checkboxes and radios** use the orange accent colour. The transcript paste box is set in Anonymous Pro with an orange caret.

### Navigation
- **Icon rail:** Surface 1, hairline right edge, 62px items stacking a 21px line icon over an 11px 500 label. Rest is Text 2; hover fills Surface 2; the active view gets Orange Wash with orange icon and label. Views that need a check first carry a small muted dot after the label. The code link sits at the bottom.
- **Phone tab bar:** the same items in a 64px bar along the bottom edge, mark and code link hidden.
- **View header:** Anton headline title, then a 16px Text 2 intro, max 780px wide.
- **Stepper (Check view):** a pill-shaped Surface 1 track of pill buttons with numbered discs; the current step fills Surface 3, reached steps turn their disc orange.
- **Tabs (explorer):** small pill buttons on Surface 1; the selected tab fills orange with Orange Ink text and carries its count in bold.

### Chips and Status Pills
- **Course chip:** 12.5px, 6px radius, 3px 9px, tinted fill with a matching border at about 25% of the status hue. Done is green with a filled dot, in progress amber with a half dot, missing rose (600 weight) with a hollow dot. A screen-reader word precedes the code. Option chips are transparent with a strong hairline; equivalents use a dashed border.
- **Status pill:** 12px 600, full pill, status wash plus status hue, always with its word: Complete, In progress, Still needed, Ask an advisor, Not checked, Needs your grades. Credits left append to the word ("Still needed · 3 cr left").
- **Tag:** 11px 600 neutral pill on Surface 3.

### Panels and Notices
- **Panel:** Surface 1, hairline border, 12px radius, 22px 24px padding (16px 14px on phones), 16px apart.
- **Requirement section:** Surface 2 block inside a panel with a header row whose background is a status wash fading to transparent at 60%, a status pill on the right.
- **Notices:** amber (warn) and green (ok) boxes, status wash fill, matching border at about 27%, 8px radius, 14px text.
- **Empty state:** dashed strong hairline, Surface 1, an Anton line at 2.1rem, then Text 2 prose and actions.
- **Loading toast:** Surface 2, fixed bottom-right, 4px orange progress bar.

### Term Board
Columns of Surface 1 (12px radius, min 250px wide, scrolling sideways) headed by an editable Anton term name and a mono credit count. Course cards are Surface 2 with a strong hairline: Anonymous Pro code, Fira Sans title, and a note line in the status hue. Card state recolours as it moves: green "Prereqs met", amber "Take first…" or "Prereq in progress now", rose "Needs…" or "Not in this calendar year", blue "Check the other conditions"; the fill becomes a top-down status wash. Drag lifts the card to 45% opacity; the target column takes an orange border and Orange Wash. Cards are keyboard-movable with the arrow keys. On phones the columns stack.

### Course Explorer Rows
Full-width rows on Surface 1, 10px radius, a 118px mono code column, the title truncated in Text 2, and a status chip at the right. Hover and selection both turn the border orange and fill Surface 2. The detail pane sits sticky on the right with an Anton title.

### Ticker
A full-width Surface 1 band with hairlines above and below. Real numbers from the loaded calendar in Anton 30px with Fira Sans 14px captions, scrolling left over 60s, linear. Pauses on hover; under reduced motion it stops and wraps.

### Feature Index
A ruled list: each row is an outlined Anton name (1.5px stroke) beside a Fira Sans description and an arrow icon. On hover or focus the row gains an orange wash fading left to right, indents 18px, the name fills solid orange and the arrow slides 6px right.

### Hero Graph (signature)
A canvas drawing York's real prerequisite web for the selected calendar year in levels from left to right. At rest: nodes 2.6px in Text at 50%, edges as quadratic curves in Text at 9%, slow sparks travelling each edge, mono 11px course labels in Text 2 at 42% placed without overlap. Hovering or tapping a course (or an automatic tour every 4.2s) lights it and every course that leads to it: edges orange at 85% and 1.6px, lit nodes 4px Ember, the focus node 6px Electric Orange with a pulsing ring, lit labels in a pale orange. A Surface 2 callout with an orange hairline names the course (Fira Sans 600 13px) and the count of courses leading to it (Anonymous Pro 12px in Ember). Nodes drift a few pixels; under reduced motion the graph holds still.

### Motion
One easing for everything that settles: `cubic-bezier(.16, 1, .3, 1)`. Views fade and rise 6px over 0.35s. Hover and focus colour changes run 0.15 to 0.25s. Under `prefers-reduced-motion` all transitions and animations collapse to near zero, the ticker stops, and the graph stops drifting.

## Do's and Don'ts

### Do:
- **Do** keep Electric Orange to actions, selection, focus, drop targets and the lit graph path.
- **Do** pair every status hue with its word, and give course chips the filled, half or hollow dot.
- **Do** set course codes in Anonymous Pro 700 and everything a student reads in Fira Sans.
- **Do** set titles and big numbers in uppercase Anton, with units beside them in Fira Sans Muted.
- **Do** build depth from Ground, Surface 1, 2, 3 and hairlines; tint status areas with a wash that fades into the surface.
- **Do** keep 16px inputs and the bottom tab bar on phones, and respect reduced motion everywhere.

### Don't:
- **Don't** use orange for a status, a decorative fill or a chart colour that is not the current selection.
- **Don't** show a status as colour alone.
- **Don't** set prose, names or titles in Anonymous Pro, or set Anton in sentence case.
- **Don't** put shadows on panels, cards or rows; only floating layers cast them.
- **Don't** mark status or emphasis with a thick border on one side of a card; borders are 1px all round.
- **Don't** use York's logo, crest or red, or ScarletSync's name, logo or crimson.
- **Don't** let the graph's labels or lit path sit at full strength behind body copy.
