"""Generates the category SVG images and favicon in frontend/assets/img (original artwork, no licensing issues).

    python -m scripts.make_images
"""

from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "frontend" / "assets" / "img"

# slug: (background, foreground, inner drawing)
ICONS = {
    "electronics": ("#e0e7ff", "#4f46e5",
                    '<rect x="50" y="45" width="100" height="70" rx="8" fill="none" stroke="FG" stroke-width="8"/>'
                    '<rect x="80" y="122" width="40" height="8" rx="4" fill="FG"/>'),
    "clothing": ("#fce7f3", "#db2777",
                 '<path d="M70 50 L100 62 L130 50 L160 75 L145 95 L135 88 L135 140 L65 140 L65 88 L55 95 L40 75 Z" '
                 'fill="none" stroke="FG" stroke-width="7" stroke-linejoin="round"/>'),
    "books": ("#dcfce7", "#15803d",
              '<rect x="55" y="45" width="40" height="95" rx="4" fill="none" stroke="FG" stroke-width="7"/>'
              '<rect x="105" y="45" width="40" height="95" rx="4" fill="none" stroke="FG" stroke-width="7"/>'
              '<line x1="65" y1="65" x2="85" y2="65" stroke="FG" stroke-width="5"/>'
              '<line x1="115" y1="65" x2="135" y2="65" stroke="FG" stroke-width="5"/>'),
    "home-kitchen": ("#fef3c7", "#b45309",
                     '<path d="M45 85 L100 45 L155 85" fill="none" stroke="FG" stroke-width="8" stroke-linejoin="round"/>'
                     '<rect x="62" y="85" width="76" height="55" fill="none" stroke="FG" stroke-width="8"/>'
                     '<rect x="90" y="108" width="20" height="32" fill="FG"/>'),
    "sports-fitness": ("#cffafe", "#0e7490",
                       '<circle cx="100" cy="92" r="45" fill="none" stroke="FG" stroke-width="8"/>'
                       '<path d="M55 92 H145 M100 47 V137" stroke="FG" stroke-width="6"/>'
                       '<path d="M70 60 Q100 92 70 124 M130 60 Q100 92 130 124" fill="none" stroke="FG" stroke-width="6"/>'),
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for slug, (bg, fg, body) in ICONS.items():
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 185" role="img" aria-label="{slug}">'
               f'<rect width="200" height="185" rx="16" fill="{bg}"/>{body.replace("FG", fg)}</svg>\n')
        (OUT / f"{slug}.svg").write_text(svg, encoding="utf-8")
    (OUT / "favicon.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#4f46e5"/>'
        '<text x="32" y="43" font-family="Arial, sans-serif" font-size="30" font-weight="700" fill="#fff" '
        'text-anchor="middle">Q</text></svg>\n', encoding="utf-8")
    print(f"Wrote images to {OUT}")


if __name__ == "__main__":
    main()
