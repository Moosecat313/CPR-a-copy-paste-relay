# Windows Utility House Style — v1.1

Shared portfolio design extension, adopted 2026-12-04. CPR retains its connection-oriented workflow, 0.10 black, graphite and gold theme (see ARCHITECTURE.md), established safety gates and lightweight tkinter implementation. The original house-style foundation remains documented in [IMCOOKD](https://github.com/Moosecat313/IMCOOKD/blob/0ae22b8808ad6037ca6c633f162f3e10ee507e37/docs/WINDOWS_UTILITY_HOUSE_STYLE.md); the common visual requirements are reproduced locally so CPR's bundled guides remain useful offline.

## Shared visual vocabulary — icons first, text when necessary

Owner-approved 2026-12-04. Applies to IMCOOKD, CPR and future portfolio productivity/engineering utilities. BobberBell is intentionally exempt from this visual identity because it serves the World of Warcraft gaming audience; general usability and safety principles still apply. This is a design requirement, not evidence of implementation or qualification.

Icons communicate actions; colour communicates significance; position communicates hierarchy; animation communicates actual activity; text communicates precision and context. Use familiar symbols consistently across products. Do not introduce controls for unavailable features.

| Function | Common visual metaphor |
|---|---|
| Start / resume, pause, stop | Play triangle, two vertical bars, solid square |
| Settings, more, help, information | Gear, ellipsis, question mark, circled i |
| Pick window, choose from list, open folder | Window + pointer/crosshair, list, open folder |
| Preview, investigate, recheck | Eye, magnifying glass, circular arrow |
| Connection, disconnected, new, edit, save, remove | Link, broken link, plus, pencil, save symbol, trash |
| Copy, import, export, report/log/details | Overlapping rectangles, inward arrow, outward arrow, document/list |
| One-way / two-way, expand / collapse | Directional arrow / opposing arrows, chevrons |
| Ready, warning, failure, restricted | Check mark, warning triangle, cross, padlock |
| CPU, GPU | Processor chip, graphics processor/card |

Use consistent proportions, alignment, stroke/fill and small-size legibility. Every icon-only interactive control needs a meaningful tooltip and keyboard focus; provide accessible names/roles and focus-triggered help where supported. Retain explicit words for consequential controls, warnings, authorization, uncertain states, and safety-critical distinctions (including Preview vs Start, Paste vs Send, Stop requested vs confirmed, and ready vs verified). A check mark conveys only the scoped state actually established. Never rely on colour, animation or tooltips alone for required safety information.

### Shared palette and product identity

Default utility surfaces use black #000000, dark grey #333333, secondary grey #A3A3A3 and primary white #FFFFFF. Product accents remain independent: IMCOOKD teal #68D3C2; CPR yellow #FFD60A. **Shared semantic red #FF5555** supersedes earlier product-specific red values for Stop, errors and failures. Reserve red for those meanings; pair it with text or recognizable symbols. Existing warning/selection roles remain distinct. System high-contrast colours override fixed palette values when active. Preserve each canonical product logo and artwork.

Validate contrast on actual surfaces: normal text at least 4.5:1, large text and applicable UI boundaries at least 3:1. #FF5555 on #333333 is about 4.0:1; use a compliant foreground or surface for normal-size text, not bold alone. Test monochrome legibility without relying on colour separation alone.

Use local native drawing or compact cached assets; no new runtime dependency, remote font, icon service or common runtime required. Frameworks remain independent. No decorative continuous animation. Verify keyboard access, visible focus, icon semantics, tooltips, disabled states, scaling (100/125/150% where supported), high contrast, stop/cancel operation, truthful engine state and resource impact. Record limitations; rendering tests do not establish human recognition or accessibility conformance.

## CPR application

CPR defines `#FF5555` in `assets/tokens.json` and uses a centralized, self-drawn icon set in `icons.py`. Preserve those implementations and existing safety labels; future changes must follow this standard. See [architecture](ARCHITECTURE.md#theme-and-look) and the [user guide](USER_GUIDE.md#icons). No new release or qualification is implied by adopting this documentation.
