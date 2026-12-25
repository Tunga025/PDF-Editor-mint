# ชุดทดสอบ 100 เคส

```
pip install pypdfium2 pillow
python -m pytest tests/sdet                 # TC-001 ถึง TC-097 (ต้องมี qpdf และ pdftotext)
xvfb-run -a bash tests/sdet/installer_wine.sh NEW.exe OLD.exe   # TC-098 ถึง TC-100
```

เคสที่ไม่ผ่านกับ 1.1.0 Demo คือปัญหาที่ยังไม่ได้แก้ จึงคาดว่าจะแดง 13 เคสจนกว่าจะแก้โปรแกรม
