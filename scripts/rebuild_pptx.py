"""Rebuild PPTX cleanly: keep original slides + one copy of each new slide."""

from zipfile import ZipFile
import xml.etree.ElementTree as ET
import os, shutil

SRC = "/Users/maoliangliang/platform/docs/superpowers/specs/Knowledge-Agent-Platform-售前方案.pptx"
DST = "/Users/maoliangliang/platform/docs/superpowers/specs/Knowledge-Agent-Platform-售前方案.pptx"
TMP = "/tmp/pptx_rebuild"

# Clean rebuild: extract ZIP entries, keeping only the first copy of each filename
os.makedirs(TMP, exist_ok=True)
seen = set()

with ZipFile(SRC, 'r') as z:
    for info in z.infolist():
        if info.filename in seen:
            continue
        seen.add(info.filename)
        # Extract the first entry for each filename
        data = z.read(info)
        filepath = os.path.join(TMP, info.filename)
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, 'wb') as f:
            f.write(data)

# Fix presentation.xml: remove duplicate slide references (rId21, rId22)
ns = {
    'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
}
pres_path = os.path.join(TMP, 'ppt/presentation.xml')
tree = ET.parse(pres_path)
root = tree.getroot()
sldIdLst = root.find('.//p:sldIdLst', ns)

to_remove = []
for child in sldIdLst:
    rid = child.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')
    if rid in ('rId21', 'rId22'):
        to_remove.append(child)

for child in to_remove:
    sldIdLst.remove(child)
    print(f"Removed {child.get('id')} ({child.get('{' + ns['r'] + '}id')}) from sldIdLst")

tree.write(pres_path, xml_declaration=True, encoding='UTF-8')

# Fix _rels/presentation.xml.rels: remove relationships for rId21, rId22
rels_path = os.path.join(TMP, 'ppt/_rels/presentation.xml.rels')
rels_tree = ET.parse(rels_path)
rels_root = rels_tree.getroot()
rels_ns = {'r': 'http://schemas.openxmlformats.org/package/2006/relationships'}

rels_to_remove = []
for child in rels_root:
    rid = child.get('Id')
    if rid in ('rId21', 'rId22'):
        rels_to_remove.append(child)
        print(f"Removed rel: {rid} → {child.get('Target')}")

for child in rels_to_remove:
    rels_root.remove(child)

rels_tree.write(rels_path, xml_declaration=True, encoding='UTF-8')

# Also need to fix slide order - the new slides should be inserted at the right positions
# Update sldIdLst order:
# Desired: rId7, rId8, rId9, rId10, rId11, rId12, rId23, rId13, rId24, rId14, rId15, rId16, rId17, rId18, rId19, rId20
# (cover, 痛点, 方案, 核心, 问答, 图纸, WC, 文档管理, 权限, 团队, 部署, 价值, 场景, 选择, 流程, 谢谢)
#
# But rId23 (WC) is before rId13, and rId24 (权限) is after rId13
# Currently: rId7(0), rId8(1), rId9(2), rId10(3), rId11(4), rId12(5), rId23(6), rId13(7), rId24(8), rId14(9), ...
# That's already correct! The order is right.

# Repack
import io
new_zip_path = DST
with ZipFile(new_zip_path, 'w') as zout:
    for dirpath, dirnames, filenames in os.walk(TMP):
        for fn in filenames:
            filepath = os.path.join(dirpath, fn)
            arcname = os.path.relpath(filepath, TMP)
            zout.write(filepath, arcname)

# Verify
print("\n=== Verification ===")
from pptx import Presentation
prs = Presentation(DST)
print(f"Total slides: {len(prs.slides)}")
for i, slide in enumerate(prs.slides):
    text = ""
    for shape in slide.shapes:
        if shape.has_text_frame:
            t = shape.text_frame.text.strip()
            if t:
                text = t[:50]
                break
    print(f"  {i+1}. {text}")

# Cleanup
shutil.rmtree(TMP)
print("\n✅ Done!")
