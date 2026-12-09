# Final CV v2 Link & Pre-Export Checklist

Replace the **4 bracketed placeholders** in [docs/CV_V2_MASTER_CONTENT.md](CV_V2_MASTER_CONTENT.md) with your live URLs before exporting your 1-page PDF CV:

| # | Placeholder in `CV_V2_MASTER_CONTENT.md` | Exact URL Format to Paste | Pre-Flight Check |
|---|---|---|---|
| **1** | `[github.com/your-handle]` | `https://github.com/<your-handle>/ai-workroom-zero-trust` | Repo is **Public**, `README.md` badges & Mermaid diagram render cleanly, `60/60` pytest & `benchmarks/cv_metrics.json` are visible. |
| **2** | `[linkedin.com/in/your-handle]` | `https://linkedin.com/in/<your-handle>` | Headline, About, EIU Education (`2025–2029`), Projects, and Featured section updated from `docs/LINKEDIN_READY_PACKAGE.md`. |
| **3** | `[demo-link]` | `https://youtu.be/<unlisted-id>` *(or Loom share URL)* | 60-second video recorded following `docs/DEMO_SCRIPT_60S.md`, set to **Unlisted** (anyone with link can view without login), HD 1080p audio checked. |
| **4** | `docs/EUREKA_ZEROTRUST_ABSTRACT_EN.md` *(link target)* | `https://github.com/<your-handle>/ai-workroom-zero-trust/blob/main/docs/EUREKA_ZEROTRUST_ABSTRACT_EN.md` | Direct clickable link in PDF header so recruiters can read the 1-page abstract in 1 click. |
| **5** | `[Your University Name(s)]` & `[Year]` | `Eastern International University (EIU)` · `Expected 2029` | Matches LinkedIn Education entry exactly (`B.Eng. in Integrated Circuit Design`, Second-Year / Rising Third-Year). |

---

## Final 60-Second PDF Export Sanity Check
- [ ] **Exactly 1 page** (A4 or US Letter, 0.5–0.6 in margins, clean sans-serif font like Inter/Calibri/Lato 9.5–10.5 pt).
- [ ] All 4 header links are **clickable hyperlinks** in the exported PDF (test in macOS Preview / Chrome).
- [ ] Filename follows recruiter convention: `TuongMinhNguyen_AI_Agent_Python_Intern_CV.pdf` (and/or `TuongMinhNguyen_Bilingual_STEM_AI_Evaluator_CV.pdf`).
- [ ] Zero personal Tailscale IPs, API keys, or local macOS paths anywhere in the CV or public GitHub repo.
