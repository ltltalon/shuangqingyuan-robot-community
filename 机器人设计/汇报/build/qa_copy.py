"""Copy a pptx for LibreOffice QA, swapping Microsoft YaHei for a CJK font this Mac has."""
import sys, zipfile
src, dst, font = sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "PingFang SC"
with zipfile.ZipFile(src) as zi, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zo:
    for it in zi.infolist():
        data = zi.read(it.filename)
        if it.filename.endswith(".xml"):
            data = data.replace(b'typeface="Microsoft YaHei"', f'typeface="{font}"'.encode())
        zo.writestr(it, data)
