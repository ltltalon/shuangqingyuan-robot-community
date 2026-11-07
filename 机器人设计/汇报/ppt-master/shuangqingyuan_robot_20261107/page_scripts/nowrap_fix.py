"""Drop <a:spAutoFit/> from no-wrap text boxes so WPS/LibreOffice keep single lines like PowerPoint."""
import re, sys, zipfile
src, dst = sys.argv[1], sys.argv[2]
pat = re.compile(rb'(<a:bodyPr[^>]*wrap="none"[^>]*>)\s*<a:spAutoFit/>\s*(</a:bodyPr>)')
n = 0
with zipfile.ZipFile(src) as zi, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zo:
    for it in zi.infolist():
        data = zi.read(it.filename)
        if it.filename.startswith("ppt/slides/slide") and it.filename.endswith(".xml"):
            data, k = pat.subn(rb'\1\2', data); n += k
        zo.writestr(it, data)
print("patched bodyPr:", n)
