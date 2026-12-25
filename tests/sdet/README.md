# ชุดทดสอบ 100 เคส

```
pip install pypdfium2 pillow
python -m pytest tests/sdet                 # TC-001 ถึง TC-097 (ต้องมี qpdf และ pdftotext)
xvfb-run -a bash tests/sdet/installer_wine.sh NEW.exe OLD.exe   # TC-098 ถึง TC-100
```

เวอร์ชัน 1.1.0 Demo ไม่ผ่าน 13 เคส แก้แล้วใน 1.2.0 Demo
