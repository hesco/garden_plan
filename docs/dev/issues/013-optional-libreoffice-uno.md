# Make LibreOffice/UNO optional: generate the .ods with odfpy
Labels: architecture, backlog

UNO plus headless soffice is heavy for newcomers. Investigate generating the workbook and conditional formats with `odfpy`, keeping UNO only for features that need it (charts, macros). The report already uses matplotlib and Playwright.
