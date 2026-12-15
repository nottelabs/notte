---
title: Page
description: Navigate, click, fill, scroll, screenshot and run JavaScript in a session's current page with notte page commands.
type: reference
reviewed: 2026-12-08
readFirst:
  - cli/sessions
related:
  - control/ai-actions
  - cli/sessions
  - cli/files
---

`notte page` runs page actions in a session with a short command syntax. It is shorthand for `notte sessions execute`.

An element is addressed by its ID from `notte page observe` (for example `B3`) or by a CSS selector. The ID is detected automatically; the legacy `@` prefix also works.

```bash
notte page click "#btn"
notte page click B3         # element ID (auto-detected)
notte page click @B3        # @-prefix also works (legacy)
notte page fill I1 "hello"
notte page goto "https://example.com"
```

Every `notte page` command takes `--session-id <string>`. Without it, the command runs in the current session. The tables below list the other flags.

## Read the page

### `notte page observe`

Observe the current page state: its content and the element IDs you can act on.

### `notte page scrape`

Scrape content from the page.

| Flag | Description |
| - | - |
| `--instructions <string>` | Extraction instructions |
| `--only-main-content` | Only scrape the main content |

### `notte page screenshot [output]`

Take a screenshot of the current page and save it as a JPEG file. By default it goes to a temp directory; pass a path to save it elsewhere.

| Flag | Description |
| - | - |
| `--path <string>` | Output path for the screenshot. Defaults to a temp directory |

```bash
notte page screenshot                    # saves to tmp directory
notte page screenshot screenshot.jpg     # saves to specified path
notte page screenshot --path out.jpg     # saves to specified path (alt syntax)
```

### `notte page eval-js <code>`

Evaluate JavaScript in the current page's main frame and return the result.

The value is printed alone on stdout (objects and arrays as JSON, a JS `null` as `null`), so it pipes straight into `jq` or a shell variable. The status line goes to stderr. Use `-o json` for the full execution result.

```bash
notte page eval-js "document.title"
notte page eval-js "window.location.href"
notte page eval-js "document.querySelectorAll('a').length"
notte page eval-js "JSON.stringify([...document.links].map(a => a.href))" | jq length
```

## Navigate

| Command | What it does |
| - | - |
| `notte page goto <url>` | Navigate to a URL |
| `notte page back` | Go back in browser history |
| `notte page forward` | Go forward in browser history |
| `notte page reload` | Reload the current page |
| `notte page new-tab <url>` | Open a URL in a new tab |
| `notte page switch-tab <index>` | Switch to a tab by index, 0-based |
| `notte page close-tab` | Close the current tab |
| `notte page scroll-down [amount]` | Scroll down the page |
| `notte page scroll-up [amount]` | Scroll up the page |
| `notte page wait <milliseconds>` | Wait for the given duration |

## Interact with elements

### `notte page click <id|selector>`

Click an element.

| Flag | Description |
| - | - |
| `--enter` | Press Enter after clicking |
| `--timeout <int>` | Timeout in milliseconds |

### `notte page fill <id|selector> [value]`

Fill an input with a literal value, or with a credential from the vault attached to the current session. Use `--vault-field` instead of a value to keep credentials out of the command.

```bash
notte page fill "input[name=email]" --vault-field email
notte page fill "input[name=password]" --vault-field password
notte page fill "input[autocomplete=cc-number]" --vault-field card_number
```

| Flag | Description |
| - | - |
| `--clear` | Clear the field before filling |
| `--enter` | Press Enter after filling |
| `--vault-field <string>` | Fill from the session vault: `email`, `username`, `password`, `mfa`, `card_number`, `card_holder_name`, `card_expiration` or `card_cvv` |

### `notte page form-fill --data <json>`

Fill a form with JSON data.

| Flag | Description |
| - | - |
| `--data <string>` | JSON object with the form field values. Required |

### `notte page check <id|selector>`

Check or uncheck a checkbox.

| Flag | Description |
| - | - |
| `--value` | Check (`true`) or uncheck (`false`). Default: `true` |

### `notte page select <id|selector> <value>`

Select a dropdown option.

### `notte page press <key>`

Press a key, for example `Enter`, `Escape` or `Tab`.

### `notte page upload <id|selector> --file <path>`

Upload a file to an input element.

| Flag | Description |
| - | - |
| `--file <string>` | Path to the file to upload. Required |

### `notte page download <id|selector>`

Download a file by clicking an element.

## Use the mouse at coordinates

These commands act on a point instead of an element. Coordinates are CSS pixels in the viewport, origin top-left: the same scale as the image from `notte page screenshot`. Use them for content that has no element IDs in `notte page observe`: canvas, WebGL and 3D scenes, sliders, and other drag or hover interactions.

### `notte page mouse-click <x> <y>`

Click at a point in the viewport.

| Flag | Description |
| - | - |
| `--button <string>` | Mouse button: `left`, `right` or `middle`. Default: `left` |
| `--count <int>` | Number of clicks, 1-3 (2 = double-click). Default: `1` |

```bash
notte page mouse-click 640 360
notte page mouse-click 640 360 --button right
notte page mouse-click 640 360 --count 2      # double-click
```

### `notte page mouse-move <x> <y>`

Move the pointer to a point without pressing a button, to trigger hover effects. With `--from-x` and `--from-y`, the pointer first jumps to that point, then sweeps to `<x> <y>` in `--steps` moves, leaving a hover trail.

| Flag | Description |
| - | - |
| `--from-x <float>` | Start x of a sweep. Requires `--from-y` |
| `--from-y <float>` | Start y of a sweep. Requires `--from-x` |
| `--steps <int>` | Number of intermediate moves, 1-200. Default: `25` |

```bash
notte page mouse-move 640 360
notte page mouse-move 900 360 --from-x 300 --from-y 360 --steps 40
```

### `notte page drag <from_x> <from_y> <to_x> <to_y>`

Press a mouse button at (`<from_x>`, `<from_y>`), optionally hold it for `--hold-ms`, move to (`<to_x>`, `<to_y>`) in `--steps` moves, then release. Use it to swipe, rotate a 3D scene, move a slider, or drag an object on a canvas. Alias: `swipe`.

| Flag | Description |
| - | - |
| `--button <string>` | Mouse button: `left`, `right` or `middle`. Default: `left` |
| `--hold-ms <int>` | Milliseconds to hold the button before moving, 0-5000 |
| `--steps <int>` | Number of intermediate moves, 1-200. More is slower and smoother. Default: `25` |

```bash
notte page drag 200 400 900 400                 # swipe right
notte page swipe 640 600 640 200 --steps 50     # swipe up, slower
notte page drag 300 300 500 300 --hold-ms 300   # press and hold, then drag
```

## Captchas and completion

### `notte page captcha-solve <type>`

Solve a CAPTCHA, for example `recaptcha_v2` or `hcaptcha`.

### `notte page complete <answer>`

Mark the task as complete with an answer.

| Flag | Description |
| - | - |
| `--success` | Whether the completion was successful. Default: `true` |
