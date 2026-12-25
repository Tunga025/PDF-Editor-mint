# ชุดทดสอบ 120 เคส

```
pip install pypdfium2 pillow
python -m pytest tests/sdet                 # TC-001 ถึง TC-097 และ TC-101 ถึง TC-120 (ต้องมี qpdf และ pdftotext)
xvfb-run -a bash tests/sdet/installer_wine.sh NEW.exe OLD.exe   # TC-098 ถึง TC-100
```

เวอร์ชัน 1.1.0 Demo ไม่ผ่าน 13 เคส แก้แล้วใน 1.2.0 Demo

ผลกับ 1.2.0 Demo: ผ่าน 118 ไม่ผ่าน 2 (TC-108 และ TC-109: รูปหรือลายพื้นหลังที่ซ้ำทุกหน้าถูกติ๊กเป็นลายน้ำ)
