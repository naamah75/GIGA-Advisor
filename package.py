"""Build the unsigned PixInsight Windows update from an explicit file list."""
import hashlib
from pathlib import Path
import zipfile

root=Path(__file__).resolve().parent
out=root/'updates'
out.mkdir(exist_ok=True)
version='0.4.0'
files=['GIGAAdvisor.js','Advisor.svg','advisor.py','metrics.py','provider.py','compare.py',
       'Session.jsh','RecorderRead.js','recorder.py','session_ui.py','regions.py','coach.py',
       'test_advisor.py','requirements.txt','setup.ps1','README.md']
package=out/f'GIGAAdvisor-{version}.zip'
with zipfile.ZipFile(package,'w') as archive:
    for name in files:
        entry=zipfile.ZipInfo('src/scripts/GIGAAdvisor/'+name,(2026,12,31,0,0,0))
        entry.create_system=0
        data=(root/name).read_bytes().replace(b'\r\n',b'\n')
        if name.endswith(('.js','.jsh','.ps1')): data=data.replace(b'\n',b'\r\n')
        archive.writestr(entry,data,compress_type=zipfile.ZIP_DEFLATED)
digest=hashlib.sha1(package.read_bytes()).hexdigest()
(out/'updates.xri').write_text(f"""<?xml version="1.0" encoding="utf-8"?>
<xri version="1.0">
  <platform os="windows" arch="x64" version="1.9.6:1.9.6">
    <package fileName="{package.name}" sha1="{digest}" type="script" releaseDate="20261231">
      <title>GIGA Advisor {version}</title>
      <description>Live guidance for the selected view, ranked PixInsight process recommendations and before/after checks. Unsigned read-only preview. Requires Python 3.14 x64 with Tk. Existing 0.1.0 runtime supported.</description>
    </package>
  </platform>
</xri>
""",encoding='utf8',newline='\n')
print(package.name,digest)
