# 26. Zoom and pan like Figma and Miro

Date: 2026-12-13

## Status

Accepted. Changes V20.

## Context

V20 made the mouse wheel zoom and a drag on the background pan. In use, Lior found the
scroll zoom unintuitive: scrolling, the most common thing a hand does over a page, made
the diagram jump in size, and there was no way to pan without hunting for empty
background between boxes. Zooming from the keyboard meant `+` and `-` alone, which no
other canvas tool trained anyone to press, while Cmd + and Cmd − zoomed the whole page,
header and panel included.

The canvas tools people already know agree: Figma, Miro, and most map and diagram tools
scroll to pan, zoom with Cmd or Ctrl and the wheel or a pinch, zoom with Cmd + and Cmd −,
fit with Cmd 0 (Figma's is Shift 1), and pan with Space held or the middle button.

## Decision

- **The wheel alone pans.** A mouse wheel and a two-finger scroll scroll the stage, which
  is how the stage already panned (ADR 0017 sizes the scroll room). Shift and the wheel
  pan sideways, as the browser does anyway. The stage has `overscroll-behavior: contain`,
  so a sideways two-finger scroll that reaches the edge does not swipe the browser back a
  page.
- **Cmd or Ctrl with the wheel, and a pinch, zoom around the pointer.** Chrome and
  Firefox send a trackpad pinch as a wheel event with ctrl held, in small steps; a mouse
  notch is about 100 px. A ctrl-held event under 50 px that counts pixels is a pinch and
  zooms faster per pixel; anything else zooms a fifth per notch, so Ctrl and the wheel on
  Windows or Linux zooms as gently as Cmd and the wheel on a Mac. The page does not zoom.
- **Cmd + (or =), Cmd −, Cmd 0** zoom in, out and fit, with Ctrl off a Mac. Each one
  calls `preventDefault`, so the browser's own page zoom does not happen. Every other key
  with Cmd or Ctrl stays the browser's: Cmd R still reloads, not Reanalyze.
- **The plain keys stay.** `+`, `=`, `-` and `0` kept working, and nothing clashed with
  them, so they still zoom and fit.
- **Space held is the hand.** The stage takes a grab cursor, a press anywhere pans,
  boxes included, and a click under the hand opens nothing. Space comes up on keyup or
  when the window loses focus. A focused button, link or menu keeps its Space, and a text
  field keeps every key.
- **The middle button drags to pan** anywhere, and its press no longer starts the
  browser's autoscroll.
- **A drag on the background still pans**, as before. It does not get in the way of
  picking a box or a line: a press that moves less than the drag threshold stays a
  click, and a press on a box is the box's own drag.
- **A "?" button** at the stage's bottom-left, and the `?` key, show a card that lists
  the keys and the mouse, with the Mac's ⌘ on a Mac and Ctrl elsewhere. Esc closes it.
  It hides at a phone's width, where there is no keyboard. The zoom buttons' tooltips
  name the same keys.
- `keys.js` decides what a key asks for and builds the card's rows; `zoom.js` decides
  whether a wheel event zooms and which presses pan. Both stay free of the DOM and have
  Node tests; `stage.js` and `app.js` apply them.

## Consequences

- Someone used to the old wheel now pans when they meant to zoom. The tooltips and the
  "?" card say how to zoom, and Cmd or Ctrl is the habit of every other canvas tool.
- Safari sends a pinch as its own gesture events, not as a ctrl-held wheel, so a pinch
  there still zooms the page. Chrome, Edge, Firefox and the Claude desktop app zoom the
  diagram.
- Arrow keys do not pan: in a drawing whose boxes take no keyboard focus, they would
  only duplicate the wheel.
