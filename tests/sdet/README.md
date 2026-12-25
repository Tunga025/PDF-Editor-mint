# ชุดทดสอบ TC-001 ถึง TC-275

```
pip install pypdfium2 pillow
python -m pytest tests/sdet                 # ทุกเคสยกเว้น TC-098 ถึง TC-100 (ต้องมี qpdf และ pdftotext)
xvfb-run -a bash tests/sdet/installer_wine.sh NEW.exe OLD.exe   # TC-098 ถึง TC-100
```

เวอร์ชัน 1.1.0 Demo ไม่ผ่าน 13 เคส แก้แล้วใน 1.2.0 Demo

ผลกับ 1.2.0 Demo: ผ่าน 120 ไม่ผ่าน 9 (TC-108, 109, 121, 123, 124, 125, 126, 127, 129)
ผลกับ 1.2.1 Demo: ดูเคสที่ไม่ผ่านได้จาก TC-134, TC-149, TC-155

TC-156 ถึง TC-171 เพิ่มใน 1.2.2, TC-172 ถึง TC-245 ใน 1.2.3 ถึง 1.2.6, TC-246 ถึง TC-275 ใน 1.2.7

ผลกับ 1.2.7 Demo: ไม่ผ่าน 2 เคส (TC-258, TC-275) จะแก้ในเวอร์ชันถัดไป
