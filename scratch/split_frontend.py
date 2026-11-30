import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
CSS_DIR = WEB_DIR / "css"
CSS_DIR.mkdir(parents=True, exist_ok=True)

with open(WEB_DIR / "index.html", "r", encoding="utf-8") as f:
    lines = f.readlines()

# 1. Locate boundaries
style_start = None
style_end = None
script_start = None
script_end = None

for i, line in enumerate(lines):
    if "<style>" in line and style_start is None:
        style_start = i
    elif "</style>" in line and style_end is None:
        style_end = i
    elif "<script>" in line and script_start is None:
        script_start = i
    elif "</script>" in line and script_end is None:
        script_end = i

assert style_start is not None and style_end is not None, "Failed to locate style tags"
assert script_start is not None and script_end is not None, "Failed to locate script tags"

css_lines = lines[style_start + 1 : style_end]
js_lines = lines[script_start + 1 : script_end]

# 2. Split CSS into modular elements
# Base: from start of CSS until line containing "1. STRICT MINIMAL AUTH SCREEN"
# Auth: from "1. STRICT MINIMAL AUTH SCREEN" until "3. APP SHELL & SIDEBAR"
# Layout: from "3. APP SHELL & SIDEBAR" until "4. PRIMARY VIEW: CINEBUDDY" + mobile media queries at the end
# Components: from "4. PRIMARY VIEW: CINEBUDDY" until "@media (max-width: 900px)"
# Mobile queries from "@media (max-width: 900px)" to end

auth_idx = None
layout_idx = None
comp_idx = None
mobile_idx = None

for i, l in enumerate(css_lines):
    if "1. STRICT MINIMAL AUTH SCREEN" in l:
        auth_idx = i - 1
    elif "3. APP SHELL & SIDEBAR" in l:
        layout_idx = i - 1
    elif "4. PRIMARY VIEW: CINEBUDDY" in l:
        comp_idx = i - 1
    elif "@media (max-width: 900px)" in l:
        mobile_idx = i

print(f"Indices: auth={auth_idx}, layout={layout_idx}, comp={comp_idx}, mobile={mobile_idx}")

base_css = "".join(css_lines[:auth_idx]).strip() + "\n"
auth_css = "".join(css_lines[auth_idx:layout_idx]).strip() + "\n"
layout_css = ("".join(css_lines[layout_idx:comp_idx]).strip() + "\n\n" +
              "".join(css_lines[mobile_idx:]).strip() + "\n")
comp_css = "".join(css_lines[comp_idx:mobile_idx]).strip() + "\n"

with open(CSS_DIR / "base.css", "w", encoding="utf-8") as f:
    f.write(base_css)
print("Wrote css/base.css:", len(base_css), "chars")

with open(CSS_DIR / "auth.css", "w", encoding="utf-8") as f:
    f.write(auth_css)
print("Wrote css/auth.css:", len(auth_css), "chars")

with open(CSS_DIR / "layout.css", "w", encoding="utf-8") as f:
    f.write(layout_css)
print("Wrote css/layout.css:", len(layout_css), "chars")

with open(CSS_DIR / "components.css", "w", encoding="utf-8") as f:
    f.write(comp_css)
print("Wrote css/components.css:", len(comp_css), "chars")

# Master styles.css
styles_css = """/* NextMovie Design System — Modular Stylesheet */
@import url("css/base.css");
@import url("css/auth.css");
@import url("css/layout.css");
@import url("css/components.css");
"""
with open(WEB_DIR / "styles.css", "w", encoding="utf-8") as f:
    f.write(styles_css)
print("Wrote styles.css")

# 3. Extract JavaScript into web/app.js
js_content = "".join(js_lines).strip() + "\n"
with open(WEB_DIR / "app.js", "w", encoding="utf-8") as f:
    f.write(js_content)
print("Wrote web/app.js:", len(js_content), "chars")

# 4. Create new modular index.html
head_lines = lines[:style_start]
body_markup = lines[style_end + 1 : script_start]
footer_lines = lines[script_end + 1 :]

# Change placeholder 'e.g. gatha' to 'e.g. moviebuff'
body_markup_str = "".join(body_markup).replace('placeholder="e.g. gatha"', 'placeholder="e.g. moviebuff"')

new_index_html = (
    "".join(head_lines) +
    '  <link rel="stylesheet" href="styles.css" />\n' +
    '  <link rel="stylesheet" href="css/base.css" />\n' +
    '  <link rel="stylesheet" href="css/auth.css" />\n' +
    '  <link rel="stylesheet" href="css/layout.css" />\n' +
    '  <link rel="stylesheet" href="css/components.css" />\n' +
    "</head>\n" +
    body_markup_str +
    '  <script src="app.js"></script>\n' +
    "".join(footer_lines)
)

with open(WEB_DIR / "index.html", "w", encoding="utf-8") as f:
    f.write(new_index_html)
print("Wrote web/index.html (now clean and modular):", len(new_index_html), "chars")
