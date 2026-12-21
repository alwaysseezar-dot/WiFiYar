Vazirmatn (SIL Open Font License) is served from THIS folder, never from Google.
The stylesheet (../app.css) already points at these two files:

    Vazirmatn-Regular.woff2
    Vazirmatn-Bold.woff2

Copy them here once, from the official Vazirmatn release (github.com/rastikerdar/vazirmatn, fonts/webfonts).
Until they exist the pages use Tahoma / the system font; nothing breaks. The Content-Security-Policy already allows fonts from the same origin ('self').


NOTE: Vazirmatn-Bold.woff2 in this package is the Vazirmatn ExtraBold file under the Bold name (it works; headings look slightly heavier). Replace it with the real Bold file if you prefer.
