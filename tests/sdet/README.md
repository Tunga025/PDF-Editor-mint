# ชุดทดสอบ 155 เคส

```
pip install pypdfium2 pillow
python -m pytest tests/sdet                 # TC-001 ถึง TC-097 และ TC-101 ถึง TC-155 (ต้องมี qpdf และ pdftotext)
xvfb-run -a bash tests/sdet/installer_wine.sh NEW.exe OLD.exe   # TC-098 ถึง TC-100
```

เวอร์ชัน 1.1.0 Demo ไม่ผ่าน 13 เคส แก้แล้วใน 1.2.0 Demo

ผลกับ 1.2.0 Demo: ผ่าน 120 ไม่ผ่าน 9 (TC-108, 109, 121, 123, 124, 125, 126, 127, 129)
ผลกับ 1.2.1 Demo: ดูเคสที่ไม่ผ่านได้จาก TC-134, TC-149, TC-155
