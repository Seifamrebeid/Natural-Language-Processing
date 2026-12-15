# Technical Report

| File | What it is |
|---|---|
| `final_report.pdf` | The report to submit |
| `final_report.html` | Its source. Edit this file, then make the PDF again |

## Make the PDF

Any recent Google Chrome or Microsoft Edge (version 131 or newer) can do it. No extra package is needed.

- **In the browser:** open `final_report.html`, print, choose "Save as PDF", paper size A4, margins "Default", and turn off "Headers and footers".
- **On the command line**, from the repository root, with the full path to the HTML file:

```bash
chrome --headless --no-pdf-header-footer --generate-pdf-document-outline \
  --print-to-pdf=DOCS/reports/final_report.pdf "file:///<full path>/DOCS/reports/final_report.html"
```

The page numbers in the table of contents are typed by hand. Check them after any edit that moves text to another page.

Every number in the report comes from the repository: evaluation results from [EVALUATION.md](../evaluation/EVALUATION.md), tests and limitations from [INTEGRATION.md](../testing/INTEGRATION.md), and contributions from the git history.
