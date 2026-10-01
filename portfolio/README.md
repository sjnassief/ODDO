# CareerBook System — Arabic Sales Portfolio

## Deliverable

- **PDF:** [`output/CareerBook-System-Portfolio-AR.pdf`](output/CareerBook-System-Portfolio-AR.pdf)
- 9-page A4 Arabic sales portfolio
- Clickable `mailto:` CTAs to `info@careerbookpro.com`
- Brand palette and official logo assets from CareerBook Brand Book v3.2

## Rebuild

The generator uses ReportLab, Pillow, `arabic-reshaper`, and `python-bidi`:

```bash
python portfolio/generate_portfolio.py
```

The PDF is vector-first. Product UI illustrations and infographics are drawn by the generator so they stay sharp in print.

## Image sources

The cover photograph was chosen to reflect professional teams in the Egyptian and Gulf market rather than generic Western stock imagery:

- Arab Gulf business team: Pexels photo 7984480 — https://www.pexels.com/photo/7984480/

It was listed as a free stock photograph by Pexels when sourced. Product interface visuals are original vector mockups based on the actual CareerBook palette and implemented modules. They demonstrate desktop and mobile use cases without presenting fabricated customer data as a live deployment.

## Fonts

- Arabic: Tajawal Regular, Medium, Bold, and ExtraBold from the font assets bundled with Odoo
- Latin labels: the Saira webfonts already bundled with `careerbook_theme`, converted to TTF for PDF embedding

The portfolio viewer also self-hosts Tajawal, so the web preview and PDF stay visually consistent.
